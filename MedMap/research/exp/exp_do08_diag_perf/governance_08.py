"""EXP-DO-08 실데이터 관문 — governance_v5(USER_AUTHORIZED_AUTOMATED_VALIDATION, 개정 2)를 그대로 쓰고 실험 ID·파일·범위만 바꾼다(재설계 아님, governance_07 과 같은 방식).

범위 변경(사용자 EXP-DO-08 프롬프트 승인 문구 근거): DEV 안 진단 성능 평가와 '학습 fold 안' 임계값 선정을 허용한다.
  금지 목록에서 DIAGNOSTIC_ACCURACY_EVALUATION·LABEL_BASED_THRESHOLD_TUNING·NEW_COHORT 를 빼고 아래로 대체(더 좁은 허용 + TEST 금지 강화):
  TEST_LABEL_ACCESS·TEST_REPORT_ACCESS·TEST_AGGREGATION·TEST_PREDICTION·TEST_BASED_MODEL_SELECTION·VALIDATION_FOLD_LABEL_IN_TRAINING·LABEL_BASED_RULE_CHANGE(유지).
사용: python -I governance_08.py --freeze | --safety-tests | --check RUN_ID
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
S3 = HERE.parent / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
import governance_v5 as G  # noqa: E402

SEALED = Path.home() / "medmap_exp_do08_sealed"
G.GOV = HERE / "governance"
G.APPROVAL = G.GOV / "USER_APPROVAL_EXP-DO-08.json"
G.FROZEN = G.GOV / "FROZEN_08.json"
G.SAFETY = G.GOV / "SAFETY_TESTS_08.json"
G.PREREG = HERE / "PREREG_08.md"
G.DUC = S3 / "governance" / "DATA_USE_CONDITIONS_V5.md"
G.EXPERIMENT = "EXP-DO-08"
G.STATEMENT = "나는 EXP-DO-08 실데이터 실행을 위 범위로 직접 승인한다"
G.REQUESTED = {"datasets": ["MIMIC-IV 3.1 hosp", "MIMIC-IV-ED 2.2", "MIMIC-IV-Ext-PE 1.0.0 DEV",
                            "MIMIC-IV-Note 2.2 radiology (charttime·storetime only — index CTPA 시각)",
                            "MIMIC-IV 3.1 hosp poe (첫 CT 주문 시각 — 시점 정의·누수 검사 전용)",
                            "MIMIC-IV 3.1 hosp patients (나이·성별)", "MIMIC-IV-ED 2.2 diagnosis (이전 방문 만성질환 정의)"],
               "cohort": "EXTPE_DEV_FIRST_ED_VISIT_WITH_CTPA_24H_LABEL_FREE_SELECTION",
               "timepoints": ["T_ED", "T_30", "T_60", "T_PRECT", "T_REPORT"],
               "outputs": ["SEALED_LOCAL_ONLY", "AGGREGATE_LABELS_AFTER_SMALL_CELL_CHECK", "DEV_PATIENT_LEVEL_CV_PERFORMANCE_AGGREGATE"]}
G.FORBIDDEN_REQUIRED = ["Ext-PE TEST", "TEST_LABEL_ACCESS", "TEST_REPORT_ACCESS", "TEST_AGGREGATION", "TEST_PREDICTION", "TEST_BASED_MODEL_SELECTION",
                        "VALIDATION_FOLD_LABEL_IN_TRAINING", "MC-MED VALIDATION", "MC-MED TEST", "SEALED_HOLDOUT", "LABEL_BASED_RULE_CHANGE", "NEW_DOWNLOAD",
                        "EXTERNAL_AI_TRANSFER", "PATIENT_LEVEL_DISCLOSURE"]


def code_files() -> list[str]:
    code = ("import sys,json,os;sys.path.insert(0,%r);os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1';"
            "import run_08, analysis_08, cohort_08, features_08, cdss_08, eval_08, public_08, governance_08; import run_06 as R6; R6.CtxV6();"
            "import run_07, lib_07, adi, src.extract_v3, src.merge_v3, src.availability_v3, src.loader_real, src.loader_real_v3, src.build, src.context_cc, src.lab_concepts_v3, run_dev_pilot;"
            "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m,'__file__',None)})))") % str(HERE)
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=900, cwd=str(HERE))
    if out.returncode:
        raise G.Refused(f"C07 코드 목록 측정 실패 rc={out.returncode}")
    root = G.EXP.resolve()
    files = [Path(f).resolve() for f in json.loads(out.stdout.strip().splitlines()[-1])]
    return sorted(str(f.relative_to(root)) for f in files if root in f.parents and f.suffix == ".py" and "__pycache__" not in f.parts)


G.code_files = code_files
G.SAFETY_TESTS = ["test_08.py", "test_08_loader.py"]


def run_safety_tests() -> dict:
    env = dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1")
    res = {}
    for d, t in ((HERE, "test_08.py"), (HERE, "test_08_loader.py"), (S3, "test_governance_v5.py")):
        r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", t], capture_output=True, text=True, timeout=3000, cwd=str(d), env=env)
        res[f"{d.name}/{t}"] = {"returncode": r.returncode, "summary": r.stderr.strip().splitlines()[-3:]}
    ok = all(v["returncode"] == 0 and any(x.startswith("OK") for x in v["summary"]) for v in res.values())
    d = {"ran_at": datetime.now(timezone.utc).isoformat(), "tests": res, "passed": ok, "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None}
    G.SAFETY.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


G.run_safety_tests = run_safety_tests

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
