"""사양 §13 구조 지표 A~G 집계. **군(참조 기준) 구분 없이 전체 분포만** 만든다.

공개 정책(4차): 공개 파일 = verdict 라벨만(5키·수치 0, run_r1.build_outputs). 이 모듈의 수치는 전부 봉인이다.
봉인(sealed_aggregate): 정확 개수·분위수. 봉인 내부 가림 미리보기(public_aggregate — 이름은 이력상 유지, 공개 경로 아님):
  사용자 로컬 보고(1~9 '<10' 표기)의 근거. 허용 목록 행만, 1차 1~9 → MASKED, 2차 행 단위 보완 가림(01A run_dev_pilot._mask_rows import),
  칸 8개 초과 행 전체 가림, 3차 교차 보완 가림(01A find_cross_leaks·cross_suppress 규칙의 사례 집합(bitset) 일반형).
  사건 합계는 1~9 가림만. 연속값은 고정 폭 구간, n 없음. 미리보기는 로컬 열람 전용 — 외부 전송(외부 LLM 포함) 금지, 반출은 별도 승인.
"""
from __future__ import annotations

import bisect
import collections

from . import _paths  # noqa: F401

MASK = "MASKED"
MODULES = ("copd", "pe")
STATUSES = ("SUPPORTED", "WEAKENED", "UNKNOWN", "NOT_APPLICABLE", "CONFLICT", "EXCLUDED")
DISPOSITIONS = ("RETAINED", "HELD_UNKNOWN", "HELD_WEAKENED", "NOT_APPLICABLE", "EXCLUDED_VERIFIED", "NO_KNOWLEDGE")
PE_VIS = ("REVIEW", "HOLD", "NOT_SHOWN", "NOT_RUN")
LEVELS = ("INFORMATION", "REVIEW_RECOMMENDED", "URGENT_REVIEW", "DEFERRED")
_PRIO = {"E": 0, "A": 0, "B": 0, "F": 1, "Q": 1, "C": 2, "D": 2, "M": 3, "P": 3}


def _yn(b) -> str:
    return "yes" if b else "no"


