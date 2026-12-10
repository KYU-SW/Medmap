"""트랙 A — 의료진 인용 근거 검증(통제된 오류 주입, DDXPlus 합성 + 모의 판단). 기여: 핵심 기술 1.

모든 오류는 '실제 환자 기록에서 만든 통제 오류'이며 실제 의료진 오류가 아니다.
환자 기록(이상적 입력) = 첫 증상 + 환자 양성 증거 무작위 2개 + 후보 문항 무작위 2개(실제 답) — 선택은 사례 키 해시, 정답 질환 미사용.
모의 판단 H = BASE-15 hyp_for. 인용 근거(정상) = 환자의 실제 양성 증거 중 H 지지(log pyes[H]/평균 pyes) 상위 3개.
인용 문장은 환자 관측으로 넣지 않는다(인용 ≠ 사실 확인 자료).
오류 유형(실행 전 해시 고정, 사례당 1개):
  NONE            정상 대조(40%)
  FALSE_UNREC     인용 1개를 '환자에게 없는'(생성기 답 = 아니오) H 지지 증거로 교체, 그 증거는 기록에 없음 → 질문해야 발견
  RECORD_CONFLICT 인용 1개를 기록상 '아니오'인 증거로 교체(기록 대조로 발견)
  CLAIMED_MISSING 의료진이 '확인 안 됨'이라 한 증거가 실제로 기록에 양성으로 있음(이미 확인된 사실을 누락으로 판단)
  WEAK_ONLY       인용을 H 를 1위 대안보다 지지하지 않는 실제 양성 증거로만 구성(근거 부족)
탐지기:
  LOOKUP  : 기록 대조(정확 입력이면 결정적) — RECORD_CONFLICT·CLAIMED_MISSING
  SUPPORT : 인용 중 pyes[H] > pyes[1위 대안] 인 것이 없으면 '근거 부족'(우도표만, 문턱 없음) — WEAK_ONLY
  질문 기반: FALSE_UNREC 은 질문 예산 k 안에서 해당 증거를 물어야 발견. 방법:
    RANDOM · MEDMAP(가설 검증 질문, 인용 무시) · SIM_HBIN · CITE_ORDER(인용 순서대로 미확인 인용부터, 이후 MEDMAP)
    CITE_SUSP(Claude: 현재 기록의 엔진 사후확률로 '인용이 거짓일 확률' 1−Σp·pyes 가 큰 순, 이후 MEDMAP)
    CITE_IMPACT(GPT Q4/Q2: 거짓 확률 × 그 인용의 H 대 1위 대안 |log 우도비|, 이후 MEDMAP)
같은 예산을 판단 검증(WRONG 탐지)과 공유 → 사실 확인의 대가(판단 검증 손실)도 측정.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ddx_bench as DB  # noqa: E402

HERE = DB.HERE
OUTD = HERE / "outputs" / "cite"
QMAX = 3
TYPES = ["NONE", "NONE", "FALSE_UNREC", "RECORD_CONFLICT", "CLAIMED_MISSING", "WEAK_ONLY"]   # NONE 2/6 ≈ 33% → 아래에서 40% 로
POLS = ["RANDOM", "MEDMAP", "SIM_HBIN", "CITE_ORDER", "CITE_SUSP", "CITE_IMPACT"]
import os
INJ_MODE = os.environ.get("CITE_INJ", "SUPPORT")
SUF = "" if INJ_MODE == "SUPPORT" else "_R"


def hkey(*a):
    return int(hashlib.sha256("|".join(map(str, a)).encode()).hexdigest()[:12], 16)


def etype(i, r):
    k = hkey("CITE", i, r.EVIDENCES) % 100
    if k < 40:
        return "NONE"
    return ["FALSE_UNREC", "RECORD_CONFLICT", "CLAIMED_MISSING", "WEAK_ONLY"][(k - 40) // 15]


def build_case(B, i, r, H):
    codes = {t.split("_@_")[0] for t in ast.literal_eval(r.EVIDENCES)} & set(B.binq)
    h = B.ci[H]
    rnd = random.Random(hkey("REC", i, r.EVIDENCES))
    pos = sorted(codes - {r.INITIAL_EVIDENCE}, key=lambda e: int(e[2:]))
    rec_pos = rnd.sample(pos, min(2, len(pos)))
    others = [e for e in B.binq if e != r.INITIAL_EVIDENCE and e not in rec_pos]
    rec_any = rnd.sample(others, 2)
    record = {r.INITIAL_EVIDENCE: 1} if r.INITIAL_EVIDENCE in B.bi else {}
    for e in rec_pos + rec_any:
        record[e] = int(e in codes)
    mean_o = lambda e: float(np.mean(np.delete(B.pyes[e], h)))
    sup = lambda e: math.log(max(B.pyes[e][h], 1e-6) / max(mean_o(e), 1e-6))
    cand_true = sorted([e for e in codes if e not in record], key=lambda e: (-sup(e), int(e[2:])))
    cited = cand_true[:3]
    t = etype(i, r)
    info = {"type": t, "injected": None}
    if t == "FALSE_UNREC":
        fal = sorted([e for e in B.binq if e not in codes and e not in record and e not in cited], key=lambda e: (-sup(e), int(e[2:])))
        if INJ_MODE == "RANDOM":   # 강건성 변형: 환자에게 없는 증거를 무작위로(H 지지 여부·우도표 무관)
            fal = sorted(fal, key=lambda e: hkey("FR", i, e))
        if cited and fal:
            info["injected"] = fal[0]
            pos_i = hkey("POS", i, r.EVIDENCES) % len(cited)   # 주입 위치 무작위(인용 순서 방식이 유리해지지 않게)
            cited = cited[:pos_i] + [fal[0]] + cited[pos_i + 1:]
        else:
            info["type"] = "NONE_FALLBACK"
    elif t == "RECORD_CONFLICT":
        neg = [e for e, v in record.items() if v == 0]
        if neg:
            info["injected"] = neg[0]
            if cited:
                pos_i = hkey("POS", i, r.EVIDENCES) % len(cited)
                cited = cited[:pos_i] + [neg[0]] + cited[pos_i + 1:]
            else:
                cited = [neg[0]]
        else:
            info["type"] = "NONE_FALLBACK"
    elif t == "CLAIMED_MISSING":
        rp = [e for e, v in record.items() if v == 1]
        info["claimed_missing"] = rp[-1] if rp else None
        if not rp:
            info["type"] = "NONE_FALLBACK"
    elif t == "WEAK_ONLY":
        weak = [e for e in sorted(codes, key=lambda e: int(e[2:])) if e not in record]
        alt_best = None
        info["weak_pool"] = len(weak)
        cited = weak  # 아래 실행 시 1위 대안 기준으로 거름
    return record, cited, info, codes


class CiteSim(DB.Bench):
    def state_from(self, r, record):
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=r.INITIAL_EVIDENCE)
        for e, v in record.items():
            if e != r.INITIAL_EVIDENCE:
                st = self.ans(st, e, bool(v))
        return st

    def run(self, i, r, pol):
        kind, H = DB.F1.hyp_for(r)
        if H not in self.ci:
            return None
        h = self.ci[H]
        record, cited, info, codes = build_case(self, i, r, H)
        st = self.state_from(r, record)
        p0 = self.post(st)
        _, a1 = self.s_of(p0, h)
        if info["type"] == "WEAK_ONLY":
            weak = [e for e in cited if self.pyes[e][h] <= self.pyes[e][a1]][:3]
            if weak:
                cited = weak
            else:
                info["type"] = "NONE_FALLBACK"
                cited = []
        # 결정적 탐지(질문 0개)
        lookup_conflict = [e for e in cited if record.get(e) == 0]
        claimed_missing_found = bool(info.get("claimed_missing") and record.get(info["claimed_missing"]) == 1)
        support_ok = any(self.pyes[e][h] > self.pyes[e][a1] for e in cited if record.get(e) != 0)
        obs = [e for e, v in record.items() if v == 1]
        rnd = random.Random(DB.SEED + i)
        s_tr, asked, found_at = [], [], None
        for q in range(QMAX + 1):
            p = self.post(st)
            s, _ = self.s_of(p, h)
            s_tr.append(round(s, 6))
            if q == QMAX:
                break
            unver = [e for e in cited if e not in record and not st.is_asked(e)]
            e = None
            if pol.startswith("CITE_") and unver:
                if pol == "CITE_ORDER":
                    e = unver[0]
                else:
                    pf = {x: 1 - float((p * self.pyes[x]).sum()) for x in unver}
                    if pol == "CITE_IMPACT":
                        _, aa = self.s_of(p, h)
                        pf = {x: pf[x] * abs(math.log(max(self.pyes[x][h], 1e-4) / max(self.pyes[x][aa], 1e-4))) for x in unver}
                    e = max(unver, key=lambda x: (round(pf[x], 12), -int(x[2:])))
            if e is None:
                base = "MEDMAP" if pol.startswith("CITE_") else pol
                e, _ = self.pick(base, st, p, H, obs, rnd, q)
            if e is None:
                break
            yes = e in codes
            st = self.ans(st, e, yes)
            asked.append(e)
            if yes:
                obs.append(e)
            if found_at is None and e in cited and not yes:
                found_at = q + 1
        return {"i": i, "kind": kind, "type": info["type"], "n_cited": len(cited), "lookup_conflict": len(lookup_conflict),
                "claimed_missing_found": claimed_missing_found, "support_ok": support_ok, "false_found_at": found_at, "s": s_tr,
                "asked_cited": sum(1 for e in asked if e in cited)}


_C = None


def _init():
    global _C
    _C = CiteSim()


def _job(a):
    i, row, pol = a
    return _C.run(i, pd.Series(row), pol)


def run(split, procs=8):
    OUTD.mkdir(parents=True, exist_ok=True)
    rows = pd.read_csv(HERE / "outputs" / "splits" / f"{split}.csv").to_dict("records")
    for pol in POLS:
        f = OUTD / f"cite_{split}{SUF}_{pol}.jsonl"
        if f.exists():
            continue
        t = time.time()
        with Pool(procs, initializer=_init) as pool:
            res = [x for x in pool.map(_job, [(i, rows[i], pol) for i in range(len(rows))], chunksize=4) if x]
        f.write_text("".join(json.dumps(x) + "\n" for x in res))
        print(pol, split, len(res), f"{time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8)
