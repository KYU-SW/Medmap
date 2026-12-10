"""실제 자료 접근 승인·봉인·경로·출력 검사(79회차 2차 지시 1항). 합성·실제 실행기 공통.
- in_test(start_value): 시험 프로세스(시작 시 표시 '1' 또는 unittest/pytest 적재) → 실제 자료 금지.
- require_approval(): 사용자가 직접 작성한 승인 파일(실험 id·승인 문구) 필요. 에이전트는 서식 견본만 만든다(승인 파일 작성 금지).
- require_safety_evidence(): 안전 시험 10종 전부 PASS + 시험 당시 코드 해시 = 현재 코드 해시.
- check_path(path, mode): 합성 실행기는 실제 자료 경로 전부 거부 · 실제 실행기는 허용 목록 파일만, 봉인 경로(b19_guard) 거부.
- subject_allowed(sid): MIMIC-IV 개발 허용 환자만(b19_guard). 봉인·시험 환자 거부.
- emit(obj): 숫자·불리언·None 과 정해진 짧은 키만 통과(문자열 값 금지) — 세션·보고서로 나가는 출력의 마지막 관문.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
import b19_guard as G  # noqa: E402

EXPERIMENT_ID = "B19-04B-REAL-TEMPORAL"
APPROVAL_FILE = EXP / "base19_eval" / "local_protected" / "APPROVAL_B19_04B_REAL.txt"
APPROVAL_PHRASE = "승인: BASE-19 04B 시간 처리 실제 자료 실행"
SAFETY_EVIDENCE = EXP / "base19_eval" / "outputs" / "temporal_safety" / "safety_tests.json"
REAL_ROOTS = [Path.home() / "medmap_ext_data", *[d / "Users" for d in sorted(Path("/mnt").glob("?"))]]   # 마운트된 모든 윈도우 드라이브의 사용자 폴더 차단
REAL_ALLOW = [Path.home() / "medmap_ext_data" / "cache" / "b19_conv" / "mimic4_labevents_dev.parquet",
              Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp" / "admissions.csv.gz"]
SYNTH_ROOT = EXP / "base19_eval" / "synthetic_temporal"
CODE_FILES = [HERE / "common.py", HERE / "guard.py", HERE / "run_real.py", HERE / "run_synthetic.py"]


class Refused(RuntimeError):
    pass


def in_test(start_value) -> bool:
    return start_value == "1" or "unittest" in sys.modules or "pytest" in sys.modules


def code_hash() -> str:
    h = hashlib.sha256()
    for f in CODE_FILES:
        h.update(f.read_bytes())
    return h.hexdigest()


def require_approval(path: Path | None = None) -> None:
    path = path or APPROVAL_FILE
    if not Path(path).is_file():
        raise Refused("APPROVAL_MISSING")
    t = Path(path).read_text(encoding="utf-8")
    if EXPERIMENT_ID not in t or APPROVAL_PHRASE not in t:
        raise Refused("APPROVAL_CONTENT_MISMATCH")


def require_safety_evidence(path: Path | None = None) -> None:
    path = path or SAFETY_EVIDENCE
    if not Path(path).is_file():
        raise Refused("SAFETY_EVIDENCE_MISSING")
    ev = json.loads(Path(path).read_text())
    if ev.get("code_hash") != code_hash():
        raise Refused("SAFETY_EVIDENCE_FOR_OTHER_CODE")
    if ev.get("n_tests") != 10 or ev.get("n_pass") != 10:
        raise Refused("SAFETY_TESTS_NOT_ALL_PASS")


def check_path(path, mode: str) -> Path:
    p = Path(path).resolve()
    G.guard_open(p)                                            # 봉인 경로(시험군 파일 등)
    is_real = any(str(p).startswith(str(r.resolve())) for r in REAL_ROOTS)
    if mode == "synthetic":
        if is_real:
            raise Refused("SYNTHETIC_RUNNER_REAL_PATH")
        return p
    if mode == "real":
        if p not in [a.resolve() for a in REAL_ALLOW]:
            raise Refused("REAL_PATH_NOT_ALLOWLISTED")
        return p
    raise Refused("BAD_MODE")


def subject_allowed(sid) -> bool:
    return G.mimic4_allowed(int(sid))


KEY_RX = re.compile(r"^[A-Za-z0-9_:.\-]{1,60}$")


def emit(obj):
    """숫자·불리언·None·(허용 키 사전/목록)만 통과. 문자열 값이 하나라도 있으면 거부(제한 자료 문자열 유출 차단)."""
    if obj is None or isinstance(obj, (bool, int, float)):
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if not isinstance(k, str) or not KEY_RX.match(k):
                raise Refused("EMIT_BAD_KEY")
            out[k] = emit(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [emit(v) for v in obj]
    raise Refused("EMIT_NON_NUMERIC_VALUE")
