# EXP-DO-08 사전 등록(2026-11-29 작성, 실데이터 성능 확인 전 고정)
# 실제 환자 기반 진단 성능 비교 및 기존 알고리즘 실패 원인 분석

자체 검증이며 독립 검증 아님. DEV 환자 단위 교차검증 결과는 외부 임상 검증이 아니다. 이 문서는 실데이터 실행 전 고정되며, 관문(governance_08)이 해시로 확인한다. 고정 후 변경은 '변경 N' 절로 덧붙이고 결과 확인 전/후를 표시한다.

## 0. 범위
- 데이터: Ext-PE 1.0.0 DEV(01A 해시 규칙 sha256('EXTPE|'+subject_id)[0] ∈ '0123')만. TEST 행은 subject_id 판정 직후 버리고 세지 않는다. MIMIC-IV 3.1 hosp(admissions·diagnoses_icd·labevents·d_labitems·patients·poe), ED 2.2(edstays·diagnosis·triage·vitalsign), Note 2.2 radiology(charttime·storetime 만 — index CTPA 시각). poe_detail·radiology 본문·discharge note 미사용. MC-MED·봉인 holdout 미사용.
- 참조 라벨(Type_of_PE)은 (1) 코호트 분류 (2) 학습 fold 안의 학습·임계값 선정 (3) 검증 fold 평가에만 쓴다. 모델 입력·규칙·지식 변경에 쓰지 않는다.
- 실행: 봉인 출력 격리(관문 개정 2). 환자별 예측·특징은 봉인 폴더에만. 에이전트는 공개 가림 집계(기계 점검 통과본)만 읽는다.
- TRACK B·C·제품 코드 미수정. 커밋 없음.
- 새 알고리즘 개발 없음. M_ADI 는 STEP 4 코드 그대로(규칙 사후 수정 없음), 실데이터 적용을 위한 '소견 역할 변환기'만 추가(§6 B6 — 기존 KB 구조에서 기계적으로 도출, 새 의학 규칙·가중치 없음).

## 1. 기존 판단 시점 오류 확인(코드 감사 결과, 실행 전)
- 발견 1: EXP-DO-07 run_07.timepoints 의 T_30 = min(도착+30분, T1), T_60 = min(도착+60분, T1), T0 = min(도착+60분, T1). T1 = index CTPA 판독 charttime −1초. → '고정 시점'이 T1 로 잘려, CTPA 가 일찍 시행된 환자는 사실상 T1(검사 직전) 시점으로 평가됐다. 수정: T_30·T_60 은 정확히 도착+30·60분. T 가 T1 보다 늦으면 그 시점에서 '참조 검사 이미 시행'(REFERENCE_PERFORMED_BEFORE_T)으로 분리하고 해당 시점 분석에서 제외(사후 시각으로 조정하지 않음).
- 발견 2: 01A choose_visits 는 '환자에게 PE_POS 방문이 있으면 첫 PE_POS, 없으면 첫 PE_NEG' — 방문 선택이 참조 라벨에 의존(양성 우선). 수정: 라벨과 무관하게 '도착 후 24시간 안 Ext-PE CTPA 가 있는 첫 ED 방문'을 선택하고, 그 방문의 라벨이 주 분석 정의에 맞지 않으면 다른 방문으로 대체하지 않고 환자를 제외(계수).
- 발견 3: 01A POS_LABELS = {acute, subsegmental} — 주 분석 정의(급성 PE)와 다름. §2 에서 분리.
- 01A·07 코드는 수정하지 않는다(보존). EXP-DO-08 은 새 모듈 cohort_08 에서 01A 순수 함수(is_dev·classify 보조·prior_available·visit_end·in_window·norm·ts·is_copd·HX_PRED·CC_RX·LAB_LABELS·lab_category)를 import 해 쓴다.

