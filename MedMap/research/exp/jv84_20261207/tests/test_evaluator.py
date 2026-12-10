"""평가 코드 자체 검증(12-5): 손으로 계산한 작은 정답 사례로 채점 함수(score_states·eval_ctrl2.checks)를 대조. 자체 개발 시험.
실행: ~/ai_env/bin/python -I tests/test_evaluator.py → 종료 코드 = 실패 수."""
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tools"))
import eval_validity as EV  # noqa: E402
import eval_ctrl2 as E2  # noqa: E402

R = []
c = lambda n, ok: R.append((n, bool(ok)))
g = {"req": ["SUPPORTED"], "forb": ["CONTRARY_EVIDENCE"], "allowed": ["SUPPORTED", "CITED_CONFLICT"]}
c("S1 필수만 있음 → 정답", EV.score_states(["SUPPORTED"], g)[0] is True)
c("S2 필수 + 허용된 추가 → 정답", EV.score_states(["SUPPORTED", "CITED_CONFLICT"], g)[0] is True)
c("S3 필수 + 금지 동시 → 오답(추가 오류를 허용하지 않음)", EV.score_states(["SUPPORTED", "CONTRARY_EVIDENCE"], g)[0] is False)
c("S4 필수 + 허용 밖 추가 → 오답", EV.score_states(["SUPPORTED", "HOLD"], g)[0] is False)
c("S5 필수 없음 → 오답", EV.score_states(["CITED_CONFLICT"], g)[0] is False)
c("S6 정답 필드 없음 → 채점 안 함(None)", EV.score_states(["X"], {})[0] is None)
c("S7 허용 집합 없는 부분 정답: 미표시 상태는 오류 아님", EV.score_states(["SUPPORTED", "HOLD"], {"req": ["SUPPORTED"]})[0] is True)
o = {"states": ["SUPPORTED"], "cited_fact_checks": [], "reasons": [], "alternatives": [{"disease": "X", "role": "A_ALTERNATIVE"}], "comorbidity": [],
     "questions": [], "distinguishing_questions": [{"item": "q", "alt": "X"}], "record_checks": [], "tests": [], "distinguishing_tests": [],
     "urgent": [], "argument": {"consistent_with_state": True}, "states_by_algorithm": {}}
r = E2.checks(o, {"alt_supported_none": True, "q_empty": True, "dq_none": True})
c("C1 근거 없는 대안 금지 사례에서 대안 있음 → ALT_NOISE 실패", r["ALT_NOISE"][0] is False)
c("C2 질문 없어야 하는데 구별 질문 있음 → Q_EMPTY 실패", r["Q_EMPTY"][0] is False)
c("C3 구별 항목 없어야 하는데 있음 → DQ_NONE 실패", r["DQ_NONE"][0] is False)
r = E2.checks(o, {"alt_inc": ["X"], "dq_alt": ["X"]})
c("C4 필수 대안·구별 대상 포함 → 통과", r["ALT"][0] and r["DQ_ALT"][0])
r = E2.checks(dict(o, tests=[{"id": "I2", "limits": []}]), {"test_inc": ["I3"], "test_exc": ["I2"]})
c("C5 금지 검사 제안 + 필수 누락 → TEST 실패", r["TEST"][0] is False)
for n, ok in R:
    print("PASS" if ok else "FAIL", n)
sys.exit(sum(not ok for _, ok in R))
