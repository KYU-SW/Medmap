"""합성 테스트·import 중 실제 의료 데이터 접근 차단(방어 계층).

방법: 파이썬 표준 감사 훅(sys.addaudithook, PEP 578)으로 'open' 이벤트를 검사해 금지 경로면 DataAccessBlocked 를 던진다.
- 환자·제한 데이터(MIMIC·MC-MED·Ext-PE·봉인·holdout·제한 폴더) 경로: 항상 차단.
- set_block_official_raw(True) 이면 UMLS·SNOMED 원본 대용량 파일도 차단(합성 테스트는 사전 추출 ID 파일만 쓴다).
감사 훅은 한 번 등록하면 해제할 수 없다(차단을 끄는 API 없음). 패키지 코드에는 환자 데이터 경로·로더 자체가 없고,
정적 검사 테스트(test_data_guard)가 소스에 그런 경로가 없는지 함께 확인한다.
"""
from __future__ import annotations

import os
import sys

PATIENT_DATA_PATTERNS = ("mimic", "physionet", "mc-med", "mc_med", "mcmed", "ext_pe", "ext-pe", "extpe", "holdout", "sealed",
                         "medmap_restricted", "/restricted/")
OFFICIAL_RAW_PATTERNS = ("/umls/2026aa/", "mrconso", "mrrel.rrf", "/snomed/snomedct_", "sct2_")


class DataAccessBlocked(PermissionError):
    pass


_state = {"installed": False, "official": False}


def check_path(path) -> None:
    """금지 경로면 DataAccessBlocked. 패키지 내부 파일 읽기도 이 함수를 먼저 거친다."""
    try:
        p = os.fspath(path)
    except TypeError:
        return
    if isinstance(p, bytes):
        p = p.decode("utf-8", "ignore")
    low = str(p).lower()
    for pat in PATIENT_DATA_PATTERNS:
        if pat in low:
            raise DataAccessBlocked(f"환자·제한 데이터 경로 차단({pat}): 합성 테스트·import 에서는 실제 의료 데이터를 열 수 없음")
    if _state["official"]:
        for pat in OFFICIAL_RAW_PATTERNS:
            if pat in low:
                raise DataAccessBlocked(f"공식 원본 대용량 파일 차단({pat}): 합성 테스트는 사전 추출 ID 파일만 사용")


def _hook(event, args):
    if event == "open" and args:
        check_path(args[0])


def install(block_official_raw: bool = True) -> None:
    """감사 훅 등록(프로세스당 1회). 차단 범위는 강화만 가능(공식 원본 차단을 켠 뒤 끄지 않는다)."""
    _state["official"] = _state["official"] or bool(block_official_raw)
    if not _state["installed"]:
        sys.addaudithook(_hook)
        _state["installed"] = True


def is_installed() -> bool:
    return _state["installed"]


def official_raw_blocked() -> bool:
    return _state["official"]
