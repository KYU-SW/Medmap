"""BASE-12C 분할 규칙(코드 = 정본). 개발 코드는 is_dev() 가 참인 환자만 쓴다. 시험군은 개선판 동결 후 1회 평가에서만 연다.
TEST = sha256("RENAL07|"+subject_id)[0] ∈ c–f (BASE-07A 정의, 미사용 보류) − 제외집합.
제외 = MIMIC Demo 100 · MIMIC-IV-Ext-PE 전체 · NBI 코호트(ED 진단 ACS·PE·PERI) — 개발·평가에 환자 단위로 쓰인 적 있음.
제외 목록 정본 = local_protected/split_b12c.parquet(잠금 해시는 outputs/test_lock_b12c_public.json)."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def in_holdout_hash(subject_id) -> bool:
    return hashlib.sha256(("RENAL07|" + str(subject_id)).encode()).hexdigest()[0] in "cdef"


@lru_cache(maxsize=1)
def _split() -> dict:
    import polars as pl
    d = pl.read_parquet(HERE / "local_protected/split_b12c.parquet")
    return dict(zip(d["subject_id"], d["split"]))


def split_of(subject_id) -> str:
    return _split().get(str(subject_id), "UNKNOWN")


def is_dev(subject_id) -> bool:
    return split_of(subject_id) == "DEV"


def assert_dev_only(subject_ids) -> None:
    bad = [s for s in subject_ids if not is_dev(s)]
    if bad:
        raise PermissionError(f"개발 코드에 DEV 아닌 환자 {len(bad)}명 — 시험군·제외 환자 사용 금지")