## 2. 코호트·참조 진단(성능 확인 전 고정)
흐름 단계(환자·방문 수 모두 봉인 집계, 공개는 가림): 1 DEV 판독 기록 2 고유 환자 3 고유 ED 방문 4 ED 방문 연결 가능(방문 기간 안 CTPA) 5 시간 정보 연결 가능(판독 charttime·storetime 존재, 역전 없음) 6 참조 진단 분류 가능 7 판단 시점 구성 가능 8 최종 평가 포함.
- 방문 적격: ED 방문(edstays intime 존재) 중 도착~도착+24시간(경계 포함) 안에 Ext-PE 판독 CTPA charttime 이 있는 방문(방문 기간 = ED 도착 ~ max(ED 퇴실, 연결 입원 퇴원)). 환자당 그런 첫 방문 1개(라벨 무관).
- index CTPA = 그 방문의 24시간 창 안 첫 CTPA(같은 시각 여러 판독은 한 묶음). T1 = index charttime −1초(01A 와 같음).
- index 라벨 분류(Type_of_PE 소문자):
  - ACUTE: index 묶음에 'acute' 포함, 'negative' 미포함.
  - NEGATIVE: index 묶음 = {'negative'} 이고 같은 24시간 창 안 이후 판독에 acute·subsegmental 없음.
  - DISCORDANT: index = {'negative'} 인데 같은 창 안 이후 acute 또는 subsegmental.
  - SUBSEGMENTAL_ONLY: index 묶음 ⊆ {'subsegmental'} (acute 없음).
  - CHRONIC_ONLY: index 묶음 = {'chronic'}.
  - EQUIVOCAL / CONFLICT(양성·음성 동시) / OTHER(그 외 조합·빈 값) / TIME_PROBLEM(storetime 없음·역전).
- 주 분석: 양성 = ACUTE, 음성 = NEGATIVE. 나머지는 주 분석 제외(계수).
- 민감도 S1: 양성 = ACUTE ∪ SUBSEGMENTAL_ONLY. S2: 음성 = NEGATIVE ∪ CHRONIC_ONLY. S3: DISCORDANT 를 양성으로. (S1~S3 는 주 분석 모델의 OOF 를 다시 학습해 평가 — 같은 분할 규칙, 라벨 정의만 다름.)
- EQUIVOCAL·CONFLICT·OTHER·TIME_PROBLEM 은 어떤 분석에서도 양성·음성으로 넣지 않는다.
- CTPA 미시행 환자는 코호트에 없다(PE 음성 아님). 결과 적용 범위 = 'ED 도착 24시간 안 CTPA 를 받은 DEV 환자'.
- 반복 방문 분석은 이번에 하지 않는다(환자당 1방문만) — 보고서에 '미수행'.

## 3. 기존 만성질환(판단 시점 이전 기록만)
- 정의(연구자 조작적 정의, 청구 코드 — 임상 확진 아님): COPD = 01A is_copd. 심부전 I50*/428*. 천식 J45*/493*. CKD N18*/585*. 출처 = 이전 입원 diagnoses_icd(이용 가능 = 퇴원) + 이전 ED diagnosis(이용 가능 = 퇴실), 엄격 '<' ED 도착. 현재 방문 진단·퇴원 후 기록 미사용.
- 상태: CONFIRMED(이전 기록 있음) / NO_RECORD(이전 진료 기록은 있으나 해당 코드 없음) / HISTORY_INSUFFICIENT(도착 전 이용 가능한 이전 입원·ED 기록 0건). 활성 상태·현재 악화 = 모든 환자 UNCHECKED(판정하지 않음).
- 층: G0 4개 모두 기록 없음 / G1 1개 이상 / G2 2개 이상 / G3 COPD / G4 심부전 / G5 천식 / G6 CKD / G7 전체. 겹침 있음(합산 금지).
- 민감도 H1: HISTORY_INSUFFICIENT 환자 제외 후 G0 대 G1 비교.

