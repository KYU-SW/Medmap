# v5-2B 구현 결정(제안) — v5-2B-Research / v5-2B-Validated 분리

- 근거: `knowledge/v5_2b_p0_relation_review.json`(22개 후보, 검토 상태), `knowledge/v5_2b_p0_condition_matrix.csv`, `docs/V5_2B_P0_PE_SEMANTIC_AUDIT.md`.
- **엔진 활성화 없음.** 이 문서의 모든 항목은 제안이며 별도 승인 대상.

## 1. 두 단계 정의

| | v5-2B-Research | v5-2B-Validated |
|---|---|---|
| 목적 | 문헌 확인 관계를 격리 환경에서 평가 | 사용 목적에 맞게 승인된 관계만 사용 |
| 입력 관계 | LITERATURE_SUPPORTED_FOR_RESEARCH + (명시 승인 시) CLINICAL_INTERPRETATION_PENDING 를 '연구 가정' 라벨로 | 전문의 검토 + 독립 평가 통과분 |
| 위치 | 새 디렉터리, 별도 카탈로그 버전(v4 무수정) | 미정 |
| 출력 라벨 | RESEARCH_ONLY_NOT_VALIDATED, CLINICIAN_REVIEW_PENDING | 승인 근거·버전 |
| 금지 | 실제 환자 판단, 임상 정확도 주장 | 승인 범위 밖 사용 |

## 2. PE 기존 8개 — 유지 / 조건 변경 / 사용 금지

| 관계 | 결정 | 필요한 변경(Research 카탈로그) |
|---|---|---|
| PE-CTPA-POSITIVE | 조건 변경 후 Research | 혈역학 게이트 HOLD(CRQ-P01 결과에 따름), 충돌을 '관계별 적용 결과'로 판정 |
| PE-CTPA-NEGATIVE | 조건 변경 후 Research | 위 + 경로 내 충돌(LOW↔INTERMEDIATE) 허용, 2단계 매핑(CRQ-P03), 시간 정책(CRQ-P02) |
| PE-DDIMER-NORMAL | 조건 변경 후 Research | 위 + 입원·임신 게이트, YEARS 독립 경로(CRQ-P04) |
| PE-DDIMER-ELEVATED | 그대로 유지(방향 없음) | 없음 |
| PE-PERFUSION-NORMAL | 조건 변경 후 Research | 혈역학 게이트 추가(정책 C), 비진단적 판독 구분 |
| PE-PROXIMAL-DVT | **PE SUPPORT 로는 사용 금지** | 'VTE_TREATMENT_SUFFICIENT' 비방향 상태로 분리 + 단계·에피소드 게이트(CRQ-04) |
| PE-FILLING-DEFECT | 그대로(UNCERTAIN) | 원문 확보 전 변경 없음 |
| PE-HISTORY-VTE | 그대로(방향 없음) | 없음 |

신규 PE 후보: PE2B-09(Table 4 세 항목 사실 키 — 비방향 조건), PE2B-10(V/Q high-probability SUPPORT — CRQ-P05 전 보류).

## 3. ACS·MI

| 후보 | 결정 |
|---|---|
| MI2B-01 급성 심근손상(상태) | Research 가능 — 이미 v5-1 연구 분류. 방향 아님 |
| MI2B-02 원발성 MI likely | Research 는 **ECG·Q파 경로만**(측정값·'새로운' 판정 필요), 증상 경로는 CRQ-06 전 보류. '다른 급성 질환 유발' 제외 조건은 의사 가설·기록 필요 |
| MI2B-03 MI 기준 미충족(WEAKEN) | CRQ-07·08 전 보류. 구현 시 MI 한정(ACS 전체 금지) |
| MI2B-04 속발성 MI | 방향 근거 아님 — 가설 '검토 제안' 표시만(자동 생성 금지) |
| MI2B-05 불안정 협심증 | MI2B-03 의존 — 보류 |
| MI2B-06 트로포닌 단독·rule-in | 가드 유지 |
| MI2B-07 만성 손상 <20% | 방향 구현 금지(상태 분류만) |

## 4. 심낭염
- 진단 등급(Definite/Possible/Unlikely)은 **분류 결과로만** 유지(v5-1 그대로). 등급 → SUPPORT/WEAKEN 변환 금지(PERI2B-01·02).
- 등급과 별개로 방향 판단을 지원하는 관계는 이번 확인 범위에서 **찾지 못함**.
- 분류 정확성 개선(Research): 임상 양상을 흉막성·체위성 흉통으로 좁힐지(CRQ-10), 발병 ≤4주, CMR 미시행 시 Unlikely 불성립(CRQ-11), 영상 계수(CRQ-15).

## 5. 기존 v5-2A.2 구조로 바로 처리 가능한 것(코드 변경 없음)
- 에피소드 분리(실측 G 정상), 결과 공개·정정 시점, 같은 사건 반복 서술 그룹화, 문맥 의존 판단 표시(검사 전 확률 노트가 판단을 바꾼 경우의 원인 귀속), 원시 판단 보존.
- 등급과 방향의 분리 출력(v5-1 연구 분류 + v5-2A 비교).

## 6. 새 맥락 추출이 필요한 것
- Table 4 혈역학 항목(SBP 수치·하강 폭·지속 시간, 승압제, 저관류 소견, 심정지/CPR).
- 검사 전 확률의 **평가 시각·도구·2단계 표현**(현재 도구는 추출만, 시각은 기록 시각뿐).
- YEARS 항목, 입원 여부, 임신 주수, 항응고 상태.
- 근위부/원위부 DVT, V/Q 판독 범주, 아분절 단독 여부.
- MI: 증상 발생 시각, 흉통 양상(급성 발생·변화), ECG '새로운' 여부(이전 ECG 비교), 검사법·검출 한계, 영상(RWMA·관상동맥 소견).
- 심낭염: 흉통의 흉막성·체위성, 발병일.

## 7. 전문의 검토 전 구현·활성화 보류
- 모든 SUPPORT/WEAKEN 신규 등록(PE2B-10, MI2B-02·03·05).
- v4 혈역학·충돌 정책 변경의 Validated 반영.
- 근위부 DVT 관계 강도 변경.
- 심낭염 등급의 방향 사용.

## 8. Graph vs Flat 공정 비교
- 가능: 같은 Research 카탈로그 원본을 그래프(DiseaseKG)와 평면 규칙표가 함께 읽는 v4 구조를 그대로 쓰면 지식이 같다. 새 사실 키는 v5-2A.2 의 공용 수집 경로(그래프 순회/행 필터)로 양쪽에 같이 넣어야 한다.
- 일치는 구현 일관성일 뿐 정확도가 아니다.

## 9. 임상 평가에 필요한 정답·데이터
- 정답: 최종 진단(퇴원 진단 + 판정 위원회), 판단 시점별 의사 작업 진단, 검사 사건 ID·정정 이력이 있는 실제 기록, 혈역학·확률 평가 시각.
- 데이터 접근은 승인·IRB 범위 확인 필요(제한 자료 접근 금지 유지). 현재 결과는 모두 합성.

## 10. 바로 다음 작업(제안 1개)
**전문의 검토 1·2순위(CRQ-P01 혈역학 미기록, CRQ-P02 검사 전 확률 충돌) 답변 확보.** 이 두 답변이 PE 3관계의 Research 카탈로그 조건을 결정한다. 답변 전에는 Research 카탈로그 초안만 '정책 미정' 라벨로 준비 가능.
