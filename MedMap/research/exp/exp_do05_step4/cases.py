"""STEP 4 구조적 반례 17종(기호 지식, 2026-11-28 실행 전 기대 고정). 임상 정답이 아니라 논리 원칙 시험이다.

REQUIRED 기준(이 시험의 판정 원칙 — 후보의 안전 원칙을 그대로 담고 있으므로 '후보가 원칙을 지키는가'만 시험한다. 임상적 옳음의 증거 아님):
  REQUIRED      N 이 반박되지 않았고 N 지지 양성이 하나라도 있음(만성 질환으로 설명 가능해도), 또는 필수 검토 유발 소견 양성
  NOT_REQUIRED  N 지지 양성 없음·미확인 없음, 또는 해석 가능한 반박 양성(필수 유발 없음·구별 근거 없음)
  HOLD          N 지지 양성 없음 + 관련 미확인 있음
"""
from adi import Context, Finding, Obs

KB = {
    "f_c_state": Finding("f_c_state", frozenset({"C_STATE"})),                       # 만성 보유 상태의 평소 소견
    "f_c_sig": Finding("f_c_sig", frozenset({"C_EXAC"})),                            # 악화 특이 소견(N 은 설명 못 함)
    "f_s": Finding("f_s", frozenset({"C_EXAC", "N"}), supports_n=True),              # 공통 소견
    "f_disc": Finding("f_disc", frozenset({"N"}), supports_n=True),                  # N 구별 소견
    "f_disc2": Finding("f_disc2", frozenset({"N"}), supports_n=True),
    "f_ref": Finding("f_ref", frozenset(), refutes_n=True),                          # N 반박(해석 조건 충족 시)
    "f_mand": Finding("f_mand", frozenset({"C_EXAC", "N"}), supports_n=True, mandatory_n=True),
}
E = Context(True, "RESEARCHER")         # 만성 보유 + 연구자 악화 가설(H1)
S = Context(True, None)                 # 만성 보유, 악화 가설 없음


def o(oid, f, st="PRESENT", root=None, retracted=False):
    return Obs(oid, f, st, root or oid, retracted)


CASES = [
    # id, 설명, 관측, 맥락, 기대(ADI 결정, ADI 가설 집합, REQUIRED 판정)
    (1, "기존 질환만 악화", [o("a", "f_c_sig"), o("b", "f_c_state")], E, ("NO_SIGNAL", ("H10",), "NOT_REQUIRED")),
    (2, "기존 안정 + 신규 발생", [o("a", "f_s"), o("b", "f_disc")], S, ("REVIEW_DISCRIMINATING", ("H01", "H11"), "REQUIRED")),
    (3, "악화 + 신규 공존", [o("a", "f_c_sig"), o("b", "f_disc"), o("c", "f_s")], E, ("REVIEW_DISCRIMINATING", ("H11",), "REQUIRED")),
    (4, "공통 증상만", [o("a", "f_s")], E, ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (5, "구별 근거 추가", [o("a", "f_s"), o("b", "f_c_sig"), o("c", "f_disc")], E, ("REVIEW_DISCRIMINATING", ("H11",), "REQUIRED")),
    (6, "반박 근거 존재", [o("a", "f_s"), o("b", "f_ref")], E, ("NO_REVIEW_REFUTED", ("H10",), "NOT_REQUIRED")),
    (7, "검사값 있으나 해석 조건 부족", [o("a", "f_s"), o("b", "f_ref", "UNINTERPRETABLE")], E, ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (8, "검사 결과 미확인", [o("a", "f_s"), o("b", "f_ref", "PENDING")], E, ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (9, "같은 원본에서 여러 근거", [o("a1", "f_disc", root="R1"), o("a2", "f_disc2", root="R1")], S, ("REVIEW_DISCRIMINATING", ("H01",), "REQUIRED")),
    (10, "기존 질환 가설만 변경(불변성)", [o("a", "f_s")], Context(True, "PHYSICIAN"), ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (11, "새 증거 없이 같은 원본 반복", [o("a1", "f_s", root="R1"), o("a2", "f_s", root="R1"), o("a3", "f_s", root="R1")], E,
     ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (12, "필수 검토 소견이 만성으로 설명 가능", [o("a", "f_mand")], E, ("REVIEW_MANDATORY", ("H10", "H01", "H11"), "REQUIRED")),
    (13, "만성 기록 철회", [o("a", "f_s")], Context(False, None), ("REVIEW_DISCRIMINATING", ("H01",), "REQUIRED")),
    (14, "모두 불확실", [o("a", "f_s", "UNCERTAIN"), o("b", "f_disc", "PENDING")], E, ("HOLD_INFO", ("H00", "HU"), "HOLD")),
    (15, "신규 질환 없는 공통 증상(4와 관측 동일)", [o("a", "f_s"), o("b", "f_c_state")], E, ("REVIEW_SHARED_ONLY", ("H10", "H01", "H11"), "REQUIRED")),
    (16, "서로 다른 원본의 구별 근거", [o("a", "f_disc", root="R1"), o("b", "f_disc2", root="R2")], S,
     ("REVIEW_DISCRIMINATING_MULTI_SOURCE", ("H01",), "REQUIRED")),
    (17, "같은 증상에 둘 다 기여 가능", [o("a", "f_c_sig"), o("b", "f_s")], E, ("REVIEW_SHARED_ONLY", ("H10", "H11"), "REQUIRED")),
]
