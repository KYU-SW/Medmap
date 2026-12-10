"""EXP-DO-04-R1 실데이터 실행 관문 v5 — 승인 유형 USER_AUTHORIZED_AUTOMATED_VALIDATION(사용자 서면 승인 + 자동 검증 증거).

정책 근거: governance/POLICY_USER_AUTHORIZED_V1.md(2026-11-27 사용자 승인으로 추가한 프로젝트 내부 경로). 기존 경로(RG 심사 에이전트 RUN → lock → 승인)는
삭제하지 않았고 다른 실험에는 그대로 적용된다. 이 관문은 RG review_status 를 RUN 으로 쓰지 않으며 RG manifest·lock 을 만들거나 읽어 대체하지 않는다.
데이터 제공기관·소속 기관·IRB 요구는 이 경로로 대체되지 않는다 — 승인 파일에 사용자가 직접 적은 확인 결과가 '확인됨' 이 아니면 거부한다.

자동 차단(하나라도 걸리면 데이터 접근 전 Refused):
  C01 승인 파일 없음/형식/서명 문구        C02 데이터셋 불일치            C03 코호트 불일치
  C04 금지 데이터 접근(로더 테이블·열 정적 검사 + 승인의 금지 목록 누락)        C05 데이터 이용 조건 미확인
  C06 기관·IRB 미확인                     C07 코드 해시 불일치           C08 지식 해시 불일치
  C09 사전 등록 문서 불일치               C10 필수 안전 시험 실패·증거 없음·증거가 다른 코드
  C11 실제 실행 플래그 없음               C12 에이전트 세션 안 + 출력 격리 미검증(개정 2)
  C13 승인 범위보다 넓은 요청             C14 테스트·import 과정
명령: --freeze(고정 목록·해시 생성) / --safety-tests(필수 시험 실행·증거 기록) / --check RUN_ID(관문 판정만, 데이터 접근 없음)
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")      # import 전 값(run_04r1_v5 와 같은 이유)
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
GOV = HERE / "governance"
APPROVAL = GOV / "USER_APPROVAL_EXP-DO-04-R1_v5.json"
FROZEN = GOV / "FROZEN_V5.json"
SAFETY = GOV / "SAFETY_TESTS_V5.json"
PREREG = HERE / "PREREG_04R1_v5.md"
DUC = GOV / "DATA_USE_CONDITIONS_V5.md"
APPROVAL_TYPE = "USER_AUTHORIZED_AUTOMATED_VALIDATION"
STATEMENT = "나는 EXP-DO-04-R1 v5 실데이터 실행을 위 범위로 직접 승인한다"
EXPERIMENT = "EXP-DO-04-R1"
REQUESTED = {   # 실행기가 실제로 요구하는 범위(사전 등록과 같아야 함)
    "datasets": ["MIMIC-IV 3.1 hosp", "MIMIC-IV-ED 2.2", "MIMIC-IV-Ext-PE 1.0.0 DEV", "MIMIC-IV-Note 2.2 radiology (charttime·storetime only — 01A cohort·T1)"],   # 01A 로더가 T1 산정에 radiology 시각을 읽음(2026-11-28 누락 수정)
    "cohort": "01A_03A-R1_COPD_DEV",
    "timepoints": ["T0", "T1"],
    "outputs": ["SEALED_LOCAL_ONLY", "AGGREGATE_LABELS_AFTER_SMALL_CELL_CHECK"],
}
FORBIDDEN_REQUIRED = ["Ext-PE TEST", "MC-MED VALIDATION", "MC-MED TEST", "SEALED_HOLDOUT", "NEW_COHORT", "LABEL_BASED_THRESHOLD_TUNING",
                      "LABEL_BASED_RULE_CHANGE", "DIAGNOSTIC_ACCURACY_EVALUATION", "NEW_DOWNLOAD", "EXTERNAL_AI_TRANSFER", "PATIENT_LEVEL_DISCLOSURE"]
FORBIDDEN_TABLES = ("note", "discharge", "radiology", "ctpa", "type_of_pe", "pe_label", "pe_positive", "test_split", "mc-med", "mcmed")   # d_labitems.label(검사 이름)은 참조 라벨 아님
INST_OK = ("CONFIRMED_APPROVED", "CONFIRMED_EXEMPT", "CONFIRMED_NOT_REQUIRED_IN_WRITING")
# 개정 2(2026-11-28, 소유자 지시): IRB 확인서가 없어도, 법령 정의에 근거한 연구자 판단을 '판단 주체·근거·기관 규정 확인 여부'와 함께 기록하면 통과.
# IRB 승인·면제로 기록하는 것이 아니다(irb_confirmed=false 를 요구 — 허위 기재 방지).
INST_STATUTE = "STATUTE_BASED_RESEARCHER_DETERMINATION_NOT_IRB_CONFIRMED"
INST_STATUTE_BASIS = ("PhysioNet Credentialed Health Data License 1.5.0", "생명윤리법 제2조 제1호")
AGENT_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT", "ANTHROPIC_API_KEY", "CODEX_SANDBOX", "CURSOR_TRACE_ID")
SAFETY_TESTS = ["test_phase_a.py", "test_v4.py", "test_source_layer.py", "test_loader_real.py", "test_governance_v5.py"]
KNOWLEDGE_DIRS = ("exp_do03a_multidisease", "exp_do03a_r1", "exp_do04a_knowledge_extension", "exp_do04_patient_kg_reasoning", "exp_do04b_fix",
                  "exp_do02b_ontology", "exp_do04b_temporal", "exp_do04b_temporal_r2", "exp_do04b_step3a")


class Refused(RuntimeError):
    pass


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _in_test() -> bool:
    return os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA") == "1" or "unittest" in sys.modules or "pytest" in sys.modules


def code_files() -> list[str]:
    """실행기 v5 를 import 했을 때 실제로 적재되는 이 작업 트리의 .py 전부(별도 프로세스에서 측정 — 데이터 접근 없음)."""
    code = ("import sys,json,os;sys.path.insert(0,%r);os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1';import run_04r1_v5 as V;V.V4.CtxV4();"
            "import src.extract_v3,src.merge_v3,src.availability_v3,src.loader_real,src.loader_real_v3,src.synth_v3,governance_v5;"
            "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m,'__file__',None)})))") % str(HERE)
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600, cwd=str(HERE))
    if out.returncode:
        raise Refused(f"C07 코드 목록 측정 실패 rc={out.returncode}")
    root = EXP.resolve()
    files = [Path(f).resolve() for f in json.loads(out.stdout.strip().splitlines()[-1])]
    return sorted(str(f.relative_to(root)) for f in files if root in f.parents and f.suffix == ".py" and "__pycache__" not in f.parts)


def knowledge_files() -> list[str]:
    out = []
    for d in KNOWLEDGE_DIRS:
        for p in sorted((EXP / d).rglob("*")):
            if p.is_file() and p.suffix in (".yaml", ".yml", ".json") and "knowledge" in p.parts and "outputs" not in p.parts:
                out.append(str(p.relative_to(EXP)))
    return out


def freeze() -> dict:
    d = {"created_at": datetime.now(timezone.utc).isoformat(), "code": {f: sha(EXP / f) for f in code_files()},
         "knowledge": {f: sha(EXP / f) for f in knowledge_files()}, "prereg": sha(PREREG) if PREREG.is_file() else None,
         "data_use_conditions": sha(DUC) if DUC.is_file() else None}
    GOV.mkdir(exist_ok=True)
    tmp = FROZEN.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(FROZEN)
    return d


def _diff(table: dict) -> list:
    return sorted(k for k, v in table.items() if not (EXP / k).is_file() or sha(EXP / k) != v)


def run_safety_tests() -> dict:
    env = dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1")
    res = {}
    for t in SAFETY_TESTS:
        r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", t], capture_output=True, text=True, timeout=3000,
                           cwd=str(HERE), env=env)
        res[t] = {"returncode": r.returncode, "summary": r.stderr.strip().splitlines()[-3:]}
    ok = all(v["returncode"] == 0 and any(x.startswith("OK") for x in v["summary"]) for v in res.values())
    d = {"ran_at": datetime.now(timezone.utc).isoformat(), "tests": res, "passed": ok, "frozen_sha256": sha(FROZEN) if FROZEN.is_file() else None}
    SAFETY.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def static_forbidden_scan() -> list:
    """로더가 읽는 테이블·열 이름에 금지 대상이 있으면 보고(C04)."""
    sys.path.insert(0, str(HERE))
    from src import loader_real_v3 as L
    bad = []
    for t, cols in L.COLS.items():
        for x in [t] + list(cols):
            if any(f in x.lower() for f in FORBIDDEN_TABLES):
                bad.append(f"{t}.{x}")
    return bad


def check_approval(d: dict) -> list:
    p = []
    if d.get("approval_type") != APPROVAL_TYPE or d.get("experiment") != EXPERIMENT:
        p.append("C01:type/experiment")
    if d.get("approved_by") != "user" or d.get("user_statement") != STATEMENT or not d.get("user_confirmed_at"):
        p.append("C01:user_statement")
    if sorted(d.get("allowed_datasets") or []) != sorted(REQUESTED["datasets"]):
        p.append("C02:datasets")
    if d.get("allowed_cohort") != REQUESTED["cohort"]:
        p.append("C03:cohort")
    if [x for x in FORBIDDEN_REQUIRED if x not in (d.get("not_allowed") or [])]:
        p.append("C04:not_allowed_list")
    duc = d.get("data_use_conditions") or {}
    if duc.get("confirmed_by_user") is not True or duc.get("doc_sha256") != (sha(DUC) if DUC.is_file() else None):
        p.append("C05:data_use_conditions")
    inst = d.get("institution_irb") or {}
    if inst.get("status") == INST_STATUTE:
        if not (inst.get("determined_by") == "user" and inst.get("irb_confirmed") is False and inst.get("evidence_ref")
                and all(b in (inst.get("basis") or []) for b in INST_STATUTE_BASIS) and "institution_rule_checked" in inst):
            p.append("C06:statute_determination_incomplete")
    elif inst.get("status") not in INST_OK or not inst.get("evidence_ref"):
        p.append("C06:institution_irb")
    if d.get("frozen_sha256") != (sha(FROZEN) if FROZEN.is_file() else None):
        p.append("C07:frozen_manifest")
    if d.get("prereg_sha256") != (sha(PREREG) if PREREG.is_file() else None):
        p.append("C09:prereg")
    for k in ("timepoints", "outputs"):
        if not set(REQUESTED[k]) <= set(d.get(f"allowed_{k}") or []):
            p.append(f"C13:{k}")
    return p


def isolated_output_ok(sealed_root: Path) -> bool:
    """개정 2: 이 프로세스의 표준 출력·오류가 모두 봉인 폴더(권한 700) 안의 일반 파일인가(/proc/self/fd 로 확인). 에이전트 세션으로 출력이 돌아갈 경로가 없음을 보장."""
    root = Path(sealed_root).resolve()
    try:
        if not root.is_dir() or (root.stat().st_mode & 0o077):
            return False
        for fd in (1, 2):
            t = Path(os.readlink(f"/proc/self/fd/{fd}"))
            if not (t.is_file() and root in t.resolve().parents):
                return False
    except OSError:
        return False
    return True


def gate_v5(run_id: str, flag: bool, sealed_root: Path, approval: Path = APPROVAL, env: dict | None = None, isolated_output: bool = False) -> dict:
    """관문 — 통과하면 승인 dict, 아니면 Refused(사유 코드 목록). 데이터·환자 파일에 접근하지 않는다."""
    if _in_test():
        raise Refused("C14:test_or_import_process")
    probs = []
    if not flag:
        probs.append("C11:no_flag")
    env = os.environ if env is None else env
    if any(k in env for k in AGENT_ENV) and not isolated_output:
        probs.append("C12:agent_session_without_output_isolation")      # 개정 2: 에이전트 세션은 출력 격리가 검증될 때만
    if not re.fullmatch(r"[A-Za-z0-9_\-]{6,80}", run_id or ""):
        probs.append("RUN_ID")
    elif (Path(sealed_root) / run_id).exists():
        probs.append("RUN_ID_EXISTS")
    if not Path(approval).is_file():
        raise Refused(" ".join(["C01:no_approval_file"] + probs))
    try:
        d = json.loads(Path(approval).read_text(encoding="utf-8"))
    except ValueError:
        raise Refused("C01:approval_not_json")
    probs += check_approval(d)
    if not FROZEN.is_file():
        probs.append("C07:no_frozen")
    else:
        fz = json.loads(FROZEN.read_text(encoding="utf-8"))
        if _diff(fz["code"]):
            probs.append("C07:code_hash")
        if sorted(code_files()) != sorted(fz["code"]):
            probs.append("C07:code_set_changed")
        if _diff(fz["knowledge"]) or sorted(knowledge_files()) != sorted(fz["knowledge"]):
            probs.append("C08:knowledge_hash")
        if fz.get("prereg") != (sha(PREREG) if PREREG.is_file() else None):
            probs.append("C09:prereg_changed_after_freeze")
    sf = json.loads(SAFETY.read_text(encoding="utf-8")) if SAFETY.is_file() else {}
    if not sf.get("passed") or sf.get("frozen_sha256") != (sha(FROZEN) if FROZEN.is_file() else None):
        probs.append("C10:safety_tests")
    if static_forbidden_scan():
        probs.append("C04:forbidden_table_in_loader")
    if probs:
        raise Refused(" ".join(probs))
    return d


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--freeze", action="store_true")
    g.add_argument("--safety-tests", action="store_true")
    g.add_argument("--check", metavar="RUN_ID")
    ap.add_argument("--assume-isolated", action="store_true", help="판정만: 실제 실행 때 출력 격리를 한다는 전제로 C12 를 뺀 나머지 확인(실행기는 직접 다시 검증)")
    a = ap.parse_args(argv)
    if a.freeze:
        d = freeze()
        print(json.dumps({"code": len(d["code"]), "knowledge": len(d["knowledge"]), "frozen_sha256": sha(FROZEN)}))
    elif a.safety_tests:
        print(json.dumps(run_safety_tests(), ensure_ascii=False))
    else:
        sys.path.insert(0, str(HERE))
        import run_04r1_v5 as V5
        if _GUARD_AT_START is None:
            os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
        try:
            gate_v5(a.check, True, V5.SEALED, isolated_output=a.assume_isolated)
            print("GATE_PASS (데이터 접근 없음 — 판정만)")
        except Refused as e:
            print(f"GATE_BLOCKED {e}")
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
