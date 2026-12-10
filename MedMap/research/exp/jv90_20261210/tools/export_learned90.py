"""판단 검증 학습판 고정본 내보내기 → local_protected/learned90.pkl (공개 금지, PhysioNet). 봉인 시험 분할에서 평가한 것과 같은 학습(개발 분할 전체).
담는 것(일반 dict + sklearn 모델): J1 벡터 규칙(keys·median·extra keys·평균·표준편차)과 모델, J0s(환자 자료만) 벡터 규칙과 질환별 모델,
정보가치 후보 검사·질환별 백분위, 개발 분할 J1 점수 분포(백분위 표시용)와 '같은 경고량' 문턱(개발 분할 MedMap 규칙 경고 비율)."""
import pickle, sys
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402
import hybrid90 as HY  # noqa: E402
import train91 as T  # noqa: E402
import judge92 as JG  # noqa: E402
import voi93 as VO  # noqa: E402

DZS = SB.DZS


def vec_params(rows, extra, add_dz):
    from collections import Counter
    c = Counter(k for r in rows for k in r["f"])
    keys = sorted(k for k, n in c.items() if n >= 20)
    num = [k for k in keys if k.endswith(("|last", "|max", "|min", "|v2_last"))]
    med = {k: float(np.median([r["f"][k] for r in rows if k in r["f"]])) for k in num}
    ekeys = sorted({k for r in rows for k in extra(r)})
    P = {"keys": keys, "med": med, "ekeys": ekeys, "add_dz": add_dz, "dzs": DZS}
    X = np.array([raw(P, r["f"], extra(r), r["ed_dz"]) for r in rows])
    sd = X.std(0)
    sd[sd == 0] = 1.0
    P["mu"], P["sd"] = X.mean(0), sd
    return P, (X - P["mu"]) / P["sd"]


def raw(P, f, e, dz):
    x = []
    for k in P["keys"]:
        if k in P["med"]:
            x += [f.get(k, P["med"][k]), 0.0 if k in f else 1.0]
        else:
            x.append(f.get(k, 0.0))
    x += [e.get(k, 0.0) for k in P["ekeys"]]
    if P["add_dz"]:
        x += [1.0 if dz == d else 0.0 for d in P["dzs"]]
    return x


def main():
    dev, _, mm, ex, demo = T.load()
    fdz = HY.final_dz_map()
    e1 = T.min_count_extra(dev, T.make_extra(mm, ex, demo, True))
    P1, X1 = vec_params(dev, e1, True)
    j1 = HistGradientBoostingClassifier(**T.GB).fit(X1, T.y(dev))
    # 판별 확인: export 규칙이 평가 때 Vec 과 같은 점수를 내는가
    V = VO.Vec(dev, e1)
    j1b = HistGradientBoostingClassifier(**T.GB).fit(np.array([V(r) for r in dev]), T.y(dev))
    same = float(np.max(np.abs(j1.predict_proba(X1)[:, 1] - j1b.predict_proba(np.array([V(r) for r in dev]))[:, 1])))
    e0 = T.min_count_extra(dev, JG.patient_only(ex, demo))
    P0, X0 = vec_params(dev, e0, False)
    j0s = {X: HistGradientBoostingClassifier(**T.GB).fit(X0, np.array([1 if X in fdz.get(r["stay_id"], []) else 0 for r in dev])) for X in DZS}
    score = j1.predict_proba(X1)[:, 1]
    rate = sum(SB.concern(mm[r["stay_id"]]) for r in dev) / len(dev)
    qs = {f"{d}|{c}": [float(v) for v in np.percentile([r["f"][f"{c}|last"] for r in dev if r["ed_dz"] == d and f"{c}|last" in r["f"]] or [np.nan], [10, 30, 50, 70, 90])]
          for d in DZS for c in VO.CAND}
    art = {"version": "learned90-v1", "trained_on": "MIMIC-IV-ED 개발 분할(eval87=False) 정답 있는 체류", "n_train": len(dev),
           "J1": {"params": P1, "model": j1}, "J0s": {"params": P0, "models": j0s},
           "dev_scores_sorted": np.sort(score), "alert_threshold": float(np.quantile(score, 1 - rate)), "alert_rate": rate,
           "voi": {"cand": VO.CAND, "quantiles": qs}, "dzs": DZS, "str_fields": list(SB.STR_FIELDS)}
    out = H90 / "local_protected/learned90.pkl"
    out.write_bytes(pickle.dumps(art))
    print(f"EXPORT_DONE n_train {len(dev)} keys {len(P1['keys'])} ekeys {len(P1['ekeys'])} alert_rate {rate:.3f} thr {art['alert_threshold']:.3f} vec_check_maxdiff {same:.2e}")


if __name__ == "__main__":
    main()
