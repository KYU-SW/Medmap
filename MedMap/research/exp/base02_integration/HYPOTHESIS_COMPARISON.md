# 가설 객체 비교·선택(BASE-02 §4)

BASE-01 은 5종으로 셌으나 비교 중 6번째(하이브리드 v1 `DiagnosisAssertion`)를 찾았다. 코드 정의를 직접 대조했다(○ 있음, △ 부분, × 없음).

| 요구 정보 | 01A `asof_adapter.Hypothesis` | 02B `HypothesisInput` | exp03 `HypothesisEvent` | 하이브리드 v3 `Hypothesis` | 하이브리드 v5-2A `HypothesisSpec` | **하이브리드 v1 `DiagnosisAssertion`** |
|---|---|---|---|---|---|---|
| 진단 개념 ID | × (text 만) | ○ | △ dx 문자열 | ○ concept | ○(지원 개념 목록 밖 거부) | ○ concept_id |
| 원 의사 입력 문자열 | ○ text | × | × | ○ label | × | ○ diagnosis_label |
| 입력 출처 | ○(실험·의사 2종) | ○(의사·실험·감사 후보) | △ provenance 문자열 | ○ asserted_by | ○(의사 WD·추가·AI 후보·기록 이력) | ○ AssertedBy 7종 |
| 입력 시각 | × | × | ○ float | ○ float | ○ float | ○ float |
| 잠정 / 확정 | × | × | × | ○ DxStatus | △ 의사 확인 여부 | ○ DxStatus 7종 |
| 확실성 표현 | × | × | × | × | × | ○ certainty(원문 범주, 확률 아님) |
| 활성 상태 | × | × | × | △ kind(현재·과거 에피소드) | △ HISTORY_ONLY | × |
| 세부 유형 | × | × | × | × | × | ○ subtype |
| 중증도 | × | × | × | × | × | × |
| 수정·철회 | × | × | ○ action SET/WITHDRAW | ○ supersedes | × | ○ supersedes |
| 여러 개 | ○(목록) | ○ | ○ | ○ | ○ | ○ |
| 표준 개념 연결 여부 | × | × | × | × | △(목록 밖 거부) | × |
| 근거 id | ○ source_event_id | ○ source_evidence_id | × | × | × | ○ basis_evidence_ids |
| 엔진 입력 연결 | 01A 전용 | ○(KG → hyp 사건) | × | 하이브리드 전용 | 하이브리드 전용 | 하이브리드 전용 |

선택: **DiagnosisAssertion**(가장 많은 요구 정보 보유). 01A 객체는 개념 ID·시각·상태가 없어 선택하지 않음.
최소 확장(`hypothesis.WorkingDiagnosis`): tz 시각, 환자 키, 매핑 상태(MappingStatus), 활성(R1 DiseaseState), 중증도 원 표현, 동작(exp03 SET/REVISE/WITHDRAW). 열거형 DxStatus·AssertedBy 는 v1 것을 import(재정의 없음). `to_diagnosis_assertion()` 으로 기존 객체 호환 확인.
엔진 연결은 02B `HypothesisInput(PHYSICIAN_RECORDED, 근거 id)` 로 변환(기존 KG 경로) — 6종 중 엔진 경로가 있는 유일한 객체를 출력 형식으로 유지.

출처 구분 규칙(시험 `test_hypothesis_sources_strict`): 의사 가설만 hyp(PHYSICIAN), 연구자 가설(SIMULATED) → EXPERIMENTAL, 모델 후보·EMR 기록은 가설 입력 거부, 모델 후보 확정 진단 금지, 미매핑은 엔진 가설 없음.
기존 5종 코드는 수정하지 않았다(각 실험 재현성 유지). 앞으로 새 코드는 WorkingDiagnosis 만 쓴다.
