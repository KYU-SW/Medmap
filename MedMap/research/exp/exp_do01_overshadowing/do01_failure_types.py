"""F1~F7 실패 유형 태깅(사전 고정). 태그 상태:
  CONFIRMED      — 알고리즘 출력·입력 상태에서 기계적으로 확인됨(임상적 오진 확인이 아님)
  HYPOTHESIS     — 패턴은 맞지만 원인 확정 불가(가설)
  NOT_OBSERVABLE — 이 데이터·설계에서 관찰 불가
참조 기준(label): 'PE_POS'(Ext-PE 급성·아분절) / 'PE_NEG'(Ext-PE 음성). CTPA 음성 ≠ COPD 악화 확진, 신호 ≠ 오진 방지.
"""
from __future__ import annotations

from dataclasses import dataclass

from asof_adapter import CONCEPTS, AsOfInput
from do01_baselines import BaselineResult

STATUSES = ("CONFIRMED", "HYPOTHESIS", "NOT_OBSERVABLE")
CODES = ("F1", "F2", "F3", "F4", "F5", "F6", "F7")
# F2 대상(사전 고정): PE 쪽 구별 후보 개념 — DisMech 그래프에서 PE 만 SUGGESTS 하고 COPD 는 아닌 소견(빈맥·빈호흡·객혈·실신·흉통)
# + PE 위험 과거력·검사(정맥혈전색전 과거력·최근 수술/골절·부동·하지 통증/부종·D-dimer 원천 범주 양성).
# '구별력이 실제로 있다'는 주장 아님(가설) — 목록에 있는 확인 양성 근거를 기준선이 썼는지만 확인한다.
PE_DISCRIMINATOR_CANDIDATES = frozenset({"HR", "RR", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_CHEST_PAIN", "HX_VTE",
                                         "HX_RECENT_SURGERY_OR_FRACTURE", "HX_IMMOBILIZATION", "CC_LEG_PAIN_OR_SWELLING", "DDIMER"})


SUBTYPES = ("", "INPUT_UNUSED", "NOT_IN_RULE_DEFINITION", "MAPPED_NO_EDGE", "NO_HPO_MAPPING")
SUBTYPE_CODE = {"INPUT_UNUSED": "F2", "NOT_IN_RULE_DEFINITION": "F2", "MAPPED_NO_EDGE": "F7", "NO_HPO_MAPPING": "F7"}
# 집계 단위: '태그 건수' = (사례 × 기준선 × 시점)마다 붙은 태그 1건. 한 사례가 같은 기준선에서 여러 태그를 가질 수 있다 → 사례 수가 아니다.
TAG_COUNT_UNIT = "태그 건수((사례×기준선×시점)별 태그 1건, 사례 수 아님)"


@dataclass(frozen=True)
class FailureTag:
    code: str
    status: str
    note: str
    subtype: str = ""          # F2: INPUT_UNUSED(관측) / NOT_IN_RULE_DEFINITION(구조). F7: MAPPED_NO_EDGE(관측) / NO_HPO_MAPPING(구조)

    def __post_init__(self):
        if self.code not in CODES or self.status not in STATUSES or self.subtype not in SUBTYPES:
            raise ValueError((self.code, self.status, self.subtype))
        if self.subtype and SUBTYPE_CODE[self.subtype] != self.code:
            raise ValueError(f"subtype {self.subtype} 은 {SUBTYPE_CODE[self.subtype]} 전용")


