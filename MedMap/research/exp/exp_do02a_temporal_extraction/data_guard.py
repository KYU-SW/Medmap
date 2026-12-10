"""실데이터 접근 차단 가드(합성 테스트·import·빌드 단계용).

sys.addaudithook 으로 파이썬 수준의 파일 열기·디렉터리 나열·하위 프로세스 실행을 감시하고,
금지 경로(실제 제한 의료 데이터·봉인 결과)에 닿으면 즉시 RealDataAccessBlocked 를 던진다.

- 감사 훅은 한 번 설치하면 제거할 수 없다(파이썬 사양). 그래서 테스트 프로세스에서만 install() 한다.
- 실데이터 실행기(run_realdata.py)는 이 가드를 설치하지 않는다. 대신 3중 승인 검사를 통과해야 한다.
- 차단 시도는 BLOCK_LOG(메모리)에 남아 테스트가 '시도 자체'를 검증할 수 있다.
- 한계: C 확장이 파이썬 open 을 거치지 않고 직접 여는 경우, 셸 리다이렉션 등은 잡지 못한다(확인 필요 항목으로 문서화).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HOME = Path.home()
# 금지 경로 접두사(문자열 비교, 정규화 후). 새 데이터 위치가 생기면 여기에 추가.
FORBIDDEN_PREFIXES: tuple[str, ...] = (
    "<WINDOWS_HOME>/Downloads",            # MIMIC-IV·ED·Note·Ext-PE·MC-MED·ER-REASON 원본
    str(HOME / "medmap-exp-do01-prep" / "data_validation_20261123" / "results"),
)
FORBIDDEN_NAME_PREFIXES: tuple[str, ...] = ("medmap_exp_", "medmap_er_reason_", "medmap_graph_shift_sealed",
                                            "medmap_model_root_cause_sealed", "medmap_public_risk_sealed")

BLOCK_LOG: list[tuple[str, str]] = []
_INSTALLED = False


class RealDataAccessBlocked(PermissionError):
    pass


def is_forbidden_path(p) -> bool:
    if p is None or isinstance(p, int):
        return False
    try:
        s = os.fsdecode(p)
    except TypeError:
        return False
    try:
        s_abs = os.path.abspath(os.path.expanduser(s))
    except (ValueError, OSError):
        s_abs = s
    if any(s_abs == pre or s_abs.startswith(pre.rstrip("/") + "/") for pre in FORBIDDEN_PREFIXES):
        return True
    home = str(HOME).rstrip("/") + "/"
    if s_abs.startswith(home):
        first = s_abs[len(home):].split("/", 1)[0]
        if any(first.startswith(n) for n in FORBIDDEN_NAME_PREFIXES):
            return True
    return False


def _args_forbidden(args) -> bool:
    if args is None:
        return False
    if isinstance(args, (str, bytes, os.PathLike)):
        args = [args]
    try:
        items = list(args)
    except TypeError:
        return False
    for a in items:
        if isinstance(a, (str, bytes, os.PathLike)):
            s = os.fsdecode(a)
            if is_forbidden_path(s) or any(pre in s for pre in FORBIDDEN_PREFIXES):
                return True
            for part in s.replace("'", " ").replace('"', " ").split():
                if part.startswith(("/", "~")) and is_forbidden_path(part):
                    return True
    return False


def _hook(event: str, args: tuple) -> None:
    if event == "open":
        path = args[0] if args else None
        if is_forbidden_path(path):
            BLOCK_LOG.append((event, os.fsdecode(path)))
            raise RealDataAccessBlocked(f"DO02A_GUARD: real-data path blocked: {path}")
    elif event in ("os.listdir", "os.scandir", "os.chdir", "os.stat"):
        path = args[0] if args else None
        if is_forbidden_path(path):
            BLOCK_LOG.append((event, os.fsdecode(path)))
            raise RealDataAccessBlocked(f"DO02A_GUARD: real-data path blocked ({event}): {path}")
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
        flat = []
        for a in args:
            if isinstance(a, (list, tuple)):
                flat.extend(a)
            else:
                flat.append(a)
        if _args_forbidden(flat):
            BLOCK_LOG.append((event, repr(flat)[:200]))
            raise RealDataAccessBlocked(f"DO02A_GUARD: subprocess touching real data blocked: {event}")


def install() -> None:
    """테스트 프로세스에서 1회 설치(멱등)."""
    global _INSTALLED
    if not _INSTALLED:
        sys.addaudithook(_hook)
        _INSTALLED = True


def installed() -> bool:
    return _INSTALLED
