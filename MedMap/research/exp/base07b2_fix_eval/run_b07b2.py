"""BASE-07B-2 실데이터 재검증 실행기 — BASE-07A 표본(2,000명·추가 정보 150명)을 같은 규칙으로 다시 뽑아 수정 전(C)·후(D) 비교. 출력은 봉인 폴더로만.

표본 재현: run_b07a.load 와 같은 코호트 규칙(Ext-PE TEST·RENAL07 보류 제외, 성인 첫 ED 방문) → f_key 정렬 → 상위 SUPERSET(8,000) 중 ED24 크레아티닌 있는 앞 2,000명(그중 앞 150명).
차이: 검사 원자료를 표본 후보(8,000명)만 메모리에 담음 · 진단 코드 표(diagnoses_icd)는 읽지 않음(이번 비교에 불필요) · 가용성 v3 코호트 집계 안 함.
환자별 계산(sealed): C = BASE-07A medmap_eval 그대로 · D = ckd_status_b07b · A/A′ CKD · AKI 원인 v1/v2 · 보고 eGFR 기록 분류 · G 소견 근거 분해 · 근거 추적 검사 ·
안전성 평가 가능 여부 · (150명) 추가 정보 후보 수정 전후.
사용: python -I run_b07b2.py --real RUN_ID --i-have-approval  (관문 = governance_b07b2, 사용자 승인 파일 필요)"""
from __future__ import annotations

import csv
import json
import os
import random
import subprocess
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b07b2paths as BP  # noqa: E402

SEALED = BP.SEALED
N_F, N_H, SUPERSET = 2000, 150, 8000
SAFETY_FACTS = ("on_metformin", "iodinated_contrast_planned", "iodinated_contrast_planned_iv", "iodinated_contrast_administered", "gadolinium_contrast_planned",
                "nephrotoxic_drug_exposure")    # base03 adapter_renal.FLAG_LITERALS 의 안전성 입력 — labevents 에는 이 정보 원천 없음


def load_sample(P01, log=lambda *_: None):
    import avail_core_b05 as AV
    import run_b07a as RA
    LRc = AV.V2.LR.catalog()
    items = sorted(LRc["mimic_itemids"])
    excl = set()
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        i = next(rd).index("subject_id")
        for row in rd:
            if not P01.is_dev(row[i]):
                excl.add(row[i])                   # TEST: subject_id 만 제외 집합 — 다른 열·개수 공개 안 함
    first = {}
    for r in P01._ed("edstays", ["subject_id", "stay_id", "hadm_id", "intime", "outtime"]):
        s = r["subject_id"]
        if s in excl or RA.holdout(s):
            continue
        t = RA._utc(P01.ts(r["intime"]))
        if t is None:
            continue
        key = (t, int(r["stay_id"] or 0))
        if s not in first or key < first[s][0]:
            first[s] = (key, r["hadm_id"] or None, RA._utc(P01.ts(r["outtime"])))
    pat = {r["subject_id"]: r for r in P01._gz(P01.H / "patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"]) if r["subject_id"] in first}
    cohort = {}
    for s, ((arr, _sid), h, out) in first.items():
        p = pat.get(s, {})
        try:
            aa, ay = int(p.get("anchor_age")), int(p.get("anchor_year"))
        except (TypeError, ValueError):
            continue
        age = aa + (arr.year - ay)
        if age < 18:
            continue
        cohort[s] = {"arrival": arr, "hadm": h, "ed_out": out, "demo": {"age": age, "capped": aa >= 91, "sex": (p.get("gender") or "").strip().upper() or None}}
    order = sorted(cohort, key=RA.f_key)
    sup = set(order[:SUPERSET])
    adm = {}
    for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"]):
        if r["subject_id"] in sup:
            adm[r["hadm_id"]] = RA._utc(P01.ts(r["dischtime"]))
    for s in sup:
        d = cohort[s]
        d["end"] = adm.get(d["hadm"]) or d["ed_out"]
    fluid = {r["itemid"]: r["fluid"] for r in P01._gz(P01.H / "d_labitems.csv.gz", ["itemid", "fluid"]) if r["itemid"] in items}
    log("meta")
    raw = defaultdict(list)
    cmd = f"zcat {P01.H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{','.join(items)}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    for r in csv.DictReader(proc.stdout):
        s = r.get("subject_id")
        if s not in sup or None in r or r.get("itemid") not in fluid:
            continue
        d = cohort[s]
        ct, st = RA._utc(P01.ts(r["charttime"])), RA._utc(P01.ts(r["storetime"]))
        if ct is None:
            continue
        concept = LRc["mimic_itemids"][r["itemid"]]["concept"]
        lb = RA.RENAL_TEXT_LOOKBACK if concept in RA.RENAL_CONCEPTS else RA.OTHER_LOOKBACK
        if not (d["arrival"] - lb <= ct <= d["arrival"] + RA.HORIZON):
            continue
        raw[s].append({"itemid": r["itemid"], "charttime": ct, "storetime": st, "value": r["value"], "valuenum": r["valuenum"], "valueuom": r["valueuom"] or None,
                       "ref_range_lower": r["ref_range_lower"], "ref_range_upper": r["ref_range_upper"], "fluid": fluid[r["itemid"]]})
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("LABEVENTS_STREAM_INCOMPLETE")
    log("labs")
    return cohort, raw, order


