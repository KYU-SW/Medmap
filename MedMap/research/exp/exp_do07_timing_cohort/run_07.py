"""EXP-DO-07 단계 2: COPD DEV 178명 재분석(봉인 실행 전용). EXP-DO-06 run_06(CtxV6·pre_record·interp·classify6·shared_types)과 v5 조립을 import 만.

판단 시점(사례별): T0·T1(기존), T_ED(도착), T_30, T_60, T_PRECT(창 안 첫 'CT Scan' 영상 주문 −1초 — poe_detail 에 영상 세부 항목이 없어
  CTPA 를 다른 CT 와 구분 불가 → 첫 CT 주문 전은 CTPA 주문 전의 보수적 하한). 고정 시점이 첫 CT 주문 이후면 PRE_TEST=False 로 따로 센다.
조건: R0 = EXP-DO-06 R3(T0·T1) / R1 = 가용 시각 규칙 감사(파이프라인은 이미 storetime 기준 — charttime 기준이면 더 들어왔을 결과 수만 센다, 입력 불변)
  R2 = 새 판단 시점 / R3 = R2 + eGFR 계산(CKD-EPI 2021, lib_07) / R4 = 규칙 추가 없음 / R5 = R3.
B4·B5 대 B3 의미 일치는 EXP-DO-04-R1·06 에서 실데이터 확인(이번 반복 안 함).
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import json  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from collections import Counter, defaultdict  # noqa: E402
from datetime import timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "exp_do04_r1_step3"))
sys.path.insert(0, str(EXP / "exp_do06_utilization"))
sys.path.insert(0, str(HERE))
import run_06 as R6  # noqa: E402
import lib_07 as L  # noqa: E402

V5 = R6.V5
SEALED = Path.home() / "medmap_exp_do07_sealed"
LAB_CLASSES = ("DDIMER", "NTPROBNP", "TROPONIN", "CREATININE", "CRP", "SAO2")


def timepoints(case, first_ct):
    it, t1 = case.intime, case.t1
    tps = [("T0", min(it + timedelta(minutes=60), t1)), ("T1", t1), ("T_ED", it), ("T_30", min(it + timedelta(minutes=30), t1)),
           ("T_60", min(it + timedelta(minutes=60), t1))]
    if first_ct is not None:
        tps.append(("T_PRECT", first_ct - timedelta(seconds=1)))
    return tps


def egfr_events(extra, age, capped, sex):
    from md04.patient import Event
    out, why = [], Counter()
    for e in extra:
        if e.concept != "RAW:CREATININE" or e.status != "PRESENT":
            continue
        v, w = L.egfr_ckd_epi_2021(e.value, e.unit, age, sex, age_capped=capped)
        why[w.split(":")[0]] += 1
        if v is None:
            continue
        out.append(Event(f"{e.event_id}:egfr_ckdepi2021", e.patient_id, "RAW:EGFR", "PRESENT", kind="LAB", observed_at=e.observed_at, available_at=e.available_at,
                         value=round(v, 1), unit="mL/min/{1.73_m2}",
                         provenance=(("lab_concept", "EGFR"), ("parents", e.event_id), ("derived", "CKD-EPI 2021 creatinine (Inker NEJM 2021)"),
                                     ("steady_state", "NOT_ASSESSED"))))
    return out, why


def run(cases, cx, meta):
    from src import availability_v3 as AV
    kb, s = cx.K["K1"]
    bk, bs = cx.K["base"]
    o = defaultdict(Counter)
    for C in cases:
        c01, case3, extra, audit, scope = C["case01"], C["case3"], C["extra"], C["audit"], C["scope"]
        m = meta[c01.case_key]
        o["cohort"]["has_first_ct_order_in_window"] += m["first_ct"] is not None
        eg, why = egfr_events(extra, m["age"], m["capped"], m["sex"])
        o["egfr_compute_reason"].update(why)
        o["egfr_cohort"]["patients_with_computed_egfr_any_time_in_window"] += bool(eg)
        for tp, T in timepoints(c01, m["first_ct"]):
            pre_test = m["first_ct"] is None or T < m["first_ct"]
            o["pretest"][f"{tp}:{'BEFORE_FIRST_CT_ORDER' if m['first_ct'] is not None and T < m['first_ct'] else 'NO_CT_ORDER_IN_WINDOW' if m['first_ct'] is None else 'AFTER_FIRST_CT_ORDER'}"] += 1
            for lc in LAB_CLASSES:                                 # R1 가용 시각 감사: charttime ≤ T 인 결과 중 storetime ≤ T / > T / 없음
                st = Counter()
                for e in extra:
                    if e.kind == "LAB" and e.concept.startswith(f"RAW:{lc}") and e.observed_at is not None and e.observed_at <= T:
                        st["avail" if e.available_at is not None and e.available_at <= T else "pending" if e.available_at is not None else "no_storetime"] += 1
                o["avail_time"][f"{tp}:{lc}:{'charted_and_stored_by_T' if st['avail'] else 'charted_not_yet_stored' if st['pending'] else 'charted_no_storetime' if st['no_storetime'] else 'not_charted_by_T'}"] += 1
            egT = tuple(e for e in eg if e.available_at is not None and e.available_at <= T)
            for cond, add, unstruct in (("R2", (), False), ("R3", egT, False), ("R3b", egT, True)):
                ex = tuple(extra) + add
                if unstruct:
                    ex = tuple(reconcept_unstructured(e) for e in ex)
                pre = R6.pre_record(cx, case3, ex, T, "MAP-04A", False, R6.UNIT_ALIAS)
                rv = R6.interp(cx, pre)
                b = cx.EF.evaluate(kb, s, rv, "04B-B0")[0]
                for mod in ("copd", "pe", "ckd04a", "t2d04a"):
                    if mod in b.decisions:
                        o[f"{cond}_status"][f"{tp}:{mod}:{b.decisions[mod].status}"] += 1
                o[f"{cond}_review"][f"{tp}:review_actions:{sum(v == 'REVIEW' for v in (b.final_actions or {}).values())}"] += 1
                for it in ("EGFR", "DDIMER", "NTPROBNP", "TROPONIN", "HR", "RR", "CREATININE"):
                    r = R6.classify6(AV, it, audit, scope, rv, T, kb, b, c01.intime)
                    o[f"{cond}_avail"][f"{tp}:{it}:{r['status']}"] += 1
                if cond in ("R3", "R3b"):
                    b2 = cx.EF.evaluate(kb, s, R6.interp(cx, R6.pre_record(cx, case3, extra, T, "MAP-04A", False, R6.UNIT_ALIAS)), "04B-B0")[0]
                    o[f"R2_vs_{cond}"][f"{tp}:" + ",".join(R6.shared_types(b2, b, set(b.decisions), set(b.final_actions or {}) | set(b2.final_actions or {})))] += 1
                    o[f"{cond}_actions"].update(f"{tp}:{k}:{v}" for k, v in (b.final_actions or {}).items())
            st_ = {"PRIOR_VTE": "PRESENT" if any(r["concept"] == "HX_VTE" for r in case3.rows) else "UNKNOWN", "AGE_GT_65": m["age_gt_65"],
                   "HEMOPTYSIS": "PRESENT" if any(r["concept"] == "CC_HEMOPTYSIS" for r in case3.rows) else "UNKNOWN"}
            hr = next((float(r["value"]) for r in case3.rows if r["concept"] == "HR" and r.get("source") == "ED_TRIAGE_ASSUMED_AT_ARRIVAL" and r.get("value") not in (None, "")), None)
            o["scores"][f"{tp}:geneva:{L.geneva_range(st_, hr)[1]}"] += 1
            o["scores"][f"{tp}:wells:{L.wells_range(st_, hr)[1]}"] += 1
    return {k: dict(v) for k, v in o.items()}


def reconcept_unstructured(e):
    """사전 등록 변경 1(2026-11-28, R3 결과 확인 후 — 원인: 값·단위가 빈 기록 eGFR 이 해석 계층에서 '더 새로운 결과 대기'로 읽혀 계산 eGFR 을 UNCERTAIN 으로 만듦.
    합성 재현으로 확인). 구조화 값이 없는 기록 eGFR 은 대기 결과가 아니므로 보존 전용 개념으로 옮긴다(삭제 아님)."""
    from dataclasses import replace
    if e.concept == "RAW:EGFR" and e.value is None and not e.unit:
        prov = tuple((k, "EGFR_RECORDED_NO_STRUCTURED_VALUE" if k == "lab_concept" else v) for k, v in (e.provenance or ()))
        return replace(e, concept="RAW:EGFR_RECORDED_NO_STRUCTURED_VALUE",
                       provenance=prov + (("lab_concept_original", "EGFR"), ("reconcept", "PREREG_07 변경 1")))   # 해석 계층은 lab_concept 로 묶으므로 함께 바꾼다
    return e


def utc(t):
    """01A ts() 는 시간대 없는 시각을 돌려준다 — 01A 규칙대로 UTC 로 해석(StructCase 시각은 UTC 필수). 2026-11-28 1차 실행 TypeError 수정."""
    from datetime import timezone
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def load_meta(struct, ids, P01):
    subj = {v[0] for v in ids.values()}
    pat = {r["subject_id"]: r for r in P01._gz(P01.H / "patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"]) if r["subject_id"] in subj}
    cts = defaultdict(list)
    for r in P01._gz(P01.H / "poe.csv.gz", ["subject_id", "ordertime", "order_type", "order_subtype", "transaction_type"]):
        if r["subject_id"] in subj and (r["order_type"] or "").lower() == "radiology" and r["order_subtype"] == "CT Scan" and r["transaction_type"] == "New":
            t = P01.ts(r["ordertime"])
            if t is not None:
                cts[r["subject_id"]].append(utc(t))
    meta = {}
    for c in struct:
        s = ids[c.case_key][0]
        p = pat.get(s, {})
        try:
            aa, ay = int(p.get("anchor_age")), int(p.get("anchor_year"))
            age, capped = aa + (c.intime.year - ay), aa >= 91
        except (TypeError, ValueError):
            age, capped = None, False
        first = min((t for t in cts.get(s, []) if c.intime <= t <= c.t1), default=None)
        meta[c.case_key] = {"age": age, "capped": capped, "sex": (p.get("gender") or "").strip().upper() or None, "first_ct": first,
                            "age_gt_65": "UNKNOWN" if age is None else ("PRESENT" if age > 65 else "ABSENT")}
    return meta


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args()
    if _GUARD_AT_START is None:
        os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    import governance_07 as G7
    SEALED.mkdir(mode=0o700, exist_ok=True)
    try:
        G7.G.gate_v5(a.real, a.i_have_approval, SEALED, approval=G7.G.APPROVAL, isolated_output=G7.G.isolated_output_ok(SEALED))
        cx = R6.CtxV6()
        import run_dev_pilot as P01
        from src import loader_real as LR, loader_real_v3 as LR3
        struct, chk, ids = LR.load_cohort_with_ids(lambda _m: None)
        if not chk["matches_01a_reported_counts"]:
            raise V5.V1.Refused("COHORT_MISMATCH")
        meta = load_meta(struct, ids, P01)
        tabs = LR3.load_tables({v[0] for v in ids.values()}, {v[1] for v in ids.values()}, P01.H, P01.ED)
        cases = [V5.assemble(c, LR.per_patient(tabs, ids[c.case_key][0]), ids[c.case_key][0], ids[c.case_key][1]) for c in struct]
        del tabs, ids
        res = run(cases, cx, meta)
        res["n_cases"] = len(cases)
        d = SEALED / a.real
        d.mkdir(mode=0o700)
        fd = os.open(d / "run07_sealed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
    except G7.G.Refused as e:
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
