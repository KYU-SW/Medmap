"""BASE-14 실험 4 — 다음 질문 선택(이번에 새로 실행, DDXPlus 합성 개발 자료, 2026-12-04).

대상: 실험 1 SN 세트(holdout B 풀, 자연 분포) 앞 1,000명(파일 순서) — STEP16B SIM_COHORT 와 다른 실행.
시작 = 나이·성별·첫 증상. 질문 후보 = 예/아니오(B형) 문항(제품 카탈로그가 받는 것). 답 = 환자 증거에 있으면 예, 없으면 아니오.
선택기: RANDOM(seed 1·2·3) · FIXED(학습 80% 표본 10만 명의 양성 빈도순, 고정) · IG(제품 NextInformationEngine.rank_questions).
진단 = 제품 DiagnosisEngine(k10) — 모든 선택기 같은 엔진·같은 질문 수.
지표: 질문 0·1·3·5개 후 상위1·상위3, 5개 안에 상위1 정답 도달까지 질문 수, 중복 질문 0(구조상).
참고(같은 질문 수 아님): BASD 대화형 최종 성능과 평균 질문 수(실험 1 SN 포획).
"""
from __future__ import annotations

import ast
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXT = Path.home() / "medmap_b11_external"
PRODUCT = Path.home() / "medmap"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
OUTD = HERE / "outputs" / ("e4" if N == 1000 else f"e4_smoke{N}")
QMAX = 5


def main():
    import numpy as np
    import pandas as pd
    sys.path.insert(0, str(PRODUCT))
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    from medmap.next_information import AnswerLikelihoodTable
    from medmap.patient_state import PatientState, negative, positive
    cat = EvidenceCatalog()
    eng = DiagnosisEngine(cat, "k10")
    lik = AnswerLikelihoodTable(cat)
    evd = json.loads((EXT / "data" / "release_evidences.json").read_text())
    binq = sorted([e for e, v in evd.items() if v.get("data_type") == "B" and e in lik.index], key=lambda e: int(e[2:]))
    tr = pd.read_csv(EXT / "data" / "basd_train80.zip", nrows=100000)
    freq = Counter(t.split("_@_")[0] for ev in tr.EVIDENCES for t in ast.literal_eval(ev))
    fixed_order = sorted(binq, key=lambda e: (-freq.get(e, 0), int(e[2:])))
    s = pd.read_csv(HERE / "outputs" / "e1" / "set_SN.csv").head(N)

    def ask(state, codes, e):
        return state.with_answer(e, positive() if e in codes else negative())

    def ig_pick(state):
        dx = eng.diagnose(state)
        post = np.array([dx.probabilities[c] for c in eng.classes], dtype=np.float64)
        g = lik.information_gain(post)
        el = [e for e in binq if not state.is_asked(e)]
        return min(el, key=lambda e: (-round(float(g[lik.index[e]]), 12), int(e[2:])))

    sels = {"RANDOM_s1": 1, "RANDOM_s2": 2, "RANDOM_s3": 3, "FIXED": None, "IG": None}
    res = {k: {q: {"top1": [], "top3": []} for q in (0, 1, 3, 5)} for k in sels}
    reach = {k: [] for k in sels}
    t0 = time.time()
    for i, r in enumerate(s.itertuples()):
        codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)}
        init = r.INITIAL_EVIDENCE if r.INITIAL_EVIDENCE in lik.index or r.INITIAL_EVIDENCE in evd else None
        for name, seed in sels.items():
            st = PatientState.new(int(r.AGE), r.SEX, initial_evidence=init)
            rnd = random.Random(seed * 100003 + i) if seed else None
            first_hit = None
            for q in range(QMAX + 1):
                rank = [c for c, _ in eng.diagnose(st).ranking]
                if q in res[name]:
                    res[name][q]["top1"].append(rank[0] == r.PATHOLOGY)
                    res[name][q]["top3"].append(r.PATHOLOGY in rank[:3])
                if first_hit is None and rank[0] == r.PATHOLOGY:
                    first_hit = q
                if q == QMAX:
                    break
                el = [e for e in binq if not st.is_asked(e)]
                if name.startswith("RANDOM"):
                    e = rnd.choice(el)
                elif name == "FIXED":
                    e = next(x for x in fixed_order if not st.is_asked(x))
                else:
                    e = ig_pick(st)
                st = ask(st, codes, e)
            reach[name].append(first_hit)
        if i % 100 == 0:
            print(i, N, round(time.time() - t0), flush=True)
    out = {"n": len(s), "qmax": QMAX, "selectors": {}}
    rng = np.random.default_rng(20261204)
    idx = rng.integers(0, len(s), (2000, len(s)))
    for name in sels:
        d = {f"q{q}_{m}": float(np.mean(v[m])) for q, v in res[name].items() for m in ("top1", "top3")}
        rc = reach[name]
        d["reached_top1_within5"] = float(np.mean([x is not None for x in rc]))
        d["mean_q_to_top1_if_reached"] = float(np.mean([x for x in rc if x is not None])) if any(x is not None for x in rc) else None
        out["selectors"][name] = d
    for q in (1, 3, 5):
        a = np.array(res["IG"][q]["top1"], float)
        for b_name in ("RANDOM_s1", "FIXED"):
            b = np.array(res[b_name][q]["top1"], float)
            dd = (a[idx] - b[idx]).mean(1)
            out[f"IG_minus_{b_name}_top1_q{q}"] = {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(dd, .025)), float(np.quantile(dd, .975))]}
    z = np.load(EXT / "basd_capture_b14_SN.npz")
    pk = [str(x) for x in z["patho_keys"]]
    b1 = np.mean([pk[int(np.argmax(z["final"][j]))] == pk[int(z["true"][j])] for j in range(N)])
    b3 = np.mean([int(z["true"][j]) in np.argsort(-z["final"][j])[:3] for j in range(N)])
    out["BASD_reference_not_same_question_count"] = {"top1": float(b1), "top3": float(b3), "mean_inquired": float(z["inquired"][:N].sum(1).mean())}
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "score_e4.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