def case_rows(summaries: list) -> tuple[dict, dict, list]:
    """사례 요약 목록 → (행 → {열 → set(case_key)}, 사건 단위 합계 dict, 사례 키 목록). 행 이름은 '시점|지표|...'."""
    rows = collections.defaultdict(lambda: collections.defaultdict(set))
    events = collections.Counter()
    keys = sorted({s["case_key"] for s in summaries})
    for s in summaries:
        k, tp = s["case_key"], s["tp"]
        A, B, C, D, E, F = s["A"], s["B"], s["C"], s["D"], s["E"], s["F"]
        rows[f"{tp}|A|copd_record_reached_module"][_yn(A["copd_record_reached_module"])].add(k)
        rows[f"{tp}|A|copd_chronic_present_in_m0_input"][_yn(A["copd_chronic_present_in_m0_input"])].add(k)
        sts = {st for st, _l in A["copd_projection"]}
        links = {lk for _s, lk in A["copd_projection"]}
        for st in ("PROJECTED_EXACT", "PROJECTED_SUBTYPE", "PROJECTED_RESEARCHER_DEFINED", "PRESERVED_UNVERIFIED",
                   "PRESERVED_BROADER_NOT_PROJECTED", "REJECTED_MAPPING_CONFLICT", "EXCLUDED_AFTER_AS_OF", "TIME_UNKNOWN_PRESERVED"):
            rows[f"{tp}|A|copd_projection_any|{st}"][_yn(st in sts)].add(k)
        for lk in ("EXACT_SAME_CONCEPT", "SUBTYPE_LOCAL_ISA", "UNVERIFIED", "BROADER_THAN_DISEASE", "RESEARCHER_DEFINED"):
            rows[f"{tp}|A|copd_link_any|{lk}"][_yn(lk in links)].add(k)
        rows[f"{tp}|A|copd_code_systems"][A["copd_code_systems"]].add(k)
        rows[f"{tp}|A|copd_record_within_7d_before_arrival"][_yn(A["copd_record_within_7d_before_arrival"])].add(k)
        rows[f"{tp}|A|copd_records_lost"][_yn(A["copd_records_lost"] > 0)].add(k)
        events[f"{tp}|A|copd_records_in"] += A["copd_records_in"]
        rows[f"{tp}|T0EQ|t0_equals_t1"][_yn(s.get("t0_eq_t1"))].add(k)
        rows[f"{tp}|EXAC|hypothesis_active_without_copd_present"][_yn(s["EXAC"]["exac_hypothesis_active_without_copd_present"])].add(k)
        for m, q in s["Q4"].items():
            rows[f"{tp}|Q4|{m}|case_has_unconfirmed"][_yn(q["case_has_unconfirmed"])].add(k)
            events[f"{tp}|Q4|{m}|decision_paths"] += q["decision_paths"]
            events[f"{tp}|Q4|{m}|unconfirmed_paths"] += q["unconfirmed_paths"]
        rows[f"{tp}|A|contract_errors"][_yn(A["contract_errors"] > 0)].add(k)
        rows[f"{tp}|A|roundtrip_field_loss"][_yn(bool(A["roundtrip_field_loss"]))].add(k)
        rows[f"{tp}|A|patient_key_mismatch"][_yn(A["patient_key_mismatch"] > 0)].add(k)
        rows[f"{tp}|A|blocked_reference_rows"][_yn(A["blocked_reference_rows"] > 0)].add(k)
        rows[f"{tp}|A|blocked_other_encounter"][_yn(A["blocked_other_encounter"] > 0)].add(k)
        for key in A["m0_input_fidelity_mismatch"]:
            events[f"{tp}|A|m0_input_fidelity_mismatch|{key}"] += A["m0_input_fidelity_mismatch"][key]
        for key, v in A["conversion"].items():
            events[f"{tp}|A|conversion|{key}"] += v
        for key, v in A["test_status"].items():
            events[f"{tp}|A|test_status|{key}"] += v
        for key, v in A["disease_category"].items():
            events[f"{tp}|A|disease_category|{key}"] += v
        for key, v in A["roundtrip_field_loss"].items():
            events[f"{tp}|A|roundtrip_field_loss|{key}"] += v
        events[f"{tp}|A|values_total"] += A["values_total"]
        events[f"{tp}|A|values_with_unit"] += A["values_with_unit"]
        events[f"{tp}|A|n_r1_evidence"] += A["n_r1_evidence"]
        events[f"{tp}|A|time_available_at_present"] += A["time_available_at_present"]
        rows[f"{tp}|B|kg_built"][_yn(B["kg_built"])].add(k)
        for nm in ("integrated_problems", "foreign", "source_missing", "dup_groups", "conflicts", "hierarchy_derived"):
            rows[f"{tp}|B|{nm}"][_yn(B[nm] > 0)].add(k)
            events[f"{tp}|B|{nm}"] += B[nm]
        rows[f"{tp}|B|validator_formal_errors"][_yn(bool(B["validator_formal_errors"]))].add(k)
        for key, v in B["validator_formal_errors"].items():
            events[f"{tp}|B|validator_formal_errors|{key}"] += v
        for key, v in B["excluded_by_reason"].items():
            events[f"{tp}|B|excluded_after_or_uncertain|{key}"] += v
        for key, v in B["kg_outside_reasons"].items():
            events[f"{tp}|B|kg_outside|{key}"] += v
        for m in MODULES:
            if m in C:
                rows[f"{tp}|C|{m}|status"][C[m]["status"]].add(k)
                rows[f"{tp}|C|{m}|reason"][C[m]["reason"] or "-"].add(k)
                rows[f"{tp}|D|M2|{m}"][D["M2"][m]].add(k)
                rows[f"{tp}|D|M3|{m}"][D["M3"][m]].add(k)
        rows[f"{tp}|D|m2_eq_m3"][_yn(D["m2_eq_m3"])].add(k)
        for key, v in E["key_concepts"].items():
            rows[f"{tp}|E|key|{key}"][v].add(k)
        for key in E["evidence_classes"]:
            rows[f"{tp}|E|class|{key}"]["yes"].add(k)
        for key in E["unknown_evidence"]:
            rows[f"{tp}|E|unknown|{key}"]["yes"].add(k)
        for key in E["inactive_rules"]:
            events[f"{tp}|E|inactive_rules|{key}"] += E["inactive_rules"][key]
        rows[f"{tp}|E|kg_outside"][_yn(E["kg_outside"] > 0)].add(k)
        for pol in ("RAW_PER_FIRING", "RAW_PER_RULE", "GROUPED"):
            for key, v in F[pol].items():
                events[f"{tp}|F|{pol}|{key}"] += v
            for m in MODULES:
                for lv in LEVELS:
                    rows[f"{tp}|F|{pol}|{m}|{lv}"][_yn(F[pol].get(f"{m}|{lv}", 0) > 0)].add(k)
        for key, v in F["conflicts"].items():
            events[f"{tp}|F|conflict_type|{key}"] += v
            rows[f"{tp}|F|conflict_type|{key}"]["yes"].add(k)
        for key, v in F["conflict_rules"].items():
            events[f"{tp}|F|conflict_rule|{key}"] += v
        for w in ("M0a", "M0b", "M0c"):
            rows[f"{tp}|M0|{w}"][s["M0"][w]].add(k)
        for w, v in s["PE_VISIBLE"].items():
            rows[f"{tp}|PE_VISIBLE|{w}"][v].add(k)
        rows[f"{tp}|PE_VISIBLE|M2xM0b"][f"{s['PE_VISIBLE']['M2']}x{s['PE_VISIBLE']['M0b']}"].add(k)
        rows[f"{tp}|PE_VISIBLE|M1xM2"][f"{s['PE_VISIBLE']['M1']}x{s['PE_VISIBLE']['M2']}"].add(k)
        for key, v in s["Q7"].items():
            events[f"{tp}|Q7|{key}"] += v
        rows[f"{tp}|Q|residual_01b"][str(s.get("residual_01b"))].add(k)
    for r in rows:                                       # 행마다 모든 사례가 한 열에 있어야 하는 '분할' 행은 빠진 사례를 'no' 로 채움
        cols = rows[r]
        if set(cols) <= {"yes", "no"}:
            tp = r.split("|", 1)[0]
            present = {s["case_key"] for s in summaries if s["tp"] == tp}
            cols["no"] |= present - cols["yes"]
    return {r: dict(c) for r, c in rows.items()}, dict(events), keys


