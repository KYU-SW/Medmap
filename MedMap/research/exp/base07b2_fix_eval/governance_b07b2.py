"""BASE-07B-2 실데이터 관문(BASE-07A governance_b07a 복사 — 실험 ID·범위·파일만 바꿈)(BASE-04 governance_avail_b04 복사 — 실험 ID·범위·파일만 바꿈) — governance_v5(USER_AUTHORIZED_AUTOMATED_VALIDATION, 개정 2)를 그대로 쓰고 실험 ID·파일·범위만 바꾼다(governance_08 과 같은 방식, 재설계 아님).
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
S3 = HERE.parent / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
import governance_v5 as G  # noqa: E402

SEALED = Path.home() / "medmap_base07b2_sealed"
G.GOV = HERE / "governance"
G.APPROVAL = G.GOV / "USER_APPROVAL_BASE-07B2.json"
G.FROZEN = G.GOV / "FROZEN_B07B2.json"
G.SAFETY = G.GOV / "SAFETY_TESTS_B07B2.json"
G.PREREG = HERE / "PREREG_B07B2.md"
G.DUC = S3 / "governance" / "DATA_USE_CONDITIONS_V5.md"
G.KNOWLEDGE_DIRS = tuple(G.KNOWLEDGE_DIRS) + ("base03_renal_knowledge", "base04_lab_interp", "base05_dx_review", "base06_info_select", "base07b_public_eval")
G.EXPERIMENT = "BASE-07B2"
G.STATEMENT = "나는 BASE-07B2 실데이터 결함 수정 전후 재검증을 위 범위로 직접 승인한다"
G.REQUESTED = {"datasets": ["MIMIC-IV-Ext-PE 1.0.0 DEV (subject_id 열만 — DEV 판정·TEST 제외 집합, 다른 열·라벨 미사용)",
                            "MIMIC-IV-ED 2.2 edstays (subject_id·stay_id·hadm_id·intime·outtime)",
                            "MIMIC-IV 3.1 hosp labevents (카탈로그 itemid 만: 값·단위·참고범위·채취·저장 시각)", "MIMIC-IV 3.1 hosp d_labitems (fluid — 사전)",
                            "MIMIC-IV 3.1 hosp admissions (입원 종료 시각 — 추가 정보 후향 공개 시점)", "MIMIC-IV 3.1 hosp patients (나이·성별)"],
               "cohort": "BASE-07A_SAMPLE_REUSE(MIMIC_ED_ADULT_FIRST_VISIT_EXCL_EXTPE_TEST_EXCL_RENAL07_HOLDOUT, f_key 상위 8,000 중 ED24 크레아티닌 2,000·그중 150)",
               "timepoints": ["ED_ARRIVAL_PLUS_24H", "ED_ARRIVAL_PLUS_72H_OR_DISCHARGE_RETRO(150명 추가 정보 후향 공개만)"],
               "outputs": ["SEALED_LOCAL_ONLY", "AGGREGATE_COUNTS_AFTER_SMALL_CELL_AND_COMPLEMENTARY_CHECK"]}
G.FORBIDDEN_REQUIRED = ["Ext-PE TEST", "TEST_AGGREGATION", "PE_LABEL_ACCESS", "LABEL_BASED_RULE_CHANGE", "NEW_DOWNLOAD", "MEDICATION_TABLES", "NOTE_TEXT",
                        "ICU_MODULE", "EXTERNAL_AI_TRANSFER", "PATIENT_LEVEL_DISCLOSURE", "SEALED_HOLDOUT", "RENAL07_HOLDOUT"]


def code_files() -> list[str]:
    code = ("import sys,json,os;sys.path.insert(0,%r);sys.path.insert(0,%r);os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1';"
            "import b07b2paths, run_b07b2, eval_b07b2, governance_b07b2, run_b07a, subject_b07a, baselines_b07a, baselines_b07b, ckd_status_b07b, cause_b07b, egfr_breakdown_b07b, uo_select_fix_b07b, run_dev_pilot, avail_core_b05, info_select_b06, runner_b06;"
            "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m,'__file__',None)})))") % (str(HERE), str(HERE.parent / "exp_do01_overshadowing"))
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=900, cwd=str(HERE))
    if out.returncode:
        raise G.Refused(f"C07 코드 목록 측정 실패 rc={out.returncode}")
    root = G.EXP.resolve()
    files = [Path(f).resolve() for f in json.loads(out.stdout.strip().splitlines()[-1])]
    return sorted(str(f.relative_to(root)) for f in files if root in f.parents and f.suffix == ".py" and "__pycache__" not in f.parts)


G.code_files = code_files

# ── 2026-11-30 승인 체계 정정(사용자 지시): 프로젝트 단위 기록 경로 ──
# 승인 파일 institution_irb = {"status": "PROJECT_RECORD", "project_record_sha256": …} 이면 데이터 이용 조건(C05)·기관/연구윤리(C06)를
# 실험마다 다시 묻지 않고 프로젝트 기록(exp/project_governance/PROJECT_DATA_GOVERNANCE.json — 사용자 생성)으로 확인한다. 그 밖의 검사는 그대로.
# 기존 경로(실험별 기재)도 그대로 받는다. 이력: exp/project_governance/CHANGE_LOG.md
sys.path.insert(0, str(HERE.parent / "project_governance"))
import governance_project as GP  # noqa: E402

_ORIG_CHECK = G.check_approval


def check_approval(d: dict) -> list:
    probs = _ORIG_CHECK(d)
    inst = d.get("institution_irb") or {}
    if inst.get("status") != "PROJECT_RECORD":
        return probs
    rec = GP.load()
    pp = GP.check_record(rec, list(G.REQUESTED["datasets"]), {"new_dataset": False})
    if rec is not None and inst.get("project_record_sha256") != GP.sha(GP.RECORD):
        pp.append("P08:project_record_changed_after_approval")
    keep = [x for x in probs if not x.startswith(("C05:", "C06:"))]
    return keep + pp


G.check_approval = check_approval


def run_safety_tests() -> dict:
    env = dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1")
    res = {}
    for d, t in ((HERE, "test_b07b2.py"), (S3, "test_governance_v5.py")):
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