## 4. 판단 시점
- T_ED = ED 도착. T_30 = 도착+30분. T_60 = 도착+60분. T_PRECT = 창(도착~index CTPA charttime) 안 첫 poe 'Radiology/CT Scan/New' 주문 −1초(주문 있는 환자만). T_REPORT = T1(index CTPA charttime −1초) — 비교 참고용, 검사 전 성능 아님.
- 시점별 상태: (a) T > T1 → REFERENCE_PERFORMED_BEFORE_T(그 시점 제외) (b) 첫 CT 주문 ≤ T → AFTER_FIRST_CT_ORDER (c) 첫 CT 주문 > T → BEFORE_FIRST_CT_ORDER (d) 창 안 CT 주문 없음 → FIRST_CT_ORDER_TIME_UNKNOWN. ED 퇴실 < T 는 DEPARTED_ED_BEFORE_T 표시(포함, 그 시각까지 이용 가능한 정보만).
- **주 분석 시점 = T_60**, 주 분석 집합 = T_60 에서 (a) 아님 그리고 (b) 아님인 환자((c)∪(d)). 이 집합은 T_ED·T_30 에서도 (a)·(b) 가 아니다(시점이 이르므로) → 같은 환자 집합에서 시간만 다른 비교가 가능(§13).
- 보조: 각 시점 자체 집합(T_ED·T_30·T_60 의 (c)∪(d)), (c) 만(주문 시각 확인된 주문 전), T_PRECT(주문 있는 환자만 — 선택 편향), T_REPORT(검사 직전, 주문 이후 — 검사 전 성능으로 해석 금지).
- T_PRECT 는 '확인된 첫 CT 주문 기록 이전'이며 CTPA 주문 전이라고 확정하지 않는다(CTPA 주문 식별 불가, EXP-DO-07).

## 5. 입력(시간 누수 방지)
- 가용 시각: 검사 = storetime ≤ T(charttime 아님). ED 분류 활력·주호소 = 도착 시각(ASSUMED). vitalsign = charttime. 과거 진단 = 이전 퇴원·퇴실 시각 < 도착. 나이·성별 = 도착 시각.
- 결측 구분: 검사별 NOT_CHARTED_BY_T / CHARTED_NOT_STORED_BY_T / STORED_NO_VALUE / STORED_VALUE. 결측을 정상·음성으로 넣지 않는다(LR 은 학습 fold 중앙값 대체 + 결측 표시 열, 트리는 NaN 그대로 + 결측 표시 열).
- 금지 입력: CTPA 결과·판독문·Type_of_PE·T 이후 값·진단·처방·퇴원 진단·현재 방문 처분(disposition)·입원 여부·CT 주문 여부·주문 시각·라벨 파생 정보. CT 주문 시각은 시점 정의와 누수 검사에만.
- F0 인구학: 나이(91 상한 비식별은 결측+표시), 성별(F/M/기타 → 결측).
- F1 과거력: COPD·심부전·천식·CKD 상태(§3, CONFIRMED=1), HX_VTE·HX_MALIGNANCY·HX_AF(01A 정의), 도착 전 이전 진료 기록 수(0 = HISTORY_INSUFFICIENT).
- F2 주호소: CC_DYSPNEA·CHEST_PAIN·HEMOPTYSIS·SYNCOPE·COUGH·LEG_PAIN_OR_SWELLING(v3 문맥 판정 후 PRESENT 행만 1).
- F3 활력: HR·RR·SpO2·SBP·DBP·체온 — T 까지 마지막 값, T 까지 측정 횟수.
- F4 검사(T 까지 storetime): D-dimer 는 단위 문자열별 별도 열('ng/mL' / 'ng/mL FEU' / 그 외 — 통합·환산 안 함), NT-proBNP, 트로포닌(개념별 TROPONIN_T·_I·_T_HS·_I_HS·_UNSPECIFIED 별도 열), 크레아티닌, CRP, 동맥 SaO2. 각 마지막 값 + 4상태 결측 표시.
- F5 검증된 파생: CKD-EPI 2021 eGFR(EXP-DO-07 lib_07, 크레아티닌 storetime 기준), shock index = 마지막 HR/마지막 SBP(둘 다 있을 때). 그 외 없음.
- F6 MedMap 파생(B2 통합 추론, 같은 시점 기록): PE·COPD·CKD·T2D 결정 상태(one-hot), PE 모듈 발화 규칙 수(결론 종류별: nonspec·cue·risk·weak·noinfo), PE 모듈 NOT_FIRED_UNKNOWN 규칙 수, REVIEW 행동 수, PE 지지 근거의 서로 다른 원본 사건 수(provenance 원천 키로 중복 제거), M_ADI 결과(검토 등급·공통 근거 수·구별 근거 수·구별 원본 수·정보 요청 수). 발화 규칙 수는 학습 특징일 뿐 가능성으로 해석하지 않는다. 파생 특징은 원본 입력의 결정론적 함수 — 새 독립 정보로 주장하지 않는다.
- 비교 입력: A(공통) = F0~F5 를 LR·트리에, CDSS 는 자기 지식이 읽는 부분 / B(전체 허용) = 각 방법이 쓸 수 있는 전부 / C = A + F6. CDSS 가 못 쓰는 원본 검사값(D-dimer 수치 등)을 ML 이 쓰는 차이는 보고서에 명시.

