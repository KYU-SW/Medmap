"""BASE-03 §8 실데이터 가용성 봉인 집계 실행기. **사용자 승인 파일(USER_APPROVAL_BASE-03-AVAIL.json, 사용자 직접 작성) 없이는 데이터에 접근하지 않는다.**

관문 = governance_avail(governance_v5 재사용 — 실험 ID·파일·범위만 바꿈). 출력은 봉인 폴더(~/medmap_base03_avail_sealed/<RUN>/)의 파일로만,
표준출력은 한 줄(SEALED_WRITTEN / FAILED:<이유> / REFUSED:<코드>). 환자 식별자는 메모리에서만 쓰고 파일에 쓰지 않는다.
읽는 원천(사전 등록 범위): Ext-PE 표의 subject_id 열만(DEV 판정용 — 다른 열 읽지 않음), MIMIC-IV-ED edstays(subject_id·intime),
MIMIC-IV hosp labevents(신기능 itemid 만, subject_id·itemid·charttime·storetime·valuenum), admissions(hadm_id·subject_id·dischtime), diagnoses_icd(투석 코드).
TEST 해시 분할 행은 읽자마자 버린다(세지 않음). 사용: python -I run_avail.py --real RUN_ID --i-have-approval  /  --synthetic-selftest
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import avail_core as AC  # noqa: E402

SEALED = Path.home() / "medmap_base03_avail_sealed"
NOT_LOCAL = ["icu/outputevents(소변량)", "hosp/omr(체중·혈압 외래)", "icu/chartevents(체중)", "hosp/procedures_icd·hcpcsevents(투석 시술)"]
OUT_OF_SCOPE = ["hosp/prescriptions·emar·pharmacy(약물 — 승인 범위 밖, 집계 안 함)", "note/radiology 본문(영상·조영 — 승인 범위 밖)"]


def load_and_aggregate(P01, log=lambda *_: None) -> dict:
    dev = set()
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        i_sid = next(rd).index("subject_id")
        for row in rd:
            if P01.is_dev(row[i_sid]):
                dev.add(row[i_sid])
    first_ed = {}
    for r in P01._ed("edstays", ["subject_id", "intime"]):
        s = r["subject_id"]
        if s in dev:
            t = P01.ts(r["intime"])
            if t is not None and (s not in first_ed or t < first_ed[s]):
                first_ed[s] = t
    log("ed")
    adm = {r["hadm_id"]: (r["subject_id"], P01.ts(r["dischtime"])) for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"])
           if r["subject_id"] in first_ed}
    codes = defaultdict(list)
    for r in P01._gz(P01.H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        if r["subject_id"] in first_ed and r["hadm_id"] in adm:
            codes[r["hadm_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    adm_codes = defaultdict(list)
    for h, (s, dt) in adm.items():
        adm_codes[s].append((dt, codes.get(h, [])))
    log("dx")
    labs = defaultdict(list)
    items = ",".join(sorted(AC.ALL_ITEMS))
    cmd = f"zcat {P01.H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{items}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    bad = 0
    for r in csv.DictReader(proc.stdout):
        if None in r or r.get("itemid") not in AC.ALL_ITEMS:
            bad += 1
            continue
        if r["subject_id"] in first_ed:
            labs[r["subject_id"]].append((r["itemid"], P01.ts(r["charttime"]), P01.ts(r["storetime"]), r["valuenum"]))
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("LABEVENTS_STREAM_INCOMPLETE")
    log("labs")
    flags = [AC.subject_flags(first_ed[s], labs.get(s, []), adm_codes.get(s, [])) for s in sorted(first_ed)]
    counts = AC.aggregate(flags)
    counts["cohort:dev_subjects_in_extpe"] = len(dev)
    counts["qa:labevents_malformed_or_unmatched_rows"] = bad
    return {"counts": counts, "sources_not_local": NOT_LOCAL, "not_counted_out_of_scope": OUT_OF_SCOPE,
            "definitions": "avail_core.py 머리말(사전 등록 PREREG_B03_AVAIL.md 와 같음)"}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a == ["--synthetic-selftest"]:
        print("USE tests/test_avail.py")
        return 0
    if len(a) != 3 or a[0] != "--real" or a[2] != "--i-have-approval":
        print("REFUSED:USAGE")
        return 2
    run = a[1]
    import governance_avail as GA
    try:
        GA.G.gate_v5(run, True, SEALED, approval=GA.G.APPROVAL, isolated_output=True)
    except GA.G.Refused as e:
        print(f"REFUSED:{str(e)[:120]}")
        return 2
    if not GA.output_isolated(SEALED):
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
        (d / "avail_sealed.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
