"""EXP-DO-01A DEV 파일럿 실행기. 두 모드:
  --dry-run          : 합성 픽스처만으로 전체 경로(코호트 규칙 → as-of → 기준선 → 태깅 → 집계) 실행. 파일을 쓰지 않고 집계만 출력.
  --real RUN_ID      : MIMIC-IV 3.1 + ED 2.2 + Note 2.2 + Ext-PE DEV 실데이터. 아래 조건이 모두 참일 때만 실행한다.
                       (1) 환경변수 DO01_APPROVED=1 (사용자 승인), (2) RG manifest review_status == RUN, (3) 같은 RUN_ID 출력 폴더 없음.
출력(실데이터): 공개 집계 outputs/<RUN_ID>/pilot_public.json(1~9 는 "<10") + 봉인 ~/medmap_exp_do01_sealed/<RUN_ID>/pilot_sealed.json(600).
환자 ID·원문은 어떤 출력·표준출력에도 쓰지 않는다. 봉인 파일의 사례 키는 HMAC 없이 순번(case_0001…)만 쓴다.
분할: Ext-PE EXP-02 봉인 규칙 sha256('EXTPE|'+subject_id)[0] in '0123' = DEV. CSV 줄 파싱 후 subject_id 를 먼저 판정하고,
TEST 행은 다른 열 값을 참조·저장하지 않고 즉시 버린다(파일 형식상 줄 전체가 파서를 거치는 것은 피할 수 없음).
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import asof_adapter as A  # noqa: E402
import do01_baselines as B  # noqa: E402
import do01_failure_types as F  # noqa: E402

csv.field_size_limit(10**9)
D = Path("<WINDOWS_HOME>/Downloads")
H = D / "mimic_raw/mimiciv_3.1/hosp"
ED = D / "mimic-iv-ed-2.2.zip"
EXTPE = D / "MIMIC-IV-Ext-PE.csv"
RAD = D / "mimic_raw/mimic-iv-note_2.2/note/radiology.csv.gz"
SEALED = Path.home() / "medmap_exp_do01_sealed"
MANIFEST = HERE.parents[1] / ".research-guardian/experiments/EXP-DO-01A/manifest.yaml"
HYP = (A.Hypothesis("COPD exacerbation (experimentally assigned, not a recorded physician judgment)", "EXPERIMENTAL_ASSIGNED"),)
T0_OFFSET = timedelta(minutes=60)          # 사전 고정: T0 = min(ED 도착 + 60분, T1)
T1_GAP = timedelta(seconds=1)              # 사전 고정: T1 = 첫 CTPA 판독문 charttime(검사 시행 시각) − 1초


def is_dev(subject_id: str) -> bool:
    return hashlib.sha256(("EXTPE|" + subject_id).encode()).hexdigest()[0] in "0123"


# ── 코드 정의(사전 고정, 연구자 정의 — 청구 코드이며 임상 확진 아님) ─────────────────
def is_copd(c, v):
    return (v == "10" and c.startswith("J44")) or (v == "9" and (c.startswith("4912") or c == "496"))


def is_copd_exac(c, v):                    # 하위군 표시 전용(퇴원 청구 코드 = T 이후 정보 → 입력 금지)
    return (v == "10" and c.startswith("J441")) or (v == "9" and c == "49121")


def is_vte(c, v):
    return (v == "10" and (c.startswith("I26") or c.startswith("I824") or c.startswith("I825") or c.startswith("Z8671"))) or \
           (v == "9" and (c.startswith("4151") or c.startswith("4534") or c == "V1251"))


def is_af(c, v):
    return (v == "10" and c.startswith("I48")) or (v == "9" and c == "42731")


def is_malignancy(c, v):
    if v == "10":
        return c[:1] == "C" and not c.startswith("C44")
    if v == "9" and c[:3].isdigit():
        return 140 <= int(c[:3]) <= 208 and not c.startswith("173")
    return False


HX_PRED = {"HX_VTE": is_vte, "HX_AF": is_af, "HX_MALIGNANCY": is_malignancy}
CC_RX = {   # 주호소 핵심어(존재만 PRESENT, 없으면 행을 만들지 않음 = NO_RECORD)
    "CC_DYSPNEA": re.compile(r"\b(sob|dyspnea|short(ness)? of breath|difficulty breathing|dib)\b", re.I),
    "CC_CHEST_PAIN": re.compile(r"\b(chest pain|cp)\b", re.I),
    "CC_HEMOPTYSIS": re.compile(r"\bhemoptysis\b", re.I),
    "CC_SYNCOPE": re.compile(r"\bsyncope\b", re.I),
    "CC_COUGH": re.compile(r"\bcough\b", re.I),
    "CC_LEG_PAIN_OR_SWELLING": re.compile(r"\b(leg|calf)\s*(pain|swelling)\b", re.I),
}
LAB_LABELS = {"DDIMER": ("d-dimer", "ddimer"), "BNP": ("ntprobnp", "bnp", "nt-probnp"), "TROPONIN": ("troponin",)}


def lab_category(flag: str, valuenum: str, ref_lo: str, ref_hi: str, storetime: str):
    """검사실 원천 범주(사전 고정). abnormal flag → ABNORMAL / 수치 + flag 없음 + 참고범위 있음 → NORMAL /
    수치 있음·참고범위 없음 → None(값만, 기준치 미등록 → INDETERMINATE) / 수치·flag 없음 + storetime 있음 → NONNUMERIC(INDETERMINATE) /
    그 외 None(결과 시각 없음 → 대기 또는 시각 모름)."""
    flag = (flag or "").strip().lower()
    if flag == "abnormal":
        return "ABNORMAL"
    if valuenum:
        return "NORMAL" if flag == "" and (ref_lo or ref_hi) else None
    return "NONNUMERIC" if storetime else None


CTPA_WINDOW = timedelta(hours=24)          # D1 사전 고정: ED 도착 후 24시간 이내 첫 CTPA
POS_LABELS = frozenset({"acute", "subsegmental"})     # D10: 둘 다 양성, 하위 수 별도, 아분절 단독은 민감도에서 제외


def index_ctpa_time_problem(charttime, storetime):
    """첫(index) CTPA 시각 사전 제외 규칙. 문제 없으면 None, 있으면 흐름표 키(전체 실행을 멈추지 않고 사례만 제외)."""
    if storetime is None:
        return "excluded_ctpa_storetime_missing"
    if storetime < charttime:                    # 판독 확인이 시행보다 이름 → 시각 역전(T1 ≥ 참조 시각이 되어 어댑터가 거부할 사례)
        return "excluded_ctpa_storetime_before_charttime"
    return None


def classify_visit(intime, ed_outtime, ctpas) -> dict:
    """방문 1개의 참조 범주(D1·D2·D10, 사전 고정). ctpas = [(charttime, storetime, label)] — 이 방문 기간의 Ext-PE CTPA.
    - index = 도착~도착+24h(경계 포함) 안 첫 CTPA(charttime 최소). 같은 시각 CTPA 여러 개(중복)는 한 묶음.
    - index 라벨: acute/subsegmental → PE_POS, negative → PE_NEG, 그 외 → 제외. 같은 시각에 양성과 비양성이 섞이면 제외(충돌).
    - index 음성 + 같은 24h 창 안 이후 양성 → DISCORDANT_FIRST_NEG_LATER_POS(양성·음성 어디에도 넣지 않음).
    - 24h 안 CTPA 없음 + 방문 중 그 뒤 CTPA 있음 → excluded_first_ctpa_after_24h.
    반환: status, t1, ref, label_subtype(ACUTE_INCLUDED/SUBSEGMENTAL_ONLY/None), ctpa_location(ED_STAY/AFTER_ED_DEPARTURE), n_dup_at_index."""
    cs = sorted((c for c in ctpas if c[0] is not None), key=lambda c: (c[0], c[1] or c[0], c[2]))
    inwin = [c for c in cs if intime <= c[0] <= intime + CTPA_WINDOW]
    if not inwin:
        return {"status": "excluded_first_ctpa_after_24h" if cs else "no_ctpa_in_visit"}
    t_idx = inwin[0][0]
    idx = [c for c in inwin if c[0] == t_idx]
    labs = {c[2] for c in idx}
    stores = [c[1] for c in idx if c[1] is not None]
    ref = min(stores) if len(stores) == len(idx) else None
    out = {"t1": t_idx - T1_GAP, "ref": ref, "n_dup_at_index": len(idx) - 1, "label_subtype": None,
           "ctpa_location": "ED_STAY" if ed_outtime is not None and t_idx <= ed_outtime else "AFTER_ED_DEPARTURE"}
    if labs & POS_LABELS and labs - POS_LABELS:
        return {**out, "status": "excluded_index_ctpa_conflicting_duplicate"}
    bad = index_ctpa_time_problem(t_idx, ref)
    if bad:
        return {**out, "status": bad}
    if labs & POS_LABELS:
        return {**out, "status": "PE_POS", "label_subtype": "SUBSEGMENTAL_ONLY" if labs == {"subsegmental"} else "ACUTE_INCLUDED"}
    if labs == {"negative"}:
        if any(c[2] in POS_LABELS for c in inwin if c[0] > t_idx):
            return {**out, "status": "DISCORDANT_FIRST_NEG_LATER_POS"}
        # 참조 완전성 감사(c): index 음성 뒤 24h 창 밖·같은 방문 안 양성(라벨 불변, 봉인 집계만)
        later = any(c[2] in POS_LABELS for c in cs if c[0] > intime + CTPA_WINDOW)
        return {**out, "status": "PE_NEG", "same_visit_pos_after_24h": later}
    return {**out, "status": "excluded_index_chronic_or_equivocal"}


def choose_visits(visits: list) -> tuple:
    """환자당 1방문(사전 고정): PE_POS 방문이 있으면 첫 PE_POS, 없으면 첫 PE_NEG. DISCORDANT·제외 방문은 선택 대상 아님.
    visits: [{"subject", "intime", "status", ...}]. 반환 (선택 목록, 선택 관련 집계). 선택 방문에 selection 정보(반복 방문 등)를 붙인다."""
    by_s = collections.defaultdict(list)
    for v in visits:
        by_s[v["subject"]].append(v)
    chosen, stat = [], collections.Counter()
    for s, vs in sorted(by_s.items()):
        vs = sorted(vs, key=lambda v: v["intime"])
        pos = [v for v in vs if v["status"] == "PE_POS"]
        neg = [v for v in vs if v["status"] == "PE_NEG"]
        if not pos and not neg:
            if any(v["status"] == "DISCORDANT_FIRST_NEG_LATER_POS" for v in vs):
                stat["patients_only_discordant"] += 1
            continue
        c = dict(pos[0] if pos else neg[0])
        c["selection"] = {"patient_has_pos_and_neg_visits": bool(pos and neg),
                          "neg_ctpa_visit_before_chosen_pos": bool(pos and any(v["intime"] < c["intime"] for v in neg)),
                          "patient_has_discordant_visit": any(v["status"] == "DISCORDANT_FIRST_NEG_LATER_POS" for v in vs),
                          "n_eligible_visits_before_chosen": sum(1 for v in vs if v["intime"] < c["intime"])}
        stat["patients_with_pos_and_neg_visits"] += c["selection"]["patient_has_pos_and_neg_visits"]
        stat["patients_neg_before_chosen_pos"] += c["selection"]["neg_ctpa_visit_before_chosen_pos"]
        stat["patients_with_discordant_visit_but_chosen_other"] += c["selection"]["patient_has_discordant_visit"]
        chosen.append(c)
    return chosen, dict(stat)


def prior_available(entries, t, pred, latest: bool = False):
    """entries: [(이용 가능 시각, 출처, [(code, ver)])]. 이용 가능 시각 < t 이고 pred 를 만족하는 코드가 있는 항목의 가장 이른(또는 늦은) 시각.
    엄격 '<': 같은 시각은 이전이 아님. 없으면 None."""
    hits = [dt for dt, _src, cs in entries if dt is not None and dt < t and any(pred(c, v) for c, v in cs)]
    return (max(hits) if latest else min(hits)) if hits else None


def visit_end(ed_outtime, hadm_dischtime):
    """방문 기간 끝 = ED 퇴실과 연결 입원 퇴원 중 늦은 것(하나만 있으면 그것)."""
    if ed_outtime and hadm_dischtime:
        return max(ed_outtime, hadm_dischtime)
    return ed_outtime or hadm_dischtime


def in_window(t, start, end) -> bool:
    return t is not None and start is not None and end is not None and start <= t <= end


def is_pe(c, v):                           # 참조 완전성 감사 전용(입력 아님)
    return (v == "10" and c.startswith("I26")) or (v == "9" and c.startswith("4151"))


def norm(code: str) -> str:
    return code.replace(".", "").strip().upper()


def ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.strip())
    except ValueError:
        return None


# ── 사례 구성(공통: 합성·실데이터 모두 같은 함수) ───────────────────────────────
# 분석 변형(사전 고정): main = 활력징후 최악값(D3) + 빈호흡 HPO >20(D4)
#   sens_vital_last = 활력징후 마지막 값 / sens_tachypnea_ge30 = A 의 빈호흡 매핑 ≥30 / sens_exclude_subsegmental = 아분절 단독 양성 제외(집계 단계)
VARIANTS = {"main": ("WORST", None), "sens_vital_last": ("LAST", None), "sens_tachypnea_ge30": ("WORST", A.SENS_TACHYPNEA_CUTOFF)}


def _eval_timepoints(case: dict, vital_rule: str, tachy) -> tuple:
    tps, t1_ai = {}, None
    t0 = min(case["intime"] + T0_OFFSET, case["t1"])
    for name, t, applicable in (("T0", t0, False), ("T1", case["t1"], True)):
        ai = A.build_asof(case["key"], case["rows"], t, HYP, reference_available_at=case["ref_available_at"], vital_rule=vital_rule)
        res = B.run_all(ai, in_original_applicability=applicable, tachypnea_cutoff=tachy)
        tps[name] = {
            "states": ai.counts(),
            "concept_states": {c: it.state for c, it in ai.items.items()},
            "audit": {k: v for k, v in ai.audit.items() if k != "max_used_available_at"},
            "results": [{"baseline": r.baseline, "decision": r.decision, "reasons": list(r.reasons)[:3], "used": list(r.used),
                         "ignored": list(r.ignored), "tags": [(x.code, x.status, x.subtype) for x in F.tag(ai, r, case["label"])],
                         "c1_condition_ok": B.c1_no_signal_condition_ok(r)} for r in res],
        }
        if name == "T1":
            t1_ai = ai
    return tps, t1_ai, t0


def evaluate_case(case: dict) -> dict:
    """case: key, label(PE_POS/PE_NEG), label_subtype, exac_subgroup(bool, 퇴원 청구 코드 — 입력 아님), intime, t1, ref_available_at,
    rows(추상 이벤트 행), confounders(dict, 선택). 반환: 주 분석 timepoints + sensitivity + confounders(식별정보 없음)."""
    out = {"label": case["label"], "label_subtype": case.get("label_subtype"), "exac_subgroup": case["exac_subgroup"]}
    tps, t1_ai, t0 = _eval_timepoints(case, *VARIANTS["main"])
    out["timepoints"] = tps
    out["sensitivity"] = {k: {"timepoints": _eval_timepoints(case, *v)[0]} for k, v in VARIANTS.items() if k != "main"}
    conf = dict(case.get("confounders") or {})
    conf["hours_arrival_to_T1"] = round((case["t1"] - case["intime"]).total_seconds() / 3600, 2)
    conf["T0_equals_T1"] = t0 == case["t1"]
    for c in ("DDIMER", "BNP"):
        conf[f"{c.lower()}_result_available_at_T1"] = t1_ai.items[c].available_at is not None
    out["confounders"] = conf
    return out


DEC = B.DECISIONS                                       # SIGNAL / NO_SIGNAL / RULE_OUT_DIRECTION / HOLD — 상호 배타·전체 포괄
GROUPS = ("PE_POS", "PE_NEG", "PE_NEG_EXAC")           # PE_NEG_EXAC ⊂ PE_NEG — 합산 금지
MASK = "MASKED"
DENOMINATOR_NOTE = "모든 범주의 분모 = 해당 군 환자 전체(HOLD·RULE_OUT_DIRECTION 포함). 네 범주 합 = 군 n. PE_NEG_EXAC 는 PE_NEG 의 부분집합(합산 금지)"


def sup(n: int):
    return n if (n == 0 or n >= 10) else "<10"


def _groups(e) -> list:
    return [e["label"]] + (["PE_NEG_EXAC"] if e["label"] == "PE_NEG" and e["exac_subgroup"] else [])


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple:
    """Wilson 점수 구간(95%). 반환 (점추정, 하한, 상한). n=0 이면 예외."""
    if n <= 0:
        raise ValueError("n must be > 0")
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return p, max(0.0, c - h), min(1.0, c + h)


def _ci_cell(k: int, n: int):
    """사전 고정: 분모 = 군 환자 전체(HOLD 포함), 범주 각각. 군 n<10 이면 미산출. 0/n 은 '0, 95% 상한 x'."""
    if n < 10:
        return "NOT_COMPUTED_N_LT_10"
    p, lo, hi = wilson(k, n)
    if k == 0:
        return {"k": 0, "n": n, "estimate": 0.0, "note": f"0/{n}, 95% 상한 {hi:.3f}", "upper": round(hi, 4)}
    return {"k": k, "n": n, "estimate": round(p, 4), "lower": round(lo, 4), "upper": round(hi, 4)}


def is_structural_cell(baseline: str, tp: str, decision: str) -> bool:
    """D7: 사전 등록 구조 칸(ALWAYS 기준선·시점의 모든 칸, FORBIDDEN 판정 칸)."""
    for b, t, _g, kind, dec, _w in B.STRUCTURAL_CELLS:
        if b == baseline and (t == "*" or t == tp) and (kind == "ALWAYS" or (kind == "FORBIDDEN" and dec == decision)):
            return True
    return False


def is_structural_tag(baseline: str, tp: str, tag: tuple) -> bool:
    """구조 태그: ALWAYS 구조 칸(기준선·시점)에서 나온 모든 태그, F2 NOT_IN_RULE_DEFINITION, F7 NO_HPO_MAPPING."""
    code, _st, sub = (tuple(tag) + ("",))[:3]
    return B.always_cell(baseline, tp) or (code == "F2" and sub == "NOT_IN_RULE_DEFINITION") or (code == "F7" and sub == "NO_HPO_MAPPING")


def _raw_counts(evals: list, key: str = "timepoints") -> dict:
    n = {g: sum(1 for e in evals if g in _groups(e)) for g in GROUPS}
    dec, tags, cs, au = {}, {}, {}, {}
    for tp in ("T0", "T1"):
        dc, tg, c_s, a_u = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
        for e in evals:
            x = (e[key] if key == "timepoints" else e["sensitivity"][key]["timepoints"])[tp]
            for k, v in x["audit"].items():
                if isinstance(v, int) and not isinstance(v, bool):
                    a_u[k] += v
            for c, st in x["concept_states"].items():
                c_s[(c, st)] += 1
            for r in x["results"]:
                for g in _groups(e):
                    dc[(r["baseline"], g, r["decision"])] += 1
                    for t in r["tags"]:
                        tg[(r["baseline"], g) + tuple(t)] += 1
        dec[tp], tags[tp], cs[tp], au[tp] = dc, tg, c_s, a_u
    baselines = sorted({r["baseline"] for e in evals for r in e["timepoints"]["T1"]["results"]})
    return {"n": n, "decisions": dec, "tags": tags, "concept_states": cs, "audit": au, "baselines": baselines}


def _decision_table(raw: dict, tp: str, observed: bool) -> dict:
    return {f"{b}|{g}|{d}": raw["decisions"][tp].get((b, g, d), 0) for b in raw["baselines"] for g in GROUPS for d in DEC
            if is_structural_cell(b, tp, d) != observed}


def _structural_block(evals: list, raw: dict) -> dict:
    flat = collections.Counter()
    for tp in ("T0", "T1"):
        for (b, _g, d), v in raw["decisions"][tp].items():
            if _g != "PE_NEG_EXAC":                       # 하위군 중복 계산 방지
                flat[(b, tp, d)] += v
    c1_bad = sum(1 for e in evals for tp in ("T0", "T1") for r in e["timepoints"][tp]["results"] if not r.get("c1_condition_ok", True))
    return {"preregistered": [{"baseline": b, "timepoint": t, "kind": k, "decision": d, "reason": w} for b, t, _g, k, d, w in B.STRUCTURAL_CELLS],
            "structural_tags": list(B.STRUCTURAL_TAGS),
            "violations": [list(v) for v in B.structural_violations(flat)], "c1_no_signal_condition_violations": c1_bad,
            "note": "구조 칸은 코드·정의로 정해진 값이며 관측 결과(실패·성능)가 아니다. 위반이 있으면 구현 이상으로 보고"}


CONF_CATEGORICAL = ("ctpa_location", "T0_equals_T1", "ddimer_result_available_at_T1", "bnp_result_available_at_T1", "admitted", "prior_vte",
                    "sex", "age_band", "ed_disposition", "prior_copd_code_to_visit_lt7d", "n_eligible_visits_before_chosen",
                    "patient_has_pos_and_neg_visits", "neg_ctpa_visit_before_chosen_pos", "patient_has_discordant_visit", "label_subtype",
                    "n_dup_ctpa_at_index")
CONF_CONTINUOUS = ("hours_arrival_to_T1", "days_prior_copd_code_to_visit")


def _conf_value(e, k):
    if k == "label_subtype":
        return e.get("label_subtype")
    c = e.get("confounders", {})
    v = c.get(k, (c.get("selection") or {}).get(k))
    if k == "n_eligible_visits_before_chosen" and isinstance(v, int):
        return "0" if v == 0 else "1" if v == 1 else "2+"
    return v


def _quantiles(xs: list) -> dict:
    """사분위 방식(사전 고정): 최근접 순위(nearest-rank) — 정렬 후 round(p·(n−1)) 번째 값. 봉인 전용 정확값."""
    xs = sorted(xs)
    q = lambda p: xs[min(len(xs) - 1, max(0, round(p * (len(xs) - 1))))]  # noqa: E731
    return {"n": len(xs), "median": q(0.5), "q1": q(0.25), "q3": q(0.75)}


def confounder_tables(evals: list) -> dict:
    """D8 교락·선택 표(군별). 정확값 — 봉인 전용. 공개는 public_aggregate 에서 행 단위 가림."""
    out = {"categorical": {}, "continuous": {}}
    for g in GROUPS:
        m = [e for e in evals if g in _groups(e)]
        for k in CONF_CATEGORICAL:
            out["categorical"][f"{g}|{k}"] = dict(collections.Counter(str(_conf_value(e, k)) for e in m))
        for k in CONF_CONTINUOUS:
            xs = [_conf_value(e, k) for e in m if isinstance(_conf_value(e, k), (int, float)) and not isinstance(_conf_value(e, k), bool)]
            out["continuous"][f"{g}|{k}"] = _quantiles(xs) if len(xs) >= 10 else {"n": len(xs), "note": "n<10 요약 미산출"}
    return out


def crosstab_t1(evals: list, b1: str, b2: str) -> dict:
    """사전 등록 짝 비교(기술용, 검정 없음): T1 에서 두 기준선 판정 4×4 교차표, 군별."""
    out = {}
    for g in GROUPS:
        tab = {f"{a}x{c}": 0 for a in DEC for c in DEC}
        for e in evals:
            if g not in _groups(e):
                continue
            d = {r["baseline"]: r["decision"] for r in e["timepoints"]["T1"]["results"]}
            if b1 in d and b2 in d:
                tab[f"{d[b1]}x{d[b2]}"] += 1
        out[g] = tab
    return {"rows": b1, "cols": b2, "tables": out, "note": "기술용 교차표 — 일치도 검정·우월성 해석 없음"}


def sealed_aggregate(evals: list) -> dict:
    """봉인 전용(가림 없음): 정확 개수 + Wilson CI + T0×T1 전이표 + B_WD↔B_PROBE 불일치 + 구조/관측 분리 + 민감도 + 교락 표. 검정 없음."""
    raw = _raw_counts(evals)
    out = {"n_cases": raw["n"], "tag_count_unit": F.TAG_COUNT_UNIT, "denominator_rule": DENOMINATOR_NOTE,
           "ci_rule": "Wilson 95%, " + DENOMINATOR_NOTE + ", 범주 각각, 군 n<10 미산출, 0/n 은 95% 상한 표기. 검정 없음",
           "structural": _structural_block(evals, raw), "decisions_observed": {}, "decisions_structural": {}, "wilson_ci_95": {},
           "tags_observed": {}, "tags_structural": {}, "concept_states": {}, "audit": {tp: dict(v) for tp, v in raw["audit"].items()},
           "transitions_T0_T1": {}, "b_wd_vs_b_probe_disagreement": {}, "probe_hold_reasons": {}, "sensitivity": {},
           "confounders": confounder_tables(evals), "crosstab_T1_A_x_C2": crosstab_t1(evals, "A_assess_working_dx", "C2_copd_pe_predictors"),
           "rule_out_note": B.RULE_OUT_NOTE,
           "label_subtypes": {g: dict(collections.Counter(str(e.get("label_subtype")) for e in evals if g in _groups(e))) for g in GROUPS}}
    for tp in ("T0", "T1"):
        out["decisions_observed"][tp] = _decision_table(raw, tp, True)
        out["decisions_structural"][tp] = _decision_table(raw, tp, False)
        tg_o, tg_s = {}, {}
        for k, v in sorted(raw["tags"][tp].items()):
            (tg_s if is_structural_tag(k[0], tp, k[2:]) else tg_o)["|".join(map(str, k))] = v
        out["tags_observed"][tp], out["tags_structural"][tp] = tg_o, tg_s
        out["concept_states"][tp] = {"|".join(k): v for k, v in sorted(raw["concept_states"][tp].items())}
        out["wilson_ci_95"][tp] = {f"{b}|{g}|{d}": _ci_cell(raw["decisions"][tp].get((b, g, d), 0), raw["n"][g])
                                   for b in raw["baselines"] for g in GROUPS for d in DEC if not is_structural_cell(b, tp, d)}
        dis = {}
        for g in GROUPS:
            m = [e for e in evals if g in _groups(e)]
            res = [{r["baseline"]: r["decision"] for r in e["timepoints"][tp]["results"]} for e in m]
            dis[g] = {"n": len(m), "disagree": sum(1 for r in res if r.get("B_hybrid_WD") != r.get(B.B_PROBE_ID))}
        out["b_wd_vs_b_probe_disagreement"][tp] = {"structural": "구조적 0(정보 없음): 두 기준선 모두 ALWAYS HOLD 구조 칸", "counts": dis}
        pr = collections.Counter()
        for e in evals:
            for r in e["timepoints"][tp]["results"]:
                if r["baseline"] == B.B_PROBE_ID:
                    pr[(e["label"], (r.get("reasons") or ["?"])[0])] += 1
        out["probe_hold_reasons"][tp] = {"|".join(k): v for k, v in sorted(pr.items())}
    for b in raw["baselines"]:
        for g in GROUPS:
            tab = {f"{a}->{c}": 0 for a in DEC for c in DEC}
            for e in evals:
                if g not in _groups(e):
                    continue
                d0 = next(r["decision"] for r in e["timepoints"]["T0"]["results"] if r["baseline"] == b)
                d1 = next(r["decision"] for r in e["timepoints"]["T1"]["results"] if r["baseline"] == b)
                tab[f"{d0}->{d1}"] += 1
            st = ("STRUCTURAL_ALL" if B.always_cell(b, "T0") and B.always_cell(b, "T1")
                  else "STRUCTURAL_T0_ROW(T0 전원 HOLD)" if B.always_cell(b, "T0") else "OBSERVED")
            out["transitions_T0_T1"][f"{b}|{g}"] = {"structural": st, "table": tab}
    for k in VARIANTS:
        if k == "main" or not all(k in e.get("sensitivity", {}) for e in evals):
            continue
        rs = _raw_counts(evals, k)
        out["sensitivity"][k] = {"n_cases": rs["n"], "decisions": {tp: _decision_table(rs, tp, True) for tp in ("T0", "T1")}}
    ns = [e for e in evals if e.get("label_subtype") != "SUBSEGMENTAL_ONLY"]
    rs = _raw_counts(ns)
    out["sensitivity"]["sens_exclude_subsegmental"] = {"n_cases": rs["n"], "n_excluded_subsegmental_only": len(evals) - len(ns),
                                                       "decisions": {tp: _decision_table(rs, tp, True) for tp in ("T0", "T1")}}
    return out


def _mask_rows(rows: dict) -> dict:
    """rows: 행 키 → {열: 정수}. 1차: 1~9 → MASK. 2차: 행에 MASK 가 하나라도 있으면 그 행 전체(0·≥10 포함) MASK(합계·상보 역산 차단)."""
    out = {}
    for rk, cells in rows.items():
        if any(0 < v < 10 for v in cells.values()):
            out[rk] = {c: MASK for c in cells}
        else:
            out[rk] = dict(cells)
    return out


def _band(key: str, q: dict) -> dict:
    w = 1 if key.endswith("hours_arrival_to_T1") else 30
    f = lambda x: f"{int(x // w) * w}-{int(x // w) * w + w}"  # noqa: E731
    return {"n": q["n"], "median": f(q["median"]), "q1": f(q["q1"]), "q3": f(q["q3"]), "unit": "h" if w == 1 else "d"}


FLOW_GROUPS = (("dev_ed_visits_prior_copd_strict", "visit_status:"),)      # (합계 키, 구성 키 접두사)
FLOW_SUBSETS = (("patients_PE_POS", "patients_PE_POS_subsegmental_only"),)
FLOW_SEALED_ONLY_PREFIX = ("refaudit:", "type_of_pe:", "labevents_")      # 공개 제외(정확값 봉인만)


def public_flow(flow: dict) -> dict:
    """흐름표 공개용: 봉인 전용 키 제외, 1차 1~9 가림, 합계·구성 묶음에 가린 칸이 있으면 묶음 전체 가림, 부분집합 차가 1~9 면 부분집합 가림."""
    f = {k: v for k, v in flow.items() if not k.startswith(FLOW_SEALED_ONLY_PREFIX)}
    out = {k: (MASK if 0 < v < 10 else v) for k, v in f.items()}
    for total, prefix in FLOW_GROUPS:
        keys = [total] + [k for k in f if k.startswith(prefix)]
        if any(out.get(k) == MASK for k in keys if k in out):
            for k in keys:
                if k in out:
                    out[k] = MASK
    for sup_k, sub_k in FLOW_SUBSETS:
        if sup_k in f and sub_k in f and 0 < f[sup_k] - f[sub_k] < 10:
            out[sub_k] = MASK
            if f[sub_k] != 0:
                out[sup_k] = MASK
    return out


def public_aggregate(evals: list) -> dict:
    """공개용: 2차 보완 가림. 민감도·CI·전이표·사례별 정보는 공개하지 않는다(봉인 전용).
    - 군 n: 1~9 MASK. PE_NEG 와 PE_NEG_EXAC 의 차가 1~9 면 PE_NEG_EXAC n 도 MASK.
    - 판정: 행 = (시점, 기준선, 군), 열 = 네 범주(0 포함). 군 n 이 MASK 면 그 행도 MASK.
      PE_NEG − PE_NEG_EXAC 차가 1~9 인 칸이 있으면 PE_NEG_EXAC 행 전체 MASK. 그다음 행 단위 2차 가림. 구조/관측 칸은 분리 표기.
    - 태그: 같은 (시점, 기준선, 군) 판정 행이 MASK 면 그 태그도 MASK, 아니면 1~9 MASK.
    - 개념 상태·교락 범주: 행 단위 2차 가림. 교락 연속값은 n≥10 일 때 사분위만.
    - 감사 합계: 1~9 MASK."""
    raw = _raw_counts(evals)
    n = raw["n"]
    n_pub = {g: (MASK if 0 < v < 10 else v) for g, v in n.items()}
    if 0 < n["PE_NEG"] - n["PE_NEG_EXAC"] < 10:
        n_pub["PE_NEG_EXAC"] = MASK
    out = {"n_cases": n_pub, "tag_count_unit": F.TAG_COUNT_UNIT, "denominator_rule": DENOMINATOR_NOTE, "decisions_observed": {},
           "decisions_structural": {}, "tags_observed": {}, "tags_structural": {}, "concept_states": {}, "audit": {}, "confounders": {},
           "structural": {k: v for k, v in _structural_block(evals, raw).items() if k != "violations"} | {
               "n_violations": len(_structural_block(evals, raw)["violations"])},
           "masking_rule": "1차 1~9 가림 + 2차 행 단위 보완 가림(합계·상보 칸 포함) + 하위군 차감 가림"}
    for tp in ("T0", "T1"):
        rows = {(b, g): {d: raw["decisions"][tp].get((b, g, d), 0) for d in DEC} for b in raw["baselines"] for g in GROUPS}
        for b in raw["baselines"]:
            for d in DEC:
                diff = rows[(b, "PE_NEG")][d] - rows[(b, "PE_NEG_EXAC")][d]
                if 0 < diff < 10:
                    rows[(b, "PE_NEG_EXAC")] = {k: 5 for k in DEC}      # 행 전체를 가리도록 1~9 표식
        masked = _mask_rows(rows)
        for (b, g) in rows:
            if n_pub[g] == MASK:
                masked[(b, g)] = {d: MASK for d in DEC}
        out["decisions_observed"][tp] = {f"{b}|{g}|{d}": masked[(b, g)][d] for (b, g) in masked for d in DEC if not is_structural_cell(b, tp, d)}
        out["decisions_structural"][tp] = {f"{b}|{g}|{d}": masked[(b, g)][d] for (b, g) in masked for d in DEC if is_structural_cell(b, tp, d)}
        tg_o, tg_s = {}, {}
        for k, v in sorted(raw["tags"][tp].items()):
            b, g = k[0], k[1]
            sub_diff = False
            if g == "PE_NEG_EXAC":                             # 하위군 차감 가림: PE_NEG − PE_NEG_EXAC 가 1~9 면 EXAC 태그 가림
                sub_diff = 0 < raw["tags"][tp].get((b, "PE_NEG") + tuple(k[2:]), 0) - v < 10
            if g == "PE_NEG":                                  # 반대 방향: EXAC 가 공개되고 차가 1~9 면 PE_NEG 쪽도 가림
                sub_diff = 0 < v - raw["tags"][tp].get((b, "PE_NEG_EXAC") + tuple(k[2:]), 0) < 10
            val = MASK if (masked[(b, g)]["SIGNAL"] == MASK or 0 < v < 10 or sub_diff) else v
            (tg_s if is_structural_tag(b, tp, k[2:]) else tg_o)["|".join(map(str, k))] = val
        out["tags_observed"][tp], out["tags_structural"][tp] = tg_o, tg_s
        crow = collections.defaultdict(dict)
        for (c, st), v in raw["concept_states"][tp].items():
            crow[c][st] = v
        for c in crow:
            for st in A.STATES:
                crow[c].setdefault(st, 0)
        cm = _mask_rows(crow)
        out["concept_states"][tp] = {f"{c}|{st}": cm[c][st] for c in sorted(cm) for st in A.STATES}
        out["audit"][tp] = {k: (MASK if 0 < v < 10 else v) for k, v in raw["audit"][tp].items()}
    ct = confounder_tables(evals)
    cat = _mask_rows({k: v for k, v in ct["categorical"].items()})
    for k in cat:
        g, item = k.split("|", 1)
        if n_pub[g] == MASK:
            cat[k] = {c: MASK for c in cat[k]}
        if g in ("PE_NEG", "PE_NEG_EXAC"):                    # 하위군 차감 가림(범주별 차가 1~9 면 두 행 모두)
            a, b = ct["categorical"].get(f"PE_NEG|{item}", {}), ct["categorical"].get(f"PE_NEG_EXAC|{item}", {})
            if any(0 < a.get(c, 0) - b.get(c, 0) < 10 for c in set(a) | set(b)):
                cat[k] = {c: MASK for c in cat[k]}
    out["confounders"] = {"categorical": cat, "continuous": {k: (_band(k, v) if v.get("n", 0) >= 10 and n_pub[k.split("|")[0]] != MASK else MASK)
                                                             for k, v in ct["continuous"].items()},
                          "continuous_rule": "공개 사분위는 구간화(시간 1시간 단위, 일 30일 단위). 정확값은 봉인만"}
    out["flow_rule"] = "흐름표는 public_flow() 로 합계·구성 묶음 단위 2차 가림"
    cross_suppress(evals, out)                               # 3차: 교차 보완 가림(2026-11-24 deviation, 검증 FAILED 원인 수정)
    return out


# ── 교차 보완 가림(3차) ───────────────────────────────────────────────────────
# 검증에서 발견된 경로: concept_states(전체 n 기준) BNP 상태 합 − confounders PE_NEG BNP 결과 존재 = PE_POS 칸(1~9) 역산.
# 일반화: 공개되는 모든 사례 단위 개수 칸을 '사례 집합'으로 복원하고, 같은 행 안 칸들의 모든 합집합 조합끼리
#   X ⊇ Y 이고 0 < |X| − |Y| < 10 이면 X − Y 가 공개 숫자만으로 1~9 를 드러낸다 → 우선순위가 낮은 쪽 행을 가린다. 더 없을 때까지 반복.
#   (같은 행 안의 보완 역산은 기존 2차 가림이 막는다. 사건 단위 합계(audit)·흐름표(방문 단위)·구간화 연속값은 사례 집합이 아니라 대상 밖)
_MASK_PRIORITY = {"cs": 0, "conf": 0, "tag": 1, "dec": 2, "n": 9}     # 낮을수록 먼저 가림. n_cases 는 가리지 않음


def _public_cells(evals: list, out: dict) -> dict:
    """공개 칸 → (행 id, 사례 집합 bitset, 공개 여부). 사례 집합은 evals 에서 다시 계산한다."""
    cells = {}

    def bits(pred):
        b = 0
        for i, e in enumerate(evals):
            if pred(e):
                b |= 1 << i
        return b
    for g, v in out["n_cases"].items():
        cells[("n", g)] = (("n", g), bits(lambda e, g=g: g in _groups(e)), v != MASK)
    for sec in ("decisions_observed", "decisions_structural"):
        for tp, d in out[sec].items():
            for k, v in d.items():
                b, g, dec = k.split("|")
                cells[(sec, tp, k)] = (("dec", tp, b, g), bits(lambda e, tp=tp, b=b, g=g, dec=dec: g in _groups(e) and any(
                    r["baseline"] == b and r["decision"] == dec for r in e["timepoints"][tp]["results"])), v != MASK)
    for sec in ("tags_observed", "tags_structural"):
        for tp, d in out[sec].items():
            for k, v in d.items():
                parts = k.split("|")
                b, g, tag = parts[0], parts[1], tuple(parts[2:])
                cells[(sec, tp, k)] = (("tag", tp, k), bits(lambda e, tp=tp, b=b, g=g, tag=tag: g in _groups(e) and any(
                    r["baseline"] == b and any(tuple(map(str, t)) == tag for t in r["tags"]) for r in e["timepoints"][tp]["results"])), v != MASK)
    for tp, d in out["concept_states"].items():
        for k, v in d.items():
            c, st = k.split("|")
            cells[("cs", tp, k)] = (("cs", tp, c), bits(lambda e, tp=tp, c=c, st=st: e["timepoints"][tp]["concept_states"].get(c) == st),
                                    v != MASK)
    for rk, row in out["confounders"]["categorical"].items():
        g, item = rk.split("|", 1)
        for val, v in row.items():
            cells[("conf", rk, val)] = (("conf", rk), bits(lambda e, g=g, item=item, val=val: g in _groups(e) and str(_conf_value(e, item)) == val),
                                        v != MASK)
    return cells


def find_cross_leaks(evals: list, out: dict, max_row_cells: int = 8) -> list:
    """공개 칸(같은 행 안 공개 칸들의 합집합 포함) 쌍 중 X ⊇ Y, 0 < |X|−|Y| < 10 인 것. 반환 [(X 행, Y 행, 차)]."""
    cells = _public_cells(evals, out)
    rows = collections.defaultdict(list)
    for _k, (row, b, pub) in cells.items():
        if pub:
            rows[row].append(b)
    sets = []                                                     # (개수, bitset, 행)
    for row, bs in rows.items():
        bs = bs[:max_row_cells]
        for mask in range(1, 1 << len(bs)):
            u = 0
            for j, b in enumerate(bs):
                if mask >> j & 1:
                    u |= b
            sets.append((bin(u).count("1"), u, row))
    uniq = {}
    for c, u, row in sets:
        uniq.setdefault(u, (c, row))
    items = sorted(((c, u, row) for u, (c, row) in uniq.items()), key=lambda x: x[0])
    counts = [x[0] for x in items]
    import bisect
    leaks = []
    for cX, uX, rX in items:
        lo = bisect.bisect_left(counts, cX - 9)
        hi = bisect.bisect_left(counts, cX)
        for cY, uY, rY in items[lo:hi]:
            if uY & ~uX == 0 and 0 < cX - cY < 10:
                leaks.append((rX, rY, cX - cY))
    return leaks


def _mask_public_row(out: dict, row: tuple) -> None:
    kind = row[0]
    if kind == "cs":
        _, tp, c = row
        for k in out["concept_states"][tp]:
            if k.split("|")[0] == c:
                out["concept_states"][tp][k] = MASK
    elif kind == "conf":
        r = out["confounders"]["categorical"][row[1]]
        for k in r:
            r[k] = MASK
    elif kind == "tag":
        _, tp, key = row
        for sec in ("tags_observed", "tags_structural"):
            if key in out[sec][tp]:
                out[sec][tp][key] = MASK
    elif kind == "dec":
        _, tp, b, g = row
        for sec in ("decisions_observed", "decisions_structural"):
            for k in out[sec][tp]:
                kb, kg, _d = k.split("|")
                if kb == b and kg == g:
                    out[sec][tp][k] = MASK


def cross_suppress(evals: list, out: dict, max_iter: int = 200) -> dict:
    """find_cross_leaks 가 0 이 될 때까지 우선순위가 낮은 행부터 가린다(cs·conf → tag → dec, n_cases 는 가리지 않음).
    가린 행 목록을 out['cross_suppression'] 에 남긴다(값 없이 행 이름만)."""
    masked_rows = []
    for _ in range(max_iter):
        leaks = find_cross_leaks(evals, out)
        if not leaks:
            break
        rX, rY, _d = leaks[0]
        cand = [r for r in (rX, rY) if r[0] != "n"]
        if not cand:
            raise RuntimeError("n_cases 끼리의 역산 — 군 n 가림 규칙 점검 필요")
        target = min(cand, key=lambda r: _MASK_PRIORITY[r[0]])
        _mask_public_row(out, target)
        masked_rows.append("|".join(map(str, target)))
    else:
        raise RuntimeError("교차 보완 가림이 수렴하지 않음")
    out["cross_suppression"] = {"rule": "공개 칸 합집합 쌍의 포함 관계 차가 1~9 이면 행 가림(3차, deviation 2026-11-24)",
                                "masked_rows": masked_rows}
    return out


def aggregate(evals: list, mask: bool) -> dict:
    """하위 호환: mask=True → 공개용, False → 봉인용."""
    return public_aggregate(evals) if mask else sealed_aggregate(evals)


# ── 합성 dry-run ───────────────────────────────────────────────────────────
def synthetic_cases() -> list:
    base = datetime(2100, 1, 1, 8, 0, tzinfo=timezone.utc)

    def iso(m):
        return (base + timedelta(minutes=m)).isoformat()

    def mk(key, label, exac, rows, ctpa_min=240, subtype=None):
        rows = rows + [dict(case_key=key, row_id="ctpa", concept="CTPA", performed_at=iso(ctpa_min), available_at=iso(ctpa_min + 50),
                            value_category="POSITIVE" if label == "PE_POS" else "NEGATIVE")]
        return {"key": key, "label": label, "label_subtype": subtype or ("ACUTE_INCLUDED" if label == "PE_POS" else None), "exac_subgroup": exac,
                "intime": base, "t1": base + timedelta(minutes=ctpa_min) - T1_GAP, "ref_available_at": base + timedelta(minutes=ctpa_min + 50),
                "rows": rows, "confounders": {"ctpa_location": "ED_STAY", "admitted": True, "prior_vte": "none", "sex": "SYN", "age_band": "65-79",
                                              "ed_disposition": "SYN", "prior_copd_code_to_visit_lt7d": False, "days_prior_copd_code_to_visit": 100,
                                              "selection": {"n_eligible_visits_before_chosen": 0}}}

    def r(key, i, c, m, **k):
        return dict(case_key=key, row_id=str(i), concept=c, performed_at=iso(m), available_at=iso(m + k.pop("lag", 0)), **k)
    return [
        mk("syn1", "PE_POS", False, [r("syn1", 1, "CC_DYSPNEA", 0, value_category="PRESENT"), r("syn1", 2, "SPO2", 5, value="86", unit="%")]),
        mk("syn2", "PE_POS", False, [r("syn2", 1, "HR", 5, value="118", unit="bpm"), r("syn2", 2, "DDIMER", 30, lag=90, value="1", unit="x",
                                                                                      value_category="ABNORMAL")]),
        mk("syn3", "PE_NEG", True, [r("syn3", 1, "CC_DYSPNEA", 0, value_category="PRESENT"), r("syn3", 2, "HR", 5, value="112", unit="bpm"),
                                    r("syn3", 3, "RR", 5, value="32", unit="insp/min")]),
        mk("syn4", "PE_NEG", False, []),
    ]


# ── 실데이터 로더(승인 후에만 호출) ────────────────────────────────────────────
def _gz(path, cols):
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            yield {c: r.get(c, "") for c in cols}


def _ed(name, cols):
    z = zipfile.ZipFile(ED)
    n = [x for x in z.namelist() if x.endswith(f"/{name}.csv.gz")][0]
    with z.open(n) as raw, io.TextIOWrapper(gzip.GzipFile(fileobj=raw), newline="") as f:
        for r in csv.DictReader(f):
            yield {c: r.get(c, "") for c in cols}


def real_cases(log) -> tuple:
    """DEV 환자만. 반환: (사례 목록, 코호트 흐름 집계). 각 단계 집계는 사례 단위 정수(공개 시 가림)."""
    flow = collections.Counter()
    # 1) Ext-PE DEV 라벨. CSV 는 줄 단위로 파싱되므로 TEST 행도 파서를 거치지만, subject_id 열만 먼저 판정하고
    #    TEST 이면 다른 열 값을 참조·저장하지 않고 즉시 버린다(text 열은 DEV 행에서도 참조하지 않음).
    ext = collections.defaultdict(list)
    with open(EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        hdr = next(rd)
        i_sid, i_nid, i_lab = hdr.index("subject_id"), hdr.index("note_id"), hdr.index("Type_of_PE")
        for row in rd:
            sid = row[i_sid]
            if not is_dev(sid):
                flow["extpe_rows_discarded_test_split"] += 1
                continue
            ext[sid].append((row[i_nid], row[i_lab].strip().lower()))
            flow[f"type_of_pe:{row[i_lab].strip().lower() or '(blank)'}"] += 1     # 봉인 전용: DEV 라벨 값별 건수
    need = {nid for v in ext.values() for nid, _ in v}
    rad_t = {}
    for r in _gz(RAD, ["note_id", "charttime", "storetime"]):
        if r["note_id"] in need:
            rad_t[r["note_id"]] = (ts(r["charttime"]), ts(r["storetime"]))
    log("extpe_dev_loaded")
    dev_subj = set(ext)
    # 2) 입원·진단(이용 가능 시각 = 퇴원 시각), ED 체류·진단(이용 가능 = 퇴실 시각)
    adm = {r["hadm_id"]: (r["subject_id"], ts(r["dischtime"])) for r in _gz(H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"])
           if r["subject_id"] in dev_subj}
    codes = collections.defaultdict(list)             # subject → [(available_at, source, [(code, ver)])]
    dx = collections.defaultdict(list)
    for r in _gz(H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        if r["subject_id"] in dev_subj:
            dx[r["hadm_id"]].append((norm(r["icd_code"]), r["icd_version"].strip()))
    for h, (s, dt) in adm.items():
        if dt and dx.get(h):
            codes[s].append((dt, "adm", dx[h]))
    stays = {}
    dispo = {}
    for r in _ed("edstays", ["subject_id", "hadm_id", "stay_id", "intime", "outtime", "disposition"]):
        if r["subject_id"] in dev_subj:
            stays[r["stay_id"]] = (r["subject_id"], r["hadm_id"], ts(r["intime"]), ts(r["outtime"]))
            dispo[r["stay_id"]] = r["disposition"] or "UNKNOWN"
    eddx = collections.defaultdict(list)
    for r in _ed("diagnosis", ["stay_id", "icd_code", "icd_version"]):
        if r["stay_id"] in stays:
            eddx[r["stay_id"]].append((norm(r["icd_code"]), r["icd_version"].strip()))
    for st, (s, h, i, o) in stays.items():
        if o and eddx.get(st):
            codes[s].append((o, "ed", eddx[st]))
    pat = {r["subject_id"]: r for r in _gz(H / "patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"]) if r["subject_id"] in dev_subj}
    log("codes_loaded")

    def prior(s, t, pred):                                  # 엄격: 이용 가능 시각(퇴원·퇴실) < t (순수 함수 prior_available)
        return prior_available(codes.get(s, []), t, pred)

    def prior_latest(s, t, pred):
        return prior_available(codes.get(s, []), t, pred, latest=True)
    # 3) 적격 방문: 이전 COPD(엄격) + 방문 기간 중 Ext-PE CTPA → classify_visit(D1 24h 창·D2 index 라벨·D10 하위 유형)
    visits = []
    for st, (s, h, i, o) in stays.items():
        if not i or prior(s, i, is_copd) is None:
            continue
        flow["dev_ed_visits_prior_copd_strict"] += 1
        end = visit_end(o, adm[h][1] if h and h in adm else None)
        cts = [(rad_t[n][0], rad_t[n][1], lab) for n, lab in ext[s] if n in rad_t and in_window(rad_t[n][0], i, end)]
        cv = classify_visit(i, o, cts)
        flow[f"visit_status:{cv['status']}"] += 1
        visit_codes = eddx.get(st, []) + (dx.get(h, []) if h else [])
        visit_pe_code = any(is_pe(c, v) for c, v in visit_codes)        # 참조 완전성 감사 전용(T 이후 정보, 입력 아님)
        if visit_pe_code and not cts:
            flow["refaudit:d_dev_eligible_visit_pe_code_without_extpe_ctpa"] += 1
        if cv.get("same_visit_pos_after_24h"):
            flow["refaudit:c_index_neg_same_visit_pos_after_24h"] += 1
        if cv["status"] not in ("PE_POS", "PE_NEG", "DISCORDANT_FIRST_NEG_LATER_POS"):
            continue
        visits.append({"stay": st, "subject": s, "intime": i, "end": end, "hadm": h, **cv, "label": cv["status"], "visit_pe_code": visit_pe_code,
                       "exac": any(is_copd_exac(c, v) for c, v in visit_codes)})      # 악화 코드 = 하위군 표시 전용(입력 아님)
    # 4) 환자당 1방문(사전 고정, choose_visits)
    chosen, selstat = choose_visits(visits)
    flow.update({f"selection:{k}": v for k, v in selstat.items()})
    flow["patients_PE_POS"] = sum(1 for v in chosen if v["label"] == "PE_POS")
    flow["patients_PE_NEG"] = sum(1 for v in chosen if v["label"] == "PE_NEG")
    flow["patients_PE_POS_subsegmental_only"] = sum(1 for v in chosen if v.get("label_subtype") == "SUBSEGMENTAL_ONLY")
    flow["refaudit:a_selected_PE_NEG_with_visit_pe_code"] = sum(1 for v in chosen if v["label"] == "PE_NEG" and v["visit_pe_code"])
    flow["refaudit:b_selected_PE_POS_without_visit_pe_code"] = sum(1 for v in chosen if v["label"] == "PE_POS" and not v["visit_pe_code"])
    sel = {v["stay"]: v for v in chosen}
    sel_subj = {v["subject"] for v in chosen}
    # 5) 행 구성: 활력징후(triage 이용 가능 = 도착 시각, ASSUMED), vitalsign(charttime), 주호소, 과거력, 나이, 검사
    rows = collections.defaultdict(list)

    def add(st, **k):
        k.setdefault("row_id", str(len(rows[st])))
        rows[st].append({"case_key": st, **k})
    for r in _ed("triage", ["stay_id", "temperature", "heartrate", "resprate", "o2sat", "sbp", "chiefcomplaint"]):
        v = sel.get(r["stay_id"])
        if not v:
            continue
        t = v["intime"].isoformat()
        for col, c, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"),
                          ("temperature", "TEMP", "degF")):
            if r[col] not in ("", None):
                add(r["stay_id"], concept=c, performed_at=t, available_at=t, value=r[col], unit=u, source="ED_TRIAGE_ASSUMED_AT_ARRIVAL")
        for c, rx in CC_RX.items():
            if rx.search(r["chiefcomplaint"] or ""):
                add(r["stay_id"], concept=c, available_at=t, value_category="PRESENT", source="ED_TRIAGE_CHIEFCOMPLAINT")
    for r in _ed("vitalsign", ["stay_id", "charttime", "temperature", "heartrate", "resprate", "o2sat", "sbp", "rhythm"]):
        v = sel.get(r["stay_id"])
        if not v or not r["charttime"]:
            continue
        t = r["charttime"]
        for col, c, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"),
                          ("temperature", "TEMP", "degF")):
            if r[col] not in ("", None):
                add(r["stay_id"], concept=c, performed_at=t, available_at=t, value=r[col], unit=u, source="ED_VITALSIGN")
        if re.search(r"atrial fib|\bafib\b|a[\s-]?fib", r["rhythm"] or "", re.I):
            add(r["stay_id"], concept="ECG_AF", performed_at=t, available_at=t, value_category="PRESENT", source="ED_VITALSIGN_RHYTHM")
    for st, v in sel.items():
        s, i = v["subject"], v["intime"]
        for c, pred in HX_PRED.items():
            dt = prior(s, i, pred)
            if dt is not None:
                add(st, concept=c, available_at=dt.isoformat(), value_category="PRESENT", source="PRIOR_DX_CODE")
        p = pat.get(s)
        if p and p["anchor_age"]:
            age = int(p["anchor_age"]) + (i.year - int(p["anchor_year"]))
            add(st, concept="AGE_OVER_65", available_at=i.isoformat(), value_category="PRESENT" if age > 65 else "ABSENT", source="PATIENTS_ANCHOR")
    log("ed_rows_built")
    item2c = {}
    for r in _gz(H / "d_labitems.csv.gz", ["itemid", "label"]):
        lab = r["label"].lower().strip()
        for c, keys in LAB_LABELS.items():
            if any(k in lab for k in keys) and not (c == "BNP" and lab not in ("bnp", "ntprobnp", "nt-probnp")):
                item2c[r["itemid"]] = c
    win = collections.defaultdict(list)
    for st, v in sel.items():
        win[v["subject"]].append((st, v["intime"], v["t1"]))
    items = ",".join(item2c)
    cmd = f"zcat {H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{items}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    p = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    for r in csv.DictReader(p.stdout):
        flow["labevents_rows_parsed_after_itemid_filter"] += 1
        if None in r or any(v is None for v in r.values()) or r.get("itemid") not in item2c:     # 열 수 불일치(따옴표 줄바꿈 등)
            flow["labevents_malformed_rows"] += 1
            continue
        s = r["subject_id"]
        if s not in sel_subj:
            continue
        ct = ts(r["charttime"])
        for st, i, t1 in win[s]:
            if in_window(ct, i, sel[st]["end"]):
                flag = (r["flag"] or "").strip().lower()
                add(st, concept=item2c[r["itemid"]], performed_at=r["charttime"], available_at=r["storetime"] or None,
                    value=r["valuenum"] or None, unit=r["valueuom"] or None,
                    value_category=lab_category(flag, r["valuenum"], r["ref_range_lower"], r["ref_range_upper"], r["storetime"]),
                    source="LABEVENTS")
    p.wait()
    flow["labevents_stream_returncode"] = p.returncode       # 0 이 아니면 스트림 불완전 — 해석 전 확인(봉인 전용)
    log("labs_loaded")
    utc = timezone.utc

    def age_band(s, i):
        p = pat.get(s)
        if not p or not p["anchor_age"]:
            return "UNKNOWN"
        a = int(p["anchor_age"]) + (i.year - int(p["anchor_year"]))
        return "<50" if a < 50 else "50-64" if a < 65 else "65-79" if a < 80 else "80+"

    def prior_vte_band(s, i):
        dt = prior_latest(s, i, is_vte)
        if dt is None:
            return "none"
        d = (i - dt).days
        return "<=30d" if d <= 30 else "<=90d" if d <= 90 else ">90d"

    cases = []
    for k, (st, v) in enumerate(sorted(sel.items(), key=lambda x: (x[1]["label"], x[1]["intime"]))):
        s, i = v["subject"], v["intime"]
        last_copd = prior_latest(s, i, is_copd)
        conf = {"ctpa_location": v["ctpa_location"], "admitted": bool(v["hadm"]), "prior_vte": prior_vte_band(s, i),
                "sex": (pat.get(s) or {}).get("gender") or "UNKNOWN", "age_band": age_band(s, i), "ed_disposition": dispo.get(st, "UNKNOWN"),
                "days_prior_copd_code_to_visit": (i - last_copd).days, "prior_copd_code_to_visit_lt7d": (i - last_copd).days < 7,
                "n_dup_ctpa_at_index": v["n_dup_at_index"], "selection": v["selection"]}
        cases.append({"key": f"case_{k + 1:04d}", "label": v["label"], "label_subtype": v.get("label_subtype"), "exac_subgroup": v["exac"],
                      "intime": i.replace(tzinfo=utc), "t1": v["t1"].replace(tzinfo=utc), "ref_available_at": v["ref"].replace(tzinfo=utc),
                      "rows": [{**row, "case_key": f"case_{k + 1:04d}"} for row in rows.get(st, [])], "confounders": conf})
    return cases, dict(flow)


def _manifest_status() -> str:
    if not MANIFEST.exists():
        return "MISSING"
    m = re.search(r"^review_status:\s*(\S+)", MANIFEST.read_text(encoding="utf-8"), re.M)
    return m.group(1).strip("'\"") if m else "MISSING"


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--real", metavar="RUN_ID")
    a = ap.parse_args()
    if a.dry_run:
        evals = [evaluate_case(c) for c in synthetic_cases()]
        print(json.dumps({"mode": "DRY_RUN_SYNTHETIC", "aggregate": aggregate(evals, mask=False)}, ensure_ascii=False, indent=1, default=str))
        return
    if os.environ.get("DO01_APPROVED") != "1":
        sys.exit("BLOCKED: DO01_APPROVED=1 (사용자 승인) 없음")
    if _manifest_status() != "RUN":
        sys.exit(f"BLOCKED: RG review_status={_manifest_status()} (RUN 필요)")
    pub = HERE / "outputs" / a.real
    sealed = SEALED / a.real
    if pub.exists() or sealed.exists():
        sys.exit("BLOCKED: 같은 RUN_ID 출력 존재")

    def log(msg):
        print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)
    cases, flow = real_cases(log)
    evals = [evaluate_case(c) for c in cases]
    log(f"evaluated n={sup(len(evals))}")
    pub.mkdir(parents=True)
    sealed.mkdir(parents=True)
    os.chmod(sealed, 0o700)
    (pub / "pilot_public.json").write_text(json.dumps({"run_id": a.real, "flow": public_flow(flow),
                                                       "aggregate": aggregate(evals, mask=True)}, ensure_ascii=False, indent=1, default=str))
    sp = sealed / "pilot_sealed.json"
    sp.write_text(json.dumps({"run_id": a.real, "flow": flow, "aggregate": aggregate(evals, mask=False), "cases": evals}, ensure_ascii=False,
                             indent=1, default=str))
    os.chmod(sp, 0o600)
    log("done")


if __name__ == "__main__":
    main()
