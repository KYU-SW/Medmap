"""BASE-19 S3-b — 자체 통계 모델 2: 질환별 검사 주문·결과 가용·결과 분포 (ADD-1 1-2·1-4·1-5, 2026-12-04).

환자군 MCMED_ED(MC-MED TRAIN 방문, 판단 시점 τ = 응급실 퇴실(Dispo_time) — 그 이전 결과만 '가용'):
  방문 단위, 질환 d = 방문 진단 코드(ICD-10 → CUI → 상위 3단계, build_prior 와 같은 규칙), 검사 g = 공통 검사 그룹(lab_name MCMED → labs_b19 그룹).
  n_vis_d      d 방문 수, n_pat_d 환자 수
  n_ord        d 방문 중 g 주문 행이 있는 방문(주문률 O = n_ord / n_vis_d)
  n_avail      d 방문 중 g 결과가 τ 이전 가용(Result_time ≤ τ, 값 있음)인 방문(가용률 = n_avail / n_ord)
  n_high/n_low/n_norm/n_abn_unk  가용 결과(방문당 첫 결과) 분포 — 이상 판정 = 자료 이상 표지 + 기준범위(labs_b19.interpret), 판정 불가는 n_abn_unk
  같은 값을 전체 환자군(ALL) 행으로도 저장 → 비교군(¬d) = ALL − d.
  주문 없음·결과 대기·값 없음은 정상/음성에 넣지 않는다.
출력: ~/medmap_ext_data/cache/b19_stats/prior.sqlite 의 lab_lik 표(집계만). 실행은 tools/safe_run.py 경유(제한 자료).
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
MC = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med"))
HIER = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI")


def main():
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    code2cui = defaultdict(set)
    for cid, code in kb.execute("SELECT cid, code FROM source_id WHERE sys='ICD10CM'"):
        code2cui[code.replace(".", "").upper()].add(cid)
    par = defaultdict(set)
    for c, p in kb.execute(f"SELECT child, parent FROM uhier WHERE sab IN ({','.join('?' * len(HIER))})", HIER):
        par[c].add(p)
    cache = {}

    def concepts(code):
        k = code.replace(".", "").strip().upper()
        if k in cache:
            return cache[k]
        cs = code2cui.get(k, set())
        for L in range(len(k) - 1, 2, -1):
            if cs:
                break
            cs = code2cui.get(k[:L], set())
        out, fr = set(cs), set(cs)
        for _ in range(3):
            fr = {p for x in fr for p in par.get(x, ())} - out
            out |= fr
        cache[k] = frozenset(out)
        return cache[k]
    tr = {k for k, v in G.mcmed_split().items() if v == "TRAIN"}
    vis = pl.read_csv(MC / "visits.csv", columns=["MRN", "CSN", "Dx_ICD10", "Dispo_time"], infer_schema=False)
    vinfo = {}
    for mrn, csn, dx, dispo in vis.iter_rows():
        try:
            c = int(csn)
        except (TypeError, ValueError):
            continue
        if c in tr:
            ds = set()
            for code in str(dx or "").split(","):
                if code.strip():
                    ds |= concepts(code)
            vinfo[c] = (mrn, ds, dispo)
    del vis
    gmap = {}
    for (name,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='MCMED'"):
        gmap[name] = LB.lgid_of("MCMED", name)
    lf = pl.scan_csv(MC / "labs.csv", infer_schema=False).select(["CSN", "Component_name", "Result_time", "Component_value", "Component_abnormal",
                                                                    "Component_nml_low", "Component_nml_high", "Order_time"])
    lf = lf.with_columns(pl.col("CSN").cast(pl.Int64, strict=False)).filter(pl.col("CSN").is_in(list(tr)))
    labs = lf.sort(["CSN", "Component_name", "Result_time"]).collect(engine="streaming")
    per = {}  # (csn, g) → state
    for csn, comp, rtime, val, abn, lo, hi, otime in labs.iter_rows():
        g = gmap.get(comp)
        if not g or csn not in vinfo:
            continue
        key = (csn, g)
        dispo = vinfo[csn][2]
        avail = bool(rtime) and (not dispo or rtime <= dispo) and val not in (None, "")
        if key in per and per[key] != "ORDERED":
            continue
        if not avail:
            per.setdefault(key, "ORDERED")
            continue
        try:
            v = float(val)
        except (TypeError, ValueError):
            v = None
        def fnum(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None
        st = LB.interpret(v, None, fnum(lo), fnum(hi), flag=abn if abn not in (None, "", "N", "n") else None)
        per[key] = st
    del labs
    agg = defaultdict(lambda: [0, set(), 0, 0, 0, 0, 0, 0])  # n_ord, pats, n_avail, high, low, abn_other, norm, unk
    dvis = defaultdict(lambda: [0, set()])
    for csn, (mrn, ds, _) in vinfo.items():
        for d in ds | {"ALL"}:
            dvis[d][0] += 1
            dvis[d][1].add(mrn)
    for (csn, g), st in per.items():
        mrn, ds, _ = vinfo[csn]
        for d in ds | {"ALL"}:
            a = agg[(d, g)]
            a[0] += 1
            a[1].add(mrn)
            if st != "ORDERED":
                a[2] += 1
                if st == "ABNORMAL_HIGH":
                    a[3] += 1
                elif st == "ABNORMAL_LOW":
                    a[4] += 1
                elif st == "ABNORMAL":
                    a[5] += 1
                elif st == "NORMAL":
                    a[6] += 1
                else:
                    a[7] += 1
    db = sqlite3.connect(OUT)
    db.execute("DROP TABLE IF EXISTS lab_lik")
    db.execute("CREATE TABLE lab_lik(cohort TEXT, cid TEXT, lgid TEXT, n_vis_d INT, n_pat_d INT, n_ord INT, n_pat_ord INT, n_avail INT, n_high INT, n_low INT, n_abn_other INT, n_norm INT, n_unk INT)")
    rows = []
    for (d, g), a in agg.items():
        if dvis[d][0] < 30 and d != "ALL":   # 승인 최소 표본(분모 30 방문) 미만은 저장하지 않음(자료 부족 = 미저장)
            continue
        rows.append(("MCMED_ED", d, g, dvis[d][0], len(dvis[d][1]), a[0], len(a[1]), a[2], a[3], a[4], a[5], a[6], a[7]))
    db.executemany("INSERT INTO lab_lik VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.execute("CREATE INDEX IF NOT EXISTS i_ll ON lab_lik(cid, lgid, cohort)")
    db.commit()
    print({"visits": len(vinfo), "lab_groups": len(set(g for _, g in per)), "rows": len(rows), "diseases_ge30": sum(1 for d, v in dvis.items() if v[0] >= 30) - 1})


if __name__ == "__main__":
    main()