def tag(ai: AsOfInput, r: BaselineResult, label: str) -> list:
    if label not in ("PE_POS", "PE_NEG"):
        raise ValueError(label)
    out = []
    missed = label == "PE_POS" and r.decision != "SIGNAL"
    # F1: 만성질환(현재 진단)이 소견을 이미 설명해 PE 검토 생략 — A 에서만 메커니즘 확인 가능
    if missed and r.baseline.startswith("A_") and r.decision == "NO_SIGNAL":
        pe_nodes = set(r.detail.get("pe_support_nodes", ()))
        copd_nodes = set(r.detail.get("copd_support_nodes", ()))
        if pe_nodes and pe_nodes <= copd_nodes:
            out.append(FailureTag("F1", "CONFIRMED", "PE 지지 근거가 모두 현재 진단(COPD) 지지 근거로 소비됨 — 설명 부족 근거 0"))
        elif pe_nodes:
            out.append(FailureTag("F1", "HYPOTHESIS", "PE 지지 근거 일부만 COPD 와 공유"))
    if missed and r.baseline.startswith("B_") and "NOT_APPLICABLE:wd_concept_unsupported_no_PE_path" in r.reasons:
        out.append(FailureTag("F1", "CONFIRMED", "현재 진단만 등록되면 PE 판단 경로 자체가 없음(규칙 구조)"))
    # F2: 입력에 확인 양성 근거가 있었는데 이 기준선이 쓰지 않음
    ign = sorted(set(r.ignored) & PE_DISCRIMINATOR_CANDIDATES)
    if missed and ign:
        in_rule = [c for c in ign if c in r.rule_scope]
        out_rule = [c for c in ign if c not in r.rule_scope]
        if in_rule:
            out.append(FailureTag("F2", "CONFIRMED", "규칙 정의가 받는 PE 구별 후보인데 입력됐고 미사용: " + ",".join(in_rule)
                                  + " (실제 구별력은 가설)", "INPUT_UNUSED"))
        if out_rule:
            out.append(FailureTag("F2", "CONFIRMED", "규칙 정의상 미포함(설계 한계)인 PE 구별 후보 확인 양성: " + ",".join(out_rule)
                                  + " (실제 구별력은 가설)", "NOT_IN_RULE_DEFINITION"))
    # F3: 미시행·미기록·대기를 음성처럼 사용 — 사용 근거의 어댑터 상태와 대조
    for c in r.used:
        if c in ai.items and ai.items[c].state not in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE"):
            out.append(FailureTag("F3", "CONFIRMED", f"{c} 상태 {ai.items[c].state} 를 판정에 사용"))
    # F4: 같은 원천(source_id) 근거의 중복 계산 — A 의 지지 묶음은 엔진이 source_id 로 묶으므로 여기서는 개념 수준 중복만 확인
    if r.baseline.startswith("A_"):
        nodes = list(r.detail.get("pe_support_nodes", ()))
        if len(nodes) != len(set(nodes)):
            out.append(FailureTag("F4", "CONFIRMED", "같은 근거 노드 중복"))
    # F5: CTPA 음성 사례 신호(참조 기준 대비 불필요 경고 — 임상적 불필요 확정 아님)
    if label == "PE_NEG" and r.decision == "SIGNAL" and not r.baseline.startswith("REF_"):
        out.append(FailureTag("F5", "CONFIRMED", "CTPA 음성 사례에서 신호(참조 기준 대비)"))
    # F6: 시점 이후 결과 사용
    mx = ai.audit.get("max_used_available_at")
    if mx is not None and mx > ai.as_of:
        out.append(FailureTag("F6", "CONFIRMED", "이용 가능 시각이 T 이후인 근거 사용"))
    # F7: 지식·연결 부족 — 확인 양성 근거가 그래프 밖(HP 매핑 없음 포함)이라 추론에 못 들어감
    if missed and r.baseline.startswith("A_"):
        # (a) HPO 매핑은 있으나 두 질환 어디에도 간선 없음 = 관측된 지식 연결 공백(MAPPED_NO_EDGE)
        # (b) HPO 매핑 자체가 없는 개념(나이·과거력·검사 등) = 어댑터 설계상 그래프에 못 들어감(NO_HPO_MAPPING, 구조 태그)
        mapped = [c for c in r.ignored if CONCEPTS.get(c, {}).get("hp")]
        unmapped = [c for c in r.ignored if not CONCEPTS.get(c, {}).get("hp")]
        if mapped:
            out.append(FailureTag("F7", "CONFIRMED", "HPO 매핑 있음·질환 간선 없음: " + ",".join(mapped), "MAPPED_NO_EDGE"))
        if unmapped:
            out.append(FailureTag("F7", "CONFIRMED", "HPO 매핑 없음(설계상 그래프 입력 불가): " + ",".join(unmapped), "NO_HPO_MAPPING"))
        if not r.detail.get("pe_support_nodes"):
            out.append(FailureTag("F7", "HYPOTHESIS", "PE 지지 경로 0 — 데이터 부재인지 지식 부재인지 사례 검토 필요"))
    return out
