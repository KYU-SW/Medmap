"""TEST2(다음 AKI 실험용 독립 시험군) 규칙 — 2026-12-03 BASE-12C 사후 감사에서 정의·잠금. 기존 split_guard_b12c.py 는 동결 파일이라 수정하지 않고 별도 파일.
TEST2 = BASE-12C 분할 DEV 환자 중 BASE-12C DEV 표본(t24_DEV_ref 3,000입원)에 쓰인 환자를 뺀 환자 가운데 sha256("B12E-TEST2|"+subject_id)[0] ∈ 0–7(50%).
TEST2 환자는 다음 개발·오류 분석·규칙 결정에 쓰지 않는다. 정본 = local_protected/split_test2.parquet(잠금 해시 outputs/test2_lock_public.json)."""
from __future__ import annotations
import hashlib
from functools import lru_cache
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]


def in_test2_hash(subject_id) -> bool:
    return hashlib.sha256(("B12E-TEST2|" + str(subject_id)).encode()).hexdigest()[0] in "01234567"


@lru_cache(maxsize=1)
def _t2() -> frozenset:
    import polars as pl
    return frozenset(pl.read_parquet(HERE / "local_protected/split_test2.parquet")["subject_id"])


def is_test2(subject_id) -> bool:
    return str(subject_id) in _t2()


def assert_dev2_only(subject_ids) -> None:
    import split_guard_b12c as SG
    bad = [s for s in subject_ids if is_test2(s) or not SG.is_dev(s)]
    if bad:
        raise PermissionError(f"다음 개발 코드에 TEST·TEST2·제외 환자 {len(bad)}명 — 사용 금지")
