"""BASE-19 F — DDXPlus 합성 퇴행 시험 (계획 v2·ADD-5 비열등, 2026-12-05, 79회차).

목적: BASE-19 엔진의 질문 점수 경로(engine_b19.medmap_core — 비교 대상 선택 + MEDMAP 수식)를 BASE-16 과 같은 조건으로 돌려
      BASE-16 질문 성능을 유지하는지(비열등) 확인. 엔진 전체(추출·후보·순위)는 DDXPlus 코드 입력에 맞지 않으므로 이 시험 범위 밖 — 보고서에 그렇게 쓴다.
같은 조건: BASE-16 Sim16(49 질환 모델·k10 가능도표 pyes·질문 후보·답 규칙·모의 의사 판단 hyp_for·전환 문턱 κ(DEV)·씨앗) 그대로,
           medmap_scores(use_k=False) 만 medmap_core 호출로 교체. use_k=True(MEDMAP_K)는 엔진에 같은 기능이 없어 원본 유지(시험 대상 아님).
대상 정책: MEDMAP · MEDMAP_KQ · SW_FIX2 · SW_SOFT · MEDMAP_NOHYP(1단계) · SW_ADAPT · M16(2단계).
비교: BASE-16 저장 예측(base16_eval/outputs/b16/pred_<set>_P<phase>.jsonl, 같은 사례 i) 과 사례 대응.
지표(BASE-16 단계 기록에서 계산): 질문 q=0..10 의 정답 1위율·3위 안 비율, 질문 순서 완전 일치율.
비열등: 대응 차이(새 − 기존) 환자 단위 부트스트랩 95% 구간 하한 > −2%p (ADD-5). 점 추정만으로 판정 안 함.
출력: base19_eval/outputs/f_ddxplus/{pred_<set>_P<phase>.jsonl, regression_summary.json}
사용: python f_ddxplus_regression.py <DEV|EVAL16> <1|2> [nproc] [limit]
"""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base16_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine"))
import b16_sim as B  # noqa: E402

OUTD = HERE / "outputs" / "f_ddxplus"
POL = {"1": ["MEDMAP", "MEDMAP_KQ", "SW_FIX2", "SW_SOFT", "MEDMAP_NOHYP"], "2": ["SW_ADAPT", "M16"]}


class Sim19(B.Sim16):
    def medmap_scores(self, cand, p, h, observed_pos, use_k=False):
        if use_k:
            return super().medmap_scores(cand, p, h, observed_pos, use_k=True)
        import engine_b19 as EN
        n = len(self.cls)
        p_alt = {i: float(p[i]) for i in range(n) if i != h}
        alts = [int(i) for i in np.argsort(-p) if i != h][:3]

        def pf(d, x):
            v = self.pyes.get(x)
            return None if v is None else float(v[d])
        num, nonnum, tgt, _w = EN.medmap_core(h, p_alt, alts, [e for e in observed_pos if e in self.pyes], cand, pf)
        if nonnum:
            raise RuntimeError(f"nonnumeric candidates {len(nonnum)}")
        return num, tgt


_SIM = None


def _init(kappa):
    global _SIM
    _SIM = Sim19(kappa)


def _work(args):
    name, idx, policies = args
    import pandas as pd
    df = pd.read_csv(B.OUTD / f"set_{name}.csv")
    out = []
    for i in idx:
        r = next(df.iloc[[i]].itertuples())
        typ, H = B.F1.hyp_for(r)
        if H not in _SIM.ci:
            continue
        o = {"i": int(i), "type": typ, "H": H, "Hi": _SIM.ci[H], "truth": r.PATHOLOGY, "ti": _SIM.ci[r.PATHOLOGY]}
        for pol in policies:
            o[pol] = _SIM.run16(r, H, pol, B.SEED + int(i))
        out.append(o)
    return out


def run(name, phase, nproc=4, limit=None):
    import pandas as pd
    OUTD.mkdir(parents=True, exist_ok=True)
    n = len(pd.read_csv(B.OUTD / f"set_{name}.csv"))
    if limit:
        n = min(n, limit)
    kappa = json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text()) if phase == "2" else None
    chunks = [list(range(k, n, nproc * 4)) for k in range(nproc * 4)]
    res = []
    t0 = time.time()
    with Pool(nproc, initializer=_init, initargs=(kappa,)) as pool:
        for k, o in enumerate(pool.imap_unordered(_work, [(name, c, POL[phase]) for c in chunks])):
            res += o
            print(name, phase, f"chunk {k + 1}/{len(chunks)}", round(time.time() - t0), flush=True)
    res.sort(key=lambda x: x["i"])
    tag = f"{name}_P{phase}" + (f"_lim{limit}" if limit else "")
    (OUTD / f"pred_{tag}.jsonl").write_text("\n".join(json.dumps(x) for x in res) + "\n")
    return tag


def compare(name, phase, tag, nboot=2000):
    new = {r["i"]: r for r in map(json.loads, (OUTD / f"pred_{tag}.jsonl").read_text().splitlines())}
    old = {r["i"]: r for r in map(json.loads, (B.OUTD / f"pred_{name}_P{phase}.jsonl").read_text().splitlines())}
    ids = sorted(set(new) & set(old))
    rng = np.random.default_rng(20261205)
    out = {"n_cases": len(ids), "policies": {}}
    for pol in POL[phase]:
        same = np.mean([[s.get("e") for s in new[i][pol]] == [s.get("e") for s in old[i][pol]] for i in ids])
        res = {"question_sequence_identical_rate": round(float(same), 4), "by_q": {}}
        for q in (0, 1, 3, 5, 10):
            def at(r, k):
                st = r[pol][min(q, len(r[pol]) - 1)]
                return st["trank"] <= k
            for k in (1, 3):
                a = np.array([at(new[i], k) for i in ids], float)
                b = np.array([at(old[i], k) for i in ids], float)
                d = a - b
                bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(nboot)]
                lo, hi = np.percentile(bs, [2.5, 97.5])
                res["by_q"][f"q{q}_top{k}"] = {"new": round(float(a.mean()), 4), "base16": round(float(b.mean()), 4), "diff": round(float(d.mean()), 4),
                                               "ci95": [round(float(lo), 4), round(float(hi), 4)], "noninferior_-2pp": bool(lo > -0.02)}
        out["policies"][pol] = res
    return out


if __name__ == "__main__":
    name, phase = sys.argv[1], sys.argv[2]
    nproc = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else None
    tag = run(name, phase, nproc, limit)
    summ = compare(name, phase, tag)
    p = OUTD / "regression_summary.json"
    allr = json.loads(p.read_text()) if p.exists() else {}
    allr[tag] = summ
    p.write_text(json.dumps(allr, indent=1, ensure_ascii=False))
    print(json.dumps({k: {pp: v["question_sequence_identical_rate"] for pp, v in s["policies"].items()} for k, s in allr.items()}))
