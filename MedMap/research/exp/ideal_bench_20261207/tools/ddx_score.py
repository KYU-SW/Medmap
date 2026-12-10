"""DDXPlus 벤치 채점. 문턱 κ_q(방법·질문 수별) = DEV_I CORRECT 의 90% 분위(목표 반박 10%) — 평가 분할에선 고정 적용.
지표(질문 q = 0,1,2,3,5):
 det   = WRONG 중 s>κ 비율(잘못된 판단 탐지) · fa = CORRECT 중 s>κ(맞는 판단 불필요 반박, 실제값)
 auc   = s 로 WRONG/CORRECT 구분 AUROC(문턱 무관)
 det@B = 같은 경고량(전체의 B% 를 s 상위로 경고) 탐지율, B=30·45
 alt   = WRONG 중 경고 & 엔진 최선 대안 == 정답(정답 대안 제시) · top1 = 엔진 1위 == 정답(진단 정확도, 참고)
대응 비교: 같은 사례 쌍 부트스트랩(사례 단위 2,000회) 차이 95% 구간 — 기준 MEDMAP·IG_HALT.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
D = HERE / "outputs" / "ddx"
QS = [0, 1, 2, 3, 5]
NB = 2000


def load(split, pol, tag=""):
    f = D / f"pred_{split}{tag}_{pol}.jsonl"
    if not f.exists():
        return None
    rows = [json.loads(l) for l in f.open()]
    rows = [r for r in rows if "skip" not in r]
    rows.sort(key=lambda r: r["i"])
    return rows


def arr(rows, q):
    s = np.array([r["s"][min(q, len(r["s"]) - 1)] for r in rows])
    w = np.array([r["kind"] == "WRONG" for r in rows])
    return s, w


def auc(s, w):
    from scipy.stats import rankdata
    r = rankdata(s)
    n1, n0 = w.sum(), (~w).sum()
    return float((r[w].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def kappa(rows, q):
    s, w = arr(rows, q)
    return float(np.quantile(s[~w], 0.90))


def at_budget(s, w, frac):
    k = int(round(frac * len(s)))
    idx = np.argsort(-s, kind="stable")[:k]
    m = np.zeros(len(s), bool)
    m[idx] = True
    return m


def metrics(rows, q, kap):
    s, w = arr(rows, q)
    al = s > kap
    alt_ok = np.array([r["alt"][min(q, len(r["alt"]) - 1)] == r["truth"] for r in rows])
    top1 = np.array([r["top1"][min(q, len(r["top1"]) - 1)] == r["truth"] for r in rows])
    out = {"n": len(rows), "det": float(al[w].mean()), "fa": float(al[~w].mean()), "auc": auc(s, w), "alt": float((al & alt_ok)[w].mean()),
           "top1": float(top1.mean()), "alerts_per100": float(al.mean() * 100)}
    for B in (30, 45):
        m = at_budget(s, w, B / 100)
        out[f"det@{B}"] = float(m[w].mean())
    return out, (s, w, al, alt_ok)


def boot(a, b, w, fn, rng):
    n = len(w)
    vals = []
    for _ in range(NB):
        i = rng.integers(0, n, n)
        vals.append(fn(a[i], w[i]) - fn(b[i], w[i]))
    return [float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))]


def main(target="EVAL_I", pols=None, tag="", dev_tag=""):
    pols = pols or ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_NOHYP", "HBIN_LR", "SIM_HBIN", "SIM_MARGIN", "LOOK2", "HBIN2_IG", "SIMH2_IG",
                    "LEARN_LIN", "LEARN_TREE", "LEARN_GBM", "LEARN_RANK", "LEARN_MLP", "ORACLE1"]
    res, raw = {}, {}
    for pol in pols:
        dv = load("DEV_I", pol, dev_tag)
        tg = load(target, pol, tag)
        if dv is None or tg is None:
            continue
        res[pol] = {}
        raw[pol] = {}
        for q in QS:
            k = kappa(dv, q)
            m, rw = metrics(tg, q, k)
            m["kappa_dev"] = k
            res[pol][q] = m
            raw[pol][q] = rw
    rng = np.random.default_rng(20261207)
    cmp = {}
    det_fn = lambda al, w: al[w].mean()
    auc_fn = lambda s, w: auc(s, w)
    for base in ("MEDMAP", "IG_HALT"):
        if base not in raw:
            continue
        cmp[base] = {}
        for pol in raw:
            if pol == base:
                continue
            cmp[base][pol] = {}
            for q in (1, 3, 5):
                s1, w1, a1, _ = raw[pol][q]
                s0, w0, a0, _ = raw[base][q]
                assert (w1 == w0).all()
                d = res[pol][q]["det"] - res[base][q]["det"]
                cmp[base][pol][q] = {"d_det": d, "ci_det": boot(a1, a0, w1, det_fn, rng),
                                     "d_auc": res[pol][q]["auc"] - res[base][q]["auc"], "ci_auc": boot(s1, s0, w1, auc_fn, rng) if q != 5 or True else None}
    out = {"target": target, "metrics": res, "paired": cmp}
    (HERE / "outputs" / f"score_ddx_{target}{tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    md = [f"# DDXPlus 이상적 입력 벤치 — {target}{tag} (합성·모의 판단, 문턱 = DEV_I 반박 10%)", "",
          "| 방법 | 질문 | 탐지 | 반박(실제) | AUROC | 탐지@경고30% | 탐지@경고45% | 정답 대안 제시 | 엔진 1위 정답 |", "|---|---|---|---|---|---|---|---|---|"]
    for pol in res:
        for q in QS:
            m = res[pol][q]
            md.append(f"| {pol} | {q} | {m['det']:.3f} | {m['fa']:.3f} | {m['auc']:.3f} | {m['det@30']:.3f} | {m['det@45']:.3f} | {m['alt']:.3f} | {m['top1']:.3f} |")
    for base, d in cmp.items():
        md += ["", f"## 대응 비교(기준 {base}, 사례 부트스트랩 {NB}회 95% 구간)", "", "| 방법 | 질문 | Δ탐지 [95%] | ΔAUROC [95%] |", "|---|---|---|---|"]
        for pol, dq in d.items():
            for q, v in dq.items():
                md.append(f"| {pol} | {q} | {v['d_det']:+.3f} [{v['ci_det'][0]:+.3f}, {v['ci_det'][1]:+.3f}] | {v['d_auc']:+.3f} [{v['ci_auc'][0]:+.3f}, {v['ci_auc'][1]:+.3f}] |")
    md += ["", "ORACLE1 = 실제 답·정답 방향을 보는 탐욕 상한(참고, 순위 비교 대상 아님). 여러 방법 중 최고값 선택에 따른 낙관 편향 있음(다중 비교 미보정)."]
    (HERE / "docs" / f"DDX_TABLES_{target}{tag}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:3 + len(res) * len(QS)]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "EVAL_I")
