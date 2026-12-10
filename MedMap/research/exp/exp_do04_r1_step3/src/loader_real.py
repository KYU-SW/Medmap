"""실데이터 원천 테이블 로더(v4 실제 분기 전용 — 관문 통과 뒤에만 호출, 실데이터에서 실행된 적 없음).

1 load_cohort_with_ids: 03A-R1 cohort(01A real_cases 관찰·DEV 해시 재확인·무작위 재키·T1 제외)를 그대로 쓰고,
  선택 방문(subject·stay·hadm·intime)을 도착 시각으로 StructCase 와 1:1 대응(같은 시각이 둘 이상이면 중단). 식별자는 메모리에만, 파일·로그에 쓰지 않는다.
2 load_tables: 그 환자들의 행만 스트리밍으로 걸러 읽는다(hosp: d_labitems·labevents·admissions·diagnoses_icd, ED: edstays·triage·vitalsign).
  필요한 열만 읽는다. 참조 기준(CTPA 판독·Ext-PE 라벨·note 테이블)은 읽지 않는다.
경로는 01A run_dev_pilot 의 H·ED 를 그대로 쓴다(인자로 바꿀 수 있음 — 합성 시험용).
"""
from __future__ import annotations

import collections
import csv
import gzip
import io
import zipfile

COLS = {"d_labitems": ["itemid", "label", "fluid"],
        "labevents": ["subject_id", "hadm_id", "itemid", "charttime", "storetime", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag", "comments"],
        "admissions": ["subject_id", "hadm_id", "admittime", "dischtime"], "diagnoses_icd": ["subject_id", "hadm_id", "icd_code", "icd_version"],
        "edstays": ["subject_id", "stay_id", "hadm_id", "intime", "outtime"],
        "triage": ["subject_id", "stay_id", "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "chiefcomplaint"],
        "vitalsign": ["subject_id", "stay_id", "charttime", "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp"]}
HOSP = ("d_labitems", "labevents", "admissions", "diagnoses_icd")
EDT = ("edstays", "triage", "vitalsign")


class LoaderError(RuntimeError):
    pass


def _gz(path, cols):
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            yield {c: r.get(c, "") for c in cols}


def _ed(zpath, name, cols):
    z = zipfile.ZipFile(zpath)
    n = [x for x in z.namelist() if x.endswith(f"/{name}.csv.gz")]
    if not n:
        raise LoaderError(f"ED 테이블 없음: {name}")
    with z.open(n[0]) as raw, io.TextIOWrapper(gzip.GzipFile(fileobj=raw), newline="") as f:
        for r in csv.DictReader(f):
            yield {c: r.get(c, "") for c in cols}


def load_tables(subjects: set, stays: set, hosp_dir, ed_zip) -> dict:
    out = {k: [] for k in COLS}
    for t in HOSP:
        for r in _gz(f"{hosp_dir}/{t}.csv.gz", COLS[t]):
            if t == "d_labitems" or r.get("subject_id") in subjects:
                out[t].append(r)
    for t in EDT:
        for r in _ed(ed_zip, t, COLS[t]):
            if r.get("stay_id") in stays or (t == "edstays" and r.get("subject_id") in subjects):
                out[t].append(r)
    return out


def per_patient(tables: dict, subject: str) -> dict:
    out = {"d_labitems": tables["d_labitems"]}
    for t, rows in tables.items():
        if t != "d_labitems":
            out[t] = [r for r in rows if r.get("subject_id") == subject]
    return out


def load_cohort_with_ids(log):
    import run_dev_pilot as P01
    from r1 import cohort as C
    chosen = {}
    orig = P01.choose_visits

    def obs(visits):
        ch, stat = orig(visits)
        chosen["v"] = [(v["subject"], v["stay"], v.get("hadm"), v["intime"]) for v in ch]
        return ch, stat
    P01.choose_visits = obs
    try:
        with C.observe_01a(P01) as cap:
            cases, flow = P01.real_cases(log)
    finally:
        P01.choose_visits = orig
    C.verify_dev_scope([s for s, _st, _h, _i in chosen["v"]])
    struct, chk, ext = C.to_struct(cases, cap)
    by_time = collections.defaultdict(list)
    for s, st, h, i in chosen["v"]:
        by_time[i].append((s, st, h))
    ids = {}
    for c in struct:
        cand = by_time.get(c.intime.replace(tzinfo=None)) or by_time.get(c.intime)
        if not cand or len(cand) != 1:
            raise LoaderError("방문 대응 실패(같은 도착 시각 중복 또는 없음) — 실행 중단")
        ids[c.case_key] = cand[0]
    del cases
    return struct, chk, ids
