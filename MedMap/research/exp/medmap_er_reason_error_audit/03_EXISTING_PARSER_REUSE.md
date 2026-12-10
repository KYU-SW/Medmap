# 03. 기존 MedMap 문장 분석기 재사용 (3단계, EXP-MAI-007)

| 기능 | 위치 | 분류 | 근거 |
|---|---|---|---|
| 문장·절 분리 | `hybrid_reassessment_v2/hybrid2_p2/parser.py` `split_clauses` | SUPPORTED | 절 경계(;, but, however 등) 처리 |
| 부정 표현 | 같은 파일 `classify_assertion`(R_NEG_PRE·R_NEG_POST·R_NEG_POST_TEST) | PARTIAL | 합성 3/3 쌍 변화. 언급 범위 기준이라 사전에 있는 개념에만 적용 |
| 불확실 표현 | 같은 파일(R_UNC) | PARTIAL | 합성 2/2. 정규식에 점수·기준·위험 표현이 섞임 |
| 결과 대기·주문 | 같은 파일(R_PEND·R_ORDER) | PARTIAL | 합성 2/2 |
| 현재·과거 구분 | 같은 파일(R_HIST) | PARTIAL | 합성 1/2 — '5년 전에 있었음' 미처리 |
| 강도 표현 | — | NOT_IMPLEMENTED | 출력에 강도 필드 없음 |
| 검사명 추출 | `hybrid_reassessment_v3/hybrid3/concepts.py` `extract` | PARTIAL | 정의 개념 15개(폐색전증 검사 중심). 사전에 없는 검사명은 '지원 안 함' 표시 |
| 검사 결과 상태 | 같은 파일 `finding_state` | PARTIAL | 폐색전증 검사 결과 상태만 |
| 수치·단위 | `hybrid_reassessment_v5_1/hybrid5/observations.py` `extract` | PARTIAL | 트로포닌·CRP 표기만, 단위 9종 |
| 의료 용어 연결 | hybrid3 concepts + HPO 사전 | PARTIAL | 질환 개념 9개 수준, HPO 표현형 위주(EXP-MAI-005: 후보의 5.7% 만 질환 개념) |
| 한 문장 여러 소견 | 언급 단위 추출 | SUPPORTED(언급이 사전에 있을 때) | 언급마다 판정 |

- 정확성: 모두 UNVERIFIED — 실제 응급실 근거 문장에 대한 사람 검토 없음.
- 기존 코드는 수정하지 않음. 읽기 전용 import 로만 확인.

## 오류와 기존 기능의 연결

| 오류 | 기존 기능으로 해결 가능? | 판단 |
|---|---|---|
| A 부정 | 부분 | 분석기는 있으나 실제 문장의 개념이 대부분 사전 밖 |
| B 불확실 | 부분 | 같은 이유 |
| C 현재·과거 | 부분 | 과거 표현 범위 부족 |
| D 수치·강도 | 아니오 | 강도 미구현, 수치 커버리지 좁음 |
| E 표준 의료 개념 연결 | 아니오 | 질환·검사 개념 범위가 좁음 |
| F 의학 관계 지식 | UNKNOWN | 이번 자료로 판단 불가 |

## 그래프의 역할

- 이번 오류는 (후보, 근거) 한 쌍 안에서의 문장 해석·강도 판단 문제. 근거 간 관계를 표현하지 못해서 생긴 오류라는 증거 없음.
- 그래프로 바꾸기만 해서 해결되는 오류는 확인되지 않음 → 새 그래프 모델 제안 안 함. 기존 그래프는 보존.