## 6. 비교군
- B0 발생률: 학습 fold 양성률(모든 환자 같은 점수). 순위 지표는 무작위 순위 기대값(AUROC 0.5, AUPRC = 유병률, 경고 예산 발견율 = 예산 비율).
- B1 질병별 독립 CDSS = V4.independent(모듈별 단독 지식), PE 결정 상태.
- B2 MedMap 통합 = K1 전체 그래프(04B-B0), PE 결정 상태.
- B3 FLAT = K['FLAT'] 같은 지식 단일 엔진, PE 결정 상태(FLAT 결정 표현이 다르면 claims 에서 PE 지지 여부).
- CDSS 순서 점수(사전 고정): SUPPORTED·CONFLICT = 3, UNKNOWN·NOT_APPLICABLE = 2(판단 보류), WEAKENED = 1, EXCLUDED = 0. 경고(이진) = 3. 판단 보류 = 2.
- B4 로지스틱 회귀: L2, C=1.0, lbfgs, max_iter 5000, class_weight 없음. 전처리(학습 fold 안): 중앙값 대체 + 결측 표시 + 표준화 + 범주 one-hot. 하이퍼파라미터 탐색 없음(고정).
- B5 LightGBM: n_estimators 300, learning_rate 0.03, num_leaves 15, min_child_samples 20, subsample 0.8(bagging_freq 1), colsample_bytree 0.8, reg_lambda 1.0, num_threads 4, seed 고정. 탐색 없음. (XGBoost 는 이 기기에서 CPU 학습 불가 확인 — 제외.)
- B6 M_ADI(STEP 4 adi.m_adi 무수정): 실데이터 소견 = 해석된 기록의 MM:* 사건(PRESENT/ABSENT/UNCERTAIN/PENDING/UNINTERPRETABLE). 소견 역할은 K1 지식에서 기계적으로: supports_n = PE 모듈 규칙(결론 cue·risk·rec)의 긍정 전제(nonspec 결론 전제는 엔진에서도 PE 지지 상태를 만들지 않으므로 제외 — 합성 사례 점검 후 데이터 접근 전 결정), refutes_n = PE 모듈 결론 weak 규칙의 전제, explains ∋ C_STATE = 같은 개념이 COPD·CKD04A·T2D04A 모듈 규칙의 전제에도 쓰임, mandatory_n 없음(출처 있는 필수 검토 표지가 KB 에 없음). 맥락 c_present = COPD 또는 CKD 결정 SUPPORTED. 순서 점수 = 등급 순서(MANDATORY 5 > DISCRIMINATING_MULTI 4 > DISCRIMINATING 3 > SHARED_ONLY 2 > HOLD_INFO 1 > NO_SIGNAL·NO_ADDITIONAL·REFUTED 0). 경고(이진) = STEP 4 adi.REVIEWED(점수 ≥2). B7 경고 = B1 경고.
- B7 근거 우선순위 CDSS: B1 순서 점수를 1차, B1 PE 지지 규칙(nonspec 제외 cue·risk)의 서로 다른 원본 사건 수를 2차 정렬 키로(가중치·확률 없음). M_ADI 등급이 단순 근거 정렬보다 나은지 비교용.
- Wells·개정 Geneva: lib_07 범위 계산. 범위 전체가 한 범주일 때만 범주 부여, 아니면 UNDETERMINED. 결정 환자가 0이면 NOT_APPLICABLE.
- M0 = B4(F0~F5), M1 = B4(F0~F6), M2 = B5(F0~F5), M3 = B5(F0~F6).

## 7. 분할
- 환자당 1방문 → 환자 = 행. 층화 5-fold(층 = 라벨 × G1 여부), shuffle, seed 20261129. 각 fold 양성 ≥ 10 이 아니면 3-fold 로 낮춘다(실행 중 자동, 기록).
- 모든 비교군 같은 분할. 분할 표(case 번호 → fold)는 봉인 보존.
- 학습 fold 안에서만: 대체·표준화·one-hot·모델 학습·임계값. 고정 임계값은 학습 fold 내부 3-fold OOF 점수로 정한다.
- 주 성능 = 환자별 OOF 예측.

