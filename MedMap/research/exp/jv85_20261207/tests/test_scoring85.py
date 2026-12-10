"""85회차 채점 코드 반례 시험(지시 15절 1–10). 기대 판정은 반례 정의에서 사람이 고정(채점기 출력으로 정답을 만들지 않음).
실행: ~/ai_env/bin/python -I tests/test_scoring85.py → 종료 코드 = 실패 수."""
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H / "tools"))
import score85 as S  # noqa: E402

R = []


def chk(cid, name, got, want):
    ok = got == want
    R.append(ok)
    print(("PASS" if ok else "FAIL"), cid, name, "" if ok else f"got={got} want={want}")


g_dx = {"alternatives": {"must": ["MM:PE"], "forbidden": ["MM:T2D"], "complete": False}}
chk("SC1", "올바른 질환 + 무관한(금지) 질환 동시 추천 → 실패", S.score_case({"alternatives": ["MM:PE", "MM:T2D"]}, g_dx)["case"], "FAIL")

g_r = {"reasons": {"must": ["D4"], "forbidden": ["D2"], "complete": True, "allowed": ["D3"]}}
chk("SC2", "올바른 부족 원인 + 잘못된 부족 원인 동시 → 실패", S.score_case({"reasons": ["D4", "D2"]}, g_r)["case"], "FAIL")

g_t = {"tests": {"must": ["CTPA"], "forbidden": ["DDIMER"], "complete": False}}
chk("SC3", "필요 검사 + 적용 조건 불충족 검사 동시 → 실패", S.score_case({"tests": ["CTPA", "DDIMER"]}, g_t)["case"], "FAIL")

g_s = {"states": {"must": ["SUPPORTED"], "forbidden": ["NO_SUPPORT"], "complete": False}}
chk("SC4", "올바른 상태 + 모순 상태 동시 → 실패", S.score_case({"states": ["SUPPORTED", "NO_SUPPORT"]}, g_s)["case"], "FAIL")

g_tr = {"tests": {"must": ["CTPA"], "complete": False, "reasons": {"CTPA": ["CURRENT:C"]}}}
chk("SC5", "검사 이름은 맞지만 필요 이유가 틀림 → 실패", S.score_case({"tests": {"CTPA": {"reason": "DISC:MM:MI"}}}, g_tr)["case"], "FAIL")

g_q = {"questions": {"must": ["CODE:MM:HX_COPD_DIAGNOSED"], "complete": False, "reasons": {"CODE:MM:HX_COPD_DIAGNOSED": ["DISC:MM:COPD_EXACERBATION"]}}}
chk("SC6", "질문은 맞지만 구별 이유가 틀림 → 실패", S.score_case({"questions": {"CODE:MM:HX_COPD_DIAGNOSED": {"reason": "CURRENT"}}}, g_q)["case"], "FAIL")

g_src = {"criteria_basis": {"must": ["np_elevated_nonacute"], "complete": False, "sources": {"np_elevated_nonacute": "ESC-HF-2021"}}}
chk("SC7", "출처는 있으나 설명과 출처가 다름 → 실패", S.score_case({"criteria_basis": {"np_elevated_nonacute": {"source": "B09-GOLD26"}}}, g_src)["case"], "FAIL")

chk("SC8", "올바른 결과 + 미래 환자 정보 사용 → 실패", S.score_case({"states": ["SUPPORTED"]}, g_s, future_info_used=True)["case"], "FAIL")

g_partial = {"states": {"must": ["SUPPORTED"], "complete": False}, "discrimination": {"not_evaluable": "기능 미구현"}}
chk("SC9", "일부만 맞고 나머지 미구현 → 전체 성공(FULL_PASS) 아님", S.score_case({"states": ["SUPPORTED"]}, g_partial)["case"], "EVALUATED_PASS")

chk("SC10", "정답 없는 기능을 자동 통과 금지 → NOT_EVALUATED", S.score_case({"discrimination": ["X"]}, {"discrimination": None})["case"], "NOT_EVALUATED")

chk("SC11", "설명 주장 오류가 있으면 판단 상태가 맞아도 실패", S.score_case({"states": ["SUPPORTED"]}, g_s, claim_errors=[("NOT_MET_AS_EXCLUSION", 0, "x")])["case"], "FAIL")
chk("SC12", "대조: 필수만 정확 → FULL_PASS", S.score_case({"states": ["SUPPORTED"]}, g_s)["case"], "FULL_PASS")
chk("SC13", "대조: 정답 불완전(complete=False)일 때 미정의 추가 항목은 실패 아님(미검증 추가로 기록)",
    (lambda r: (r["case"], r["fields"]["tests"]["unverified_extra"]))(S.score_case({"tests": ["CTPA", "ECHO"]}, g_t)), ("FULL_PASS", ["ECHO"]))
chk("SC14", "정답 완전(complete=True)일 때 미정의 추가 항목 → 실패", S.score_case({"reasons": ["D4", "D9"]}, g_r)["case"], "FAIL")
fails = R.count(False)
print(f"FAILS={fails} / {len(R)}")
sys.exit(fails)