class CachingRN:
    """runner_b06 감싸기 — BASE-07A medmap_eval 을 그대로 부르면서 같은 실행의 (v, r) 를 D 계산에 재사용(두 번 실행하지 않음)."""
    def __init__(self, RN):
        self.RN, self.last = RN, None

    def run_case(self, case, T):
        self.last = self.RN.run_case(case, T)
        return self.last


def egfr_records(rows, T, cat):
    """보고 eGFR 원 행(T 이전 채취) → avail 상태. 같은 시각 크레아티닌 동반 여부."""
    import avail_core_b05 as AV
    ids = cat["mimic_itemids"]
    scr_t = {r["charttime"] for r in rows if ids.get(r["itemid"], {}).get("concept") == "CREATININE"}
    out = []
    for r in rows:
        if ids.get(r["itemid"], {}).get("concept") != "EGFR" or r["charttime"] > T:
            continue
        v = AV.lab_view(r)
        out.append({"status": v["status"] if v else "VIEW_NONE", "D": bool(v and v["D"]), "unit_std": v.get("unit_std") if v else None,
                    "value": (r.get("value") or "").strip(), "with_scr_same_time": r["charttime"] in scr_t})
    return out


def finding_checks(v, r, T):
    """G 소견 근거 분해 + 근거 추적 검사(사건 존재·판단 시점 이전 관측·개념 일치)."""
    ev = {e.event_id: e for e in r["_record"].events}
    g = defaultdict(int)
    bad = defaultdict(int)
    n = 0
    for b in v["reviews"]:
        for x in b["findings"]:
            n += 1
            e = ev.get(x["event_id"])
            if e is None:
                bad["DANGLING"] += 1
            else:
                if e.concept != x["concept"]:
                    bad["CONCEPT_MISMATCH"] += 1
                if e.observed_at is not None and e.observed_at > T:
                    bad["OBSERVED_AFTER_T"] += 1
            if x["category"] == "G":
                g[f"{x['concept']}|{x['contract_status']}"] += 1
    return {"n_findings": n, "trace_problems": dict(bad), "G_by_concept_status": dict(g)}


def safety_eval(v, r):
    rec = r["_record"]
    flags = {f: rec.fact(f).value for f in SAFETY_FACTS}
    evaluable = any(val in ("TRUE", "FALSE") for val in flags.values())      # 하나라도 알려져야 '안전성 평가 가능' — 모두 UNKNOWN 이면 '평가 불가'(문제 없음 아님)
    return {"safety_items": len(v["safety"]["items"]), "safety_inputs_known": evaluable, "flag_values": flags}


