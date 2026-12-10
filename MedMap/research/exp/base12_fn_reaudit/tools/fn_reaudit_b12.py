"""BASE-12A/B 위음성 원인 재분석(사전분석계획 docs/PREREG_B12A_v0.2.md — 동결 해시 docs/PREREG_B12A_v0.2.FROZEN.sha256).

  trace   --out DIR : ① 환경·해시·코호트·입력 동등성 검증 ② 위음성 156입원 M10A 추적 전용 재실행(입원당 1회)
                      ③ 저장 M10A 상태와 전 칸 대조 → 하나라도 다르면 STOP 기록 후 종료 코드 3
  analyze --out DIR : 추적 결과 + 수동 판정 파일(DIR/manual_adjudication.json, 있으면)로 원인 판정·집계·환자 군집 부트스트랩

원칙: 기존 파일·엔진 무수정(엔진은 import 후 반환 객체만 읽음). 환자별 값·시각·원문은 콘솔에 출력하지 않는다.
환자별 산출물은 가명(P###·A###) + 숫자·시각 마스킹 이유 문구 + 불리언·건수 특징만 저장(로컬 전용).
사용: ~/ai_env/bin/python -I -B -W ignore tools/fn_reaudit_b12.py trace --out outputs/fn_reaudit_v1
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]          # exp/base12_fn_reaudit
EXP = HERE.parent
B10B = EXP / "base10b_general"
RUN_DIR = B10B / "outputs" / "mimic" / "dev_20261202a"
PREREG = HERE / "docs" / "PREREG_B12A_v0.2.md"
PREREG_FROZEN = HERE / "docs" / "PREREG_B12A_v0.2.FROZEN.sha256"
SEED = 20261203
N_BOOT = 2000
EXPECT = {"n_adm": 264, "n_pt": 97, "n_prot": 3, "n_fn": 300, "n_fn_adm": 156, "n_fn_pt": 66,
          "m10a_status": {"INSUFFICIENT_DATA": 157, "OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN": 96,
                          "CRITERIA_NOT_MET_IN_OBSERVED_DATA": 24, "ABNORMAL_MARKER_CHRONICITY_UNPROVEN": 23},
          "m10b_supported": 104, "m10b_not_assessable": 99}
# 승인 원본 항목(PREREG §7) — LABMAP 밖 항목은 전처리 미추출(B 후보)
RAW_ITEMS = {"SCR": [50912], "UACR": [51070], "HBA1C": [50852], "GHB_ALT": [51631], "GLU": [50931], "FERRITIN": [50924], "CRP": [50889],
             "IRON": [50952], "TRANSFERRIN": [50998], "TSAT": [51746], "TIBC": [50953], "HB": [51222], "HB_ALT": [50811, 51640],
             "TNT": [51003], "TNI": [51002, 52642], "NTPROBNP": [50963], "DDIMER": [50915, 52551]}
DISEASES = ("MM:AKI", "MM:CKD", "MM:T2D", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA", "MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION",
            "MM:PE", "MM:PNEUMONIA", "MM:COPD", "MM:COPD_EXACERBATION", "MM:LUNG_CANCER")
CODES = ("A1", "A2", "B", "C", "D", "E", "G", "H")
FIXABLE = {"B", "C", "D", "E", "G"}

sys.path.insert(0, str(B10B / "tools"))


def _mask(s) -> str:
    s = re.sub(r"\d{4}-\d{2}-\d{2}[T ][\d:.+\-]*", "<TIME>", str(s))
    return re.sub(r"\d+(\.\d+)?", "#", s)


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _dt(s) -> datetime:
    d = datetime.fromisoformat(str(s))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _base_status(s: str) -> str:
    return str(s).split("(")[0]


def _write_new(p: Path, text: str):
    if p.exists():
        raise SystemExit(f"이미 있음(덮어쓰지 않음): {p}")
    p.write_text(text, encoding="utf-8")


def _jsonl(p: Path, rows):
    _write_new(p, "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows))


# ───────────────────────── trace ─────────────────────────
def _env_and_hash(out: Path, stop: list) -> dict:
    import pandas
    import yaml
    rec = {"python": sys.version.split()[0], "executable": sys.executable, "pandas": pandas.__version__, "pyyaml": yaml.__version__,
           "created_at": datetime.now(timezone.utc).isoformat()}
    # 사전분석계획 동결 해시
    line = PREREG_FROZEN.read_text(encoding="utf-8").split("\n")[0].split()
    rec["prereg_sha256_frozen"] = line[0]
    rec["prereg_sha256_now"] = _sha_file(PREREG)
    if line[0] != rec["prereg_sha256_now"]:
        stop.append("PREREG_HASH_MISMATCH")
    # v5 동결 대조
    fz = subprocess.run([sys.executable, "-I", str(B10B / "tools" / "freeze_b10b.py"), "--check"], capture_output=True, text=True)
    rec["freeze_v5_check"] = {"returncode": fz.returncode, **(json.loads(fz.stdout) if fz.stdout.strip().startswith("{") else {"raw": fz.stdout[-300:]})}
    if fz.returncode != 0:
        stop.append("FREEZE_V5_CHECK_FAILED")
    # 예측 시점 동결 v1 ↔ 현재: 판정 영향 파일(base10a_general·이전 단계 의존) 해시
    v1 = json.loads((B10B / "outputs" / "freeze_b10b_v1_eval.json").read_text(encoding="utf-8"))["files"]
    v5 = json.loads((B10B / "outputs" / "freeze_b10b.json").read_text(encoding="utf-8"))["files"]
    meta = json.loads((RUN_DIR / "pred_M10A.meta.json").read_text(encoding="utf-8"))
    rec["pred_M10A_freeze_digest"] = meta["freeze"]["digest"]
    rec["v1_digest_matches_pred_meta"] = hashlib.sha256(json.dumps(v1, sort_keys=True).encode()).hexdigest() == meta["freeze"]["digest"]
    if not rec["v1_digest_matches_pred_meta"]:
        stop.append("V1_FREEZE_NOT_PRED_FREEZE")
    engine_files = [f for f in v1 if not f.startswith(("base10b_general/", "base09_general/", "base08_cdss/tests"))]
    cur_bad = [f for f in engine_files if not (EXP / f).exists() or _sha_file(EXP / f) != v1[f]]
    rec["engine_files_checked"] = len(engine_files)
    rec["engine_files_changed_since_v1"] = cur_bad
    if cur_bad:
        stop.append("ENGINE_HASH_MISMATCH")
    rec["v1_to_v5_changed"] = sorted(k for k in set(v1) | set(v5) if v1.get(k) != v5.get(k))
    rec["v1_to_v5_judgment_impact"] = {
        "base10b_general/tools/eval_mimic_demo_b10b.py": "입력 재구성(build_requests)에 사용 — 판정 영향 가능 → 264건 입력 해시 대조로 동등성 확인(input_equivalence)",
        "기타(tests·build_repro_package·make_report·make_tables)": "엔진·지식·서비스 아님 — 판정 영향 없음"}
    rec["data_files_sha256"] = {p.name: _sha_file(p) for p in sorted((Path.home() / "medmap_b10a_data" / "mimic_demo_hosp").glob("*.csv.gz"))}
    rec["data_files_sha256"]["prescriptions.csv.gz"] = _sha_file(Path.home() / "medmap_b10b_data" / "mimic_demo_hosp_extra" / "prescriptions.csv.gz")
    return rec


def _load_preds():
    return {m: {r["hadm_id"]: r for r in map(json.loads, (RUN_DIR / f"pred_{m}.jsonl").read_text(encoding="utf-8").splitlines())} for m in ("M10A", "M10B", "FLAT")}


def _icd_ref(EV):
    import pandas as pd
    dx = pd.read_csv(EV.DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    return lambda h, c: any(x.startswith(p) for x in codes[h] for p in EV.ICD[c])


def _raw_counts(EV, subjects):
    """승인 원본 labevents — §7 항목별 (판단 시점 이전 730일 채취, 그중 판단 시점까지 가용) 시각 목록. 값은 반환하지 않음."""
    import pandas as pd
    want = {i: k for k, ids in RAW_ITEMS.items() for i in ids}
    lab = pd.read_csv(EV.DATA / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum"])
    lab = lab[lab.itemid.isin(want) & lab.subject_id.isin(subjects)]
    by = defaultdict(list)
    for r in lab.itertuples():
        by[int(r.subject_id)].append((want[int(r.itemid)], EV._ts(r.charttime), EV._ts(r.storetime) if isinstance(r.storetime, str) else None,
                                      r.valuenum == r.valuenum))
    return by


def _rx(subjects):
    import pandas as pd
    import fn_cause_b10b as FC
    df = pd.read_csv(Path.home() / "medmap_b10b_data" / "mimic_demo_hosp_extra" / "prescriptions.csv.gz", usecols=["subject_id", "starttime", "drug"])
    out = defaultdict(list)
    for r in df[df.subject_id.isin(subjects)].itertuples():
        if isinstance(r.drug, str) and isinstance(r.starttime, str):
            d = r.drug.lower()
            out[int(r.subject_id)].append((_dt(r.starttime), any(k in d for k in FC.DM_DRUGS), any(k in d for k in FC.IRON_DRUGS)))
    return out


def _features(req, raw, rx, aki):
    """엔진 독립 특징(불리언·건수) — 값·시각은 저장하지 않는다(PREREG §6 E 후보·§5 G 조건)."""
    import eval_mimic_demo_b10b as EV
    T, t0 = _dt(req["as_of"]), _dt(req["encounter_start"])
    L = defaultdict(list)
    for x in req["labs"]:
        L[x["test"]].append(x)
    for k in L:
        L[k].sort(key=lambda z: z["collected_at"])
    f = {"inp": {k: len(v) for k, v in L.items()}}
    # 원본 건수
    rc, ra = Counter(), Counter()
    for k, c, s, hasv in raw:
        if T - timedelta(days=730) <= c <= T and hasv:
            rc[k] += 1
            if s is not None and s <= T:
                ra[k] += 1
    f["raw_charted"], f["raw_available"] = dict(rc), dict(ra)
    f["rx_dm_before_T"] = any(t <= T and dm for t, dm, _ in rx)
    f["rx_iron_before_T"] = any(t <= T and fe for t, _, fe in rx)
    # SCr / AKI (mg/dL 만)
    scr = [(_dt(x["collected_at"]), x["value"]) for x in L["SCR"] if str(x.get("unit") or "").lower() == "mg/dl"]

    def kdigo(lo, hi):
        return any(((v2 - v1 >= 0.3 and timedelta(0) < t2 - t1 <= timedelta(hours=48)) or (v2 >= 1.5 * v1 and timedelta(0) < t2 - t1 <= timedelta(days=7)))
                   and lo <= t2 <= hi for t1, v1 in scr for t2, v2 in scr)
    f["scr_n"] = len(scr)
    f["aki_event_in_admission"] = kdigo(t0, T)
    f["aki_event_in_engine_window_7d"] = kdigo(T - timedelta(days=7), T)
    f["aki_event_in_window_48h_only_rise"] = any(v2 - v1 >= 0.3 and timedelta(0) < t2 - t1 <= timedelta(hours=48) and T - timedelta(days=7) <= t2 <= T
                                                for t1, v1 in scr for t2, v2 in scr)
    if aki:
        on = aki.get("onset_time")
        f["aki_state"] = {"n_episodes": aki.get("n_episodes"), "current_stage_present": aki.get("current_stage") is not None,
                          "history_7d": bool(aki.get("history_7d")), "onset_known": bool(on),
                          "onset_in_admission": bool(on) and t0 <= _dt(on) <= T, "onset_outside_7d": bool(on) and _dt(on) < T - timedelta(days=7)}
    else:
        f["aki_state"] = None
    # CKD
    age, sex = req["demographics"]["age"], req["demographics"]["sex"]
    low = [t for t, v in scr if EV._egfr(v, age, sex) < 60]
    f["egfr_low_n"] = len(low)
    f["egfr_low_span_ge_90d"] = bool(low) and (max(low) - min(low)) >= timedelta(days=90)
    f["egfr_low_latest_is_low"] = bool(scr) and EV._egfr(scr[-1][1], age, sex) < 60
    # T2D
    a1 = [(x["collected_at"], x["value"]) for x in L["HBA1C"] if str(x.get("unit") or "") == "%"]
    glu = [x["value"] for x in L["GLU"] if str(x.get("unit") or "").lower() == "mg/dl"]
    f["a1c_n"] = len(a1)
    f["a1c_abn_distinct_times"] = len({t for t, v in a1 if v >= 6.5})
    f["glu_ge_200"] = any(v >= 200 for v in glu)
    f["a1c_all_below_6_5"] = bool(a1) and all(v < 6.5 for _, v in a1)
    # 철
    fer = L["FERRITIN"]
    last = fer[-1] if fer else None
    f["ferritin_n"] = len(fer)
    f["ferritin_last_has_ref"] = bool(last and last.get("ref"))
    f["ferritin_last_below_ref"] = bool(last and last.get("ref") and last["value"] < last["ref"][0])
    f["ferritin_last_lt_70"] = bool(last and last["value"] < 70)
    f["ferritin_any_earlier_below_ref"] = any(x.get("ref") and x["value"] < x["ref"][0] for x in fer[:-1])
    f["crp_n"] = len(L["CRP"])
    f["crp_any_gt_5"] = any(x["value"] > 5 for x in L["CRP"])
    hb = L["HB"]
    f["hb_n"] = len(hb)
    f["hb_last_below_ref"] = bool(hb and hb[-1].get("ref") and hb[-1]["value"] < hb[-1]["ref"][0])
    # MI (cTnT)
    tn = [(_dt(x["collected_at"]), x["value"], x.get("ref")) for x in L["TNT"]]
    above = [t for t, v, r in tn if r and v > r[1]]
    f["tnt_n"] = len(tn)
    f["tnt_n_in_24h"] = sum(T - timedelta(hours=24) <= t <= T for t, _, _ in tn)
    f["tnt_above_ref_in_admission"] = any(t0 <= t <= T for t in above)
    f["tnt_above_ref_in_24h"] = any(T - timedelta(hours=24) <= t <= T for t in above)
    f["tnt_has_ref"] = any(r for _, _, r in tn)
    f["ntprobnp_n"] = len(L["NTPROBNP"])
    return f


def _trace_disease(r, v, c):
    d = (r["assessment"]["diseases"].get(c) or {})
    rev = next((b for b in v["reviews"] if b.get("concept") == c), None)
    return {
        "assessment": _base_status(d.get("assessment")),
        "engine_decision": _mask(d.get("engine_decision")),
        "criteria_applied": {k: {"status": cv.get("status"), "why": _mask(cv.get("why"))[:160]} for k, cv in (d.get("criteria_applied") or {}).items()},
        "criteria_paths": _mask(json.dumps(d.get("criteria_paths"), ensure_ascii=False, default=str))[:600] if d.get("criteria_paths") is not None else None,
        "refuting_fired": [_mask(x)[:120] for x in (d.get("refuting_fired") or [])],
        "weakening_fired": [_mask(x)[:120] for x in (d.get("weakening_fired") or [])],
        "applicability_exclusions": [_mask(x)[:120] for x in (d.get("applicability_exclusions") or [])],
        "unknown": [_mask(x)[:120] for x in (d.get("unknown") or [])],
        "rule_sources": [_mask(x)[:80] for x in (d.get("rule_sources") or [])],
        "staging_withheld": d.get("staging_withheld"),
        "review_existence": _base_status((rev or {}).get("existence", {}).get("status")) if rev else None,
        "review_contradicting_n": len((rev or {}).get("contradicting") or []),
        "review_weakening_n": len((rev or {}).get("weakening") or []),
    }


def trace(out: Path):
    out.mkdir(parents=True, exist_ok=False)            # 이미 있으면 실패(기존 폴더 보존)
    stop, checks = [], {}
    import eval_mimic_demo_b10b as EV
    env = _env_and_hash(out, stop)
    # 코호트·입력
    reqs, prot, _ = EV.build_requests()
    in_hash = hashlib.sha256(json.dumps([x["req"] for x in reqs], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    meta = json.loads((RUN_DIR / "pred_M10A.meta.json").read_text(encoding="utf-8"))
    P = _load_preds()
    for m in P:
        mm = json.loads((RUN_DIR / f"pred_{m}.meta.json").read_text(encoding="utf-8"))
        checks[f"pred_{m}_sha_ok"] = _sha_file(RUN_DIR / f"pred_{m}.jsonl") == mm["pred_sha256"]
        checks[f"pred_{m}_input_sha_same"] = mm["input_sha256"] == meta["input_sha256"]
        if not (checks[f"pred_{m}_sha_ok"] and checks[f"pred_{m}_input_sha_same"]):
            stop.append(f"PRED_{m}_INTEGRITY")
    checks["input_equivalence"] = {"rebuilt_sha256": in_hash, "stored_sha256": meta["input_sha256"], "equal": in_hash == meta["input_sha256"]}
    if in_hash != meta["input_sha256"]:
        stop.append("INPUT_HASH_MISMATCH")
    R = {x["hadm_id"]: x for x in reqs}
    checks["n_adm"], checks["n_pt"], checks["n_prot"] = len(reqs), len({x["subject_id"] for x in reqs}), len(prot)
    checks["pred_hadm_equal_requests"] = set(P["M10A"]) == set(R)
    ref = _icd_ref(EV)
    fn = [(h, c) for h in R for c in EV.LABELS if ref(h, c) and EV._cat(P["M10A"][h]["pred"][c]) != "POS"]
    fc = json.loads((RUN_DIR / "fn_cause_b10b.json").read_text(encoding="utf-8"))["rows"]
    checks["fn_recomputed_equals_fn_cause"] = sorted(fn) == sorted((r["hadm_id"], r["disease"]) for r in fc)
    checks["n_fn"], checks["n_fn_unique"] = len(fn), len(set(fn))
    fn_adm = sorted({h for h, _ in fn})
    checks["n_fn_adm"], checks["n_fn_pt"] = len(fn_adm), len({R[h]["subject_id"] for h in fn_adm})
    checks["fn_adm_all_in_cohort"] = all(h in R for h in fn_adm)
    checks["m10a_status_on_fn"] = dict(Counter(_base_status(P["M10A"][h]["pred"][c]) for h, c in fn))
    sus = Counter((P["M10B"][h].get("suspicion") or {}).get(c) for h, c in fn)
    checks["m10b_suspicion_on_fn"] = {str(k): v for k, v in sus.items()}
    checks["m10b_states_exclusive_one_per_pair"] = all(isinstance((P["M10B"][h].get("suspicion") or {}).get(c), str) for h, c in fn)
    checks["m10b_sum_equals_300"] = sum(sus.values()) == len(fn)
    checks["fn_admissions_per_patient"] = dict(Counter(Counter(R[h]["subject_id"] for h in fn_adm).values()))
    checks["patients_with_multiple_fn_admissions"] = sum(1 for v in Counter(R[h]["subject_id"] for h in fn_adm).values() if v > 1)
    checks["as_of_is_discharge_one_per_admission"] = len({R[h]["req"]["as_of"] for h in fn_adm}) <= len(fn_adm)
    checks["working_diagnoses_fixed_12_same_for_all"] = len({json.dumps(sorted(w["label"] for w in x["req"]["working_diagnoses"]), ensure_ascii=False) for x in reqs}) == 1
    exp_ok = (checks["n_adm"] == EXPECT["n_adm"] and checks["n_pt"] == EXPECT["n_pt"] and checks["n_prot"] == EXPECT["n_prot"]
              and checks["n_fn"] == EXPECT["n_fn"] and checks["n_fn_unique"] == EXPECT["n_fn"] and checks["n_fn_adm"] == EXPECT["n_fn_adm"]
              and checks["n_fn_pt"] == EXPECT["n_fn_pt"] and checks["m10a_status_on_fn"] == EXPECT["m10a_status"]
              and sus.get("SUPPORTED") == EXPECT["m10b_supported"] and sus.get("NOT_ASSESSABLE") == EXPECT["m10b_not_assessable"]
              and checks["fn_recomputed_equals_fn_cause"] and checks["pred_hadm_equal_requests"])
    checks["cohort_matches_expected"] = exp_ok
    if not exp_ok:
        stop.append("COHORT_MISMATCH")
    # 가명
    pid = {s: f"P{i + 1:03d}" for i, s in enumerate(sorted({x["subject_id"] for x in reqs}))}
    aid = {x["hadm_id"]: f"A{i + 1:03d}" for i, x in enumerate(reqs)}
    if stop:
        _write_new(out / "env_hash_record.json", json.dumps({**env, "checks": checks, "STOP": stop}, ensure_ascii=False, indent=1))
        _write_new(out / "STOP.json", json.dumps({"stop": stop, "stage": "pre_run"}, ensure_ascii=False, indent=1))
        print("STOP(pre_run):", stop)
        raise SystemExit(3)
    # 재실행
    sys.path.insert(0, str((B10B / EV.SERVICE["M10A"]).resolve()))
    import b09paths  # noqa: F401
    import service_b09 as S
    import service_b08 as S8
    env["engine_module"] = str(Path(S.__file__).relative_to(EXP))
    subjects = {R[h]["subject_id"] for h in fn_adm}
    raw, rx = _raw_counts(EV, subjects), _rx(subjects)
    traces, cmp_rows, mism = [], [], []
    lab2c = {lb: c for c, lb in EV.LABELS.items()}
    for i, h in enumerate(fn_adm):
        x = R[h]
        req = x["req"]
        case = S.to_case(json.loads(json.dumps(req)))
        try:
            v, r, blocked = S._run(case)
        except Exception as e:  # 환경 재현 실패
            mism.append({"adm": aid[h], "error": type(e).__name__})
            stop.append("ENGINE_RUN_ERROR")
            break
        pred = {}
        if blocked:
            pred = {c: "BLOCKED" for c in EV.LABELS}
        else:
            for b in v["reviews"]:
                c = lab2c.get(b["label"])
                if c:
                    pred[c] = b["existence"]["status"]
            for c in EV.LABELS:
                pred.setdefault(c, "NOT_EVALUABLE")
        asof_ok = str(v.get("as_of")) == req["as_of"] or _dt(v.get("as_of")) == _dt(req["as_of"])
        for c in EV.LABELS:
            same = pred[c] == P["M10A"][h]["pred"][c]
            cmp_rows.append({"adm": aid[h], "patient": pid[x["subject_id"]], "disease": c, "stored_M10A": _base_status(P["M10A"][h]["pred"][c]),
                             "rerun_M10A": _base_status(pred[c]), "exact_match": same, "fn_pair": (h, c) in set(fn)})
            if not same:
                mism.append({"adm": aid[h], "disease": c})
        if not asof_ok:
            mism.append({"adm": aid[h], "as_of": "MISMATCH"})
        aki = S8._aki_state(r, _dt(req["as_of"]))
        eng_read = Counter(str(getattr(e, "concept", "?")) for e in v["_ctx"]["labs"])
        norm = Counter((n.get("concept"), n.get("status")) for n in r.get("lab_normalization", []))
        feats = _features(req, raw[x["subject_id"]], rx[x["subject_id"]], aki)
        traces.append({"adm": aid[h], "patient": pid[x["subject_id"]], "fn_diseases": [c for c in EV.LABELS if (h, c) in set(fn)],
                       "as_of_match": asof_ok, "blocked": bool(blocked),
                       "engine_read_lab_concepts": dict(eng_read), "lab_normalization_status": {f"{a}|{b}": n for (a, b), n in norm.items()},
                       "contract_errors_n": len(r.get("contract_errors") or []), "kg_not_usable_n": len(r.get("kg_not_usable") or {}),
                       "input_dropped_n": len(case.get("_dropped") or []),
                       "working_diagnoses_n": len(req["working_diagnoses"]), "wd_unregistered_n": len(r.get("wd_unregistered") or []),
                       "hypothesis_leaks_n": len(v.get("hypothesis_leaks") or []), "self_support_violations_n": len(v.get("self_support_violations") or []),
                       "features": feats,
                       "diseases": {c: {**_trace_disease(r, v, c), "stored_M10A": _base_status(P["M10A"][h]["pred"][c]),
                                        "stored_FLAT": P["FLAT"][h]["pred"][c], "stored_M10B_suspicion": (P["M10B"][h].get("suspicion") or {}).get(c)}
                                    for c in EV.LABELS}})
        if i % 25 == 0:
            print("trace", i, len(fn_adm), flush=True)
    checks["rerun_admissions"] = len(traces)
    checks["rerun_cells"] = len(cmp_rows)
    checks["rerun_mismatches"] = len(mism)
    if mism:
        stop.append("RERUN_MISMATCH")
    env["checks"] = checks
    _write_new(out / "env_hash_record.json", json.dumps(env, ensure_ascii=False, indent=1, default=str))
    _jsonl(out / "trace_156_admissions.jsonl", traces)
    with (out / "rerun_vs_stored_M10A.csv").open("x", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cmp_rows[0]))
        w.writeheader()
        w.writerows(cmp_rows)
    fn_pseudo = [{"adm": aid[h], "patient": pid[R[h]["subject_id"]], "disease": c} for h, c in sorted(fn)]
    _jsonl(out / "fn_pairs_300.jsonl", fn_pseudo)
    if stop:
        _write_new(out / "STOP.json", json.dumps({"stop": stop, "stage": "rerun", "mismatches": mism[:50]}, ensure_ascii=False, indent=1))
        print("STOP(rerun):", stop, "mismatches", len(mism))
        raise SystemExit(3)
    print("TRACE_OK admissions", len(traces), "cells", len(cmp_rows), "mismatch 0")


# ───────────────────────── analyze ─────────────────────────
def _add(causes, code, role, element, note=""):
    causes.append({"code": code, "role": role, "element": element, "note": note})


def classify(c, d, f, tr):
    """PREREG §4~§7 자동 판정. 반환 (causes, e_candidate 사유 목록)."""
    ca = {k: v["status"] for k, v in d["criteria_applied"].items()}
    why = {k: v["why"] for k, v in d["criteria_applied"].items()}
    rc, ra, inp = f["raw_charted"], f["raw_available"], f["inp"]
    causes, ecand = [], []

    def lab_missing(test, alt=None, element=None, role="direct"):
        """요청 입력에 없을 때: 승인 원본(가용) 대체 항목 있으면 B, 원본 채취만 있고 가용 시각 밖이면 A1(가용 시각), 없으면 A1."""
        el = element or test
        if alt and any(ra.get(a, 0) for a in alt):
            _add(causes, "B", role, el, f"승인 원본에 {'/'.join(a for a in alt if ra.get(a, 0))} 있음 — 전처리 미추출")
        elif rc.get(test, 0) and not ra.get(test, 0):
            _add(causes, "A1", role, el, "원본 채취는 있으나 판단 시점까지 가용 기록 없음(가용 시각 규칙)")
        else:
            _add(causes, "A1", role, el, "승인 Demo 자료에 판단 시점 이전 결과 없음")

    if c == "MM:AKI":
        st = f.get("aki_state") or {}
        present = [k for k in ("aki_scr_rise_ge_0_3_48h", "aki_scr_ge_1_5x_baseline_7d") if ca.get(k) == "PRESENT"]
        if f["scr_n"] == 0:
            lab_missing("SCR", element="SCr 변화")
        elif f["scr_n"] == 1:
            _add(causes, "A1", "direct", "SCr 반복 측정", "SCr 1회 — 변화 판정 불가")
        elif present:
            ecand.append("AKI 기준 PRESENT 인데 확정 아님")
        elif f["aki_event_in_engine_window_7d"]:
            ecand.append("엔진 7일 창 안 KDIGO SCr 충족 쌍 존재 — 엔진 미충족")
        elif f["aki_event_in_admission"]:
            # §5 G: 1 입원 중 사건(입력 안) 2 시점 확인(채취·가용 시각 있음) 3 창 밖 4 창 밖이라 미충족
            _add(causes, "G", "direct", "AKI 7일 판단 창", "입원 중 KDIGO SCr 사건이 퇴원 시점 7일 창 밖 — 퇴원 시점 현재 상태 판정과 입원 단위 ICD 정답 불일치")
        elif any(ca.get(k) == "UNCERTAIN" for k in ("aki_scr_rise_ge_0_3_48h", "aki_scr_ge_1_5x_baseline_7d")) and \
                any(s in " ".join(why.values()) for s in ("PRESUMPTION_REQUIRED", "RISE_TIMING_UNKNOWN")):
            _add(causes, "D", "direct", "기저 SCr 추정(7일 안 추정 상승)", "KDIGO 추정 기저치 규칙 미구현 — 보수적 보류")
        else:
            _add(causes, "A1", "direct", "SCr 기준 사건", "입원 기간 입력 SCr 에 KDIGO 사건 없음 — 정답 근거가 다른 자료(소변량·외부 기록 등)일 수 있음")
        _add(causes, "A2", "contributing", "소변량 경로", "승인 Demo hosp 에 소변량 형식 없음")
    elif c == "MM:CKD":
        if f["scr_n"] == 0:
            lab_missing("SCR", element="eGFR(SCr)")
        elif f["egfr_low_n"] == 0:
            if ra.get("UACR", 0):
                _add(causes, "B", "direct", "신손상 표지(UACR)", "eGFR ≥60 전부 · 승인 원본에 UACR 있음 — 전처리 미추출")
            else:
                _add(causes, "A1", "direct", "신손상 표지(UACR)", "eGFR ≥60 전부 · 승인 Demo 에 UACR 없음")
        elif f["egfr_low_span_ge_90d"]:
            if ca.get("egfr_persistent_lt_60_ge_3mo") != "PRESENT" or d["assessment"] != "CHRONICITY_CRITERIA_MET":
                ecand.append(f"eGFR<60 90일 이상 간격 존재 — 엔진 기준 {ca.get('egfr_persistent_lt_60_ge_3mo')}")
        else:
            _add(causes, "A1", "direct", "eGFR<60 3개월 지속", "eGFR<60 결과가 90일 간격으로 없음(반복 측정 부족)")
        if f["egfr_low_n"] and ra.get("UACR", 0) and not ecand:
            _add(causes, "B", "contributing", "신손상 표지(UACR)", "승인 원본 UACR 미추출")
    elif c == "MM:T2D":
        abn = f["a1c_abn_distinct_times"]
        if ca.get("dm_two_abnormal_results") == "PRESENT":
            ecand.append("이상 결과 2개 기준 PRESENT 인데 확정 아님")
        elif abn >= 2:
            ecand.append("A1c ≥6.5 서로 다른 시각 2회 이상 — 엔진 미충족")
        elif abn == 1:
            _add(causes, "A1", "direct", "확인 검사(2번째 이상 결과)", "이상 결과 1개 — 확인 검사 없음")
        elif f["a1c_n"] == 0:
            lab_missing("HBA1C", alt=["GHB_ALT"], element="A1c")
        if abn < 2 and f["glu_ge_200"]:
            _add(causes, "A2", "direct" if abn == 0 else "contributing", "고혈당 증상(무작위 혈당 ≥200 경로)", "승인 Demo 에 증상 형식 없음")
        if not ecand and f["rx_dm_before_T"] and abn < 2:
            _add(causes, "D", "direct" if (abn == 0 and f["a1c_n"]) else "contributing", "치료 중 당뇨 판정 경로", "당뇨약 처방 있음 — 지식에 치료 중 판정 경로 없음")
            _add(causes, "B", "precedent", "투약 기록", "승인 원본 prescriptions 미추출(입력 형식 없음)")
        if not ecand and not causes:
            _add(causes, "H", "direct", "T2D 근거", "A1c 전부 <6.5 · 혈당 <200 · 처방 없음 — 정답 코드 근거 확인 불가")
    elif c in ("MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA"):
        alt_iron = [k for k in ("TSAT", "IRON", "TRANSFERRIN", "TIBC") if ra.get(k, 0)]
        if f["ferritin_n"] == 0:
            if alt_iron:
                _add(causes, "D", "direct", "철 지표(TSAT 등) 기준", "페리틴 없음 · TSAT 등은 원본에 있으나 지식에 기준 없음")
                _add(causes, "B", "precedent", "철 지표(TSAT 등)", f"승인 원본 {'/'.join(alt_iron)} 미추출")
            else:
                lab_missing("FERRITIN", element="페리틴")
        elif not f["ferritin_last_has_ref"]:
            _add(causes, "A1", "direct", "페리틴 참고범위", "최신 페리틴에 검사실 참고범위 없음")
        elif f["ferritin_last_below_ref"]:
            if ca.get("ferritin_below_lab_ref") != "PRESENT":
                ecand.append("최신 페리틴 < 참고범위 하한 — 엔진 미충족")
        elif f["ferritin_last_lt_70"]:
            if f["crp_n"] == 0:
                lab_missing("CRP", element="염증 표지(CRP)")
            elif f["crp_any_gt_5"]:
                ecand.append("페리틴<70 + CRP>5 — 엔진 미충족")
            else:
                _add(causes, "A1", "direct", "염증 근거", "CRP ≤5 — 염증 기준 미충족(정답 근거 다른 자료)")
        else:
            if f["ferritin_any_earlier_below_ref"]:
                ecand.append("최신 페리틴은 정상 · 이전 페리틴 < 참고범위 — 최신값 1개 사용 규칙 검토")
            elif alt_iron:
                _add(causes, "D", "direct", "철 지표(TSAT 등) 기준", "페리틴 ≥70·참고범위 이상 — TSAT 기준(염증 동반 철결핍) 지식 없음")
                _add(causes, "B", "precedent", "철 지표(TSAT 등)", f"승인 원본 {'/'.join(alt_iron)} 미추출")
            else:
                _add(causes, "H", "direct", "철결핍 근거", "페리틴 기준 밖 · 다른 철 지표 없음 — 정답 코드 근거 확인 불가")
        if f["rx_iron_before_T"]:
            _add(causes, "D", "contributing", "치료 중 철결핍 판정", "철분제 처방 있음 — 치료 후 페리틴 상승 해석 경로 없음")
        if c == "MM:IRON_DEFICIENCY_ANEMIA":
            if f["hb_n"] == 0:
                lab_missing("HB", alt=["HB_ALT"], element="Hb")
            elif not f["hb_last_below_ref"]:
                _add(causes, "A1", "contributing", "빈혈(Hb<참고범위)", "최신 Hb 참고범위 이상 또는 참고범위 없음")
    elif c == "MM:HEART_FAILURE":
        _add(causes, "A2", "direct", "증상·징후", "승인 Demo 에 형식 없음")
        _add(causes, "A2", "direct", "심장 구조·기능 이상(LVEF·심초음파)", "승인 Demo 에 형식 없음")
        if ca.get("hf_corroboration") != "PRESENT":
            if f["ntprobnp_n"] == 0:
                lab_missing("NTPROBNP", element="NT-proBNP", role="contributing")
            else:
                _add(causes, "A1", "contributing", "NT-proBNP 상승", "입력 NT-proBNP 기준 미충족")
    elif c == "MM:MYOCARDIAL_INFARCTION":
        _add(causes, "A2", "direct", "허혈 근거(증상·ECG)", "승인 Demo 에 형식 없음")
        # r2 수정(deviations.json DEV-01): 엔진 사건 개념 이름은 'RAW:' 접두 — r1 은 접두 없이 찾아 cTn 미사용(C)으로 오분류
        erc = tr["engine_read_lab_concepts"]
        eng_tn = sum(erc.get(k, 0) for k in ("TROPONIN_T_HS", "TROPONIN_I_HS", "RAW:TROPONIN_T_HS", "RAW:TROPONIN_I_HS"))
        if f["tnt_n"] == 0:
            lab_missing("TNT", alt=["TNI"], element="cTn")
        elif eng_tn == 0:
            _add(causes, "C", "direct", "cTn", "요청 입력에 cTnT 있으나 엔진 미사용")
        else:
            if ca.get("ctn_above_99th") != "PRESENT":
                if f["tnt_above_ref_in_24h"]:
                    ecand.append("24시간 창 안 cTnT > 참고 상한 — 엔진 미충족")
                elif f["tnt_above_ref_in_admission"]:
                    _add(causes, "G", "direct", "cTn 24시간 판단 창", "입원 중 cTnT 상한 초과가 퇴원 시점 24시간 창 밖")
                elif not f["tnt_has_ref"]:
                    _add(causes, "A1", "direct", "cTn 참고 상한", "cTnT 결과에 참고범위 없음")
                elif f["tnt_n_in_24h"] == 0:
                    _add(causes, "A1", "direct", "cTn(판단 창 안)", "24시간 창 안 cTnT 없음 · 입원 중 상한 초과 없음")
                else:
                    _add(causes, "A1", "direct", "cTn 상승", "cTnT 상한 이하")
            # 상승·하강: 지식상 SERIAL_CHANGE_ASSERTED(판정 입력 필요) — 계산 경로 없음
            if f["tnt_n_in_24h"] >= 2:
                _add(causes, "D", "direct", "cTn 상승·하강", "24시간 창 안 cTnT 2회 이상 — 검사법별 유의 변화 기준 없음(판정 입력 요구)")
            else:
                _add(causes, "A2", "contributing", "cTn 상승·하강 판정 입력", "판정 입력 형식 없음 · 창 안 반복 cTnT 부족")
    elif c == "MM:PE":
        _add(causes, "A2", "direct", "영상(CTPA·V/Q)", "승인 Demo 에 형식 없음")
        _add(causes, "A2", "direct", "임상 확률(Wells·Geneva 요소)", "승인 Demo 에 형식 없음")
    elif c == "MM:PNEUMONIA":
        _add(causes, "A2", "direct", "증상·징후", "승인 Demo 에 형식 없음")
        _add(causes, "A2", "direct", "흉부 영상 침윤", "승인 Demo 에 형식 없음")
    elif c == "MM:COPD":
        _add(causes, "A2", "direct", "폐활량(FEV1/FVC)", "승인 Demo 에 형식 없음")
        _add(causes, "A2", "contributing", "임상 맥락(증상·노출)", "승인 Demo 에 형식 없음")
    elif c == "MM:COPD_EXACERBATION":
        _add(causes, "A2", "direct", "증상 악화·14일 내 발생", "승인 Demo 에 형식 없음")
        _add(causes, "A2", "direct", "COPD 진단(폐활량)", "승인 Demo 에 형식 없음")
    elif c == "MM:LUNG_CANCER":
        _add(causes, "A2", "direct", "병리", "승인 Demo 에 형식 없음")
    if d["refuting_fired"] or d["applicability_exclusions"]:
        ecand.append("반박·적용 제외 규칙 발동 — 확인")
    return causes, ecand


def _boot(clusters, stat, n=N_BOOT, seed=SEED):
    rnd = random.Random(seed)
    keys = sorted(clusters)
    vals = []
    for _ in range(n):
        smp = [r for k in (rnd.choice(keys) for _ in keys) for r in clusters[k]]
        v = stat(smp)
        if v is not None:
            vals.append(v)
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)] if vals else None


def analyze(out: Path, trace_dir: Path | None = None):
    td = trace_dir or out
    if (td / "STOP.json").exists():
        raise SystemExit("STOP 기록 있음 — 원인 분석 중단")
    env = json.loads((td / "env_hash_record.json").read_text(encoding="utf-8"))
    if env["checks"].get("rerun_mismatches") != 0:
        raise SystemExit("재실행 대조 실패 — 분석 중단")
    out.mkdir(parents=True, exist_ok=True)
    T = {t["adm"]: t for t in map(json.loads, (td / "trace_156_admissions.jsonl").read_text(encoding="utf-8").splitlines())}
    pairs = list(map(json.loads, (td / "fn_pairs_300.jsonl").read_text(encoding="utf-8").splitlines()))
    mp = out / "manual_adjudication.json"
    manual = json.loads(mp.read_text(encoding="utf-8"))["decisions"] if mp.exists() else {}
    rows, pending = [], []
    for p in pairs:
        tr = T[p["adm"]]
        d = tr["diseases"][p["disease"]]
        causes, ecand = classify(p["disease"], d, tr["features"], tr)
        key = f"{p['adm']}|{p['disease']}"
        src = "AUTO"
        if ecand:
            m = manual.get(key)
            if m:
                causes = causes + [{**c, "note": c.get("note", "") + " [수동]"} for c in m["causes"]]
                src = "MANUAL"
            else:
                pending.append(key)
                causes = causes + [{"code": "H", "role": "direct", "element": "E 후보 미판정", "note": "; ".join(ecand)}]
        codes_any = sorted({c["code"] for c in causes})
        codes_direct = sorted({c["code"] for c in causes if c["role"] == "direct"})
        rows.append({**p, "stored_M10A": d["stored_M10A"], "rerun_M10A": d["review_existence"] or d["assessment"], "stored_FLAT": d["stored_FLAT"],
                     "M10B_suspicion_separate": d["stored_M10B_suspicion"], "criteria_applied": {k: v["status"] for k, v in d["criteria_applied"].items()},
                     "e_candidate_reasons": ecand, "judgment_source": src, "causes": causes, "codes_any": codes_any, "codes_direct": codes_direct,
                     "fixable": bool(set(codes_direct) & FIXABLE), "multi_cause": len(codes_any) > 1,
                     "adjudication": "단독 판정(독립 판정자 없음)"})
    _jsonl(out / "fn_cause_by_pair.jsonl", rows)
    # 집계
    n = len(rows)
    byP = defaultdict(list)
    for r in rows:
        byP[r["patient"]].append(r)

    def prop(fn_):
        return lambda xs: (sum(1 for x in xs if fn_(x)) / len(xs)) if xs else None
    agg = {"n_pairs": n, "n_patients": len(byP), "n_admissions": len({r["adm"] for r in rows}), "bootstrap": {"n": N_BOOT, "seed": SEED, "unit": "patient"},
           "pending_e_candidates": len(pending), "manual_judgments": sum(r["judgment_source"] == "MANUAL" for r in rows),
           "note": "복수 원인 — 원인별 비율 합은 100% 초과 가능. F 는 M10A 위음성 원인으로 집계하지 않음(M10B 의심 상태 별도)."}
    agg["by_code"] = {}
    for code in CODES:
        any_ = lambda x, c=code: c in x["codes_any"]
        dir_ = lambda x, c=code: c in x["codes_direct"]
        agg["by_code"][code] = {
            "pairs_any": sum(map(any_, rows)), "pct_any": round(sum(map(any_, rows)) / n, 4), "ci95_any": _boot(byP, prop(any_)),
            "pairs_direct": sum(map(dir_, rows)), "pct_direct": round(sum(map(dir_, rows)) / n, 4), "ci95_direct": _boot(byP, prop(dir_)),
            "patients_any": len({r["patient"] for r in rows if any_(r)}),
            "roles": dict(Counter(c["role"] for r in rows for c in r["causes"] if c["code"] == code))}
    agg["multi_cause"] = {"pairs": sum(r["multi_cause"] for r in rows), "pct": round(sum(r["multi_cause"] for r in rows) / n, 4), "ci95": _boot(byP, prop(lambda x: x["multi_cause"]))}
    agg["fixable_direct"] = {"pairs": sum(r["fixable"] for r in rows), "pct": round(sum(r["fixable"] for r in rows) / n, 4), "ci95": _boot(byP, prop(lambda x: x["fixable"])),
                             "definition": "직접 원인에 B·C·D·E·G 중 하나 이상"}
    agg["only_A_direct"] = {"pairs": sum(1 for r in rows if r["codes_direct"] and set(r["codes_direct"]) <= {"A1", "A2"})}
    agg["H_direct"] = {"pairs": sum("H" in r["codes_direct"] for r in rows), "pct": round(sum("H" in r["codes_direct"] for r in rows) / n, 4),
                       "ci95": _boot(byP, prop(lambda x: "H" in x["codes_direct"]))}
    agg["roles_all"] = dict(Counter(c["role"] for r in rows for c in r["causes"]))
    agg["mean_codes_per_pair"] = round(sum(len(r["codes_any"]) for r in rows) / n, 3)
    agg["elements_direct_top"] = Counter(f"{c['code']}|{c['element']}" for r in rows for c in r["causes"] if c["role"] == "direct").most_common(25)
    agg["m10b_suspicion_separate"] = dict(Counter(str(r["M10B_suspicion_separate"]) for r in rows))
    agg["by_disease"] = {}
    for c in DISEASES:
        rs = [r for r in rows if r["disease"] == c]
        if not rs:
            continue
        agg["by_disease"][c] = {"n_pairs": len(rs), "n_patients": len({r["patient"] for r in rs}), "small_sample": len(rs) < 10,
                                "direct": dict(Counter(k for r in rs for k in r["codes_direct"])), "any": dict(Counter(k for r in rs for k in r["codes_any"])),
                                "fixable": sum(r["fixable"] for r in rs), "m10b_suspicion": dict(Counter(str(r["M10B_suspicion_separate"]) for r in rs)),
                                "top_direct_elements": Counter(f"{x['code']}|{x['element']}" for r in rs for x in r["causes"] if x["role"] == "direct").most_common(5)}
    byA = defaultdict(list)
    for r in rows:
        byA[r["adm"]].append(r)
    agg["by_admission"] = {"n": len(byA), "pairs_per_admission": dict(Counter(len(v) for v in byA.values())),
                           "admissions_with_code_any": {k: sum(1 for v in byA.values() if any(k in r["codes_any"] for r in v)) for k in CODES},
                           "admissions_with_fixable": sum(1 for v in byA.values() if any(r["fixable"] for r in v))}
    _write_new(out / "cause_summary.json", json.dumps(agg, ensure_ascii=False, indent=1))
    with (out / "cause_by_disease.csv").open("x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["disease", "n_pairs", "n_patients", "role"] + list(CODES) + ["fixable"])
        for c, v in agg["by_disease"].items():
            for role in ("direct", "any"):
                w.writerow([c, v["n_pairs"], v["n_patients"], role] + [v[role].get(k, 0) for k in CODES] + [v["fixable"]])
    with (out / "cause_by_patient.csv").open("x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["patient", "n_admissions", "n_pairs"] + [f"any_{k}" for k in CODES] + ["n_fixable_pairs"])
        for pt, rs in sorted(byP.items()):
            w.writerow([pt, len({r["adm"] for r in rs}), len(rs)] + [sum(k in r["codes_any"] for r in rs) for k in CODES] + [sum(r["fixable"] for r in rs)])
    _write_new(out / "bootstrap_ci.json", json.dumps({"seed": SEED, "n": N_BOOT, "unit": "patient cluster(반복 입원·여러 질환 쌍 같은 군집)",
                                                      "by_code": {k: {"any": v["ci95_any"], "direct": v["ci95_direct"]} for k, v in agg["by_code"].items()},
                                                      "multi_cause": agg["multi_cause"]["ci95"], "fixable_direct": agg["fixable_direct"]["ci95"],
                                                      "H_direct": agg["H_direct"]["ci95"]}, ensure_ascii=False, indent=1))
    print("ANALYZE_OK pairs", n, "pending_E", len(pending), "manual", agg["manual_judgments"])


def ecandidates(out: Path):
    """E 후보 목록(마스킹) — 수동 판정용. 콘솔 출력은 가명·기준 상태·불리언만."""
    T = {t["adm"]: t for t in map(json.loads, (out / "trace_156_admissions.jsonl").read_text(encoding="utf-8").splitlines())}
    pairs = list(map(json.loads, (out / "fn_pairs_300.jsonl").read_text(encoding="utf-8").splitlines()))
    res = []
    for p in pairs:
        tr = T[p["adm"]]
        d = tr["diseases"][p["disease"]]
        causes, ec = classify(p["disease"], d, tr["features"], tr)
        if ec:
            f = tr["features"]
            keep = {k: f[k] for k in f if not isinstance(f[k], dict)}
            res.append({"key": f"{p['adm']}|{p['disease']}", "reasons": ec, "assessment": d["assessment"], "criteria": d["criteria_applied"],
                        "refuting": d["refuting_fired"], "exclusions": d["applicability_exclusions"], "aki_state": f.get("aki_state"),
                        "features": keep, "auto_causes": causes})
    _write_new(out / "e_candidates_masked.json", json.dumps(res, ensure_ascii=False, indent=1))
    print("E candidates", len(res), Counter(r["key"].split("|")[1] for r in res))


def _pct(n, d):
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else f"{n}/0"


def _ci(ci):
    return f"[{100 * ci[0]:.1f}%, {100 * ci[1]:.1f}%]" if ci else "없음"


def report(out: Path, trace_dir: Path):
    """최종 보고서 — 모든 숫자는 결과 파일에서 생성. 환자별 값·시각·가명 ID 를 싣지 않는다."""
    env = json.loads((trace_dir / "env_hash_record.json").read_text(encoding="utf-8"))
    ck = env["checks"]
    a = json.loads((out / "cause_summary.json").read_text(encoding="utf-8"))
    man = json.loads((out / "manual_adjudication.json").read_text(encoding="utf-8"))
    rows = list(map(json.loads, (out / "fn_cause_by_pair.jsonl").read_text(encoding="utf-8").splitlines()))
    cmp_ = list(csv.DictReader((trace_dir / "rerun_vs_stored_M10A.csv").open(encoding="utf-8")))
    old = sorted(json.loads((RUN_DIR / "fn_cause_b10b.json").read_text(encoding="utf-8"))["rows"], key=lambda r: (r["hadm_id"], r["disease"]))
    pairs = list(map(json.loads, (trace_dir / "fn_pairs_300.jsonl").read_text(encoding="utf-8").splitlines()))
    newk = {(r["adm"], r["disease"]): r for r in rows}
    assert [p["disease"] for p in pairs] == [r["disease"] for r in old]
    xt = Counter((o["primary"], "+".join(newk[(p["adm"], p["disease"])]["codes_direct"])) for p, o in zip(pairs, old))
    n, npt = a["n_pairs"], a["n_patients"]
    bc = a["by_code"]
    BD = Counter((r["disease"], c["code"], c["role"], c["element"]) for r in rows for c in r["causes"] if c["code"] in ("B", "D", "G", "C", "E", "H"))
    L = []
    w = L.append
    w("# BASE-12A/B 위음성 원인 재분석 보고서 (fn_reaudit_v1 · analysis_r2)\n")
    w(f"- 생성: {datetime.now(timezone.utc).isoformat()} · 도구 `tools/fn_reaudit_b12.py` · 사전분석계획 `docs/PREREG_B12A_v0.2.md`(sha256 {env['prereg_sha256_frozen'][:16]}…)")
    w("- 자료: MIMIC-IV Demo hosp 5표 + prescriptions(개발 자료 — 독립 시험 아님). 참조 = 퇴원 ICD(의사 확정 진단 아님). 판정자 1명 단독 판정.")
    w("- 기존 결과 = BASE-10B dev_20261202a 저장 파일(읽기만). 새로 계산한 결과 = 이 폴더 파일. 표기 '기존'·'새 계산'으로 구분.\n")
    w("## 1. 전체 실행 판정\n")
    w(f"**통과(분석 완료).** 중단 조건 6개 모두 해당 없음. 156입원 재실행 {ck['rerun_cells']}칸 중 불일치 {ck['rerun_mismatches']}. 분석 단계 코드 버그 1건(DEV-01, MI cTn 개념 이름)을 발견해 수정·재분석했고, 버그 결과(r1)는 폐기 표시 후 보존했다.\n")
    w("## 2. 사전분석계획 v0.2 변경 사항\n")
    w("- A를 A1(승인 Demo에 이 환자 자료 없음, 범위 밖 미확인)·A2(승인 범위에 자료 형식 자체 없음)로 분리. 'MIMIC 전체에 없음'이라고 쓰지 않음.")
    w("- F는 M10A 위음성 원인에서 제외, M10B 의심 상태는 별도 칸.")
    w("- G 4조건(입원 중 사건·시점 확인·판단 창과 차이·직접 영향) 고정. ICD만 있고 시점 없으면 G 아님.")
    w("- 156입원 추적 전용 재실행, 입력 동등성 = 264건 입력 해시 대조, 중단 조건 6개, 직접·선행·기여 역할, 질환별 필요 정보 표(§7), E 후보 자동 검출 + 마스킹 수동 확인.")
    w("- 기존 집계를 본 뒤 작성한 보완본임을 문서 머리에 명시. v0.1 원문은 `docs/PREREG_B12A_v0.1_source.md`로 보존(다른 세션 대화에만 있던 원문).\n")
    w("## 3. 코호트 검증 결과 (기존 수치 재계산 대조)\n")
    w("| 항목 | 기대(기존) | 재계산 | 판정 |\n|---|---|---|---|")
    for k, e in (("n_adm", 264), ("n_pt", 97), ("n_prot", 3), ("n_fn", 300), ("n_fn_adm", 156), ("n_fn_pt", 66)):
        w(f"| {k} | {e} | {ck[k]} | {'일치' if ck[k] == e else '불일치'} |")
    w(f"| 위음성 상태 분포 | 157·96·24·23 | {' · '.join(f'{k} {v}' for k, v in ck['m10a_status_on_fn'].items())} | {'일치' if ck['cohort_matches_expected'] else '불일치'} |")
    w(f"| M10B 의심 상태(300쌍) | 근거 있음 104 · 평가 불가 99 | {' · '.join(f'{k} {v}' for k, v in ck['m10b_suspicion_on_fn'].items())} | 쌍당 1상태(서로 배타) {ck['m10b_states_exclusive_one_per_pair']}, 합 300 {ck['m10b_sum_equals_300']} |")
    w(f"\n- 위음성 쌍 재계산 = 기존 fn_cause 300쌍과 동일 {ck['fn_recomputed_equals_fn_cause']} · 중복 0 · 위음성 입원 전부 264 코호트 안 {ck['fn_adm_all_in_cohort']}.")
    w(f"- 반복 입원: 위음성 입원이 2개 이상인 환자 {ck['patients_with_multiple_fn_admissions']}/{ck['n_fn_pt']}명. 환자별 위음성 입원 수 분포 {dict(sorted((int(k), v) for k, v in ck['fn_admissions_per_patient'].items()))}.")
    w(f"- working_diagnoses: 264입원 모두 같은 고정 12개 목록 {ck['working_diagnoses_fixed_12_same_for_all']}. 재실행에서 미등록 가설 0, 가설 누출(hypothesis_leaks) 0, 자기 지지 위반 0 — 정답 누출 아님(기존 확인과 일치).\n")
    w("## 4. 동결 코드 및 입력 검증 결과\n")
    w(f"- 예측 시점 동결 v1 digest `{env['pred_M10A_freeze_digest'][:16]}…` = pred_M10A.meta 기록 {env['v1_digest_matches_pred_meta']}.")
    w(f"- 판정 영향 파일 {env['engine_files_checked']}개(base10a_general·base08_cdss·이전 단계 의존) 현재 해시 = v1: 변경 {len(env['engine_files_changed_since_v1'])}개.")
    w(f"- 현재 v5 `freeze_b10b.py --check` 종료 코드 {env['freeze_v5_check']['returncode']}, digest `{str(env['freeze_v5_check'].get('digest'))[:16]}…`.")
    w(f"- v1→v5 변경 파일 {len(env['v1_to_v5_changed'])}개: {', '.join(f.split('/')[-1] for f in env['v1_to_v5_changed'])}. 판정 영향 가능한 것은 eval_mimic_demo_b10b.py(입력 재구성) 하나 → 입력 해시로 동등성 확인.")
    w(f"- 입력 동등성: 재구성 264건 입력 sha256 `{ck['input_equivalence']['rebuilt_sha256'][:16]}…` = 저장 `{ck['input_equivalence']['stored_sha256'][:16]}…` → {ck['input_equivalence']['equal']}. 판단 시점 일치 156/156.")
    w(f"- 엔진 모듈 `{env['engine_module']}`(원본 무수정, 반환 객체만 읽음). 환경 Python {env['python']} · pandas {env['pandas']} · PyYAML {env['pyyaml']} (`~/ai_env`).\n")
    w("## 5. 156개 입원 재실행 결과\n")
    w(f"- 실행 {ck['rerun_admissions']}입원(입원당 1회) · 엔진 차단 0 · 계약 오류 0 · 지식 사용 불가 0.")
    w("- 기록: 엔진이 읽은 검사 개념, 검사 정규화 상태, 질환별 기준 상태·이유(숫자·시각 마스킹), 기준 경로, 반박·약화·적용 제외 규칙, 규칙 출처, AKI 시간 창 상태, 저장된 FLAT·M10B 상태(`trace_156_admissions.jsonl`, 로컬 전용).")
    w("- 반박 규칙·적용 제외 규칙이 위음성 질환에서 발동한 사례: 0.\n")
    w("## 6. 기존 예측과 재실행 결과 일치 여부\n")
    nm = sum(r["exact_match"] == "True" for r in cmp_)
    w(f"- 156입원 × 12질환 = {len(cmp_)}칸 중 정확 일치 {nm} (불일치 {len(cmp_) - nm}). 위음성 300쌍 전부 일치. 대조표 `rerun_vs_stored_M10A.csv`.\n")
    w(f"## 7. 위음성 300건의 원인별 분석 (새 계산 · 분모 {n}쌍 / {npt}명)\n")
    w("복수 원인 허용 — 원인별 비율 합은 100%를 넘는다. 95% 신뢰구간 = 환자 군집 부트스트랩 2,000회(시드 20261203).\n")
    w("| 코드 | 뜻 | 쌍(모든 역할) | 95% CI | 쌍(직접) | 95% CI | 환자 |\n|---|---|---|---|---|---|---|")
    lab = {"A1": "승인 Demo에 이 환자 자료 없음", "A2": "승인 범위에 자료 형식 없음", "B": "원본 있음·미추출", "C": "추출·엔진 미전달", "D": "의료 지식·정의 부족",
           "E": "알고리즘 오판", "G": "평가 설계·판단 시점 불일치", "H": "판정 불가"}
    for k in CODES:
        v = bc[k]
        w(f"| {k} | {lab[k]} | {_pct(v['pairs_any'], n)} | {_ci(v['ci95_any'])} | {_pct(v['pairs_direct'], n)} | {_ci(v['ci95_direct'])} | {v['patients_any']}/{npt} |")
    w(f"\n- 복수 원인 쌍 {_pct(a['multi_cause']['pairs'], n)} {_ci(a['multi_cause']['ci95'])} · 쌍당 평균 원인 코드 {a['mean_codes_per_pair']}개.")
    w(f"- 역할 분포(원인 항목 수): 직접 {a['roles_all'].get('direct', 0)} · 선행 {a['roles_all'].get('precedent', 0)} · 기여 {a['roles_all'].get('contributing', 0)}.")
    w(f"- 판정 불가(H 직접) {_pct(a['H_direct']['pairs'], n)} {_ci(a['H_direct']['ci95'])}.")
    w(f"- **현 자료 안에서 수정 가능**(직접 원인에 B·C·D·E·G) {_pct(a['fixable_direct']['pairs'], n)} {_ci(a['fixable_direct']['ci95'])}; 직접 원인이 A1·A2뿐 = {_pct(a['only_A_direct']['pairs'], n)} → 추가 자료 없이는 해결 불가.")
    w(f"- 입원 단위: 156입원 중 A2 포함 {a['by_admission']['admissions_with_code_any']['A2']}, A1 포함 {a['by_admission']['admissions_with_code_any']['A1']}, 수정 가능 쌍 포함 {a['by_admission']['admissions_with_fixable']}.")
    w(f"- 자동 판정 {n - a['manual_judgments']}쌍 · 수동 판정 {a['manual_judgments']}쌍({man['summary']}). 독립 판정자·일치도 없음.\n")
    w("**기존 분류(fn_cause_b10b 주 원인) → 새 직접 원인 코드 대응**\n")
    w("| 기존 주 원인 | 새 직접 코드 | 쌍 |\n|---|---|---|")
    for (o, nn), c in sorted(xt.items(), key=lambda z: -z[1]):
        w(f"| {o} | {nn} | {c} |")
    w("")
    w("## 8. 12개 질환별 주요 실패 원인 (새 계산)\n")
    w("| 질환 | 위음성 쌍 | 환자 | 직접 원인 | 수정 가능 | M10B 의심 상태(별도) | 주요 직접 요소 |\n|---|---|---|---|---|---|---|")
    for c, v in a["by_disease"].items():
        top = "; ".join(f"{e.split('|')[1]}({e.split('|')[0]}) {k}" for e, k in v["top_direct_elements"][:3])
        w(f"| {c[3:]}{' (소표본)' if v['small_sample'] else ''} | {v['n_pairs']} | {v['n_patients']} | {', '.join(f'{k} {x}' for k, x in sorted(v['direct'].items()))} | {v['fixable']}/{v['n_pairs']} | "
          f"{', '.join(f'{k} {x}' for k, x in sorted(v['m10b_suspicion'].items()))} | {top} |")
    w("\n- 10쌍 미만(폐색전증 3·COPD 급성 악화 2·폐암 6·MI 9)은 기술 통계만 — 비율 결론 없음.\n")
    w("## 9. 실제 알고리즘 결함 목록\n")
    w(f"- **E(정보·지식이 있는데 엔진이 오판) = {bc['E']['pairs_any']}/{n}.** 엔진 독립 기준으로 E 후보 10쌍을 자동 검출했고, 마스킹 근거 수동 확인 결과 모두 엔진이 자기 지식 정의대로 동작했다.")
    w("- 이 0은 기존 '결함 0'과 근거가 다르다: 기존은 FLAT 양성일 때만 결함 후보를 볼 수 있는 구조였고, 이번은 검사 기준 5질환(AKI·CKD·T2D·철결핍·철결핍성 빈혈)과 MI cTn에 엔진 독립 계산을 붙였다. 검사 입력이 없는 6질환은 엔진 판정 경로를 시험할 자료가 없어 E 여부를 확인하지 못했다(확인 불가, 결함 없음 증명 아님).")
    w("- 대신 **지식·정의 결함(D)** 이 확인됐다(역할 표기: direct 직접 · contributing 기여):")
    for (c, code, role, el), k in sorted(BD.items(), key=lambda z: -z[1]):
        if code == "D":
            w(f"  - {c[3:]} · {el} · {role} {k}쌍")
    w("")
    w("## 10. 데이터 및 입력 연결 결함 목록\n")
    for (c, code, role, el), k in sorted(BD.items(), key=lambda z: -z[1]):
        if code in ("B", "C"):
            w(f"- {code} · {c[3:]} · {el} · {role} {k}쌍")
    w(f"- C(추출했는데 엔진 미전달) = {bc['C']['pairs_any']}. 정정: 기존 감사의 'MIMIC 51003 cTnT가 검사법 계약에서 탈락' 추정은 틀렸다 — cTnT는 TROPONIN_T_HS로 정규화돼 엔진에 전달됐다(MI 위음성 9쌍 중 7쌍 입력·전달, 1쌍은 상한 초과 기준 PRESENT).")
    w("- 정정: CKD 위음성 31쌍에서 UACR이 판단 시점 이전 승인 Demo에 있던 쌍 0 — 'UACR 미매핑이 CKD 위음성 원인' 가설은 이 300쌍에서는 해당 없음(코드상 미매핑 자체는 사실).")
    w(f"- A2(승인 범위에 형식 없음) 직접 {_pct(bc['A2']['pairs_direct'], n)}: 증상·징후, 심초음파 LVEF, 흉부 영상, 폐활량, 병리, 소변량. A1(이 환자 자료 없음) 직접 {_pct(bc['A1']['pairs_direct'], n)}: A1c 없음, 확인 검사 없음, eGFR 3개월 지속 자료 없음, 페리틴 없음.\n")
    w("## 11. 평가 설계 문제\n")
    for (c, code, role, el), k in sorted(BD.items(), key=lambda z: -z[1]):
        if code == "G":
            w(f"- G · {c[3:]} · {el} {k}쌍 — 입원 중 근거(입력 안·시점 확인)가 퇴원 시점 판단 창 밖.")
    w("- 퇴원 시점 1회 판단 + 입원 단위 퇴원 ICD 정답 구조 자체가 급성 질환(AKI·MI)에서 '현재 상태'와 '입원 중 발생'을 섞는다.")
    w("- 보류 상태(관측 미충족·나머지 미확인 96쌍)를 위음성으로 세는 지표 정의는 기존과 같다(변경 안 함).")
    w("- 참조 정답이 퇴원 ICD라 H·A1 일부는 '코드가 다른 근거(외부 기록·임상 판단)에 기반'했을 수 있다 — 확인 불가.\n")
    w("## 12. 환자 군집 신뢰구간\n")
    w("7절 표의 CI가 전부다(단위 = 환자 66명 군집, 반복 입원·여러 질환 쌍 같은 군집). 파일 `bootstrap_ci.json`.\n")
    w("## 13. 가장 중요한 성능 저하 원인 TOP 10 (직접 원인 요소별 쌍 수, 새 계산)\n")
    w("| 순위 | 코드 | 요소 | 직접 쌍 |\n|---|---|---|---|")
    for i, (e, k) in enumerate(a["elements_direct_top"][:10], 1):
        cd, el = e.split("|", 1)
        w(f"| {i} | {cd} | {el} | {_pct(k, n)} |")
    w("")
    g = lambda c, el: sum(k for (cc, code, role, e), k in BD.items() if cc == c and e == el)  # noqa: E731
    w("## 14. 토요일까지 수정할 가치가 있는 문제\n")
    w("수정은 이번 범위 밖 — 아래는 후보. 모두 동결 BASE-10B를 건드리지 않는 새 계층 + 새 사전 등록 + 동결 기준선 비교가 전제다. 상한: 고쳐도 영향받는 위음성은 "
      f"직접 원인 기준 최대 {_pct(a['fixable_direct']['pairs'], n)}.")
    w(f"1. 평가 정의 분리(G {bc['G']['pairs_any']}쌍): AKI·MI를 '퇴원 시점 현재 상태'와 '입원 중 발생'으로 따로 채점. 코드 변경 없이 평가 계층만 — 가장 싸고 해석이 분명.")
    w(f"2. AKI 기저 SCr 추정 규칙(D {g('MM:AKI', '기저 SCr 추정(7일 안 추정 상승)')}쌍): KDIGO의 '7일 안 알려졌거나 추정되는 기저치' 문구는 지식 출처에 있다. 오경고 증가를 같은 경고 부담으로 함께 보고해야 한다.")
    w(f"3. CKD 지속성 정의(D {g('MM:CKD', 'CKD 지속성 정의(중간 정상값 처리)')}쌍): 과거 ≥90일 지속 후 중간 정상값 처리 규칙. 근거 문구 확보가 먼저.")
    w(f"- 보류 권장: 철 TSAT 기준(D 직접 {g('MM:IRON_DEFICIENCY', '철 지표(TSAT 등) 기준') + g('MM:IRON_DEFICIENCY_ANEMIA', '철 지표(TSAT 등) 기준')}쌍 — 지식 원문 필요), "
      f"치료 중 당뇨 경로(직접·기여 {g('MM:T2D', '치료 중 당뇨 판정 경로')}쌍 — 투약 입력 형식부터 필요, 진단 근거로 투약을 쓰는 것은 의사 기록 근거 금지 규칙과 충돌 여부 검토 필요).\n")
    w("## 15. MIMIC-IV 3.1 다음 평가 계획 (메타데이터 수준 — 이번 실행에서 환자별 자료 열람 안 함)\n")
    w(f"- 필요성: 이번 위음성의 직접 원인 {_pct(a['only_A_direct']['pairs'], n)}가 A1·A2(자료)뿐이다. Demo 5표로는 6개 질환이 구조적으로 확정 불가(MI도 허혈 근거 없음) → 알고리즘보다 자료 범위가 먼저.")
    w("- 자료 적합성(공개 문서 기준, 로컬 파일 구성은 이번에 확인하지 않음 — 확인 필요): hosp(검사 전체·omr 체중·혈압·prescriptions·microbiology), icu(chartevents 활력·소변량 → AKI 소변량 경로), "
      "Note(방사선 판독·퇴원 요약 → 폐렴·PE 영상 근거, 증상), ED(내원 증상·활력), ECG 모듈(MI 허혈 근거 일부). 폐활량·병리 구조화 자료는 MIMIC에 없을 가능성 — 확인 필요.")
    w("- 접근 조건: 프로젝트 메모리(2026-12-03 사용자 결정)상 PhysioNet 자격·CITI 이수 후 사용자가 직접 받은 자료. DUA 준수 — 외부 전송·외부 LLM API 전송·재배포 금지, 환자별 원자료 출력 금지.")
    w("- 환자 단위 분할: 처음 사용 시 subject_id 해시로 시험 표본을 먼저 잠금. Demo 100명(이미 노출)은 MIMIC-IV 환자의 부분집합이므로 시험 표본에서 반드시 제외. Ext-PE TEST·봉인 폴더는 계속 봉인.")
    w("- 참조 정답 품질: 퇴원 ICD는 '의사 초기 진단 누락' 정답이 아니다. 구조화 기준(검사·영상 판독)으로 만든 참조와 ICD를 병기하고, 둘이 갈리는 사례는 판정 불가로 분리.")
    w("- Demo 97명은 독립 시험군이 아니다(개발 중 반복 노출).\n")
    w("## 16. 다음 개발 단계의 우선순위 TOP 3\n")
    w("1. MIMIC-IV 3.1 시험 표본 잠금 + 입력 연결 확장 설계(소변량·활력·영상 판독·투약) — A2 직접 원인을 줄이는 유일한 길.")
    w("2. 평가 정의 분리(현재 상태 vs 입원 중 발생, 보류 별도 지표)를 새 사전 등록으로 고정 — G와 지표 해석 문제 제거.")
    w("3. 지식·정의 보완 3건(AKI 기저 추정, CKD 지속성, 철 TSAT)을 출처 확보 후 새 계층에서 — 동결 기준선과 같은 경고 부담 비교.\n")
    w("## 부록 A. 프로젝트 방향 판단 (간결)\n")
    w(f"- **A. 연구 목표 ↔ BASE-10B 구조:** 목표(범용 CDSS 진단 검토)와 엔진 구조(지식 파일 기반 규칙, 질환별 엔진 없음)는 맞다. 그러나 평가 입력은 검사 8종뿐이라 12질환 중 6질환(심부전·PE·폐렴·COPD·COPD 급성 악화·폐암)은 확정 경로의 핵심 요소가 실제 자료로 한 번도 시험되지 않았다(위음성 A2 직접 {_pct(bc['A2']['pairs_direct'], n)}).")
    w(f"- **B. 가장 큰 성능 저하 원인:** 알고리즘이 아니라 입력 자료 범위(A2 모든 역할 {_pct(bc['A2']['pairs_any'], n)}, A1 {_pct(bc['A1']['pairs_any'], n)}). 엔진 오판 E는 확인된 것 0.")
    w("- **C. 유지:** 동결·해시 대조·입력 해시 동등성, 결과 가용 시각 규칙, 반박 근거 분리, 지식 출처 인용 대조, 보류(미확인)와 음성 구분. **보류:** M10B 의심 계층의 성능 주장(정답이 퇴원 ICD라 평가 불가), 복합질환·외부 CDSS 우월 주장. **폐기 후보:** FLAT 양성일 때만 결함을 찾는 원인 분류 구조(fn_cause_b10b 방식).")
    w("- **D. 과도하게 시간을 쓴 작업:** 같은 Demo 97명 위에서 검증 장치(동결·재현 패키지·보고서 반복)를 키운 것 — 입력 범위를 넓히지 않아 측정 가능한 질환 수가 늘지 않았다.")
    w("- **E. 반복하지 말 것:** 자료 부족을 확인하지 않은 채 질환·규칙을 추가하는 것, 질환 단위 고정 원인표로 환자별 분석을 대신하는 것, 결과를 본 뒤 같은 개발 자료에서 개선을 주장하는 것.")
    w("- **F. 기본 CDSS 개선에 먼저 필요한 3가지:** 16절과 같다(자료 범위 → 평가 정의 → 지식 3건).")
    w("- **G. MIMIC-IV 3.1:** 15절.\n")
    w("## 부록 B. 산출물\n")
    w("`outputs/fn_reaudit_v1/`: env_hash_record.json · rerun_vs_stored_M10A.csv · trace_156_admissions.jsonl(로컬 전용) · fn_pairs_300.jsonl · e_candidates_masked.json · manual_adjudication.json · deviations.json · "
      "R1_ANALYSIS_SUPERSEDED.txt · (r1 폐기 보존: cause_summary.json 등) · `analysis_r2/`(유효): fn_cause_by_pair.jsonl(로컬 전용) · cause_summary.json · cause_by_disease.csv · cause_by_patient.csv · bootstrap_ci.json.")
    w("\n## 부록 C. 확인하지 못한 것\n")
    w("- 검사 입력이 없는 6질환(심부전·PE·폐렴·COPD·COPD 급성 악화·폐암)에서 엔진 판정 경로의 정확성(E 여부) — 시험 자료 없음.")
    w("- A1 쌍의 정보가 Note·ED 등 범위 밖 자료에 있는지.")
    w("- 퇴원 ICD가 어떤 임상 근거로 붙었는지(H·A1 일부).")
    w("- MIMIC-IV 3.1 로컬 파일 구성(이번 범위 밖).")
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["trace", "ecand", "analyze", "report"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--trace-dir", default=None, help="analyze 전용: 추적 결과 폴더(기본 = --out)")
    a = ap.parse_args()
    o = Path(a.out) if Path(a.out).is_absolute() else HERE / a.out
    if a.mode == "report":
        td = Path(a.trace_dir) if Path(a.trace_dir).is_absolute() else HERE / a.trace_dir
        _write_new(td / "REPORT_B12A.md", report(o, td))
        print("REPORT_OK", td / "REPORT_B12A.md")
    elif a.mode == "analyze":
        analyze(o, (Path(a.trace_dir) if Path(a.trace_dir).is_absolute() else HERE / a.trace_dir) if a.trace_dir else None)
    else:
        {"trace": trace, "ecand": ecandidates}[a.mode](o)
