"""BASE-19 S3-c fold — build_cclik.py 와 같은 집계를 환자 단위 5분할(fold = md5('B19K|'+환자))로 나눠 저장 (2026-12-05, 79회차, k 의 DEV 선택용).
기존 cc_lik 표는 건드리지 않고 cc_lik_fold(쌍 n_df)·cc_marg_fold(질환 n_d·소견 n_f·전체 N) 표에만 쓴다. 아래는 원 설명.

BASE-19 S3-c — 자체 통계 모델 3: 주호소(기록된 증상) ↔ 질환 (ADD-1 1-2 의 S/M 계열, 2026-12-04).

환자군: MCMED_ED(MC-MED TRAIN visits.CC ↔ Dx_ICD10) · MIMIC4_ED(MIMIC-IV-ED triage.chiefcomplaint ↔ ED diagnosis, 허용 환자 DEV2·EXTPE_DEV·DEMO).
주호소 문자열 → 통합 개념: extractor_b19(영어, PRESENT·환자 경험만). 질환: ICD → CUI → 상위 3단계(build_prior 규칙).
저장(집계): cc_lik(cohort, cid=질환, fcid=소견, n_df=그 질환 방문 중 주호소에 소견이 기록된 방문, n_d=질환 방문, n_f=소견 기록 방문, N=전체 방문, n_pat_df)
뜻: P(주호소에 f 기록 | d) — 증상 발생 확률이 아니라 '주호소로 기록될 확률'. 기록 안 됨 = 결측(음성 아님) — 부정 근거로 쓰지 않음.
실행: tools/safe_run.py 경유(제한 자료). 화면 출력 없음 — 결과 숫자는 저장된 표 집계로만 확인.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import re
import sqlite3
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
D = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror"))
HIER = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI")


def main():
    import extractor_b19 as X
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    code2cui = defaultdict(set)
    for cid, sysn, code in kb.execute("SELECT cid, sys, code FROM source_id WHERE sys IN ('ICD9CM','ICD10CM')"):
        code2cui[(sysn, code.replace(".", "").upper())].add(cid)
    par = defaultdict(set)
    for c, p in kb.execute(f"SELECT child, parent FROM uhier WHERE sab IN ({','.join('?' * len(HIER))})", HIER):
        par[c].add(p)
    cache = {}

    def concepts(sysn, code):
        k = (sysn, str(code).replace(".", "").strip().upper())
        if k in cache:
            return cache[k]
        cs = code2cui.get(k, set())
        for L in range(len(k[1]) - 1, 2, -1):
            if cs:
                break
            cs = code2cui.get((sysn, k[1][:L]), set())
        out, fr = set(cs), set(cs)
        for _ in range(3):
            fr = {p for x in fr for p in par.get(x, ())} - out
            out |= fr
        cache[k] = frozenset(out)
        return cache[k]
    cc_cache = {}

    def cc_concepts(cc):
        cc = str(cc or "").strip()
        if not cc:
            return frozenset()
        if cc not in cc_cache:
            evs = X.extract(cc.lower(), "", "cc")
            cc_cache[cc] = frozenset(e.concept_id for e in evs if e.assertion_status == "PRESENT" and e.experiencer == "PATIENT"
                                     and e.sense_status != "AMBIGUOUS" and e.concept_type in ("finding", "disease"))
        return cc_cache[cc]
    cohorts = {}
    # MC-MED
    tr = {k for k, v in G.mcmed_split().items() if v == "TRAIN"}
    vis = pl.read_csv(D / "mc-med/visits.csv", columns=["MRN", "CSN", "CC", "Dx_ICD10"], infer_schema=False)
    rows = []
    for mrn, csn, cc, dx in vis.iter_rows():
        try:
            c = int(csn)
        except (TypeError, ValueError):
            continue
        if c not in tr:
            continue
        ds = set()
        for code in str(dx or "").split(","):
            if code.strip():
                ds |= concepts("ICD10CM", code)
        rows.append((mrn, cc_concepts(cc), ds))
    cohorts["MCMED_ED"] = rows
    del vis
    # MIMIC-IV-ED
    with zipfile.ZipFile(D / "mimic-iv-ed-2.2.zip") as z:
        with z.open("mimic-iv-ed-2.2/ed/triage.csv.gz") as f:
            tri = pl.read_csv(io.BytesIO(gzip.decompress(f.read())), columns=["subject_id", "stay_id", "chiefcomplaint"], infer_schema=False)
        with z.open("mimic-iv-ed-2.2/ed/diagnosis.csv.gz") as f:
            dg = pl.read_csv(io.BytesIO(gzip.decompress(f.read())), columns=["stay_id", "icd_code", "icd_version"], infer_schema=False)
    dx_of = defaultdict(set)
    for stay, code, ver in dg.iter_rows():
        dx_of[stay] |= concepts("ICD9CM" if ver == "9" else "ICD10CM", code)
    rows = []
    for sid, stay, cc in tri.iter_rows():
        if not G.mimic4_allowed(sid):
            continue
        rows.append((sid, cc_concepts(cc), dx_of.get(stay, set())))
    cohorts["MIMIC4_ED"] = rows
    db = sqlite3.connect(OUT)
    db.execute("CREATE TABLE IF NOT EXISTS cc_lik_fold(cohort TEXT, cid TEXT, fcid TEXT, fold INT, n_df INT)")
    db.execute("CREATE TABLE IF NOT EXISTS cc_marg_fold(cohort TEXT, kind TEXT, id TEXT, fold INT, n INT)")

    def fold_of(pk):
        return int(hashlib.md5(f"B19K|{pk}".encode()).hexdigest()[:8], 16) % 5
    for coh, rows in cohorts.items():
        db.execute("DELETE FROM cc_lik_fold WHERE cohort=?", (coh,))
        db.execute("DELETE FROM cc_marg_fold WHERE cohort=?", (coh,))
        ndt = Counter()
        nd, nf, ndf, nN = Counter(), Counter(), Counter(), Counter()
        for pk, fs, ds in rows:
            fo = fold_of(pk)
            nN[fo] += 1
            for d in ds:
                nd[(d, fo)] += 1
                ndt[d] += 1
            for f in fs:
                nf[(f, fo)] += 1
                for d in ds:
                    ndf[(d, f, fo)] += 1
        keep = {d for d, n in ndt.items() if n >= 30}   # cc_lik 와 같은 저장 기준(질환 방문 30 이상)
        db.executemany("INSERT INTO cc_lik_fold VALUES(?,?,?,?,?)", [(coh, d, f, fo, n) for (d, f, fo), n in ndf.items() if d in keep])
        marg = [(coh, "d", d, fo, n) for (d, fo), n in nd.items() if d in keep] + [(coh, "f", f, fo, n) for (f, fo), n in nf.items()] \
            + [(coh, "N", "ALL", fo, n) for fo, n in nN.items()]
        db.executemany("INSERT INTO cc_marg_fold VALUES(?,?,?,?,?)", marg)
        db.commit()
    db.execute("CREATE INDEX IF NOT EXISTS i_ccf ON cc_lik_fold(cohort, cid)")
    db.commit()


if __name__ == "__main__":
    main()
