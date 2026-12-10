# BASE-02 의료정보 통합 — 실제 구현 작업 목록(초안, BASE-01 결과 기준)

목표: 세 갈래로 나뉜 환자 정보(제품 DDXPlus 문항 · 팀 앱 구조화 증상 · 연구 MIMIC 사건)와 의사 입력(WD)을 **한 개의 통합 증거 계약**으로 모은다. 새 엔진·새 저장소는 만들지 않는다. 새 코드는 계약 확정 문서 + 어댑터 + 시험뿐이다.
위치: TRACK A 연구 worktree `exp/base02_integration/`(제품·TRACK B·팀 저장소 파일 수정 없음 — 제품 연결은 BASE-08).

## 0. 기준 계약(재사용)
- 핵심: `exp_do02_common/contract.py` `ClinicalEvidence`(상태 PRESENT·ABSENT·UNCERTAIN·NOT_MENTIONED·HISTORICAL·NOT_PATIENT·CONDITIONAL·NOT_EVALUABLE, 시간 가용성 4종, 매핑 상태) + 엔진 입력 `md04.patient.Event`(관측·가용 시각, 값·단위·기준, provenance).
- 두 계약 사이 대응표가 이미 코드에 있는지 먼저 확인(02A·02B 어댑터) — 있으면 그대로 쓴다.

## 1. 작업
| # | 작업 | 입력 | 출력 | 재사용 |
|---|---|---|---|---|
| T1 | 계약 대응표 문서: 5개 원천 필드 × ClinicalEvidence/Event 필드, 손실·변환 규칙, 대응 불가 필드 목록 | 제품 PatientState(medmap-session-v1)·팀 앱 IntakeExtraction·MM2·lab_results v0·MIMIC v3 사건 | `CONTRACT_CROSSWALK.md` | 기존 스키마 정의만 |
| T2 | 팀 앱 추출 어댑터: SymptomObservation(status·부위·시작·강도·빈도·추세)·약·알레르기·과거력·흡연·음주·임신·타인 증상 → ClinicalEvidence | 팀 golden 문장 결과(JSON) | 증거 목록 | MM2 매핑표(증상·과거력), 타인 증상 → NOT_PATIENT |
| T3 | 제품 세션 어댑터: PatientState 답(POSITIVE·NEGATIVE·VALUE·NOT_APPLICABLE, 키 없음 = UNASKED) → ClinicalEvidence(UNASKED → NOT_MENTIONED, NEGATIVE → ABSENT, NOT_APPLICABLE → NOT_EVALUABLE 여부는 T1 에서 결정) | medmap-session-v1 직렬화 | 증거 목록 | `medmap/serialization.py` 읽기만 |
| T4 | 검사 결과 어댑터: lab_results v0 상태 6종 → Event(LAB) | v0 합성 픽스처 | Event | 상태 이름 동일, as-of 투영 규칙 유지 |
| T5 | MIMIC 사건 → ClinicalEvidence 역대응(연구 실데이터 경로를 같은 계약으로 표현) | v3 추출 결과(합성 픽스처) | 증거 목록 | `exp_do04_r1_step3/src` |
| T6 | 의사 WD 입력 객체: 자유 문자열·49질환 선택 → 가설(출처 PHYSICIAN, 입력 시각) + 개념 ID 연결 상태(EXACT·미연결) | 제품 doctor view WD | Hypothesis | 중복 5벌 중 하나를 기준으로 고정(후보: 01A asof_adapter.Hypothesis — 출처 구분 필드 보유. 실데이터 경로 04-R1 은 가설을 H0/H1 불리언으로만 다룸, 확인 필요), 나머지는 수정하지 않고 대응표만 |
| T7 | 통합 시험: 무손실(왕복), 상태 보존(ABSENT ≠ NOT_MENTIONED ≠ PENDING), 시각 보존(None 을 0·도착 시각으로 대체 금지), 출처 추적, 타인·과거 표지 보존 | T2~T6 | `tests/` | 기존 시험 형식 |
| T8 | 가용 정보 집계표(어떤 원천이 어떤 개념을 공급하는가): 개념 × 원천 행렬 | T1~T6 | `COVERAGE_MATRIX.csv` | — |

## 2. 하지 않는 것
제품·팀 앱·TRACK B 파일 수정, 새 추출기, 새 엔진, 실데이터 실행(필요 시 별도 사전 등록·승인), 질병 지식 추가(BASE-03).

## 3. 완료 기준
- 구현 완료: T1~T8 산출물 + 시험 통과.
- 검증 완료: 합성 왕복 무손실 100%, 상태·시각·출처 보존 시험 통과, 대응 불가 필드 목록 공개(숨기지 않음). 실데이터 대응률은 BASE-07 에서.

## 4. 결정 필요(사용자)
1. BASE-03 이후 첫 영역: 신기능 영역(AKI·CKD·약물 안전성) 권고 — 승인 여부.
2. 지침 원문 확보(KDIGO AKI 등) 다운로드 승인 — 공개 무료 여부 확인 후.
3. 가설 객체 기준 하나(T6) 고정에 동의 여부.
