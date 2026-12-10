"""BASE-19 A — 평활 상수 k 의 개발 자료 선택 (ADD-1 1-4, 2026-12-05, 79회차).

ADD-1: '사전 강도 k 는 개발 검증 환자의 로그 우도로 선택'. 78회차의 k=10 은 임의 고정(미승인) — 기준선으로 보존하고 같은 표에 함께 보고.
방법: 개발 자료(허용 환자만 집계된 표) 안에서 환자 단위 5분할 교차 — 4분할로 추정, 남은 1분할 환자의 관측을 예측한 로그 우도 합.
  검사(lab_lik3_fold): 시행·결과 가용 조건부 상태 4종(높음·낮음·기타 이상·정상, 판정 불가 제외) 다항.
     p_s = (n_s + k·a_s/A) / (n + k), a = 같은 환자군 전체(ALL) 분포. 엔진 사용 조건(추정 분할 n_avail ≥ 30·판정 가능 ≥ 30) 행만.
     보조: 이상(높음+낮음+기타) 대 정상 이항 로그 우도.
  주호소(cc_lik_fold·cc_marg_fold): 질환 d 방문에서 소견 f 가 주호소에 기록될 확률 이항.
     p = (n_df + k·n_f/N) / (n_d + k). 함께 안 나온 쌍(n_df=0)도 분모에 포함(기록 없음 = 실패로 세는 것은 '기록 여부' 확률이기 때문, 증상 음성 아님).
  환자군(자료·판단 시점)별로 따로 선택하고, 모든 환자군에 같은 k 하나를 쓸 때와의 차이도 보고(자료별 대 공통).
선택한 값은 stats/k_selected_dev.json 에 저장 → 엔진이 읽어 평가 자료에 그대로 적용(평가 결과 보고 재조정 금지).
출력: base19_eval/outputs/s3_k_select/k_select_dev.json(숫자만). 제한 자료 원문 없음(집계 표만 읽음).
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
DB = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
OUTD = EXP / "base19_eval" / "outputs" / "s3_k_select"
import os  # noqa: E402
SEL = Path(os.environ["B19_KSEL_OUT"]) if os.environ.get("B19_KSEL_OUT") else HERE / "k_selected_dev.json"
LABT = os.environ.get("B19_LAB_TABLE", "lab_lik3")
GRID = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000]
S4 = ["n_high", "n_low", "n_abn_other", "n_norm"]


def lab_cv(db, cohort):
    gl = [r[0] for r in db.execute(f"SELECT DISTINCT lgid FROM {LABT}_fold WHERE cohort=?", (cohort,))]
    if not gl:
        return None
    res = {k: [0.0, 0.0] for k in GRID}   # 다항 LL, 이항 LL
    nobs = 0
    for bi in range(0, len(gl), 40):   # 79회차 메모리 수정(12.6GB 감시 종료): 검사 그룹 묶음 단위(그룹별 합이라 결과 동일)
     qg = ",".join("'" + x.replace("'", "''") + "'" for x in gl[bi:bi + 40])
     df = pl.read_database(f"SELECT cid, lgid, fold, n_avail, {','.join(S4)} FROM {LABT}_fold WHERE cohort='{cohort}' AND lgid IN ({qg})", db)
     tot = df.group_by(["cid", "lgid"]).agg([pl.col(c).sum().alias(c + "_T") for c in ["n_avail"] + S4])
     for f in range(5):
        te = df.filter(pl.col("fold") == f).select(["cid", "lgid"] + S4).rename({c: c + "_te" for c in S4})
        tr = tot.join(df.filter(pl.col("fold") == f).select(["cid", "lgid", "n_avail"] + S4).rename({c: c + "_f" for c in ["n_avail"] + S4}),
                      on=["cid", "lgid"], how="left").fill_null(0)
        tr = tr.with_columns([(pl.col(c + "_T") - pl.col(c + "_f")).alias(c) for c in ["n_avail"] + S4])
        allr = tr.filter(pl.col("cid") == "ALL").select(["lgid"] + [pl.col(c).alias("a_" + c) for c in S4])
        d = tr.filter(pl.col("cid") != "ALL").select(["cid", "lgid", "n_avail"] + S4).join(allr, on="lgid").join(te, on=["cid", "lgid"])
        d = d.with_columns(pl.sum_horizontal(S4).alias("n"), pl.sum_horizontal(["a_" + c for c in S4]).alias("A"))
        d = d.filter((pl.col("n_avail") >= 30) & (pl.col("n") >= 30) & (pl.col("A") > 0))
        if d.is_empty():
            continue
        n = d["n"].to_numpy().astype(float)[:, None]
        cnt = d.select(S4).to_numpy().astype(float)
        aa = d.select(["a_" + c for c in S4]).to_numpy().astype(float)
        aa = aa / aa.sum(1, keepdims=True)
        te_c = d.select([c + "_te" for c in S4]).to_numpy().astype(float)
        nobs += te_c.sum()
        for k in GRID:
            p = (cnt + k * aa) / (n + k)
            with np.errstate(divide="ignore"):
                lp = np.where(te_c > 0, np.log(np.clip(p, 1e-300, 1)), 0.0)
            res[k][0] += float((te_c * lp).sum())
            pa = p[:, :3].sum(1)
            ta, tn = te_c[:, :3].sum(1), te_c[:, 3]
            res[k][1] += float((ta * np.log(np.clip(pa, 1e-300, 1)) + tn * np.log(np.clip(1 - pa, 1e-300, 1))).sum())
    if nobs == 0:
        return None
    return {"n_heldout_obs": int(nobs), "ll_per_obs_multinomial": {str(k): v[0] / nobs for k, v in res.items()},
            "ll_per_obs_abnormal_binary": {str(k): v[1] / nobs for k, v in res.items()}, "ll_total_multinomial": {str(k): v[0] for k, v in res.items()}}


def sc_cv(db, cohort):
    """S_C(증상 기록 조건부 긍정률) 이항: 있음·없음, 중심 = 같은 환자군 전체(ALL). 추정 분할 (있음+없음) ≥ 30 행만."""
    fl = [r[0] for r in db.execute("SELECT DISTINCT fcid FROM sc_lik WHERE cohort=?", (cohort,))]
    if not fl:
        return None
    res = {k: 0.0 for k in GRID}
    nobs = 0
    for bi in range(0, len(fl), 300):   # 79회차 메모리 수정(11.5GB 감시 종료): 소견 묶음 단위 — 로그 우도는 소견별 합이라 결과 동일
      qf = ",".join("'" + x.replace("'", "''") + "'" for x in fl[bi:bi + 300])
      df = pl.read_database(f"SELECT cid, fcid, fold, n_pos, n_neg FROM sc_lik WHERE cohort='{cohort}' AND fcid IN ({qf})", db)
      tot = df.group_by(["cid", "fcid"]).agg([pl.col("n_pos").sum().alias("P"), pl.col("n_neg").sum().alias("N")])
      for f in range(5):
        te = df.filter(pl.col("fold") == f).select(["cid", "fcid", pl.col("n_pos").alias("tp"), pl.col("n_neg").alias("tn")])
        d = tot.join(te, on=["cid", "fcid"], how="left").fill_null(0).with_columns([(pl.col("P") - pl.col("tp")).alias("p"), (pl.col("N") - pl.col("tn")).alias("n")])
        a = d.filter(pl.col("cid") == "ALL").select(["fcid", pl.col("p").alias("ap"), pl.col("n").alias("an")])
        x = d.filter(pl.col("cid") != "ALL").join(a, on="fcid").filter((pl.col("p") + pl.col("n") >= 30) & (pl.col("ap") + pl.col("an") > 0))
        if x.is_empty():
            continue
        p_, n_ = x["p"].to_numpy().astype(float), x["n"].to_numpy().astype(float)
        m = (x["ap"].to_numpy() / (x["ap"].to_numpy() + x["an"].to_numpy())).astype(float)
        tp, tn = x["tp"].to_numpy().astype(float), x["tn"].to_numpy().astype(float)
        nobs += float((tp + tn).sum())
        for k in GRID:
            q = (p_ + k * m) / (p_ + n_ + k)
            res[k] += float((tp * np.log(np.clip(q, 1e-300, 1)) + tn * np.log(np.clip(1 - q, 1e-300, 1))).sum())
    if nobs == 0:
        return None
    return {"n_heldout_obs": int(nobs), "ll_per_obs": {str(k): v / nobs for k, v in res.items()}, "ll_total": {str(k): v for k, v in res.items()}}


def cc_cv(db, cohort):
    pair = pl.read_database(f"SELECT cid, fcid, fold, n_df FROM cc_lik_fold WHERE cohort='{cohort}'", db)
    marg = pl.read_database(f"SELECT kind, id, fold, n FROM cc_marg_fold WHERE cohort='{cohort}'", db)
    if pair.is_empty():
        return None
    res = {k: 0.0 for k in GRID}
    nobs = 0
    for f in range(5):
        def tr_te(kind):
            m = marg.filter(pl.col("kind") == kind)
            t = m.group_by("id").agg(pl.col("n").sum().alias("T"))
            e = m.filter(pl.col("fold") == f).select(["id", pl.col("n").alias("E")])
            return t.join(e, on="id", how="left").fill_null(0).with_columns((pl.col("T") - pl.col("E")).alias("R"))
        dd, ff, NN = tr_te("d"), tr_te("f"), tr_te("N")
        N_tr = float(NN["R"].sum())
        ff = ff.filter(pl.col("R") > 0)
        q = dict(zip(ff["id"].to_list(), (ff["R"].to_numpy() / N_tr).tolist()))
        dd = dd.filter((pl.col("R") >= 24) & (pl.col("E") > 0))   # 추정 분할 질환 방문 ≥ 24(= 30×4/5) · 검증 분할 방문 있음
        if dd.is_empty():
            continue
        qv = np.array(list(q.values()))
        nd_tr = dd["R"].to_numpy().astype(float)
        md = dd["E"].to_numpy().astype(float)
        pt = pair.group_by(["cid", "fcid"]).agg(pl.col("n_df").sum().alias("T"))
        pe = pair.filter(pl.col("fold") == f).select(["cid", "fcid", pl.col("n_df").alias("E")])
        pp = pt.join(pe, on=["cid", "fcid"], how="left").fill_null(0).with_columns((pl.col("T") - pl.col("E")).alias("R"))
        pp = pp.join(dd.select([pl.col("id").alias("cid"), pl.col("R").alias("nd"), pl.col("E").alias("md")]), on="cid")
        pp = pp.filter(pl.col("fcid").is_in(list(q.keys())))
        qf = np.array([q[x] for x in pp["fcid"].to_list()])
        r, e = pp["R"].to_numpy().astype(float), pp["E"].to_numpy().astype(float)
        ndp, mdp = pp["nd"].to_numpy().astype(float), pp["md"].to_numpy().astype(float)
        nobs += float(md.sum()) * len(qv)
        for k in GRID:
            # 모든 쌍을 0 으로 본 기본 항 + 실제 함께 나온 쌍 보정
            base = float((md * np.log(np.clip(1 - k * qv[None, :] / (nd_tr[:, None] + k), 1e-300, 1)).sum(1)).sum())
            p0 = k * qf / (ndp + k)
            p = (r + k * qf) / (ndp + k)
            corr = e * np.log(np.clip(p, 1e-300, 1)) + (mdp - e) * np.log(np.clip(1 - p, 1e-300, 1)) - mdp * np.log(np.clip(1 - p0, 1e-300, 1))
            res[k] += base + float(corr.sum())
    return {"n_heldout_visit_feature_cells": int(nobs), "ll_per_cell": {str(k): v / nobs for k, v in res.items()}, "ll_total": {str(k): v for k, v in res.items()}}


def main():
    t0 = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    labc = [r[0] for r in db.execute(f"SELECT DISTINCT cohort FROM {LABT}_fold")]
    ccc = [r[0] for r in db.execute("SELECT DISTINCT cohort FROM cc_lik_fold")] if db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='cc_lik_fold'").fetchone() else []
    out = {"grid": GRID, "baseline_k_78th": 10, "lab": {}, "cc": {}}
    sel = {"note": "개발 자료 5분할 환자 단위 교차 로그 우도 최대 k (k_select_dev.py). 평가 자료 결과로 재조정 금지.", "lab": {}, "cc": {}}
    for c in labc:
        r = lab_cv(db, c)
        if r:
            best = max(GRID, key=lambda k: r["ll_total_multinomial"][str(k)])
            r["k_best"] = best
            r["ll_gain_vs_k10_per_obs"] = r["ll_per_obs_multinomial"][str(best)] - r["ll_per_obs_multinomial"]["10"]
            out["lab"][c] = r
            sel["lab"][c] = best
    for c in ccc:
        r = cc_cv(db, c)
        if r:
            best = max(GRID, key=lambda k: r["ll_total"][str(k)])
            r["k_best"] = best
            r["ll_gain_vs_k10_per_cell"] = r["ll_per_cell"][str(best)] - r["ll_per_cell"]["10"]
            out["cc"][c] = r
            sel["cc"][c] = best
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='sc_lik'").fetchone():
        out["sc"] = {}
        sel["sc"] = {}
        for (c,) in db.execute("SELECT DISTINCT cohort FROM sc_lik"):
            r = sc_cv(db, c)
            if r:
                best = max(GRID, key=lambda k: r["ll_total"][str(k)])
                r["k_best"] = best
                r["ll_gain_vs_k10_per_obs"] = r["ll_per_obs"][str(best)] - r["ll_per_obs"]["10"]
                out["sc"][c] = r
                sel["sc"][c] = best
    # 공통 k(모든 환자군 합) 대 환자군별 k
    for kind, key in (("lab", "ll_total_multinomial"), ("cc", "ll_total")):
        if out[kind]:
            tot = {k: sum(v[key][str(k)] for v in out[kind].values()) for k in GRID}
            kc = max(GRID, key=lambda k: tot[k])
            per = sum(v[key][str(v["k_best"])] for v in out[kind].values())
            out[f"{kind}_common_k"] = {"k": kc, "ll_total_common": tot[kc], "ll_total_per_cohort": per, "ll_total_k10": tot[10]}
            sel[f"{kind}_common_k"] = kc
    out["sec"] = round(time.time() - t0)
    (OUTD / ("k_select_dev.json" if LABT == "lab_lik3" else f"k_select_dev_{LABT}.json")).write_text(json.dumps(out, indent=1))
    SEL.write_text(json.dumps(sel, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
