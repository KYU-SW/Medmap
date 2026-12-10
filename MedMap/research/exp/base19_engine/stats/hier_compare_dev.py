"""BASE-19 A — 환자군(자료) 계층 추정 비교 (ADD-2, 2026-12-05, 79회차). 검사 결과 상태 분포 P(상태 | 질환 d, 검사 g, 환자군 s).

비교하는 세 방식(ADD-2 그대로) + 이식:
  1 자료별(per_source): 그 환자군 자료만. 중심 = 그 환자군 전체(ALL) 분포, 강도 k = k_select_dev 선택값.
  2 단순 통합(pooled, 참고 기준선): 모든 환자군 합산 후 그대로 적용.
  3 계층(hier): 질환 평균(모든 환자군 합)을 환자군 효과로 옮긴 중심 m_{d,s} ∝ pooled_d · a_s / pooled_ALL 쪽으로 당김,
     강도 k_h 는 개발 자료 분할 교차 로그 우도로 선택. (logit p_{d,s} = μ_d + δ_s 의 경험적 베이즈 근사 — 다항은 정상 대비 로그비로 같은 이동)
  이식(transport, 한 환자군 빼고 추정 → 그 환자군에 적용): 대상 환자군 자료 없이 다른 환자군 질환 분포 + 대상 환자군 전체 분포(환경 기본값)로만.
평가: 환자 단위 5분할, 대상 환자군 s 의 검증 분할 관측 로그 우도(판정 가능 4상태 다항). 추정 분할 n_avail ≥ 30·판정 가능 ≥ 30 인 (d,g) 만 — 같은 행 집합에서 모든 방식 비교.
입력: prior.sqlite lab_lik3_fold(집계만). 출력: base19_eval/outputs/s3_hier/hier_compare_dev.json(숫자만).
비교 대상 환자군은 같은 정보 시점끼리 묶지 않는다(응급실 퇴실 대 입원 24시간은 진료 환경 차이 = 이 비교가 보려는 것).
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
OUTD = EXP / "base19_eval" / "outputs" / "s3_hier"
S4 = ["n_high", "n_low", "n_abn_other", "n_norm"]
GRID = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
# 서로 환자가 겹치지 않는 자료만(같은 MIMIC 입원의 다른 판단 시점 T06/T48/EDOUT 은 환자 공유 → 다른 자료로 쓰면 누출이라 제외). eICU 는 검사 판정 방법 결정 후 추가.
SOURCES = ["MCMED_ED_DISPO", "MIMIC4_INPT_T24"]
EPS = 1e-6


def load(db, s, groups):
    q = ",".join("'" + g.replace("'", "''") + "'" for g in groups)
    return pl.read_database(f"SELECT cid, lgid, fold, n_avail, {','.join(S4)} FROM lab_lik3_fold WHERE cohort='{s}' AND lgid IN ({q})", db).with_columns(pl.lit(s).alias("src"))


def main():
    t0 = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    ksel = json.loads((HERE / "k_selected_dev.json").read_text())["lab"]
    srcs = [s for s in SOURCES if s in ksel]
    allg = sorted({g for s in srcs for (g,) in db.execute("SELECT DISTINCT lgid FROM lab_lik3 WHERE cohort=? AND cid='ALL'", (s,))})
    batches = [allg[i:i + 40] for i in range(0, len(allg), 40)]   # 79회차 메모리 수정(7.9GB 감시 종료): 검사 그룹 묶음 단위(로그 우도는 그룹별 합이라 결과 동일)
    res = {"sources": srcs, "k_per_source": {s: ksel[s] for s in srcs}, "grid_hier": GRID, "by_source": {}}
    for s in srcs:
        others = [o for o in srcs if o != s]
        acc = {"per_source": 0.0, "pooled": 0.0, **{f"hier_k{k}": 0.0 for k in GRID}, **{f"transport_k{k}": 0.0 for k in GRID}}
        nobs, nrows = 0.0, 0
        for bt in batches:
          df = pl.concat([load(db, x, bt) for x in srcs])
          for f in range(5):
            # 추정용 = 대상 s 의 다른 4분할 + 다른 환자군 전체(다른 환자군은 환자가 겹치지 않는 별도 자료 — 분할 무관하게 전부 사용)
            tr_s = df.filter((pl.col("src") == s) & (pl.col("fold") != f)).group_by(["cid", "lgid"]).agg([pl.col(c).sum() for c in ["n_avail"] + S4])
            te_s = df.filter((pl.col("src") == s) & (pl.col("fold") == f)).group_by(["cid", "lgid"]).agg([pl.col(c).sum().alias(c + "_te") for c in S4])
            tr_o = df.filter(pl.col("src").is_in(others)).group_by(["cid", "lgid"]).agg([pl.col(c).sum().alias(c + "_o") for c in S4])
            a_s = tr_s.filter(pl.col("cid") == "ALL").select(["lgid"] + [pl.col(c).alias("as_" + c) for c in S4])
            a_o = tr_o.filter(pl.col("cid") == "ALL").select(["lgid"] + [pl.col(c + "_o").alias("ao_" + c) for c in S4])
            d = (tr_s.filter(pl.col("cid") != "ALL").join(te_s, on=["cid", "lgid"]).join(a_s, on="lgid")
                 .join(tr_o.filter(pl.col("cid") != "ALL"), on=["cid", "lgid"], how="left").join(a_o, on="lgid", how="left").fill_null(0))
            d = d.with_columns(pl.sum_horizontal(S4).alias("n"))
            d = d.filter((pl.col("n_avail") >= 30) & (pl.col("n") >= 30))
            if d.is_empty():
                continue
            n_s = d.select(S4).to_numpy().astype(float)
            te = d.select([c + "_te" for c in S4]).to_numpy().astype(float)
            A_s = d.select(["as_" + c for c in S4]).to_numpy().astype(float) + EPS
            n_o = d.select([c + "_o" for c in S4]).to_numpy().astype(float)
            A_o = d.select(["ao_" + c for c in S4]).to_numpy().astype(float) + EPS
            a_sn = A_s / A_s.sum(1, keepdims=True)
            ks = float(ksel[s])
            N = n_s.sum(1, keepdims=True)

            def ll(p):
                return float((te * np.log(np.clip(p, 1e-300, 1))).sum())
            acc["per_source"] += ll((n_s + ks * a_sn) / (N + ks))
            pool = n_s + n_o
            A_p = A_s + A_o
            acc["pooled"] += ll((pool + ks * A_p / A_p.sum(1, keepdims=True)) / (pool.sum(1, keepdims=True) + ks))
            # 질환 평균(합산, 통합 ALL 쪽으로 약하게 평활) → 환자군 효과로 이동
            pd_ = (pool + 1.0 * A_p / A_p.sum(1, keepdims=True)) / (pool.sum(1, keepdims=True) + 1.0)
            m = pd_ * a_sn / (A_p / A_p.sum(1, keepdims=True))
            m = m / m.sum(1, keepdims=True)
            # 이식: 대상 자료 없이 다른 환자군 질환 분포 + 대상 전체 분포
            po = (n_o + 1.0 * A_o / A_o.sum(1, keepdims=True)) / (n_o.sum(1, keepdims=True) + 1.0)
            mt = po * a_sn / (A_o / A_o.sum(1, keepdims=True))
            mt = mt / mt.sum(1, keepdims=True)
            has_o = n_o.sum(1) > 0
            for k in GRID:
                acc[f"hier_k{k}"] += ll((n_s + k * m) / (N + k))
                # 이식 대상 행 중 다른 환자군 자료가 없는 행은 대상 ALL 분포로(정보 없음)
                pt = np.where(has_o[:, None], mt, a_sn)
                acc[f"transport_k{k}"] += ll(pt) if k == GRID[0] else 0.0
            nobs += te.sum()
            nrows += d.height
        r = {"heldout_obs": int(nobs), "rows_eval_sum_over_folds": nrows, "ll_per_obs": {k: (v / nobs if nobs else None) for k, v in acc.items() if not (k.startswith("transport") and k != f"transport_k{GRID[0]}")}}
        r["ll_per_obs"]["transport_only_other_sources"] = r["ll_per_obs"].pop(f"transport_k{GRID[0]}")
        hk = max(GRID, key=lambda k: acc[f"hier_k{k}"])
        r["hier_best_k"] = hk
        best = max(["per_source", "pooled", f"hier_k{hk}"], key=lambda x: acc[x])
        r["best_method_dev"] = best
        res["by_source"][s] = r
    res["sec"] = round(time.time() - t0)
    (OUTD / "hier_compare_dev.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
