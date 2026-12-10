"""BASE-16 연구 엔진 — 제품 연결용 입출력(연구 프로토타입, 제품 코드 미수정, 2026-12-04).

한 번 호출 = 현재 상태에서 의사 판단 검토 + 다음 질문 1개. 새 답·검사 결과가 들어오면 이전 상태(prev)와 함께 다시 호출(실시간 재검토).
범위 제한: DDXPlus 49 질환·예/아니오 문항 공간(자체 모델 k10) — 실제 임상 범위 아님. 검증 = 합성·모의 판단 내부 평가뿐.

입력(dict):
  age, sex, initial_evidence(E 코드), answers: {E 코드: true/false}   # 아직 안 물은 것은 넣지 않는다(= 미확인)
  doctor: {"hypotheses": [질환, ...], "status": "suspected"|"confirmed", "known_conditions": [질환, ...]}
  budget_left(int), prev(이전 호출의 출력 state, 없으면 None)
  kappa(dict, 질문 수별 DEV 문턱 — outputs/b16/kappa_MEDMAP_DEV.json), margin(DEV 종료 기준)
출력(dict):
  review: {"state": SUPPORTED|NEEDS_CHECK|OPPOSE|INSUFFICIENT, "needs_review": bool, "score_s": float,
           "support_evidence": [...], "oppose_evidence": [...], "unknown_relation_evidence": [...], "unexplained_evidence": [...]}
  alternatives: [{"disease", "p"}] (의사 판단 제외 상위 3), coexisting_candidates(기존 질환 유지 + 추가 후보)
  next_question: {"evidence", "question_text", "purpose": VERIFY_HYPOTHESIS|DISCRIMINATE_ALTERNATIVES, "reason"} 또는 None
  stop: {"stop": bool, "reason"} · alert_event: 새 경고인지(같은 대안·같은 상태면 재경고 안 함) · state(다음 호출에 prev 로 전달)
  sources: 지식 관계 출처(HSDN 문헌 연관 = 확률 아님 / DisMech / STEP15 프로필 / HPO 빈도) · caveats
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import b16_sim as B  # noqa: E402

SUPT = ("SUPPORT_PHENO", "RISK", "TIME", "OTHER_PROFILE")


class Engine:
    def __init__(self):
        self.kappa = json.loads((B.OUTD / "kappa_MEDMAP_DEV.json").read_text())
        sc = json.loads((B.OUTD / "score_b16.json").read_text()) if (B.OUTD / "score_b16.json").exists() else {}
        self.margin = (sc.get("auto_stop", {}).get("SW_ADAPT|MARGIN") or {}).get("margin_DEV")
        self.sim = B.Sim16(self.kappa)
        self.kt = json.loads((HERE / "outputs" / "k16" / "k16_table.json").read_text(encoding="utf-8"))
        self.evd = json.loads((B.EXT / "data" / "release_evidences.json").read_text())

    def review(self, inp: dict) -> dict:
        S = self.sim
        st = S.PS.new(int(inp["age"]), inp["sex"], initial_evidence=inp["initial_evidence"])
        for e, v in inp.get("answers", {}).items():
            if not st.is_asked(e) and e in S.cat.answer_space:
                st = st.with_answer(e, S.pos() if v else S.neg())
        p = S.post(st)
        hyps = [h for h in inp["doctor"]["hypotheses"] if h in S.ci]
        if not hyps:
            return {"error": "의사 판단 질환이 엔진 질환 범위(DDXPlus 49) 밖 — 판단 보류", "stop": {"stop": True, "reason": "범위 밖"}}
        H = max(hyps, key=lambda h: p[S.ci[h]])
        h = S.ci[H]
        hset = {S.ci[x] for x in hyps}
        out_alts = [int(i) for i in np.argsort(-p) if i not in hset][:3]
        s = float(np.log(max(p[out_alts[0]], 1e-12)) - np.log(max(max(p[i] for i in hset), 1e-12)))
        nq = len(inp.get("answers", {}))
        kap = self.kappa.get(str(min(nq, 10)))
        pos = [inp["initial_evidence"]] + [e for e, v in inp.get("answers", {}).items() if v]
        neg = [e for e, v in inp.get("answers", {}).items() if not v]
        rel = self.kt.get(H, {})
        sup = [{"evidence": e, "relations": rel[e]} for e in pos if any(t in rel.get(e, {}) for t in SUPT) or (rel.get(e, {}).get("FREQ") or 0) > 0]
        opp = [{"evidence": e, "relation": "HPO 빈도 ≥0.8 소견이 없음", "freq": rel[e]["FREQ"]} for e in neg if (rel.get(e, {}).get("FREQ") or 0) >= 0.8]
        opp += [{"evidence": e, "relation": rel[e]["OPPOSE"]} for e in pos if "OPPOSE" in rel.get(e, {})]
        alts_names = [S.cls[i] for i in out_alts]
        unknown = [e for e in pos if not rel.get(e)]
        unexpl = [e for e in pos if rel and not rel.get(e) and any(self.kt.get(a, {}).get(e) for a in alts_names)]
        state = "OPPOSE" if opp else ("NEEDS_CHECK" if unexpl else ("SUPPORTED" if sup else "INSUFFICIENT"))
        needs = kap is not None and s > kap
        # 다음 질문: 경고 상태(문제 확인) → 대안 구별(목적 전환), 아니면 판단 검증(BASE-15 점수)
        e, sc = S.pick16("SW_ADAPT", st, p, H, pos, None, min(nq, 10)) if inp.get("budget_left", 1) > 0 else (None, 0.0)
        purpose = "DISCRIMINATE_ALTERNATIVES" if needs else "VERIFY_HYPOTHESIS"
        stop = {"stop": False, "reason": ""}
        if inp.get("budget_left", 1) <= 0:
            stop = {"stop": True, "reason": "질문 예산 소진"}
        elif self.margin is not None and kap is not None and abs(s - kap) >= self.margin:
            stop = {"stop": True, "reason": "판단 점수가 문턱에서 충분히 멂(DEV 기준) — 질문 종료는 진단 확정이 아님"}
        prev = inp.get("prev") or {}
        alert_event = bool(needs and (not prev.get("needs_review") or prev.get("top_alt") != alts_names[0]))
        known = [k for k in inp["doctor"].get("known_conditions", []) if k in S.ci]
        res = {
            "review": {"hypothesis_reviewed": H, "hypothesis_status": inp["doctor"].get("status", "suspected"), "state": state,
                       "needs_review": needs, "score_s": s, "kappa": kap, "support_evidence": sup, "oppose_evidence": opp,
                       "unknown_relation_evidence": unknown, "unexplained_evidence": unexpl},
            "alternatives": [{"disease": S.cls[i], "p": float(p[i])} for i in out_alts],
            "coexisting_candidates": [{"keep": k, "add": alts_names[0]} for k in known] if needs and known else [],
            "next_question": None if (e is None or stop["stop"]) else {"evidence": e, "question_text": self.evd.get(e, {}).get("question_en"), "purpose": purpose,
                                                                    "reason": ("의사 판단과 상위 대안을 가르는 기대 |log 우도비| 최대" if purpose == "VERIFY_HYPOTHESIS"
                                                                               else "재검토 필요 상태 — 상위 대안들끼리 구별하는 정보이득 최대"), "score": sc},
            "stop": stop, "alert_event": alert_event,
            "state": {"needs_review": needs, "top_alt": alts_names[0], "n_questions": nq},
            "sources": "k16 지식표: HSDN(문헌 연관, 확률 아님)·DisMech 표현형·STEP15 질환 프로필·HPO 빈도. 관계 없음 = 지식 없음(반대 근거 아님).",
            "caveats": "연구 프로토타입. DDXPlus 합성·모의 판단 내부 평가만. 실제 의사 오진 감소 미검증."}
        return res


if __name__ == "__main__":
    eng = Engine()
    demo = {"age": 60, "sex": "M", "initial_evidence": "E_66", "answers": {}, "doctor": {"hypotheses": ["Pneumonia"], "status": "suspected", "known_conditions": []}, "budget_left": 5}
    out = eng.review(demo)
    print(json.dumps({k: out[k] for k in ("review", "alternatives", "next_question", "stop")}, ensure_ascii=False, indent=1, default=float)[:2500])
    ans = {out["next_question"]["evidence"]: True}
    out2 = eng.review({**demo, "answers": ans, "budget_left": 4, "prev": out["state"]})
    print("after answer:", out2["review"]["state"], out2["review"]["needs_review"], out2["alert_event"], out2["next_question"]["purpose"] if out2["next_question"] else None)
