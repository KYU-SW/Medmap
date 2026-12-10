"""BASE-07A 봉인 실행기. 사용자 승인 파일(governance/USER_APPROVAL_BASE-07A.json — 사용자가 직접 생성) + 관문 통과 없이는 자료에 접근하지 않는다.
출력: ~/medmap_base07a_sealed/<RUN>/b07a_sealed.json(환자 단위 결과 포함 — 봉인 안에서만), 표준출력 한 줄(SEALED_WRITTEN | FAILED:유형 | REFUSED:사유).
읽는 원천(사전 등록 §2): Ext-PE subject_id 열(TEST 제외 판정만) · ED edstays(subject_id·stay_id·hadm_id·intime·outtime) · hosp patients(gender·anchor_age·anchor_year)
· admissions(hadm_id·subject_id·dischtime) · diagnoses_icd(subject_id·hadm_id·icd_code·icd_version — 투석 코드·탐색용 AKI 코드) · d_labitems(itemid·fluid)
· labevents(카탈로그 itemid 만: subject_id·itemid·charttime·storetime·value·valuenum·valueuom·ref_range_lower·ref_range_upper).
사용: python -I run_b07a.py --real RUN_ID --i-have-approval"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b07apaths  # noqa: E402,F401

SEALED = Path.home() / "medmap_base07a_sealed"
UTC = timezone.utc
N_F, N_H, SUPERSET = 2000, 150, 8000
RENAL_TEXT_LOOKBACK = timedelta(days=730)
OTHER_LOOKBACK = timedelta(days=7)
HORIZON = timedelta(hours=72)
RENAL_CONCEPTS = ("CREATININE", "EGFR", "UACR")
AKI_CODES = lambda c, v: (v == "10" and c.startswith("N17")) or (v == "9" and c.startswith("584"))   # noqa: E731 — 탐색용(정답 아님)


def holdout(sid):
    return hashlib.sha256(("RENAL07|" + sid).encode()).hexdigest()[0] in "cdef"


def f_key(sid):
    return hashlib.sha256(("B07A-F|" + sid).encode()).hexdigest()


def _utc(d):
    return d.replace(tzinfo=UTC) if d is not None and d.tzinfo is None else d


def load(P01, log=lambda *_: None):
    import avail_core_b05 as AV
    LRc = AV.V2.LR.catalog()
    items = sorted(LRc["mimic_itemids"])
    flow = Counter()
    excl = set()
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        i = next(rd).index("subject_id")
        for row in rd:
            s = row[i]
            if not P01.is_dev(s):
                excl.add(s)                       # TEST: subject_id 만 제외 집합에 — 다른 열 참조·개수 공개 안 함
    first = {}
    for r in P01._ed("edstays", ["subject_id", "stay_id", "hadm_id", "intime", "outtime"]):
        s = r["subject_id"]
        if s in excl or holdout(s):
            continue
        t = _utc(P01.ts(r["intime"]))
        if t is None:
            continue
        key = (t, int(r["stay_id"] or 0))
        if s not in first or key < first[s][0]:
            first[s] = (key, r["hadm_id"] or None, _utc(P01.ts(r["outtime"])))
    flow["COHORT:first_ed_visit_after_exclusions:ALL:N"] = len(first)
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
    flow["COHORT:adults:ALL:N"] = len(cohort)
    adm = {}
    for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"]):
        if r["subject_id"] in cohort:
            adm[r["hadm_id"]] = (r["subject_id"], _utc(P01.ts(r["dischtime"])))
    krt, aki_code = defaultdict(list), set()
    import avail_core_b04 as A2
    for r in P01._gz(P01.H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        s = r["subject_id"]
        if s not in cohort or r["hadm_id"] not in adm:
            continue
        c, v = P01.norm(r["icd_code"]), r["icd_version"].strip()
        if (c, v) in A2.KRT_CODES:
            krt[s].append(adm[r["hadm_id"]][1])
        if r["hadm_id"] == cohort[s]["hadm"] and AKI_CODES(c, v):
            aki_code.add(s)
    for s, d in cohort.items():
        d["end"] = (adm[d["hadm"]][1] if d["hadm"] in adm and adm[d["hadm"]][1] else d["ed_out"])
        d["krt_before"] = any(t is not None and t <= d["arrival"] for t in krt.get(s, []))
        d["aki_code_index_hadm"] = s in aki_code
    order = sorted(cohort, key=f_key)
    superset = set(order[:SUPERSET])
    fluid = {r["itemid"]: r["fluid"] for r in P01._gz(P01.H / "d_labitems.csv.gz", ["itemid", "fluid"]) if r["itemid"] in items}
    log("meta")
    views, scr_rows, raw = defaultdict(list), defaultdict(list), defaultdict(list)
    cmd = f"zcat {P01.H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{','.join(items)}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    bad = 0
    for r in csv.DictReader(proc.stdout):
        s = r.get("subject_id")
        if None in r or r.get("itemid") not in fluid:
            bad += 1
            continue
        d = cohort.get(s)
        if d is None:
            continue
        ct, st = _utc(P01.ts(r["charttime"])), _utc(P01.ts(r["storetime"]))
        if ct is None:
            continue
        concept = LRc["mimic_itemids"][r["itemid"]]["concept"]
        lb = RENAL_TEXT_LOOKBACK if concept in RENAL_CONCEPTS else OTHER_LOOKBACK
        if not (d["arrival"] - lb <= ct <= d["arrival"] + HORIZON):
            continue
        row = {"itemid": r["itemid"], "charttime": ct, "storetime": st, "value": r["value"], "valuenum": r["valuenum"], "valueuom": r["valueuom"] or None,
               "ref_range_lower": r["ref_range_lower"], "ref_range_upper": r["ref_range_upper"], "fluid": fluid[r["itemid"]]}
        v = AV.lab_view(row)
        if v is not None:
            views[s].append((v["concept"], v["t"], v["s"], v["status"], v["B"], v["C"], v["D"], v["value_std"], v["unit_std"]))
        if concept in ("CREATININE", "UACR"):
            scr_rows[s].append(row)
        if s in superset:
            raw[s].append(row)
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("LABEVENTS_STREAM_INCOMPLETE")
    flow["QA:labevents_malformed_rows:ALL:N"] = bad
    log("labs")
    return cohort, views, scr_rows, raw, order, flow


def compute(cohort, views, scr_rows, raw, order, flow, log=lambda *_: None):
    import avail_core_b05 as AV
    import info_select_b06 as IS
    import runner_b06 as RN
    import subject_b07a as SB
    import labresult_b04 as LR
    cat = LR.catalog()
    per_v3, res = [], {}
    keys = ("concept", "t", "s", "status", "B", "C", "D", "value_std", "unit_std")
    for s in sorted(cohort):
        d = cohort[s]
        arr, T = d["arrival"], d["arrival"] + timedelta(hours=24)
        retro_end = min(d["end"] or T, arr + HORIZON)
        labs = [dict(zip(keys, x)) for x in views.get(s, [])]
        per_v3.append(AV.subject_stages_v3(arr, retro_end, labs, d["demo"], [(arr - timedelta(minutes=1), [("Z992", "10")])] if d["krt_before"] else []))
        scr = SB.scr_series(scr_rows.get(s, []))
        uacr = SB.uacr_series(scr_rows.get(s, []))
        feat = SB.features(scr, T, arr)
        feat["umol_present"] = any((r.get("valueuom") or "").strip() in SB.UMOL for r in scr_rows.get(s, []) if r["itemid"] in SB.SCR_ITEMS)
        res[s] = {"feat": feat, "base": SB.baselines(scr, uacr, arr, d["ed_out"], T, d["demo"]),
                  "departed_before_T": bool(d["end"] and d["end"] < T), "krt_before": d["krt_before"], "aki_code": d["aki_code_index_hadm"],
                  "age_capped": d["demo"]["capped"], "sex_known": d["demo"]["sex"] in ("F", "M"), "age_gt20": d["demo"]["age"] > 20}
    log("baselines")
    sample = [s for s in order if s in raw and res[s]["feat"]["scr_in_ed24"]][:N_F]
    for k, s in enumerate(sample):
        d = cohort[s]
        T = d["arrival"] + timedelta(hours=24)
        case = SB.case_from_rows(raw[s], d["demo"], T, cat)
        res[s]["F"] = SB.medmap_eval(case, T, RN)
        if k < N_H:
            T2 = min(d["end"] or (d["arrival"] + HORIZON), d["arrival"] + HORIZON)
            T2 = max(T2, T)
            case2 = SB.case_from_rows(raw[s], d["demo"], T2, cat, wd_time=T)
            res[s]["H"] = SB.info_eval(case2, T, T2, IS, RN)
        if k % 100 == 0:
            log(f"F {k}")
    return {"flow": dict(flow), "v3_counts": AV.aggregate_v3(per_v3), "n_cohort": len(cohort), "n_sample_F": len(sample), "n_sample_H": min(N_H, len(sample)),
            "_patient_level_sealed": res, "sample_ids_sealed": sample}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) != 3 or a[0] != "--real" or a[2] != "--i-have-approval":
        print("REFUSED:USAGE")
        return 2
    run = a[1]
    import governance_b07a as GB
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
        log = lambda m: (SEALED / f"_progress_{run}.txt").open("a").write(m + "\n")   # noqa: E731 — 봉인 폴더 안 진행 기록만
        cohort, views, scr_rows, raw, order, flow = load(P01, log)
        out = compute(cohort, views, scr_rows, raw, order, flow, log)
        dd = SEALED / run
        dd.mkdir(parents=True, exist_ok=False)
        os.chmod(dd, 0o700)
        (dd / "b07a_sealed.json").write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