BANDS = {"n_nodes": 10, "n_edges": 10, "n_obs": 10, "n_assessment_nodes": 10, "n_assessment_edges": 10}   # 사전 고정 폭
TIME_BAND_MS = 10


def _quart(xs):
    """봉인용 정확 사분위 — 최근접 순위(정렬 후 round(p·(n−1)) 번째 값, 01A 방식)."""
    xs = sorted(xs)
    q = lambda p: xs[min(len(xs) - 1, max(0, round(p * (len(xs) - 1))))]  # noqa: E731
    return {"n": len(xs), "q1": q(0.25), "median": q(0.5), "q3": q(0.75)}


def _band(v, w):
    lo = int(v // w) * w
    return f"{lo}-{lo + w}"


def continuous(summaries: list) -> dict:
    out = {}
    for tp in ("T0", "T1"):
        ss = [s for s in summaries if s["tp"] == tp]
        for nm in BANDS:
            out[f"{tp}|B|{nm}"] = _quart([s["B"][nm] for s in ss]) if ss else {"n": 0}
        for nm in ("convert", "kg", "modules", "m3", "m0", "total"):
            out[f"{tp}|G|time_ms|{nm}"] = _quart([round(1000 * s["timing_s"][nm], 3) for s in ss]) if ss else {"n": 0}
    return out


def banded(cont: dict) -> dict:
    """봉인 미리보기용: 사분위 값을 사전 고정 폭 구간으로(노드·간선·관측 폭 10, 시간 10 ms). n<10 은 MASKED, n 값은 쓰지 않는다(n_failed 역산 차단)."""
    out = {}
    for k, v in cont.items():
        if v.get("n", 0) < 10:
            out[k] = MASK
            continue
        w = TIME_BAND_MS if "|G|time_ms|" in k else BANDS[k.split("|")[-1]]
        out[k] = {"q1": _band(v["q1"], w), "median": _band(v["median"], w), "q3": _band(v["q3"], w),
                  "band_width": w, "method": "최근접 순위 사분위 → 고정 폭 구간"}
    return out


def sealed_aggregate(summaries: list) -> dict:
    rows, events, keys = case_rows(summaries)
    return {"n_cases": len(keys), "n_case_timepoints": len(summaries), "unit": "사례(환자당 1방문) — 시점별 행",
            "rows": {r: {c: len(v) for c, v in sorted(cols.items())} for r, cols in sorted(rows.items())},
            "events": dict(sorted(events.items())), "continuous": continuous(summaries),
            "stratified_by_exac_without_present": stratified(summaries),
            "note": "군(참조 기준) 구분 없음. 성능 지표(민감도·특이도·AUC·양성군 비율) 없음 — 구조 지표만"}


def stratified(summaries: list) -> dict:
    """봉인 전용: M2×M0b·M1×M2 PE 표시 교차표를 '악화 가설 활성 ∧ COPD_PRESENT 비활성' 조건으로 층화(이 조건 차이는 구조 효과 아님)."""
    out = {}
    for s in summaries:
        c = "EXAC_WITHOUT_PRESENT" if s["EXAC"]["exac_hypothesis_active_without_copd_present"] else "OTHER"
        v = s["PE_VISIBLE"]
        for name, a, b in (("M2xM0b", "M2", "M0b"), ("M1xM2", "M1", "M2")):
            k = f"{s['tp']}|{name}|{c}|{v[a]}x{v[b]}"
            out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def paired_tables(main: list, sens: list, main_name: str, sens_name: str) -> dict:
    """봉인 전용: 같은 사례·시점의 두 변형 대응 2×2(copd_record_reached_module, COPD·PE 상태) + 불일치 사례 코드 체계 분포."""
    a = {(s["case_key"], s["tp"]): s for s in main}
    b = {(s["case_key"], s["tp"]): s for s in sens}
    out = {"paired_unit": "사례×시점(같은 사례의 두 변형)", "tables": {}, "discordant_code_systems": {}, "n_unpaired": len(set(a) ^ set(b))}
    for key in sorted(set(a) & set(b)):
        x, y = a[key], b[key]
        tp = key[1]
        r = f"{tp}|copd_record_reached_module|{main_name}={_yn(x['A']['copd_record_reached_module'])}x{sens_name}={_yn(y['A']['copd_record_reached_module'])}"
        out["tables"][r] = out["tables"].get(r, 0) + 1
        for m in MODULES:
            r = f"{tp}|C|{m}|{x['C'][m]['status']}x{y['C'][m]['status']}"
            out["tables"][r] = out["tables"].get(r, 0) + 1
        if x["A"]["copd_record_reached_module"] != y["A"]["copd_record_reached_module"]:
            r = f"{tp}|{x['A']['copd_code_systems']}"
            out["discordant_code_systems"][r] = out["discordant_code_systems"].get(r, 0) + 1
    out["note"] = "COHORT_DEFINITION 의 COPD 기록 도달 100% 는 코호트 정의상 당연(같은 코드 목록으로 코호트를 만들었기 때문) — 효과 아님"
    return out


# ── 해석 규칙(사전 고정, PROTOCOL §9 · manifest success_criterion · res["rule"] 세 곳 같은 문장) ────────────────
A_MIN, B_MIN, C_CONTRACT_MAX, B_WITHHOLD_FAIL = 0.95, 0.50, 0.05, 0.05
RULE_TEXT = ("A: 시점별(T0, T1 각각) (KG 생성 ∧ 계약 오류 0인 성공 사례)/n_struct ≥ 0.95 가 두 시점 모두. "
             "B: 시점별로 PE 비율 또는 COPD 비율(모듈별 따로, 합집합 아님; 분자 UNKNOWN 또는 HELD_*, 분모 n_ok(tp)) 중 하나 이상 ≥ 0.50 이 두 시점 모두. "
             "B 보류: 어느 한 시점이라도 n_failed/n_struct ≥ 0.05 이면 B 해석 보류. "
             "C: 외부 혼입 > 0 / 시간 형식 오류 > 0 / 출처 누락 > 0 / PatientMixError·ReferenceLeak ≥ 1 / 계약 오류 사례 비율(분모 n_ok(tp)) ≥ 0.05 / COPD 투영 기록 소실 > 0 "
             "중 어느 시점에서든 하나라도면 C(A·B 해석 보류). PRESERVED_UNVERIFIED 는 C 아님. A·B 병기 가능. 0건은 관측 집합 한정.")


def interpret(summaries: list, n_struct: int, failed: dict, aborted: bool = False) -> dict:
    """판정 변형 1개의 사례 요약 → 경우 A/B/C. 규칙 = RULE_TEXT.
    aborted: PatientMixError·ReferenceLeak 은 실행기가 즉시 중단해 출력이 만들어지지 않으므로 실제 실행에서는 항상 False(규칙 완결성용 인자)."""
    res = {"thresholds": {"A_min": A_MIN, "B_min": B_MIN, "C_contract_error_ratio_max": C_CONTRACT_MAX, "B_withhold_fail_ratio": B_WITHHOLD_FAIL},
           "by_tp": {}}
    flags, b_withheld = set(), False
    c_any = aborted
    for tp in ("T0", "T1"):
        ss = [s for s in summaries if s["tp"] == tp]
        n_ok = len(ss)
        n_failed = sum(v for k, v in failed.items() if k.startswith(tp + "|"))
        a_num = sum(1 for s in ss if s["B"]["kg_built"] and s["A"]["contract_errors"] == 0)
        a_rate = a_num / n_struct if n_struct else None
        b = {}
        for m in MODULES:
            num = sum(1 for s in ss if s["C"][m]["status"] == "UNKNOWN" or s["D"]["M2"][m] in ("HELD_UNKNOWN", "HELD_WEAKENED"))
            b[m] = num / n_ok if n_ok else None
        c = {"foreign": sum(s["B"]["foreign"] for s in ss),
             "time_formal_errors": sum(v for s in ss for k, v in s["B"]["validator_formal_errors"].items() if k.startswith("E:")),
             "source_missing": sum(s["B"]["source_missing"] for s in ss),
             "contract_error_case_ratio": (sum(1 for s in ss if s["A"]["contract_errors"] > 0) / n_ok) if n_ok else None,
             "copd_projection_records_lost": sum(s["A"]["copd_records_lost"] for s in ss),
             "patient_mix_or_reference_leak_abort": aborted}
        c_tp = (c["foreign"] > 0 or c["time_formal_errors"] > 0 or c["source_missing"] > 0 or c["copd_projection_records_lost"] > 0
                or (c["contract_error_case_ratio"] or 0) >= C_CONTRACT_MAX or aborted)
        c_any = c_any or c_tp
        if a_rate is not None and a_rate >= A_MIN:
            flags.add(f"A@{tp}")
        if any(v is not None and v >= B_MIN for v in b.values()):
            flags.add(f"B@{tp}")
        fail_ratio = n_failed / n_struct if n_struct else None
        if fail_ratio is not None and fail_ratio >= B_WITHHOLD_FAIL:
            b_withheld = True
        res["by_tp"][tp] = {"n_struct": n_struct, "n_ok": n_ok, "n_failed": n_failed, "fail_ratio": fail_ratio,
                            "A_rate_kg_built_no_contract_error_over_n_struct": a_rate, "B_unknown_or_held_ratio_by_module": b,
                            "C_checks": c, "C": c_tp}
    if c_any:
        verdict = ["C"]
    else:
        verdict = [x for x in ("A", "B") if f"{x}@T0" in flags and f"{x}@T1" in flags]
        if "B" in verdict and b_withheld:
            verdict = [x for x in verdict if x != "B"] + ["B_WITHHELD_FAILURES"]
        verdict = verdict or ["NONE_OF_A_B"]
    res["verdict"] = verdict
    res["rule"] = RULE_TEXT
    res["flags_by_tp"] = sorted(flags)
    res["note"] = "kg_built 는 성공 사례에서 항상 참(실패 사례는 요약이 없음) → kg_built_rate ≡ no_failure_rate. A 분자는 성공 ∧ 계약 오류 0"
    return res


# ── 가림 집계(봉인 내부 미리보기 전용) ─────────────────────────────────────────────────────────────
# 4차 공개 정책(gate 3차 코디네이터 결정): 공개 파일에는 수치를 하나도 쓰지 않는다(run_r1.build_outputs). 아래 허용 목록·교차 가림은
# 봉인 안의 '가림 미리보기'(사용자 로컬 보고용 1~9 '<10' 표기 근거)로만 남긴다 — 공개 경로 아님.
# 공개 허용 목록(그 밖은 전부 봉인). 01A 공개물에서 전체값이 가려진 개념(T0/T1: BNP·DDIMER·SPO2·TROPONIN·TEMP·SBP·HR·RR·ECG_AF·
# CC_COUGH·CC_HEMOPTYSIS·CC_SYNCOPE·CC_LEG_PAIN_OR_SWELLING)과 01A 공개 군×특성 칸 변수(D-dimer·BNP 결과 가용, 도착 7일 이내 COPD 코드,
# 입원·성별·CTPA 위치 등)와 겹치는 지표, 방법별 판정 행은 공개하지 않는다(docs/EXTERNAL_PUBLIC_CELLS.md).
import re as _re  # noqa: E402

PUBLIC_ROW_ALLOW = tuple(_re.compile(x) for x in (
    r"^A\|copd_record_reached_module$", r"^A\|copd_chronic_present_in_m0_input$", r"^A\|copd_projection_any\|", r"^A\|copd_link_any\|",
    r"^A\|copd_code_systems$", r"^A\|copd_records_lost$", r"^A\|contract_errors$", r"^A\|roundtrip_field_loss$", r"^A\|patient_key_mismatch$",
    r"^A\|blocked_reference_rows$", r"^A\|blocked_other_encounter$",
    r"^B\|(kg_built|integrated_problems|foreign|source_missing|dup_groups|conflicts|hierarchy_derived|validator_formal_errors)$",
    r"^E\|key\|(pleuritic_chest_pain|active_malignancy|pretest_probability_non_high|wells_or_geneva_documented|prior_vte)$",
    r"^EXAC\|hypothesis_active_without_copd_present$"))
PUBLIC_EVENT_ALLOW = tuple(_re.compile(x) for x in (
    r"^A\|copd_records_in$", r"^A\|disease_category\|",
    r"^B\|(integrated_problems|foreign|source_missing|dup_groups|conflicts|hierarchy_derived)$", r"^B\|validator_formal_errors\|"))
MAX_ROW_CELLS = 8
RATE_DEFS = (   # (이름, 분자, 분모). 분자·분모 중 하나라도 가려지면 비율 미공개. 공개 허용 지표만
    ("kg_built_rate", ("row", "B|kg_built", "yes"), ("flow", "n_struct")),
    ("no_failure_rate", ("flow", "n_ok"), ("flow", "n_struct")),
    ("no_contract_error_rate", ("row", "A|contract_errors", "no"), ("flow", "n_ok")),
    ("copd_record_reached_rate", ("row", "A|copd_record_reached_module", "yes"), ("flow", "n_ok")),
    ("roundtrip_lossless_case_rate", ("row", "A|roundtrip_field_loss", "no"), ("flow", "n_ok")),
)
SEALED_RATE_DEFS = (   # 봉인 전용(01A 가린 개념·사건 합계 관련)
    ("value_unit_preserved_rate", ("event", "A|values_with_unit"), ("event", "A|values_total")),
    ("available_at_preserved_rate", ("event", "A|time_available_at_present"), ("event", "A|n_r1_evidence")),
    ("Q4_pe_path_rate", ("event", "Q4|pe|unconfirmed_paths"), ("event", "Q4|pe|decision_paths")),
    ("Q4_copd_path_rate", ("event", "Q4|copd|unconfirmed_paths"), ("event", "Q4|copd|decision_paths")),
)


def _allowed(name: str, pats) -> bool:
    body = name.split("|", 2)[2] if name.count("|") >= 2 else name     # '변형|시점|' 다음
    return any(p.search(body) for p in pats)


def is_public_row(name_without_variant: str) -> bool:
    """name: '시점|지표|…'."""
    return _allowed("X|" + name_without_variant, PUBLIC_ROW_ALLOW)


def is_public_event(name_without_variant: str) -> bool:
    return _allowed("X|" + name_without_variant, PUBLIC_EVENT_ALLOW)


def _mask_rows_01a(rows_counts: dict) -> dict:
    import run_dev_pilot as P01                         # 01A 2차 가림 함수 그대로 재사용(읽기 전용 import)
    return P01._mask_rows(rows_counts)


def find_cross_leaks(cells: list, max_row_cells: int = MAX_ROW_CELLS, all_pairs: bool = False) -> list:
    """cells: [(row, bitset, public)] — 01A find_cross_leaks 규칙의 일반형. 공개 칸이 max_row_cells 를 넘는 행이 있으면 오류
    (조용한 절단 금지 — 호출자가 그런 행을 먼저 전부 가린다). 반환 [(X 행, Y 행, 차)] (all_pairs=True 면 (X 행, Y 행, 차, uX, uY) 전부)."""
    by_row = collections.defaultdict(list)
    for row, b, pub in cells:
        if pub:
            by_row[row].append(b)
    uniq = collections.defaultdict(set)
    for row, bs in by_row.items():
        if len(bs) > max_row_cells:
            raise ValueError(f"공개 칸 {len(bs)} > {max_row_cells} 인 행: {row} — 행 전체를 가린 뒤 호출")
        for mask in range(1, 1 << len(bs)):
            u = 0
            for j, b in enumerate(bs):
                if mask >> j & 1:
                    u |= b
            uniq[u].add(row)
    items = sorted(((bin(u).count("1"), u, tuple(sorted(rs))) for u, rs in uniq.items()), key=lambda x: x[0])
    counts = [x[0] for x in items]
    leaks = []
    for cX, uX, rXs in items:
        lo, hi = bisect.bisect_left(counts, cX - 9), bisect.bisect_left(counts, cX)
        for cY, uY, rYs in items[lo:hi]:
            if uY & ~uX == 0 and 0 < cX - cY < 10:
                for rX in rXs:
                    for rY in rYs:
                        if rX != rY:
                            if not all_pairs:
                                return [(rX, rY, cX - cY)]
                            leaks.append((rX, rY, cX - cY, uX, uY))
    return leaks


def public_aggregate(results: dict, flow: dict, external_cells=(), struct_keys=None, max_iter: int = 3000) -> dict:
    """봉인 내부 가림 미리보기(공개 경로 아님 — 공개 파일은 verdict 라벨만). results: {변형: 사례 요약 목록}.
    두 변형·두 시점의 허용 목록 행 + 흐름 집합(n_struct, n_ok(변형,시점)) + 외부 집합(01A 공개 군 크기에 해당하는 이름 없는 사례 집합)을 한 번에 교차 가림.
    흐름–외부 누출 시 그 변형·시점의 n_ok·비율·continuous 를 가리고 n_failed 1~9 가림, failed_by_type 합계만. 이미 드러난 흐름·외부 집합과 같은 집합 때문에만 걸린 행은 가리지 않음.
    반환 dict 의 '_sealed_suppression' 은 호출자가 별도 봉인 키로 옮긴다."""
    import copy
    rows, events = {}, {}
    keys = set(struct_keys or ())
    for v, ss in results.items():
        r, e, k = case_rows(ss)
        keys |= set(k)
        for name, cols in r.items():
            if is_public_row(name):
                rows[f"{v}|{name}"] = cols
        for name, val in e.items():
            if is_public_event(name):
                events[f"{v}|{name}"] = val
    for ext in external_cells:
        keys |= set(ext)
    idx = {k: i for i, k in enumerate(sorted(keys))}

    def bits(st):
        b = 0
        for k in st:
            b |= 1 << idx[k]
        return b
    counts = {r: {c: len(x) for c, x in cols.items()} for r, cols in rows.items()}
    pub = _mask_rows_01a(counts)
    wide = sorted(r for r, cols in rows.items() if len(cols) > MAX_ROW_CELLS)
    for r in wide:
        pub[r] = {c: MASK for c in pub[r]}
    ext_cells = [(f"EXT|{i}", bits(st), True) for i, st in enumerate(external_cells)]
    struct_set = set(struct_keys) if struct_keys else {s["case_key"] for ss in results.values() for s in ss}
    flow_sets = {"FLOW|n_struct": bits(struct_set)}
    for v, ss in results.items():
        for tp in ("T0", "T1"):
            flow_sets[f"FLOW|{v}|{tp}|n_ok"] = bits({s["case_key"] for s in ss if s["tp"] == tp})
    flow_public = {k: True for k in flow_sets}
    masked_rows, flow_leaks, skipped = [], [], 0
    for _ in range(max_iter):
        cells = ([(r, bits(rows[r][c]), pub[r][c] != MASK) for r in rows for c in rows[r]] + ext_cells
                 + [(k, b, flow_public[k]) for k, b in flow_sets.items()])
        pub_flow_bits = {b for k, b in flow_sets.items() if flow_public[k]} | {b for _n, b, _p in ext_cells}
        action = None
        for rX, rY, _d, uX, uY in find_cross_leaks(cells, all_pairs=True):
            sx, sy = rX.split("|")[0], rY.split("|")[0]
            ours = [(r, u) for r, u, s_ in ((rX, uX, sx), (rY, uY, sy)) if s_ not in ("EXT", "FLOW")]
            if not ours:
                if {sx, sy} == {"EXT", "FLOW"}:
                    fl = rX if sx == "FLOW" else rY
                    if fl != "FLOW|n_struct":
                        action = ("flow", fl)
                        break
                continue
            if len(ours) == 1 and ours[0][1] in pub_flow_bits:        # 이미 공개된 흐름·외부 집합과 같은 집합 → 새 정보 없음
                skipped += 1
                continue
            cand = [r for r, _u in ours]
            action = ("row", min(cand, key=lambda r: (_PRIO.get(r.split("|")[2][0], 5), r)))
            break
        if action is None:
            break
        if action[0] == "flow":
            flow_public[action[1]] = False
            flow_leaks.append(action[1])
        else:
            pub[action[1]] = {c: MASK for c in pub[action[1]]}
            masked_rows.append(action[1])
    else:
        raise RuntimeError("교차 보완 가림이 수렴하지 않음")
    flow_pub = copy.deepcopy(flow)
    for fl in flow_leaks:
        _f, v, tp, _n = fl.split("|")
        x = flow_pub[v][tp]
        x["n_ok"] = MASK
        x["n_failed"] = MASK if 0 < x["n_failed"] < 10 else x["n_failed"]
        x["failed_by_type"] = {"TOTAL": x["n_failed"]}
    ev_pub = {k: (MASK if 0 < v < 10 else v) for k, v in sorted(events.items())}
    rates = {}
    for v in results:
        for tp in ("T0", "T1"):
            for name, num, den in RATE_DEFS:
                def val(t):
                    if t[0] == "row":
                        return pub.get(f"{v}|{tp}|{t[1]}", {}).get(t[2], MASK)
                    if t[0] == "event":
                        return ev_pub.get(f"{v}|{tp}|{t[1]}", MASK)
                    return flow_pub["n_struct"] if t[1] == "n_struct" else flow_pub[v][tp][t[1]]
                a, b = val(num), val(den)
                uses_nok = "n_ok" in (num[1], den[1])
                rates[f"{v}|{tp}|{name}"] = (MASK if (a == MASK or b == MASK or not b or (uses_nok and flow_pub[v][tp]["n_ok"] == MASK))
                                             else round(a / b, 3))
    conts = {}
    for v, ss in results.items():
        for k, x in banded(continuous(ss)).items():
            tp = k.split("|")[0]
            conts[f"{v}|{k}"] = MASK if flow_pub[v][tp]["n_ok"] == MASK else x
    return {"unit": "사례(환자당 1방문) — 변형|시점|지표 행", "flow": flow_pub, "rows": {r: dict(sorted(x.items())) for r, x in sorted(pub.items())},
            "events": ev_pub, "rates": rates, "continuous": conts,
            "masking_rule": ("봉인 내부 가림 미리보기(공개 아님, 로컬 열람 전용·외부 전송 금지). 허용 목록 행만(01A 가린 개념·01A 군×특성 변수·방법별 판정 제외). "
                             "1차 1~9 가림 + 2차 행 단위 보완 가림(01A _mask_rows) + 칸 8개 초과 행 전체 가림 + 3차 교차 보완 가림(두 변형·두 시점·흐름 집합·외부 집합을 한 번에). "
                             "사건 합계 1~9 가림. 흐름–외부 누출 시 해당 변형·시점 n_ok·비율·continuous 가림, n_failed 1~9 가림. continuous 에 n 없음. "
                             "사용자 보고는 public_blockers 가 비었을 때만, 흐름 n·continuous n 미보고"),
            "note": "군(참조 기준) 구분 없음. 성능 지표 없음 — 구조 지표만. 그래프 생성 ≠ 진단 정확도, 경고 묶음 ≠ 불필요 경고 감소",
            "_sealed_suppression": {"masked_rows": masked_rows, "wide_rows_masked": wide, "flow_leaks": flow_leaks,
                                    "skipped_same_as_public_flow_or_external": skipped, "n_external_cells": len(ext_cells)}}


def sealed_rates(results: dict) -> dict:
    out = {}
    for v, ss in results.items():
        _r, ev, _k = case_rows(ss)
        for tp in ("T0", "T1"):
            for name, num, den in SEALED_RATE_DEFS:
                a, b = ev.get(f"{tp}|{num[1]}", 0), ev.get(f"{tp}|{den[1]}", 0)
                out[f"{v}|{tp}|{name}"] = round(a / b, 4) if b else None
    return out
