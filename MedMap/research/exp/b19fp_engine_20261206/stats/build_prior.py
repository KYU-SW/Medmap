"""BASE-19 S3-a — 자체 통계 모델 1: 질환 기록 빈도 R_C(d) (ADD-1 1-2, 2026-12-04).

R_C(d) = 그 환자군 C 의 방문(입원·ED 방문·ICU 체류) 중 진단 코드가 개념 d(또는 d 의 하위 개념)에 해당하는 방문 수 / C 의 방문 수.
  - '기록 빈도'이지 발생 확률·사전 확률이 아님(ADD-1). 엔진은 후보 순위의 사전 정보로만 쓰고, 출력에 '기록 빈도'로 표시.
  - 코드 → 개념: UMLS MRCONSO 의 ICD9CM·ICD10CM 공식 코드(점 제거 일치) → CUI, 그 CUI 의 상위 개념(SNOMED·MSH·ICD10CM·NCI, 3단계까지)에도 같은 방문 1회 반영.
  - 환자 단위 군집: 방문 수와 함께 환자 수(n_pat)를 저장(같은 환자 반복 방문을 독립으로 보지 않음 — 불확실성 계산에 환자 수 사용).
환자군(개발 분할만, b19_guard):
  MIMIC4_INPT  MIMIC-IV hosp diagnoses_icd · 허용 환자(DEV2·EXTPE_DEV·DEMO)
  MIMIC4_ED    MIMIC-IV-ED diagnosis · 같은 허용 규칙
  MCMED_ED     MC-MED visits Dx_ICD10 · split TRAIN
  EICU_ICU     eICU diagnosis icd9code(ICD-9·ICD-10 둘 다) · 병원 해시 DEV
출력: ~/medmap_ext_data/cache/b19_stats/prior.sqlite (개념별 집계만 — 환자 단위 없음, 10 미만 칸도 저장하되 보고서에는 가림)
"""
from __future__ import annotations

