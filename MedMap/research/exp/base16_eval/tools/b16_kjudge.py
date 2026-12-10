"""BASE-16 트랙 A — 의료 지식 기반 '의사 판단 상태' 판정 + 판단 규칙 기여 측정(DDXPlus 합성, 사후 계산, 2026-12-04).

핵심 기술 1. 단계별 관측(첫 증상 + 질문·답)과 k16 지식표(관계 종류 구분)로 의사 판단 H 의 상태를 정한다:
  OPPOSE      : 반대 근거 — H 에서 '매우 흔함(HPO 빈도 ≥ 0.8)' 소견이 '없음'으로 확인 / STEP15 음성 사실 소견이 '있음'
  NEEDS_CHECK : H 지식이 있는데 관측 양성 소견이 H 와 관계 미확인이고 상위 대안과는 관계 있음(반대 근거 아님 — 추가 확인 필요)
  SUPPORTED   : H 와 지지 관계(표현형·위험요인·시간·빈도>0) 소견 ≥1, 위 둘 없음
  INSUFFICIENT: H 지식 없음 또는 관련 관측 없음(지식 부족 ≠ 가능성 낮음)
판단 규칙 KJ: 경고 = s > κ1_q  또는 (상태 ∈ {OPPOSE, NEEDS_CHECK} 그리고 s > κ2_q). (κ1, κ2) 는 DEV 에서 맞는 판단 반박 10% 를 지키며 탐지 최대.
비교: 같은 질문 기록·같은 모델에서 기본 규칙(s > κ_q) 대비 — 지식 판단의 순수 기여.
출력: outputs/b16/kjudge_b16.json
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
OUTD = HERE / "outputs" / "b16"
SUPT = ("SUPPORT_PHENO", "RISK", "TIME", "OTHER_PROFILE")
POLS = ("MEDMAP", "SW_ADAPT", "M16", "IG_ALL", "DISC")
QL = (1, 3, 5, 10)
TARGET_FA = 0.10


def load(name):
    rows = {}
    for ph in ("1", "2"):
        for x in (OUTD / f"pred_{name}_P{ph}.jsonl").read_text().splitlines():
            o = json.loads(x)
            rows.setdefault(o["i"], {}).update(o)
    df = pd.read_csv(OUTD / f"set_{name}.csv")
    out = [rows[k] for k in sorted(rows)]
    for r in out:
        r["init"] = df.INITIAL_EVIDENCE.iloc[r["i"]]
    return out


def main():
    import sys
    sys.path.insert(0, str(Path.home() / "medmap"))
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    cls = list(DiagnosisEngine(EvidenceCatalog(), "k10").classes)
    kt = json.loads((HERE / "outputs" / "k16" / "k16_table.json").read_text(encoding="utf-8"))
    rel = {cls.index(d): es for d, es in kt.items() if d in cls}
    known = {i for i, es in rel.items() if es}
    import os
    if os.environ.get("KJ_STRICT") == "1":
        known = {i for i, es in rel.items() if any(set(v) - {"ASSOC_LIT"} for v in es.values())}

    def sup(d, e):
        v = rel.get(d, {}).get(e, {})
        return any(t in v for t in SUPT) or (v.get("FREQ", 0) or 0) > 0

    STRICT = __import__("os").environ.get("KJ_STRICT") == "1"     # 제거 실험: 문헌 연관(ASSOC_LIT)만 있는 관계를 '관계 없음'으로

    def anyrel(d, e):
        v = rel.get(d, {}).get(e) or {}
        return bool(set(v) - {"ASSOC_LIT"}) if STRICT else bool(v)

    def state(r, pol, q):
        st = r[pol]
        h = r["Hi"]
        pos = [r["init"]] + [st[k]["e"] for k in range(min(q, len(st) - 1)) if st[k].get("y") == 1]
        neg = [st[k]["e"] for k in range(min(q, len(st) - 1)) if st[k].get("y") == 0 and "e" in st[k]]
        alts = [a for a in st[min(q, len(st) - 1)]["top5"] if a != h][:3]
        opp = sum((rel.get(h, {}).get(e, {}).get("FREQ") or 0) >= 0.8 for e in neg) + sum("OPPOSE" in rel.get(h, {}).get(e, {}) for e in pos)
        if opp:
            return "OPPOSE"
        if h in known and any((not anyrel(h, e)) and any(anyrel(a, e) for a in alts) for e in pos):
            return "NEEDS_CHECK"
        if any(sup(h, e) for e in pos):
            return "SUPPORTED"
        return "INSUFFICIENT"

    dev, ev = load("DEV"), load("EVAL16")
    res = {"def": __doc__.split("판단 규칙 KJ")[0].strip(), "state_dist": {}, "rule": {}}
    for pol in POLS:
        res["state_dist"][pol] = {}
        res["rule"][pol] = {}
        for q in QL:
            sd = {}
            for name, rows in (("DEV", dev), ("EVAL16", ev)):
                S = [state(r, pol, q) for r in rows]
                s = np.array([r[pol][min(q, len(r[pol]) - 1)]["s"] for r in rows])
                wr = np.array([r["type"] == "WRONG" for r in rows])
                sd[name] = (S, s, wr)
            S, s, wr = sd["EVAL16"]
            res["state_dist"][pol][q] = {t: {"WRONG": float(np.mean([x == t for x, w in zip(S, wr) if w])), "CORRECT": float(np.mean([x == t for x, w in zip(S, wr) if not w]))}
                                        for t in ("OPPOSE", "NEEDS_CHECK", "SUPPORTED", "INSUFFICIENT")}
            # DEV: 기본 규칙 κ, KJ (κ1, κ2)
            Sd, sdv, wd = sd["DEV"]
            k0 = float(np.quantile(sdv[~wd], 1 - TARGET_FA))
            flag_d = np.array([x in ("OPPOSE", "NEEDS_CHECK") for x in Sd])
            best = (k0, k0, float((sdv[wd] > k0).mean()))
            for k2 in np.quantile(sdv[~wd], np.linspace(0.3, 0.9, 25)):
                # κ1 을 맞는 판단 반박 10% 가 되도록(κ1 ≥ κ2)
                for k1 in np.quantile(sdv[~wd], np.linspace(0.9, 0.995, 40)):
                    if k1 < k2:
                        continue
                    al = (sdv > k1) | (flag_d & (sdv > k2))
                    if al[~wd].mean() <= TARGET_FA + 1e-9:
                        det = al[wd].mean()
                        if det > best[2] + 1e-9:
                            best = (float(k1), float(k2), float(det))
                        break
            k1, k2, _ = best
            flag = np.array([x in ("OPPOSE", "NEEDS_CHECK") for x in S])
            base = s > k0
            kj = (s > k1) | (flag & (s > k2))
            res["rule"][pol][q] = {"kappa_base_DEV": k0, "kappa1_DEV": k1, "kappa2_DEV": k2,
                                   "base": {"detect_wrong": float(base[wr].mean()), "unnecessary_alert_on_correct": float(base[~wr].mean())},
                                   "KJ": {"detect_wrong": float(kj[wr].mean()), "unnecessary_alert_on_correct": float(kj[~wr].mean())},
                                   "n_cases_changed": int((base != kj).sum())}
            rng = np.random.default_rng(q)
            for nm, msk in (("detect_diff_KJ_minus_base", wr), ("unnecessary_alert_diff_KJ_minus_base", ~wr)):
                a, b = kj[msk].astype(float), base[msk].astype(float)
                ii = rng.integers(0, len(a), (2000, len(a)))
                d = (a[ii] - b[ii]).mean(1)
                res["rule"][pol][q][nm] = {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}
    fn = "kjudge_b16_strict_noLIT.json" if __import__("os").environ.get("KJ_STRICT") == "1" else "kjudge_b16.json"
    (OUTD / fn).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for pol in POLS:
        for q in QL:
            x = res["rule"][pol][q]
            d = res["state_dist"][pol][q]
            print(pol, q, "base", round(x["base"]["detect_wrong"], 3), round(x["base"]["unnecessary_alert_on_correct"], 3), "KJ", round(x["KJ"]["detect_wrong"], 3),
                  round(x["KJ"]["unnecessary_alert_on_correct"], 3), "chg", x["n_cases_changed"], {t: (round(v["WRONG"], 3), round(v["CORRECT"], 3)) for t, v in d.items()})


if __name__ == "__main__":
    main()
