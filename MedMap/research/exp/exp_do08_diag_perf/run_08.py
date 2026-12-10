"""EXP-DO-08 봉인 실행기. 관문(governance_08) 통과 전 데이터 접근 없음. 표준 출력은 SEALED_WRITTEN / REFUSED:<코드> / FAILED:<예외 종류> 한 줄만.

흐름: cohort_08.real_cohort → 사례별 StructCase(라벨 무관 무작위 키) + v5 assemble(v3 추출·병합, 무수정) → 시점별(T_ED·T_30·T_60·T_PRECT·T_REPORT)
  R3b 기록 → CDSS(B1·B2·B3·B6·B7)·F6 + 특징(F0~F5) → analysis_08.analyze → 봉인 집계(run08_sealed.json) + 봉인 환자 단위(run08_patient_sealed.json).
참조 라벨은 사례 기록의 status 로만 분석 층에 전달되고 특징·CDSS 입력에 들어가지 않는다(features_08 FORBIDDEN_META, StructCase FORBIDDEN_KEYS).
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import hashlib  # noqa: E402
import json  # noqa: E402
import resource  # noqa: E402
import secrets  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from collections import Counter  # noqa: E402
from datetime import timezone  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cdss_08 as CD  # noqa: E402,F401  (경로 설정 포함)
import cohort_08 as CO  # noqa: E402
import features_08 as FE  # noqa: E402

SEALED = Path.home() / "medmap_exp_do08_sealed"
TPS = ("T_ED", "T_30", "T_60", "T_PRECT", "T_REPORT")
UTC = timezone.utc


def u(t):
    return None if t is None else (t if t.tzinfo else t.replace(tzinfo=UTC))


def struct_case(key, c, rows, P01):
    from r1.copd_mapping import DiagnosisRecord
    from r1.structural import StructCase
    drs = []
    for j, (dt, src, cs) in enumerate(c["hx_codes"]):
        if dt is None or not (dt < c["intime"]):
            continue
        for code, ver in cs:
            if P01.is_copd(code, ver):
                drs.append(DiagnosisRecord(patient_key=key, source_record_key=f"{key}:prior_{src}_{j}:{code}", event_key=f"{key}:prior_{src}_{j}",
                                           code_system="ICD10CM" if ver == "10" else "ICD9CM" if ver == "9" else f"ICD?{ver}", original_code=code,
                                           available_at=u(dt), source_type={"adm": "HOSP_DIAGNOSES_ICD(available=dischtime)", "ed": "ED_DIAGNOSIS(available=ed outtime)"}[src],
                                           encounter_key=f"prior_{src}_{j}", source_version="MIMIC-IV 3.1 diagnoses_icd / MIMIC-IV-ED 2.2 diagnosis"))
    return StructCase(key, u(c["intime"]), u(c["t1"]), tuple({**r, "case_key": key} for r in rows), tuple(drs))


def case_record(cx, fkb, C, c, key, tiebreak):
    """한 사례 → 분석 기록(봉인). 반환 dict(사례 상태는 분석 층에만)."""
    import lib_07 as L
    import run_07 as R7
    meta = {"age": c["age"], "capped": c["capped"], "sex": c["sex"], "chronic": c["chronic"], "n_prior": c["n_prior"]}
    eg, _why = R7.egfr_events(C["extra"], c["age"], c["capped"], c["sex"])
    case3 = C["case3"]
    st_ = {"PRIOR_VTE": "PRESENT" if any(r["concept"] == "HX_VTE" for r in case3.rows) else "UNKNOWN",
           "AGE_GT_65": "UNKNOWN" if c["age"] is None else ("PRESENT" if c["age"] > 65 else "ABSENT"),
           "HEMOPTYSIS": "PRESENT" if any(r["concept"] == "CC_HEMOPTYSIS" for r in case3.rows) else "UNKNOWN"}
    hr = next((float(r["value"]) for r in case3.rows if r["concept"] == "HR" and r.get("source") == "ED_TRIAGE_ASSUMED_AT_ARRIVAL" and r.get("value") not in (None, "")), None)
    rec = {"key": key, "status": c["status"], "chronic": c["chronic"], "groups": CO.groups_of(c["chronic"]), "tiebreak": tiebreak, "tp": {},
           "issues": sorted({i for v in C["audit"].values() for i in v["issues"]})}
    t1, fct, out = u(c["t1"]), u(c.get("first_ct")), u(c["outtime"])
    for tp in TPS:
        T = CO.timepoint_time(tp, u(c["intime"]), t1, fct)
        st = CO.tp_status(T, t1, fct, out)
        if T is None:
            rec["tp"][tp] = None
            continue
        if not st["included"]:
            rec["tp"][tp] = {"st": st}
            continue
        egT = tuple(e for e in eg if e.available_at is not None and e.available_at <= T)
        rv = CD.record_at(cx, C, T, egT)
        ev = CD.evaluate_at(cx, rv, fkb, meta_hr=hr, st_scores=st_)
        x = FE.features_at(case3, C["extra"], meta, T, egfr_fn=L.egfr_ckd_epi_2021)
        rec["tp"][tp] = {"st": st, "x": x, "f6": ev["f6"], "score": ev["score"], "status": ev["status"], "obs": ev["obs"], "clin": ev["scores_clin"]}
    return rec


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args()
    if _GUARD_AT_START is None:
        os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    import governance_08 as G8
    SEALED.mkdir(mode=0o700, exist_ok=True)
    try:
        G8.G.gate_v5(a.real, a.i_have_approval, SEALED, approval=G8.G.APPROVAL, isolated_output=G8.G.isolated_output_ok(SEALED))
        import analysis_08 as AN
        import run_06 as R6
        V5 = R6.V5
        cx = R6.CtxV6()
        fkb = CD.adi_kb(cx.K["K1"][0])
        import run_dev_pilot as P01
        cases, flow, tabs, d_lab, item2c = CO.real_cohort()
        salt = secrets.token_hex(16)                              # 실행별 무작위 키·동점 순서(라벨 무관, 대응표 미저장)
        order = sorted(range(len(cases)), key=lambda i: hashlib.sha256(f"{salt}|{i}".encode()).hexdigest())
        recs = []
        stat = Counter()
        for n, i in enumerate(order):
            c = cases[i]
            key = f"d8c_{n + 1:05d}"
            tp_ = {"d_labitems": d_lab, **{t: tabs.get(c["subject"], {}).get(t, []) for t in ("labevents", "admissions", "diagnoses_icd", "edstays", "triage", "vitalsign")}}
            rows = CO.rows_01a_style(c, tp_, item2c, P01)
            sc = struct_case(key, c, rows, P01)
            C = V5.assemble(sc, tp_, c["subject"], c["stay"])
            tb = int(hashlib.sha256(f"{salt}|tb|{key}".encode()).hexdigest()[:12], 16)
            recs.append(case_record(cx, fkb, C, c, key, tb))
            stat["assembled"] += 1
            cases[i] = None
            tabs.pop(c["subject"], None)
        del tabs, cases
        res = AN.analyze(recs)
        res["cohort_flow_loader"] = flow
        res["runtime"] = {"max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, **stat}
        d = SEALED / a.real
        d.mkdir(mode=0o700)
        pl = res.pop("_patient_level_sealed")
        for name, obj in (("run08_sealed.json", res), ("run08_patient_sealed.json", pl)):
            fd = os.open(d / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
    except G8.G.Refused as e:
        print(f"REFUSED:{str(e)[:300]}")
        return 2
    except Exception as e:  # noqa: BLE001
        fd = os.open(SEALED / f"_errors_{a.real}.txt", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