## 8. 지표
- 순위: AUROC(동점 0.5), AUPRC(average precision, 동점 묶음 처리 — sklearn 정의, 이산 점수는 기대값이 아님을 명시).
- 운영점(ML 기본): 학습 fold 양성률 이상이면 경고. CDSS 기본: 점수 3 = 경고. 민감도·특이도·PPV·NPV·정확도·균형 정확도, 판단 보류율(CDSS 점수 2 비율), 적용 가능 비율.
- 전체 평가 대상 기준(보류 = 비경고)과 판단 제공 사례 기준(보류 제외)을 따로 보고. 모든 지표에 분모 기재.
- 확률 모델(B0·B4·B5·M0~M3): Brier, 보정 절편·기울기(OOF 로지스틱 재보정), 보정 그래프 10분위(봉인, 공개는 칸 ≥10 만). CDSS·M_ADI·B7 은 보정 지표 없음.

## 9. 경고 예산(사전 고정: 5·10·20·30·50%)
- 풀링 OOF 상위 K(K = ⌈p·N⌉). 동점: 경계 묶음은 무작위 순위 기대값(발견 기대 = 묶음 양성 × 남은 자리/묶음 크기) + 초기하 분산. 정답으로 동점 순서를 정하지 않는다.
- 배포형 고정 임계값: 학습 fold 내부 OOF 점수의 (1−p) 분위수 → 검증 fold 적용, 실제 경고 비율·발견율 보고.
- 보고: 발견율, 경고 PPV, 놓친 PE 비율, 경고 중 참조 음성 수(불필요 단정 아님), G1·G0 발견율.

## 10. 목표 민감도(80·90·95%)
- 학습 fold 내부 OOF 에서 목표 이상을 처음 달성하는 최고 임계값(ML) / 가장 높은 점수 수준(CDSS, 학습 fold 라벨로 선택) → 검증 fold 적용. 달성 민감도·경고 수 보고, 미달성 그대로. CDSS 가 수준을 못 만들면 '달성 가능한 범위'.

## 11. 만성질환 층 분석
- 공통 임계값(전체)으로 층별 민감도·특이도·AUPRC·AUPRC/유병률·10% 예산 발견율·보류율·검사 가용성. 하위군별 임계값은 하지 않는다(탐색 분석 없음).
- 양성 < 10 또는 음성 < 10 인 층은 지표를 계산하되 공개하지 않고 '표본 부족'.

## 12. 입력 구성·제거(B4·B5 각각, 매번 재학습)
- 누적: A F0 / B +F1 / C +F2 / D +F3 / E +F4 / F +F5 / G +F6.
- 제거(F 기준에서 하나씩): 만성질환 4종, HX_VTE, 주호소, 활력, 검사, 결측 표시 열, (G 기준에서) MedMap 파생.
- 만성질환 영향: A F(포함) / B F−만성 / C F + 만성×{주호소·활력 요약} 상호작용(LR 만; 트리는 F 그대로가 상호작용 허용) / D F + F6.
- 입력을 0으로 바꾼 평가는 하지 않는다(재학습 제거만). 입력 의존성 분석이며 인과 개입 아님. 모두 탐색(보조) 분석.

## 13. 시간별
- 같은 환자 집합(주 분석 집합)에서 T_ED·T_30·T_60 각 시점 정보로 재학습·평가(M0·M2·B1). 각 시점 자체 집합 결과는 따로.
- 시점별 항목 가용성, 새로 발견(10% 예산, 이전 시점 놓침 → 이후 발견), 계속 놓침, G1·G0 차이.