import gzip
import io
import json
import sqlite3
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
import b19_guard as G  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats"
D = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror"))
HIER = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    code2cui = defaultdict(set)
    for cid, sysn, code in kb.execute("SELECT cid, sys, code FROM source_id WHERE sys IN ('ICD9CM','ICD10CM')"):
        code2cui[(sysn, code.replace(".", "").upper())].add(cid)
    par = defaultdict(set)
    q = f"SELECT child, parent FROM uhier WHERE sab IN ({','.join('?' * len(HIER))})"
    for c, p in kb.execute(q, HIER):
        par[c].add(p)
    anc_cache = {}

    def ancestors(c, depth=3):
        if c in anc_cache:
            return anc_cache[c]
        out, frontier = {c}, {c}
        for _ in range(depth):
            frontier = {p for x in frontier for p in par.get(x, ())} - out
            out |= frontier
        anc_cache[c] = out
        return out
    code_concepts = {}

    def concepts_of(sysn, code):
        k = (sysn, str(code).replace(".", "").strip().upper())
        if k not in code_concepts:
            s = set()
            cs = code2cui.get(k, set())
            if not cs and len(k[1]) > 3:  # 하위 코드가 UMLS 에 없으면 한 자리씩 줄여 가장 가까운 상위 코드
                for L in range(len(k[1]) - 1, 2, -1):
                    cs = code2cui.get((sysn, k[1][:L]), set())
                    if cs:
                        break
            for c in cs:
                s |= ancestors(c)
            code_concepts[k] = frozenset(s)
        return code_concepts[k]
    res = {}
    db = sqlite3.connect(OUT / "prior.sqlite")
    db.executescript("DROP TABLE IF EXISTS prior; DROP TABLE IF EXISTS cohort; CREATE TABLE prior(cohort TEXT, cid TEXT, n_visit INTEGER, n_pat INTEGER);"
                     "CREATE TABLE cohort(cohort TEXT PRIMARY KEY, n_visit INTEGER, n_pat INTEGER, note TEXT);")

    def tally(cohort, visits, note):
        """visits: dict visit_key → (patient_key, set(concepts))"""
        nv, npt = Counter(), defaultdict(set)
        pats = set()
        for vk, (pk, cs) in visits.items():
            pats.add(pk)
            for c in cs:
                nv[c] += 1
                npt[c].add(pk)
        db.executemany("INSERT INTO prior VALUES(?,?,?,?)", [(cohort, c, n, len(npt[c])) for c, n in nv.items()])
        db.execute("INSERT INTO cohort VALUES(?,?,?,?)", (cohort, len(visits), len(pats), note))
        db.commit()
        res[cohort] = {"n_visit": len(visits), "n_pat": len(pats), "n_concepts": len(nv)}
        print(cohort, res[cohort], flush=True)
    # MIMIC-IV hosp
    dx = pl.read_csv(D / "mimic_raw/mimiciv_3.1/hosp/diagnoses_icd.csv.gz", infer_schema=False)
    visits = {}
    allowed = {}
    for sid, hadm, _, code, ver in dx.iter_rows():
        s = int(sid)
        if s not in allowed:
            allowed[s] = G.mimic4_allowed(s)
        if not allowed[s]:
            continue
        v = visits.setdefault(hadm, (s, set()))
        v[1].update(concepts_of("ICD9CM" if ver == "9" else "ICD10CM", code))
    del dx
    tally("MIMIC4_INPT", visits, "MIMIC-IV 3.1 hosp diagnoses_icd, allowed subjects (DEV2/EXTPE_DEV/DEMO)")
    # MIMIC-IV-ED
    with zipfile.ZipFile(D / "mimic-iv-ed-2.2.zip") as z, z.open("mimic-iv-ed-2.2/ed/diagnosis.csv.gz") as f:
        ed = pl.read_csv(io.BytesIO(gzip.decompress(f.read())), infer_schema=False)
    visits = {}
    for sid, stay, _, code, ver, _t in ed.iter_rows():
        s = int(sid)
        if s not in allowed:
            allowed[s] = G.mimic4_allowed(s)
        if not allowed[s]:
            continue
        v = visits.setdefault(stay, (s, set()))
        v[1].update(concepts_of("ICD9CM" if ver == "9" else "ICD10CM", code))
    tally("MIMIC4_ED", visits, "MIMIC-IV-ED 2.2 diagnosis, allowed subjects")
    # MC-MED TRAIN
    mm = pl.read_csv(D / "mc-med/visits.csv", columns=["MRN", "CSN", "Dx_ICD10"], infer_schema=False)
    tr = {k for k, v in G.mcmed_split().items() if v == "TRAIN"}
    visits = {}
    for mrn, csn, codes in mm.iter_rows():
        try:
            c = int(csn)
        except (TypeError, ValueError):
            continue
        if c not in tr:
            continue
        v = visits.setdefault(c, (mrn, set()))
        for code in str(codes or "").split(","):
            if code.strip():
                v[1].update(concepts_of("ICD10CM", code))
    tally("MCMED_ED", visits, "MC-MED visits Dx_ICD10, split TRAIN")
    # eICU DEV 병원
    sp = pl.read_parquet(EXP / "base16_eval/local_protected/eicu_split.parquet")
    dev = dict((int(a), b) for a, b in sp.filter(pl.col("split") == "DEV").select(["patientunitstayid", "uniquepid"]).iter_rows())
    ei = pl.read_csv(Path.home() / "medmap_ext_data/eicu_crd_2.0/diagnosis.csv.gz", columns=["patientunitstayid", "icd9code"], infer_schema=False)
    visits = {}
    for stay, codes in ei.iter_rows():
        s = int(stay)
        if s not in dev or not codes:
            continue
        v = visits.setdefault(s, (dev[s], set()))
        for code in str(codes).split(","):
            code = code.strip().replace(".", "").upper()
            if code:
                v[1].update(concepts_of("ICD10CM" if code[0].isalpha() and code[0] not in "EV" else "ICD9CM", code))
    tally("EICU_ICU", visits, "eICU diagnosis icd9code (ICD-9/10), hospital-hash DEV")
    db.execute("CREATE INDEX i_p ON prior(cid, cohort)")
    db.commit()
    (OUT / "prior_summary.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
