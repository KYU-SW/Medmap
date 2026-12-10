"""실데이터 접근 차단 가드 재사용(02A data_guard + 02B data_guard). 02A 폴더를 sys.path 에 넣지 않고 파일 경로로 로드한다
(02A 의 evaluation.py 등 모듈 이름 충돌 방지). install_all() 은 테스트·합성 실행기에서만 호출한다(감사 훅은 해제 불가)."""
from __future__ import annotations

import importlib.util
import sys

from . import _paths

_spec = importlib.util.spec_from_file_location("do02a_data_guard", _paths.EXP / "exp_do02a_temporal_extraction" / "data_guard.py")
G02A = importlib.util.module_from_spec(_spec)
sys.modules["do02a_data_guard"] = G02A
_spec.loader.exec_module(G02A)

from ontology import data_guard as G02B  # noqa: E402


def install_all() -> None:
    G02A.install()
    G02B.install(block_official_raw=True)


def installed() -> bool:
    return G02A.installed() and G02B.is_installed()