## 14. 실패 사례(봉인 안 집계)
- 정의 기준: 10% 경고 예산(CDSS 동점은 라벨 무관 고정 시드 해시 순서로 개별 판정 — 집계용).
- F1 B1 놓침·M2 발견 / F2 M2 놓침·B1 발견 / F3 B1·B2·M0·M2·B6 모두 놓침 / F4 모두 발견 / F5 M2 놓침·M3 발견 / F6 M2 발견·M3 놓침 / F7 G1 양성 중 M2 놓침 / F8 G0 양성 중 M2 놓침.
- 관측 특성 집계(한 사례 여러 개, 인과 아님): 비특이 주호소만(dyspnea·chest pain·cough·syncope 외 PE 단서 없음) / PE 구별 근거 없음(B2 PE cue·risk 발화 0) / 만성질환 기록 / D-dimer·트로포닌·NT-proBNP 검체 채취됐으나 미저장 / 해당 검사 미시행 / D-dimer 값 있으나 엔진 해석 불가(UNINTERPRETABLE) / 감사상 매핑 문제(UNIT_UNKNOWN·REFERENCE_UNKNOWN·BASIS_UNKNOWN) / PE 규칙 NOT_FIRED_UNKNOWN ≥1 / T 이후 저장으로 제외된 결과 있음 / B1 판단 보류 / 모델 점수 하위 50%. '의료 지식 부족'은 관측 불가 → 추정 범주로만 표시.

## 15. 통계
- 환자 단위 paired bootstrap 2000회(seed 20261129), 백분위 95% CI. 학습 불확실성(재학습)은 포함하지 않음 — 한계 명시.
- **주 지표 = 10% 경고 예산 발견율**. 주 비교 4개(Holm 보정, 양측 bootstrap p): (P1) M2 대 B1, (P2) M0 대 B1, (P3) M3 대 M2, (P4) B6 대 B7. 보조: AUROC·AUPRC 차이, 다른 예산, 민감도, 경고 수.
- 판정: 개선 확인(CI 가 0 제외·주 비교는 Holm 통과) / 악화 확인 / 차이 미확인 / 표본 부족(양성 < 10) / 적용 불가. 차이 미확인을 동등으로 해석하지 않는다.

## 16. 공개·TEST 보호
- 공개 집계: 정수 1~9 칸과 그 묶음 전체 가림, 비율은 분자·여분이 1~9 이면 가림, 층·시점·조건 간 같은 계열 정수 차분 1~9 가림, 기계 점검(노출 0·역산 0) 후에만 에이전트 열람. 환자·방문 식별자·환자별 값 없음.
- 가림 적용 범위(public_08): 개수 표(흐름·검사 가용성·실패 집계·시간 패턴·점수 범주·CDSS 일치)와 모집단 n·pos 계열에는 1~9 칸·묶음·차분 가림을 모두 적용. 같은 모집단 안 모델 간 성능 차이(발견율 차 등)는 개수 칸이 아니므로 차분 가림 대상에서 제외하되, 모집단 양성 또는 음성 < 10 이면 지표 전체를 INSUFFICIENT_SAMPLE 로 바꾼다. 봉인 환자 단위 파일(run08_patient_sealed.json)은 공개 스크립트가 읽지 않는다.
- TEST: 라벨·판독문·결과·예측·집계·모델 선택 모두 없음. 실행기는 TEST 행을 세지 않는다(시험 고정).

## 17. 실행 후 연구 방향 결정 규칙
- REPORT 에서 CASE A~I(프롬프트 §20)를 결과에 따라 판정. MedMap 이 우수해야 한다는 전제 없음.

## 변경 1(2026-11-29 13:5x — 실행 RUN_08_20261129 후, 공개 가림만. 실행기·분석·지표 불변)
- 관찰: 1차 공개본에서 로더 흐름표(cohort_flow_loader)가 개수 표 목록에 빠져 index 라벨 1~9 칸이 합계 차로 역산됨. 2차 공개본은 T_60 시점 행의 라벨별 칸이 전체 양성 수와의 차로 역산됨.
- 변경: public_08 에 (1) cohort_flow_loader 를 개수 표로 추가 (2) 시점 행은 라벨을 합쳐 공개(라벨 구분은 primary_set 행만) (3) 키 성분 일부를 뺀 모든 묶음에서 가린 칸이 1개뿐이면 가장 작은 칸을 추가로 가리는 보완 가림 (4) 실패 집계 F5·F6, F7·F8 쌍은 함께 가림. 점검 함수에 같은 규칙 추가.
- 1차 공개본은 outputs/…_v1_LOADER_FLOW_SMALLCELL_DO_NOT_SHARE.json 으로 보존(공유 금지). 2차 공개본은 재생성 중 삭제됨(봉인 결과 + 당시 코드로 재현 가능) — 보존 원칙 위반으로 기록.
- 이 변경으로 public_08.py 해시가 FROZEN_08 과 달라졌다(실행 후 변경). 봉인 결과는 고정 코드로 생성됨.
