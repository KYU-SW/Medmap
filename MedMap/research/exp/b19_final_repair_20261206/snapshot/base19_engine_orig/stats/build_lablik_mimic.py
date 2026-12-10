"""BASE-19 S3-b2 — 자체 통계 모델 2(입원): MIMIC-IV DEV2 질환별 검사 주문·가용·결과 분포 (2026-12-05).

환자군 MIMIC4_INPT: 허용 환자(b19_guard: DEV2·EXTPE_DEV·DEMO) 입원, 판단 시점 τ = 입원 + 24시간.
  주문 = τ 이전 해당 검사 행(charttime ≤ τ) 존재 · 가용 = storetime ≤ τ 이고 값 있음 · 결과 = 방문당 첫 가용 결과(flag='abnormal' + 기준범위로 높음/낮음/정상, 판정 불가 별도).
  질환 = 퇴원 진단 코드(라벨로만) → CUI → 상위 3단계. 검사 = itemid → 공통 검사 그룹(labs_b19). 자주 쓰는 검사 그룹 상위 150 만(검사별로 나눠 계산 — 메모리).
  주문 없음·대기·값 없음 = 정상 아님. 분모 30 방문 미만 질환 행은 저장 안 함.
출력: prior.sqlite lab_lik(cohort='MIMIC4_INPT') 추가(기존 MCMED_ED 행 유지). 실행: tools/safe_run.py 경유.
"""
from __future__ import annotations

import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402
import labs_b19 as LB  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
H = Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp"
HIER = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI")


def main():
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
        if k not in cache:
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
    adm = pl.read_csv(H / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime"], infer_schema=False)
    adm = adm.filter(pl.col("subject_id").map_elements(lambda s: G.mimic4_allowed(int(s)), return_dtype=pl.Boolean))
    adm = adm.with_columns([pl.col("hadm_id").cast(pl.Int64), pl.col("subject_id").cast(pl.Int64),
                            (pl.col("admittime").str.to_datetime() + pl.duration(hours=24)).alias("tau")])
    hadms = set(adm["hadm_id"].to_list())
    dx = pl.read_csv(H / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], infer_schema=False)
    hc = defaultdict(set)
    for h, code, ver in dx.iter_rows():
        h = int(h)
        if h in hadms:
            hc[h] |= concepts("ICD9CM" if ver == "9" else "ICD10CM", code)
    del dx
    rows = [(h, c) for h, cs in hc.items() for c in cs]
    hcon = pl.DataFrame({"hadm_id": [r[0] for r in rows], "cid": [r[1] for r in rows]})
    del rows
    nvis = hcon.group_by("cid").agg(pl.len().alias("n_vis_d"))
    pat = adm.select(["hadm_id", "subject_id"])
    npat = hcon.join(pat, on="hadm_id").group_by("cid").agg(pl.col("subject_id").n_unique().alias("n_pat_d"))
    keep_c = nvis.filter(pl.col("n_vis_d") >= 30).select("cid")
    hcon = hcon.join(keep_c, on="cid")
    item2g = {}
    for (code,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='MIMIC4'"):
        g = LB.lgid_of("MIMIC4", code)
        if g:
            item2g[int(code)] = g
    lf = pl.scan_csv(H / "labevents.csv.gz", infer_schema=False).select(
        ["hadm_id", "itemid", "charttime", "storetime", "valuenum", "ref_range_lower", "ref_range_upper", "flag"]).filter(pl.col("hadm_id").is_not_null())
    lf = lf.with_columns([pl.col("hadm_id").cast(pl.Int64, strict=False), pl.col("itemid").cast(pl.Int64, strict=False)])
    lf = lf.join(adm.select(["hadm_id", "tau"]).lazy(), on="hadm_id")
    lf = lf.with_columns([pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False)])
    lf = lf.filter(pl.col("charttime") <= pl.col("tau"))
    lf = lf.with_columns(pl.col("itemid").replace_strict(item2g, default=None).alias("lgid")).filter(pl.col("lgid").is_not_null())
    ev = lf.collect(engine="streaming")
    avail = (pl.col("storetime") <= pl.col("tau")) & pl.col("valuenum").is_not_null()
    ev = ev.with_columns(avail.alias("avail")).sort(["hadm_id", "lgid", "storetime"])
    first = ev.group_by(["hadm_id", "lgid"]).agg([pl.col("avail").any().alias("any_avail"),
                                                  pl.col("valuenum").filter(avail).first().alias("v"),
                                                  pl.col("ref_range_lower").filter(avail).first().alias("lo"),
                                                  pl.col("ref_range_upper").filter(avail).first().alias("hi"),
                                                  pl.col("flag").filter(avail).first().alias("flag")])
    del ev

    def st(v, lo, hi, flag, av):
        if not av:
            return "ORDERED"
        f = lambda x: float(x) if x not in (None, "") else None  # noqa: E731
        try:
            return LB.interpret(f(v), None, f(lo), f(hi), flag=flag if flag else None)
        except (TypeError, ValueError):
            return "UNKNOWN"
    first = first.with_columns(pl.struct(["v", "lo", "hi", "flag", "any_avail"]).map_elements(
        lambda s: st(s["v"], s["lo"], s["hi"], s["flag"], s["any_avail"]), return_dtype=pl.Utf8).alias("st")).select(["hadm_id", "lgid", "st"])
    topg = first.group_by("lgid").agg(pl.len().alias("n")).sort("n", descending=True).head(150)["lgid"].to_list()
    db = sqlite3.connect(OUT)
    db.execute("DELETE FROM lab_lik WHERE cohort='MIMIC4_INPT'")
    N = adm.height
    for g in topg:
        sub = first.filter(pl.col("lgid") == g)
        j = sub.join(hcon, on="hadm_id")
        agg = j.group_by("cid").agg([pl.len().alias("n_ord"),
                                     (pl.col("st") != "ORDERED").sum().alias("n_avail"),
                                     (pl.col("st") == "ABNORMAL_HIGH").sum().alias("hi"), (pl.col("st") == "ABNORMAL_LOW").sum().alias("lo"),
                                     (pl.col("st") == "ABNORMAL").sum().alias("ab"), (pl.col("st") == "NORMAL").sum().alias("no"),
                                     (pl.col("st") == "UNKNOWN").sum().alias("unk")])
        agg = agg.join(nvis, on="cid").join(npat, on="cid")
        out = [("MIMIC4_INPT", c, g, nv, npd, no_, no_, na, hi, lo, ab, nm, uk) for c, no_, na, hi, lo, ab, nm, uk, nv, npd in
               agg.select(["cid", "n_ord", "n_avail", "hi", "lo", "ab", "no", "unk", "n_vis_d", "n_pat_d"]).iter_rows()]
        tot = sub.select([pl.len().alias("a"), (pl.col("st") != "ORDERED").sum().alias("b"), (pl.col("st") == "ABNORMAL_HIGH").sum().alias("c"),
                          (pl.col("st") == "ABNORMAL_LOW").sum().alias("d"), (pl.col("st") == "ABNORMAL").sum().alias("e"),
                          (pl.col("st") == "NORMAL").sum().alias("f"), (pl.col("st") == "UNKNOWN").sum().alias("g")]).row(0)
        out.append(("MIMIC4_INPT", "ALL", g, N, adm["subject_id"].n_unique(), tot[0], tot[0], tot[1], tot[2], tot[3], tot[4], tot[5], tot[6]))
        db.executemany("INSERT INTO lab_lik VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", out)
        db.commit()


if __name__ == "__main__":
    main()
