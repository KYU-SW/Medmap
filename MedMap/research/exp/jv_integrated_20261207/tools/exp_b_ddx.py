"""EXP-B 의학적 근거 타당성 — 관측이 질환 가설을 지지하는가(질환×증거 쌍 분류). DDXPlus(합성).
정답(독립): DDXPlus 생성기 질환 정의(release_conditions.json 의 symptoms ∪ antecedents) — 우리 알고리즘·엔진과 무관하게 작성된 정의.
예측기:
  BA_ANY   : 기존 지식표(BASE-16 k16_table: HSDN 문헌 공출현·DisMech·HPO 빈도·STEP15 프로필) 관계 하나라도 → 지지
  BA_CUR   : 같은 지식표에서 문헌 공출현(LIT)만인 관계 제외(선별 관계만)
  BB_LR    : 학습 자료 통계 우도비 P(예|d)/평균 P(예|다른 질환) (k10 우도표 pyes = DDXPlus 학습 80% 빈도) — 문턱 없는 AUROC + 문턱 1·2 의 정밀도·재현율
  BB_LR_AQ : 같은 우도비, 단 '검사받은 집단' 문제 점검 — DDXPlus 는 모든 문항이 모든 환자에 응답되므로 해당 없음(기록)
  COMB     : BA_CUR 있음 또는 BB_LR ≥ 2
평가 단위 = 질환×증거 쌍(예/아니오 문항 208 × 질환 49). 정답 양성 비율·정밀도·재현율·F1·AUROC.
주의: 우도비는 생성기 자료에서 계산 → 생성기 정의를 거의 그대로 반영(순환) — '자료 통계가 있으면 정의 복원 가능' 이상을 주장하지 않음.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

H = Path(__file__).resolve().parents[1]
EXP = H.parent
sys.path.insert(0, str(EXP / "base15_eval" / "tools"))
import f1_doctor_review as F1  # noqa: E402


def prf(pred, gold):
    tp = int((pred & gold).sum())
    p = tp / max(1, pred.sum())
    r = tp / max(1, gold.sum())
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4), "n_pred": int(pred.sum())}


def auc(s, y):
    from scipy.stats import rankdata
    r = rankdata(s)
    n1, n0 = y.sum(), (~y).sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def main():
    S = F1.Sim()
    cond = json.loads((F1.EXT / "data" / "release_conditions.json").read_text())
    kt = json.loads((EXP / "base16_eval" / "outputs" / "k16" / "k16_table.json").read_text())
    rows = []
    for d in S.cls:
        c = cond.get(d)
        if not c:
            continue
        gold = set(c.get("symptoms") or {}) | set(c.get("antecedents") or {})
        di = S.ci[d]
        rel = kt.get(d, {})
        for e in S.binq:
            py = S.pyes[e]
            lr = float(py[di] / max(1e-6, np.mean(np.delete(py, di))))
            r = rel.get(e) or {}
            rows.append((e in gold, bool(r), bool({k for k in r if k != "ASSOC_LIT"}), lr, d in kt))
    y = np.array([r[0] for r in rows])
    ba_any = np.array([r[1] for r in rows])
    ba_cur = np.array([r[2] for r in rows])
    lr = np.array([r[3] for r in rows])
    kb_dz = np.array([r[4] for r in rows])
    out = {"n_pairs": len(rows), "gold_positive": int(y.sum()), "diseases_with_kb": int(len({r for r in kt})),
           "BA_ANY": prf(ba_any, y), "BA_CUR": prf(ba_cur, y),
           "BB_LR>=1": prf(lr >= 1, y), "BB_LR>=2": prf(lr >= 2, y), "BB_LR_auc": round(auc(lr, y), 4),
           "COMB(BA_CUR|LR>=2)": prf(ba_cur | (lr >= 2), y),
           "KB_covered_subset": {"n": int(kb_dz.sum()), "BA_ANY": prf(ba_any[kb_dz], y[kb_dz]), "BA_CUR": prf(ba_cur[kb_dz], y[kb_dz]),
                                 "BB_LR>=2": prf((lr >= 2)[kb_dz], y[kb_dz])},
           "note": "정답 = DDXPlus 생성기 정의(합성). 우도비는 같은 생성기 자료에서 계산(순환 — 정의 복원력 측정). 지식표 관계 없음 ≠ 반대 근거."}
    (H / "outputs").mkdir(exist_ok=True)
    (H / "outputs" / "exp_b_ddx.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
