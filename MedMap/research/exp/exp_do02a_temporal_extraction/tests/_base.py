"""테스트 공통: 실데이터 가드를 '가장 먼저' 설치하고 합성 fixture 만 제공한다.

모든 테스트 모듈은 첫 줄에서 `from _base import ...` 를 해야 한다(test_guard 가 이를 검사).
합성 시각은 2150년(가명 MIMIC 시각대와 비슷한 형태의 가상 시각), 환자 키는 'SYN-' 접두사.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
for _p in (str(PKG), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import data_guard  # noqa: E402

data_guard.install()

import _paths  # noqa: E402,F401
import extractor as X  # noqa: E402
import time_policy as TP  # noqa: E402

UTC = timezone.utc
ARRIVAL = datetime(2150, 3, 1, 10, 0, tzinfo=UTC)
T1 = ARRIVAL + timedelta(hours=3)            # 합성 판단 시점(01A 의 T1 = 첫 CTPA charttime − 1초 를 흉내)
BEFORE = T1 - timedelta(hours=1)
AFTER = T1 + timedelta(hours=1)


def syn_doc(source_id: str = "SYN-DOC-1", *, available_at=BEFORE, patient="SYN-P1", source_type="SYNTHETIC", **kw):
    return TP.DocumentMeta(source_id, source_type, patient, available_at=available_at, is_synthetic=True, **kw)


def extract(text: str, doc=None, decision_time=T1, **kw):
    return X.extract_document(doc or syn_doc(), text, decision_time, **kw)


def only(evs, key):
    got = [e for e in evs if e.provenance.get("concept_key") == key]
    assert len(got) == 1, f"expected exactly one {key}, got {[(e.provenance.get('concept_key'), e.original_concept) for e in evs]}"
    return got[0]


def keys(evs):
    return sorted(e.provenance.get("concept_key") for e in evs)
