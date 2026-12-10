# 01A·01B 공개물의 군×특성 칸 목록과 R1 공개 범위 결정 (gate 2차 반영, 2026-11-24)

출처: `exp/exp_do01_overshadowing/outputs/do01a_dev_20261123_2351/pilot_public_v2.json`(01A 공개 v2), 01B 문서(01B 는 공개 JSON 을 만들지 않음 —
RESULTS_DO01B.md·docs 에 군별 판정 개수 일부 서술). 공개 파일만 읽었다(봉인 미열람).

## 01A 공개 군 크기
PE_POS 10, PE_NEG 168, PE_NEG_EXAC 35(PE_NEG 부분집합). → R1 외부 집합 = 군 전체 사례 집합 2개(PE_POS·PE_NEG, 이름 없음).

## 01A 공개 군×특성 칸(값 공개, 가림 아님)
| 변수 | 공개 칸 | R1 에서 같은 변수 | R1 처리 |
|---|---|---|---|
| ddimer_result_available_at_T1 | PE_NEG {False 134, True 34} | D-dimer 결과 상태(E key ddimer, A 변환·검사 상태·충실도, B 제외 사유) | 봉인 |
| bnp_result_available_at_T1 | PE_NEG {105, 63}, PE_NEG_EXAC {21, 14} | BNP 결과 상태(A 변환·검사 상태·충실도) | 봉인 |
| prior_copd_code_to_visit_lt7d | PE_POS {False 10}, PE_NEG {147, 21} | 도착 7일 이내 COPD 기록 | 봉인 |
| T0_equals_T1 | PE_POS {False 10} | T0=T1 | 봉인 |
| ctpa_location, admitted, ed_disposition, sex | PE_NEG·PE_POS 일부 | 없음 | — |
| n_eligible_visits_before_chosen, patient_has_pos_and_neg_visits, neg_ctpa_visit_before_chosen_pos, patient_has_discordant_visit, label_subtype, n_dup_ctpa_at_index | 상수 칸 | 없음 | — |
| hours_arrival_to_T1, days_prior_copd_code_to_visit(연속, 구간) | 군별 구간 | 없음(공개 연속값은 그래프 크기·시간뿐) | — |
| 판정(관측 칸, baseline × 군) | T0: C2 PE_NEG {SIGNAL 64, HOLD 104}, C2 PE_NEG_EXAC {14, 21} / T1: A(assess_working_dx) PE_NEG {SIGNAL 119, NO_SIGNAL 35, HOLD 14}, C1 PE_NEG {SIGNAL 35, HOLD 133}, C2 PE_NEG {85, 83} | M0a(= A 와 같은 함수)·M0b·M0c·M1~M3·PE 표시·교차표 | 봉인 |
| 판정(구조 칸) | B_hybrid_WD·B_PROBE·C1(T0)·REF_all_signal 등 PE_POS·PE_NEG·PE_NEG_EXAC 전부(코드로 정해진 상수 칸) | 없음 | — |

## 01A 공개 전체(n=178) 개념 상태 중 가려진 개념(T0 ∪ T1)
BNP, CC_COUGH, CC_HEMOPTYSIS, CC_LEG_PAIN_OR_SWELLING, CC_SYNCOPE, DDIMER, ECG_AF, HR(T0), RR(T0), SBP(T0), SPO2(T1, 교차 가림), TEMP, TROPONIN.
→ 이 개념들과 관련된 R1 행·사건 키는 모두 봉인(PROTOCOL §8). 이유: R1 전체값 − 01A 공개 PE_NEG 칸 = 양성군 값(1~9) 역산(gate 2차 공격 경로), 또는 01A 가 가린 전체값 자체 노출.
공개 유지: HX_VTE 관련 E key(01A 전체값 27 공개, 군별 칸 가림 — 새 정보 없음), 흉막성 흉통·활성 악성·검사 전 확률·Wells/Geneva(R1 원천에 없어 사실상 전부 미확인).

## 01B
01B 공개 파일 없음. 문서에 M0~M4 군별 판정 개수(예: M0 PE_NEG 119/35/14) — R1 은 방법별 판정을 전부 봉인하므로 겹침 없음.

## 테스트
`tests/test_masking_interpret.py`: 공개 행·사건·비율 이름 열거(가린 개념 토큰 없음), '전체 − 01A 공개 PE_NEG|ddimer True' 공격 재현(봉인 행이면 역산되고 공개물엔 같은 집합 칸 없음),
흐름–외부 누출 규칙, 부채널 봉인 이동.

## 4차 공개 정책(gate 3차 이후)
공개 파일에 수치를 쓰지 않는다(PROTOCOL §8·§14). 위 표의 'R1 처리'는 봉인 안 가림 미리보기(사용자 로컬 보고용)의 기준으로만 남는다. 외부 집합은 미리보기에서 PE_POS·PE_NEG 군 전체 집합 2개만 쓴다(PE_NEG_EXAC 하위군 집합은 R1 이 악화 코드를 모르므로 만들지 않음 — 공개 경로가 수치를 담지 않아 영향 없음).

## verdict 누출 분석(4차 gate 반영)
- 공개 파일의 정보는 변형 2개 × verdict 라벨뿐이다. 공개 조건(코호트 일치·T1 제외 0·실패 0)에서 verdict 는 {C}, {A}, {A, B} 만 가능하므로 변형당 최대 log2(3) 비트.
- 각 라벨은 **전체 집계 비율에 대한 임계 부등식**(예: B = PE 또는 COPD 의 UNKNOWN/HELD 비율 ≥ 0.50)의 참·거짓이다. 군별 분해가 없고, 01A 공개 칸(군 크기·군×특성·군별 판정)과 결합해도
  양성군 사례 수를 1~9 범위로 특정하는 연산이 없다(임계값 하나의 부등식은 군별 값을 결정하지 못함).
- 공개 작성 여부 자체도 라벨과 무관한 조건(코호트 일치·제외 0·실패 0)으로만 정해지고, 실패·제외가 어느 군에 있든 공개 출력이 같다는 것을 합성 테스트로 확인했다.
- 남는 위험: 이론적으로 01A 공개 판정과 R1 verdict 부등식을 함께 쓰면 '양성군 포함 전체 비율이 0.50 을 넘는가' 수준의 1비트 제약이 생긴다 — 군별 개수 복원은 불가, 허용 수준으로 판단(gate 4차 세 명 합의: 공개 경로 역산·부채널 없음).
