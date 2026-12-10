"""BASE-19 자료 분할·봉인 가드 (2026-12-04). 모든 BASE-19 코드는 환자 자료를 읽을 때 이 모듈로 허용 여부를 판정한다.

MIMIC-IV 계열(hosp·icu·Note·ED·ECG·Ext-PE·심장질환 확장): mimic4_label() 규칙 — BASE-12C 분할·TEST2 잠금 파일·RENAL07 해시·
  NBI 코호트 정의·Ext-PE DEV 해시(이전 세션 규칙 그대로). 허용 = DEV2·EXTPE_DEV·DEMO(모두 이전 사용 이력 있음 = 독립 아님).
MC-MED: split_chrono_{train,val,test}.csv → TRAIN 개발 · VAL 평가 · TEST 봉인.
eICU: base16_eval/local_protected/eicu_split.parquet 병원 해시 DEV/EVAL.
DDXPlus 공식 test·BASE-12C TEST·TEST2·MC-MED TEST 경로는 열면 예외(guard_open).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

EXP = Path(__file__).resolve().parents[2]
B12 = EXP / "base12_eval_design" / "local_protected"
MCMED = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med"))
FORBIDDEN_SUBSTR = ("split_test2.parquet_OPEN", "release_test_patients", "/mc-med/split_chrono_test", "test_patients")


LP = Path(__file__).resolve().parents[1] / "local_protected"


def _h(prefix: str, sid) -> str:
    import hashlib
    return hashlib.sha256((prefix + str(sid)).encode()).hexdigest()[0]


@lru_cache(maxsize=1)
def _b12c_rows() -> dict:
    import polars as pl
    a = pl.read_parquet(B12 / "admissions_b12c.parquet", columns=["subject_id", "split"]).unique()
    out = {}
    for sid, sp in a.iter_rows():
        out.setdefault(int(sid), set()).add(sp)
    return out


@lru_cache(maxsize=1)
def _test2() -> frozenset:
    import polars as pl
    return frozenset(int(x) for x in pl.read_parquet(B12 / "split_test2.parquet")["subject_id"].to_list())


@lru_cache(maxsize=1)
def _nbi() -> frozenset:
    """BASE-12C 와 같은 정의(ED 진단 ACS·PE·PERI, cohort_feasibility_b12c.NBI)의 NBI 코호트 환자 — 다른 연구(safety-net NBI) 봉인 상위 집합."""
    import gzip, io, re, zipfile
    import polars as pl
    cache = LP / "nbi_subjects_b12cdef.parquet"
    if cache.exists():
        return frozenset(pl.read_parquet(cache)["subject_id"].to_list())
    import sys
    sys.path.insert(0, str(EXP / "base12_eval_design" / "tools"))
    import cohort_feasibility_b12c as CF  # 상수만 사용(동결 파일, 수정 없음)
    out = set()
    with zipfile.ZipFile(CF.ED_ZIP) as z, z.open("mimic-iv-ed-2.2/ed/diagnosis.csv.gz") as fh:
        dg = pl.read_csv(io.BytesIO(gzip.decompress(fh.read())), columns=["subject_id", "icd_code", "icd_version"],
                         schema_overrides={"icd_code": pl.Utf8, "icd_version": pl.Utf8, "subject_id": pl.Int64})
    pats = [(v, re.compile(p)) for cl in CF.NBI.values() for v, ps in cl.items() for p in ps]
    for sid, c, v in dg.iter_rows():
        c = (c or "").replace(".", "").strip()
        if any(str(v) == vv and rx.match(c) for vv, rx in pats):
            out.add(int(sid))
    LP.mkdir(parents=True, exist_ok=True)
    pl.DataFrame({"subject_id": sorted(out)}).write_parquet(cache)
    return frozenset(out)


@lru_cache(maxsize=1)
def _extpe() -> frozenset:
    import polars as pl
    return frozenset(int(x) for x in pl.read_csv(Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/MIMIC-IV-Ext-PE.csv")), columns=["subject_id"])["subject_id"].unique().to_list())


@lru_cache(maxsize=1)
def _demo() -> frozenset:
    import polars as pl
    return frozenset(int(x) for x in pl.read_csv(Path.home() / "medmap_b10a_data/mimic_demo_hosp/patients.csv.gz", columns=["subject_id"])["subject_id"].to_list())


def mimic4_label(subject_id) -> str:
    """보수적 판정(먼저 걸리는 봉인이 우선):
    SEALED_NBI(NBI 코호트) > EXTPE_DEV(Ext-PE 해시 0~3, 이전 사용) / SEALED_EXTPE_TEST(Ext-PE 나머지) > DEMO >
    TEST(BASE-12C 분할 TEST 또는 RENAL07 해시 c~f) > TEST2(분할 표 TEST2, 또는 분할 표 밖 환자의 B12E-TEST2 해시 0~7) > DEV2."""
    s = int(subject_id)
    if s in _nbi():
        return "SEALED_NBI"
    if s in _extpe():
        return "EXTPE_DEV" if _h("EXTPE|", s) in "0123" else "SEALED_EXTPE_TEST"
    if s in _demo():
        return "DEMO"
    rows = _b12c_rows().get(s)
    if (rows and "TEST" in rows) or _h("RENAL07|", s) in "cdef":
        return "TEST"
    if s in _test2() or (rows is None and _h("B12E-TEST2|", s) in "01234567"):
        return "TEST2"
    return "DEV2"


def mimic4_allowed(subject_id) -> bool:
    return mimic4_label(subject_id) in ("DEV2", "EXTPE_DEV", "DEMO")


@lru_cache(maxsize=1)
def mcmed_split() -> dict:
    """CSN(int) → 'TRAIN' | 'VAL' (TEST 파일은 열지 않는다 — TRAIN·VAL 에 없는 CSN 은 'UNKNOWN_OR_TEST')."""
    out = {}
    for name, lab in (("split_chrono_train.csv", "TRAIN"), ("split_chrono_val.csv", "VAL")):
        for line in (MCMED / name).read_text().splitlines():  # 머리글 없음(첫 줄부터 CSN)
            v = line.split(",")[0].strip()
            if v.isdigit():
                out[int(v)] = lab
    return out


def mcmed_label(csn) -> str:
    return mcmed_split().get(int(csn), "UNKNOWN_OR_TEST")


def guard_open(path) -> None:
    p = str(path)
    for s in FORBIDDEN_SUBSTR:
        if s in p:
            raise PermissionError(f"BASE-19 봉인 경로 열기 금지: {p}")
