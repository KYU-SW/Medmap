"""BASE-19 S8-B — ER-REASON SCT: 새 정보에 따른 가설 갱신 방향 (2순위 목표, 전문가 정답, 2026-12-04).

정답: sct_reasoning.dxupdate(−2~+2) = 응급의학과 전문의 2인 독립 채점 + 3번째 전문의 조정 합의값(논문 2505.22919 §2.2).
  '판단 갱신 방향'의 정답이지 판단의 임상적 적절성 정답이 아니다. 194 사례·787 항목, 과거 개발 사용 이력 있음 → 독립 검증 아님.
입력(제한 자료 — 로컬 결정적 처리만, 원문·행 출력 없음): 기본 정보 = sct_test.One_Sentence_Extracted, 가설 = differential, 새 정보 = evidence.
MedMap 엔진: 가설 h 를 의사 판단으로 넣고 (기본) 과 (기본 + 새 정보) 두 번 prepare → h 의 근거 점수 변화
  Δ = [지지 등급 합 − 3×반대 수 + 수치 근거 로그합] (h 의 compare 결과) 의 차이. 예측 방향 = sign(Δ).
비교: KNOW0(지식 없음: 새 정보에 환자 현재 양성 소견이 있으면 +, 부정 소견만 있으면 −, 없으면 0) · MAJ(+1 고정).
지표: 방향 3분류 정확도·macro-F1(−/0/+), Spearman(Δ, dxupdate), 방향 일치(정답 0 제외) 비율, 가설 연결 실패율.
출력: outputs/s8/erreason_sct_eval.json (집계만)
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base19_engine"))
R = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/er-reason-1.1.0"))


def score(c):
    if c is None:
        return None
    return sum(g for _, g, _, _ in c["support"]) - 3 * len(c["oppose"]) + sum(math.log(max(v, 1e-4) / 0.5) for v in c["numeric"].values())


def sgn(x):
    return 0 if x == 0 else (1 if x > 0 else -1)


def macro_f1(y, p):
    fs = []
    for c in (-1, 0, 1):
        tp = sum(a == c and b == c for a, b in zip(y, p))
        fp = sum(a != c and b == c for a, b in zip(y, p))
        fn = sum(a == c and b != c for a, b in zip(y, p))
        pr = tp / max(tp + fp, 1)
        rc = tp / max(tp + fn, 1)
        fs.append(2 * pr * rc / max(pr + rc, 1e-9))
    return float(np.mean(fs))


def main():
    import engine_b19 as EN
    import extractor_b19 as X
    from scipy.stats import spearmanr
    eng = EN.MedMapEngine(use_prior=True)
    t = pl.read_csv(R / "sct_test.csv", columns=["encounterkey", "One_Sentence_Extracted"], infer_schema=False)
    base = dict(t.iter_rows())
    r = pl.read_csv(R / "sct_reasoning.csv", columns=["encounterkey", "differential", "evidence", "dxupdate"], infer_schema=False)
    y, pe, pk, dl, linkfail = [], [], [], [], 0
    cache = {}
    for enc, dif, ev, up in r.iter_rows():
        try:
            u = int(float(up))
        except (TypeError, ValueError):
            continue
        b = base.get(enc) or ""
        inp0 = {"case_id": "s", "documents": [{"text": b}], "doctor": {"hypotheses": [{"text": dif}]}, "setting": "ED"}
        k0 = (enc, dif)
        if k0 not in cache:
            cache[k0] = eng.prepare(inp0)
        P0 = cache[k0]
        P1 = eng.prepare({**inp0, "documents": [{"text": b}, {"text": ev}]})
        h = P0["doctor"][0] if P0["doctor"] else None
        if h is None:
            linkfail += 1
            d = 0.0
        else:
            c0 = P0["comp"].get(h) or eng.compare(h, P0["st"] | {"present_all": P0["st"].get("present_all", P0["st"]["present"])})
            c1 = P1["comp"].get(h) or eng.compare(h, P1["st"] | {"present_all": P1["st"].get("present_all", P1["st"]["present"])})
            d = (score(c1) or 0) - (score(c0) or 0)
        evs = [e for e in X.extract(ev, "", "e") if e.experiencer == "PATIENT" and e.sense_status != "AMBIGUOUS" and e.concept_type in ("finding", "disease", "lab")]
        kn = 1 if any(e.assertion_status == "PRESENT" for e in evs) else (-1 if any(e.assertion_status == "ABSENT" for e in evs) else 0)
        y.append(u)
        dl.append(d)
        pe.append(sgn(d))
        pk.append(kn)
    ys = [sgn(v) for v in y]
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_items": len(y), "gold_dist": dict(Counter(y)), "hypothesis_link_fail": linkfail, "methods": {}}
    for name, p in (("MEDMAP_B19", pe), ("KNOW0_no_knowledge", pk), ("MAJ_plus1", [1] * len(y))):
        nz = [(a, b) for a, b in zip(ys, p) if a != 0]
        res["methods"][name] = {"acc3": round(float(np.mean([a == b for a, b in zip(ys, p)])), 4), "macroF1_3": round(macro_f1(ys, p), 4),
                                "dir_agree_nonzero_gold": round(float(np.mean([a == b for a, b in nz])), 4) if nz else None,
                                "pred_dist": dict(Counter(p))}
    rho = spearmanr(dl, y)
    res["methods"]["MEDMAP_B19"]["spearman_delta_vs_dxupdate"] = round(float(rho.correlation), 4) if not np.isnan(rho.correlation) else None
    res["methods"]["MEDMAP_B19"]["spearman_p"] = float(rho.pvalue) if not np.isnan(rho.pvalue) else None
    out = HERE / "outputs" / "s8"
    out.mkdir(parents=True, exist_ok=True)
    (out / "erreason_sct_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "doc"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
