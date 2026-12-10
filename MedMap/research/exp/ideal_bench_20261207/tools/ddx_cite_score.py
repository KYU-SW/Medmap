"""트랙 A 인용 근거 검증 채점(통제 오류 주입, DDXPlus 합성).
- 결정적 탐지기(질문 0): LOOKUP(기록 상충) · CLAIMED_MISSING(기록에 있음) · SUPPORT(인용 중 H>1위 대안 지지 없음 → 근거 부족)
  → 유형별 탐지율 + 정상(NONE) 오경고율.
- 질문 기반: FALSE_UNREC 에서 k(1·2·3) 질문 안 거짓 인용 발견률 · NONE 에서 '거짓' 오판(이상적 입력이면 0이어야 함).
- 같은 예산을 판단 검증과 공유: WRONG 탐지(문턱 = DEV_I 같은 방법 CORRECT 10% 반박) · 사례 부트스트랩 95%(기준 MEDMAP).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
D = HERE / "outputs" / "cite"
POLS = ["RANDOM", "MEDMAP", "SIM_HBIN", "CITE_ORDER", "CITE_SUSP", "CITE_IMPACT"]


SUF = __import__("os").environ.get("CITE_SUF", "")


def load(split, pol):
    rows = [json.loads(l) for l in (D / f"cite_{split}{SUF}_{pol}.jsonl").open()]
    return sorted(rows, key=lambda r: r["i"])


def main(target="EVAL_I"):
    out = {"target": target}
    base = load(target, "MEDMAP")
    types = sorted({r["type"] for r in base})
    det = {}
    for t in types:
        xs = [r for r in base if r["type"] == t]
        det[t] = {"n": len(xs), "lookup_conflict": float(np.mean([r["lookup_conflict"] > 0 for r in xs])),
                  "claimed_missing_found": float(np.mean([r["claimed_missing_found"] for r in xs])),
                  "support_insufficient": float(np.mean([not r["support_ok"] for r in xs]))}
    out["deterministic"] = det
    rng = np.random.default_rng(20261207)
    qb = {}
    for pol in POLS:
        dv, tg = load("DEV_I", pol), load(target, pol)
        fu = [r for r in tg if r["type"] == "FALSE_UNREC"]
        nn = [r for r in tg if r["type"] in ("NONE",)]
        m = {"n_false_unrec": len(fu)}
        for k in (1, 2, 3):
            m[f"found@{k}"] = float(np.mean([r["false_found_at"] is not None and r["false_found_at"] <= k for r in fu]))
        m["none_false_alarm"] = float(np.mean([r["false_found_at"] is not None for r in nn]))
        m["mean_cited_asked@3"] = float(np.mean([r["asked_cited"] for r in tg]))
        for q in (1, 2, 3):
            sd = np.array([r["s"][q] for r in dv])
            wd = np.array([r["kind"] == "WRONG" for r in dv])
            kap = float(np.quantile(sd[~wd], 0.9))
            s = np.array([r["s"][q] for r in tg])
            w = np.array([r["kind"] == "WRONG" for r in tg])
            m[f"wrong_det@{q}"] = float((s[w] > kap).mean())
            m[f"fa@{q}"] = float((s[~w] > kap).mean())
        qb[pol] = m
    out["question_based"] = qb
    # 부트스트랩: 거짓 인용 발견@1·판단 탐지@3, 기준 MEDMAP
    b = load(target, "MEDMAP")
    cmpd = {}
    for pol in POLS:
        if pol == "MEDMAP":
            continue
        x = load(target, pol)
        fu_i = [i for i, r in enumerate(x) if r["type"] == "FALSE_UNREC"]
        f1 = np.array([x[i]["false_found_at"] is not None and x[i]["false_found_at"] <= 1 for i in fu_i], float)
        f0 = np.array([b[i]["false_found_at"] is not None and b[i]["false_found_at"] <= 1 for i in fu_i], float)
        diffs = [np.mean((f1 - f0)[rng.integers(0, len(f1), len(f1))]) for _ in range(2000)]
        cmpd[pol] = {"d_found@1": float(f1.mean() - f0.mean()), "ci": [float(np.quantile(diffs, .025)), float(np.quantile(diffs, .975))],
                     "d_wrong_det@3": qb[pol]["wrong_det@3"] - qb["MEDMAP"]["wrong_det@3"]}
    out["paired_vs_MEDMAP"] = cmpd
    (HERE / "outputs" / f"score_cite_{target}{SUF}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    md = [f"# 트랙 A — 인용 근거 검증(통제 오류 주입, DDXPlus 합성·모의 판단) — {target}{SUF}(_R = 무작위 거짓 인용)", "", "## 결정적 탐지(질문 0개, 이상적 입력 = 기록 대조)", "",
          "| 유형 | 사례 | 기록 상충 탐지 | '누락' 주장 반박 | 근거 부족 판정 |", "|---|---|---|---|---|"]
    for t, v in det.items():
        md.append(f"| {t} | {v['n']} | {v['lookup_conflict']:.3f} | {v['claimed_missing_found']:.3f} | {v['support_insufficient']:.3f} |")
    md += ["", "## 질문 기반(기록에 없는 거짓 인용) + 같은 예산의 판단 검증", "",
           "| 방법 | 거짓 인용 사례 | 발견@1 | 발견@2 | 발견@3 | 정상 사례 오판 | WRONG 탐지@1 | @2 | @3 | 반박@3 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for pol, m in qb.items():
        md.append(f"| {pol} | {m['n_false_unrec']} | {m['found@1']:.3f} | {m['found@2']:.3f} | {m['found@3']:.3f} | {m['none_false_alarm']:.3f} | {m['wrong_det@1']:.3f} | {m['wrong_det@2']:.3f} | {m['wrong_det@3']:.3f} | {m['fa@3']:.3f} |")
    md += ["", "## 대응 비교(기준 MEDMAP, 사례 부트스트랩 2,000회)", "", "| 방법 | Δ발견@1 [95%] | ΔWRONG 탐지@3 |", "|---|---|---|"]
    for pol, v in cmpd.items():
        md.append(f"| {pol} | {v['d_found@1']:+.3f} [{v['ci'][0]:+.3f}, {v['ci'][1]:+.3f}] | {v['d_wrong_det@3']:+.3f} |")
    md += ["", "통제 오류(실제 의료진 오류 아님). 이상적 입력에서는 기록 대조가 결정적이므로 기록 상충·'누락' 주장 탐지는 입력 정확성 문제로 귀결. NONE 의 근거 부족 판정 비율 = 오경고."]
    (HERE / "docs" / f"CITE_TABLES_{target}{SUF}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "EVAL_I")
