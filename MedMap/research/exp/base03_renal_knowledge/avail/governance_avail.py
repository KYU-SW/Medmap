"""BASE-03-AVAIL 실데이터 관문 — governance_v5(USER_AUTHORIZED_AUTOMATED_VALIDATION, 개정 2)를 그대로 쓰고 실험 ID·파일·범위만 바꾼다(governance_08 과 같은 방식, 재설계 아님).
주의: RG 규칙 7 — 이 경로는 사용자가 이 실험에 대해 다시 서면 승인해야 적용된다. 승인 파일은 사용자만 만든다(에이전트는 초안만).
사용: python -I governance_avail.py --freeze | --safety-tests | --check RUN_ID"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
S3 = HERE.parents[1] / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
import governance_v5 as G  # noqa: E402

SEALED = Path.home() / "medmap_base03_avail_sealed"
G.GOV = HERE / "governance"
G.APPROVAL = G.GOV / "USER_APPROVAL_BASE-03-AVAIL.json"
G.FROZEN = G.GOV / "FROZEN_AVAIL.json"
G.SAFETY = G.GOV / "SAFETY_TESTS_AVAIL.json"
G.PREREG = HERE / "PREREG_B03_AVAIL.md"
G.DUC = S3 / "governance" / "DATA_USE_CONDITIONS_V5.md"
G.EXPERIMENT = "BASE-03-AVAIL"
G.STATEMENT = "나는 BASE-03-AVAIL 실데이터 가용성 집계를 위 범위로 직접 승인한다"
G.REQUESTED = {"datasets": ["MIMIC-IV-Ext-PE 1.0.0 DEV (subject_id 열만 — DEV 판정)", "MIMIC-IV-ED 2.2 edstays (subject_id·intime)",
                            "MIMIC-IV 3.1 hosp labevents (신기능 itemid 만)", "MIMIC-IV 3.1 hosp admissions·diagnoses_icd (투석 진단 코드)"],
               "cohort": "EXTPE_DEV_SUBJECTS_FIRST_ED_VISIT_LABEL_FREE",
               "timepoints": ["FIRST_ED_ARRIVAL", "INDEX_SCR_24H"],
               "outputs": ["SEALED_LOCAL_ONLY", "AGGREGATE_COUNTS_AFTER_SMALL_CELL_AND_COMPLEMENTARY_CHECK"]}
G.FORBIDDEN_REQUIRED = ["Ext-PE TEST", "TEST_AGGREGATION", "PE_LABEL_ACCESS", "DIAGNOSTIC_ACCURACY_EVALUATION", "LABEL_BASED_RULE_CHANGE", "NEW_DOWNLOAD",
                        "MEDICATION_TABLES", "NOTE_TEXT", "EXTERNAL_AI_TRANSFER", "PATIENT_LEVEL_DISCLOSURE", "SEALED_HOLDOUT"]


def code_files() -> list[str]:
    code = ("import sys,json,os;sys.path.insert(0,%r);sys.path.insert(0,%r);os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1';"
            "import run_avail, avail_core, public_avail, governance_avail, run_dev_pilot;"
            "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m,'__file__',None)})))") % (str(HERE), str(HERE.parents[1] / "exp_do01_overshadowing"))
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=900, cwd=str(HERE))
    if out.returncode:
        raise G.Refused(f"C07 코드 목록 측정 실패 rc={out.returncode}")
    root = G.EXP.resolve()
    files = [Path(f).resolve() for f in json.loads(out.stdout.strip().splitlines()[-1])]
    return sorted(str(f.relative_to(root)) for f in files if root in f.parents and f.suffix == ".py" and "__pycache__" not in f.parts)


G.code_files = code_files


def run_safety_tests() -> dict:
    env = dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1")
    res = {}
    for d, t in ((HERE, "test_avail.py"), (S3, "test_governance_v5.py")):
        r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", t], capture_output=True, text=True, timeout=3000, cwd=str(d), env=env)
        res[f"{d.name}/{t}"] = {"returncode": r.returncode, "summary": r.stderr.strip().splitlines()[-3:]}
    ok = all(v["returncode"] == 0 and any(x.startswith("OK") for x in v["summary"]) for v in res.values())
    d = {"ran_at": datetime.now(timezone.utc).isoformat(), "tests": res, "passed": ok, "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None}
    G.SAFETY.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


G.run_safety_tests = run_safety_tests


def output_isolated(root: Path) -> bool:
    return G.isolated_output_ok(root)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--freeze"]:
        d = G.freeze()
        print(json.dumps({"code": len(d["code"]), "knowledge": len(d["knowledge"]), "frozen_sha256": G.sha(G.FROZEN)}))
    elif a == ["--safety-tests"]:
        print(json.dumps(run_safety_tests(), ensure_ascii=False)[:1500])
    elif len(a) == 2 and a[0] == "--check":
        try:
            G.gate_v5(a[1], True, SEALED, approval=G.APPROVAL, isolated_output=True)
            print("GATE_PASS (판정만, 출력 격리는 실행기가 실제로 다시 검증)")
        except G.Refused as e:
            print(f"GATE_BLOCKED {e}")
            sys.exit(2)
    else:
        print("사용: --freeze | --safety-tests | --check RUN_ID")
        sys.exit(1)
