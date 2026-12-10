"""BASE-04-AVAIL 봉인 집계 실행기(v2). 사용자 승인 파일(USER_APPROVAL_BASE-04-AVAIL.json — 사용자 직접 작성, 기관·IRB 항목 포함) 없이는 데이터에 접근하지 않는다.
출력: ~/medmap_base04_avail_sealed/<RUN>/avail_v2_sealed.json(개수만), 표준출력 한 줄. 같은 행으로 v1(BASE-03 avail_core) 지표도 계산해 전후 비교.
읽는 원천: Ext-PE subject_id 열 · ED edstays(subject_id, hadm_id, intime, outtime) · hosp admissions(hadm_id, subject_id, dischtime) · patients(gender, anchor_age, anchor_year)
· diagnoses_icd(투석 코드) · labevents(카탈로그 itemid 만: subject_id·itemid·charttime·storetime·value·valuenum·valueuom·ref_range_lower·ref_range_upper) · d_labitems(fluid — 사전).
사용: python -I run_avail_b04.py --real RUN_ID --i-have-approval"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "base03_renal_knowledge" / "avail"))
import avail_core_b04 as A2  # noqa: E402

SEALED = Path.home() / "medmap_base04_avail_sealed"
ITEMS = sorted(A2.LR.catalog()["mimic_itemids"])
QUAL = {k for k, v in A2.LR.catalog()["concepts"].items() if v.get("kind") == "QUALITATIVE"}


def load_and_aggregate(P01, log=lambda *_: None) -> dict:
    import avail_core as A1                                    # v1(BASE-03) — 비교용
    dev = set()
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        i_sid = next(rd).index("subject_id")
        for row in rd:
            if P01.is_dev(row[i_sid]):
                dev.add(row[i_sid])
    first = {}
    for r in P01._ed("edstays", ["subject_id", "hadm_id", "intime", "outtime"]):
        s = r["subject_id"]
        if s in dev:
            t = P01.ts(r["intime"])
            if t is not None and (s not in first or t < first[s][0]):
                first[s] = (t, r["hadm_id"] or None, P01.ts(r["outtime"]))
    adm = {r["hadm_id"]: (r["subject_id"], P01.ts(r["dischtime"])) for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"]) if r["subject_id"] in first}
    pat = {r["subject_id"]: r for r in P01._gz(P01.H / "patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"]) if r["subject_id"] in first}
    codes = defaultdict(list)
    for r in P01._gz(P01.H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        if r["subject_id"] in first and r["hadm_id"] in adm:
            codes[r["hadm_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    adm_codes = defaultdict(list)
    for h, (s, dt) in adm.items():
        adm_codes[s].append((dt, codes.get(h, [])))
    fluid = {r["itemid"]: r["fluid"] for r in P01._gz(P01.H / "d_labitems.csv.gz", ["itemid", "fluid"]) if r["itemid"] in ITEMS}
    log("meta")
    labs, v1rows, units, terms = defaultdict(list), defaultdict(list), Counter(), Counter()
    items = ",".join(ITEMS)
    cmd = f"zcat {P01.H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{items}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    bad = 0
    for r in csv.DictReader(proc.stdout):
        if None in r or r.get("itemid") not in fluid:
            bad += 1
            continue
        s = r["subject_id"]
        if s not in first:
            continue
        row = {"itemid": r["itemid"], "charttime": P01.ts(r["charttime"]), "storetime": P01.ts(r["storetime"]), "value": r["value"], "valuenum": r["valuenum"],
               "valueuom": r["valueuom"] or None, "ref_range_lower": r["ref_range_lower"], "ref_range_upper": r["ref_range_upper"], "fluid": fluid[r["itemid"]]}
        v = A2.lab_view(row)
        if v is None:
            continue
        labs[s].append(v)
        units[f"UNIT:{v['concept']}:{(r['valueuom'] or '<none>')[:16]}"] += 1
        if v["concept"] in QUAL:
            t = (r["value"] or "<empty>").strip()
            terms[f"TERM:{v['concept']}:{t if len(t) <= 12 else '<long>'}"] += 1
        if r["itemid"] in A1.ALL_ITEMS:
            v1rows[s].append((r["itemid"], row["charttime"], row["storetime"], r["valuenum"]))
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("LABEVENTS_STREAM_INCOMPLETE")
    log("labs")
    per, v1 = [], []
    timing = Counter()                                         # 변경 1: 검사 행의 시점(첫 ED 도착·사후 평가 종료 기준) — 행 수
    for s in sorted(first):
        arr0, h0, out0 = first[s]
        end0 = adm[h0][1] if h0 and h0 in adm and adm[h0][1] else out0
        for v in labs.get(s, []):
            t = v["t"]
            if t is None:
                b = "NO_CHARTTIME"
            elif t < arr0 - A2.timedelta(days=365):
                b = "BEFORE_ARRIVAL_GT_365D"
            elif t < arr0:
                b = "BEFORE_ARRIVAL_LE_365D"
            elif t <= arr0 + A2.timedelta(hours=24):
                b = "ED24"
            elif end0 and t <= end0:
                b = "INDEX_STAY_AFTER_24H"
            else:
                b = "AFTER_INDEX_STAY"
            timing[f"TIMING:{v['concept']}:{b}"] += 1
    for s in sorted(first):
        arr, h, ed_out = first[s]
        end = adm[h][1] if h and h in adm and adm[h][1] else ed_out
        p = pat.get(s, {})
        try:
            aa, ay = int(p.get("anchor_age")), int(p.get("anchor_year"))
            demo = {"age": aa + (arr.year - ay), "capped": aa >= 91, "sex": (p.get("gender") or "").strip().upper() or None}
        except (TypeError, ValueError):
            demo = {"age": None, "capped": False, "sex": None}
        per.append(A2.subject_stages(arr, end, labs.get(s, []), demo, adm_codes.get(s, [])))
        v1.append(A1.subject_flags(arr, v1rows.get(s, []), adm_codes.get(s, [])))
    counts = A2.aggregate(per)
    counts["COHORT:dev_subjects_in_extpe:ALL:N"] = len(dev)
    counts["QA:labevents_malformed_or_unmatched_rows:ALL:N"] = bad
    return {"counts_v2": counts, "counts_v1_same_rows": A1.aggregate(v1), "unit_strings": dict(units), "qualitative_terms": dict(terms), "lab_timing_rows": dict(timing),
            "sources_not_local": ["icu/outputevents", "icu/chartevents", "icu/d_items", "icu/icustays", "icu/procedureevents", "hosp/omr", "hosp/procedures_icd"],
            "not_counted_out_of_scope": ["hosp/prescriptions·emar·emar_detail·pharmacy(약물 — 이번 승인 범위 밖)", "note/radiology 본문(영상)"]}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) != 3 or a[0] != "--real" or a[2] != "--i-have-approval":
        print("REFUSED:USAGE")
        return 2
    run = a[1]
    import governance_avail_b04 as GA
    try:
        GA.G.gate_v5(run, True, SEALED, approval=GA.G.APPROVAL, isolated_output=True)
    except GA.G.Refused as e:
        print(f"REFUSED:{str(e)[:120]}")
        return 2
    if not GA.G.isolated_output_ok(SEALED):
        print("REFUSED:OUTPUT_NOT_ISOLATED")
        return 2
    sys.path.insert(0, str(HERE.parents[1] / "exp_do01_overshadowing"))
    os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    try:
        import run_dev_pilot as P01
        out = load_and_aggregate(P01)
        d = SEALED / run
        d.mkdir(parents=True, exist_ok=False)
        os.chmod(d, 0o700)
        (d / "avail_v2_sealed.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