def compute_subject(s, d, raw_rows, k, cat, RN, IS):
    import baselines_b07b as BL2
    import cause_b07b as CA
    import ckd_status_b07b as CK
    import subject_b07a as SB
    import uo_select_fix_b07b as UF
    T = d["arrival"] + timedelta(hours=24)
    scr = SB.scr_series(raw_rows)
    uacr = SB.uacr_series(raw_rows)
    feat = SB.features(scr, T, d["arrival"])
    feat["umol_present"] = any((x.get("valueuom") or "").strip() in SB.UMOL for x in raw_rows if x["itemid"] in SB.SCR_ITEMS)
    base = SB.baselines(scr, uacr, d["arrival"], d["ed_out"], T, d["demo"])
    out = {"A_AKI": base["A_AKI"]["status"], "A_CKD": base["A_CKD"]["status"]}
    out["A2_CKD"] = BL2.simple_kdigo_ckd_v2([x for x in scr if x[2] is not None], uacr, T, d["demo"])
    case = SB.case_from_rows(raw_rows, d["demo"], T, cat)
    cr = CachingRN(RN)
    out["C"] = SB.medmap_eval(case, T, cr)
    if "error" not in out["C"] and cr.last and cr.last[1] is not None:
        v, r = cr.last
        out["D_CKD"] = CK.assess(r["assessment"])
        out["findings"] = finding_checks(v, r, T)
        out["safety"] = safety_eval(v, r)
    rows_scr = [(x["charttime"], x["storetime"], SB._f(x.get("valuenum")), x.get("valueuom")) for x in raw_rows if x["itemid"] in SB.SCR_ITEMS]
    eg = egfr_records(raw_rows, T, cat)
    out["egfr_records"] = eg
    f2 = CA.features_v2(rows_scr, T, d["arrival"], d["demo"], [(T, None, x["value"], None) for x in eg])          # 보고 eGFR 은 T 이전 채취분만(egfr_records)
    out["cause_v1_AKI"] = SB.cause(None, out["C"].get("F_AKI", "ERROR") if "error" not in out["C"] else "ERROR", feat)
    out["cause_v2_AKI"] = CA.cause_v2(f2, outcome="AKI", other_status="ERROR" if "error" in out["C"] else None)
    out["cause_v2_CKD"] = CA.cause_v2(f2, outcome="CKD", other_status="ERROR" if "error" in out["C"] else None)
    if k < N_H:
        T2 = max(min(d["end"] or (d["arrival"] + timedelta(hours=72)), d["arrival"] + timedelta(hours=72)), T)
        case2 = SB.case_from_rows(raw_rows, d["demo"], T2, cat, wd_time=T)
        out["H_C"] = SB.info_eval(case2, T, T2, IS, RN)
        try:
            v1, r1 = RN.run_case(SB.case_from_rows(raw_rows, d["demo"], T, cat), T)
            c0 = IS.candidates(v1, r1)
            c1 = UF.apply(c0, v1, setting_has_uo_source=False)
            out["H_cands"] = {"before_n": len(c0), "after_n": len(c1), "uo_before": "URINE_OUTPUT" in c0, "uo_after": "URINE_OUTPUT" in c1,
                              "uo_diag_needs_before": sum(1 for n in (c0.get("URINE_OUTPUT") or {}).get("needs", []) if n["purpose"] == "DIAGNOSIS"),
                              "uo_diag_needs_after": sum(1 for n in (c1.get("URINE_OUTPUT") or {}).get("needs", []) if n["purpose"] == "DIAGNOSIS")}
        except Exception as e:  # noqa: BLE001
            out["H_cands"] = {"error": type(e).__name__}
    return out


def compute(cohort, raw, order, log=lambda *_: None):
    import info_select_b06 as IS
    import labresult_b04 as LR
    import runner_b06 as RN
    import subject_b07a as SB
    cat = LR.catalog()
    sample = []
    for s in order[:SUPERSET]:
        if s not in raw:
            continue
        d = cohort[s]
        if SB.features(SB.scr_series(raw[s]), d["arrival"] + timedelta(hours=24), d["arrival"])["scr_in_ed24"]:
            sample.append(s)
        if len(sample) >= N_F:
            break
    res = {}
    for k, s in enumerate(sample):
        try:
            res[s] = compute_subject(s, cohort[s], raw[s], k, cat, RN, IS)
        except Exception as e:  # noqa: BLE001
            res[s] = {"subject_error": type(e).__name__}
        if k % 100 == 0:
            log(f"F {k}")
    return {"n_sample_F": len(sample), "n_sample_H": min(N_H, len(sample)), "_patient_level_sealed": res, "sample_ids_sealed": sample}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) != 3 or a[0] != "--real" or a[2] != "--i-have-approval":
        print("REFUSED:USAGE")
        return 2
    run = a[1]
    import governance_b07b2 as GB
    try:
        GB.G.gate_v5(run, True, SEALED, approval=GB.G.APPROVAL, isolated_output=True)
    except GB.G.Refused as e:
        print(f"REFUSED:{str(e)[:120]}")
        return 2
    if not GB.G.isolated_output_ok(SEALED):
        print("REFUSED:OUTPUT_NOT_ISOLATED")
        return 2
    os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    try:
        import run_dev_pilot as P01
        random.seed(20261130)
        log = lambda m: (SEALED / f"_progress_{run}.txt").open("a").write(m + "\n")   # noqa: E731
        cohort, raw, order = load_sample(P01, log)
        out = compute(cohort, raw, order, log)
        dd = SEALED / run
        dd.mkdir(parents=True, exist_ok=False)
        os.chmod(dd, 0o700)
        (dd / "b07b2_sealed.json").write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
