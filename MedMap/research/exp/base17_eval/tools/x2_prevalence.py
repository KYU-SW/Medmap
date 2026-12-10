"""BASE-17 추가 실험 2 — 낮은 오류 비율에서의 경고 성능(가정 민감도, 실제 오진율 아님). BASE-16 EVAL16 점수 재사용, 문턱은 BASE-16 DEV 그대로(재조정 없음).

오류 비율 π ∈ {1, 5, 10, 20%, 원래 45.7%}: 탐지율·반박률은 사례 종류별 값이라 π 와 무관 → 정밀도 = π·탐지 / (π·탐지 + (1−π)·반박),
경고/100명 = 100(π·탐지 + (1−π)·반박), 오류 1건 발견당 경고 수(NNA) = 1/정밀도.
같은 경고량 b(100명당): 혼합 점수 분포에서 π·P(s>τ|오류) + (1−π)·P(s>τ|맞음) = b/100 인 τ(정답 미사용 순위 기준과 동등) → 탐지율.
CI: 사례 붓스트랩 1,000회(오류·맞음 각각 재표집).
출력: outputs/x2/prevalence_b17.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
B16 = HERE.parent / "base16_eval" / "outputs" / "b16"
OUT = HERE / "outputs" / "x2"
PI = [0.01, 0.05, 0.10, 0.20, None]
BUD = [1, 2, 5, 10, 15, 20, 30]
POLS = ["MEDMAP", "SW_ADAPT", "IG_ALL", "IG_HALT", "DISC", "MEDMAP_NOHYP"]


def load():
    rows = {}
    for ph in ("1", "2"):
        for x in (B16 / f"pred_EVAL16_P{ph}.jsonl").read_text().splitlines():
            o = json.loads(x)
            rows.setdefault(o["i"], {}).update(o)
    return [rows[k] for k in sorted(rows)]


def det_at_budget(sw, sc, pi, b):
    allv = np.unique(np.concatenate([sw, sc]))[::-1]
    pw = np.searchsorted(-np.sort(-sw), allv, side="left")  # 사용 안 함(가독성용)
    best = 0.0
    for tau in allv:
        rate = pi * (sw >= tau).mean() + (1 - pi) * (sc >= tau).mean()
        if rate <= b / 100 + 1e-12:
            best = (sw >= tau).mean()
        else:
            break
    return float(best)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ev = load()
    kap = json.loads((B16 / "score_b16.json").read_text())["kappa"]
    wr = np.array([r["type"] == "WRONG" for r in ev])
    pi0 = float(wr.mean())
    rng = np.random.default_rng(3)
    res = {"note": __doc__.split("출력:")[0].strip(), "pi_original": pi0, "policies": {}}
    for pol in POLS:
        res["policies"][pol] = {}
        for q in (1, 3, 5):
            s = np.array([r[pol][min(q, len(r[pol]) - 1)]["s"] for r in ev])
            k = kap[pol][str(q)]
            al = s > k
            sw, sc = s[wr], s[~wr]
            d = {}
            for pi in PI:
                p = pi0 if pi is None else pi
                det, fa = al[wr].mean(), al[~wr].mean()
                prec = p * det / (p * det + (1 - p) * fa) if (p * det + (1 - p) * fa) > 0 else None
                bs = []
                for _ in range(1000):
                    a = al[wr][rng.integers(0, wr.sum(), wr.sum())].mean()
                    c = al[~wr][rng.integers(0, (~wr).sum(), (~wr).sum())].mean()
                    bs.append(p * a / (p * a + (1 - p) * c) if (p * a + (1 - p) * c) > 0 else np.nan)
                d[str(pi if pi is not None else "orig")] = {
                    "detect_wrong": float(det), "unnecessary_alert_on_correct": float(fa), "keep_correct": float(1 - fa),
                    "alert_precision": prec, "alert_precision_ci95": [float(np.nanquantile(bs, .025)), float(np.nanquantile(bs, .975))],
                    "alerts_per_100": float(100 * (p * det + (1 - p) * fa)), "alerts_per_error_found(NNA)": (1 / prec) if prec else None,
                    "detect_at_budget": {b: det_at_budget(sw, sc, p, b) for b in BUD}}
            res["policies"][pol][q] = d
    (OUT / "prevalence_b17.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for pol in POLS:
        for q in (3,):
            for pi in ("0.01", "0.05", "0.1"):
                x = res["policies"][pol][q][pi]
                print(pol, q, pi, "prec", round(x["alert_precision"], 3), "NNA", round(x["alerts_per_error_found(NNA)"], 1), "alerts/100", round(x["alerts_per_100"], 1),
                      "det@budget", {b: round(v, 3) for b, v in x["detect_at_budget"].items() if b in (1, 2, 5)})


if __name__ == "__main__":
    main()
