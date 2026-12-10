"""실데이터 실행 차단(01B UNITTEST_NEVER 사고 재발 방지).

EXP-DO-04 에는 실데이터 실행기가 없다. 향후 EXP-DO-04-R1 실행기는 첫 줄에서 require_realdata_authorization() 을 호출해야 하며,
세 조건(명시 플래그 + RG RUN + 실제 사용자 승인 파일) 중 하나라도 없으면 거부한다. 테스트 프로세스에서는 무조건 거부한다.
이전 실험(03A-R1) 승인은 이 실험에 적용하지 않는다.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


class RealDataRefused(RuntimeError):
    pass


def _in_test() -> bool:
    return (os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA") == "1" or "unittest" in sys.modules or "pytest" in sys.modules)


def refuse_if_test() -> None:
    if _in_test():
        raise RealDataRefused("테스트·import 과정에서는 실데이터 실행 금지")


def require_realdata_authorization(flag: bool, rg_lock: Path, approval_file: Path, experiment_id: str = "EXP-DO-04-R1") -> None:
    refuse_if_test()
    if not flag:
        raise RealDataRefused("명시 플래그(--i-have-approval) 없음")
    if not Path(rg_lock).is_file():
        raise RealDataRefused("Research Guardian RUN(protocol.lock.json) 없음")
    if not Path(approval_file).is_file() or experiment_id not in Path(approval_file).read_text(encoding="utf-8"):
        raise RealDataRefused(f"{experiment_id} 사용자 승인 파일 없음(이전 실험 승인 재사용 금지)")
