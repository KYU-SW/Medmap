# EXP-DO-07 사전 등록(2026-11-28) — 검사 전 판단 시점 재구축·개발 코호트 확대

## 공통
- 범위: Ext-PE 1.0.0 DEV(01A 해시 규칙)만. TEST 행은 판정 직후 버리고 세지 않음. MIMIC-IV 3.1 hosp(admissions·diagnoses_icd·labevents·d_labitems·poe·poe_detail·patients), ED 2.2(edstays·diagnosis·triage·vitalsign), Note 2.2 radiology 시각. MC-MED·봉인 holdout 미사용.
- 참조 라벨(Type_of_PE)은 코호트 규모·평가 가능성 집계에만. 추론 입력·규칙·임계값 최적화·성능 평가 없음.
- 공개: 1~9 칸 묶음 전체 가림, 값 문자열은 검사명 항목만·10회 이상.
- 실행: 봉인 출력 격리(관문 개정 2), 원본 결과는 에이전트가 읽지 않음.

## 단계 1 — audit_07a(결과 확인 전 고정)
1. Ext-PE DEV 판독·환자 단위 분포(급성·아분절·만성·음성·불확실·반복 판독).
2. ED 방문(엄격 이전 기록 기반 만성질환: COPD=01A is_copd, 심부전 I50*/428*, 천식 J45*/493*, CKD N18*/585* — 연구자 조작적 정의)별 방문 상태(01A classify_visit: 24시간 창·첫 CTPA 기준) 집계, 01A choose_visits 로 질환군별 환자당 1방문 → 환자 단위 PE_POS/PE_NEG/불일치, 복수 만성질환·해당 질환 없음 군.
3. 선택 방문 창(ED 도착~T1) 안 영상(order_type=Radiology) 주문의 세부 종류·처리 유형·상태·중단 연결, poe_detail 항목명 분포와 검사명 항목 값(10회 이상) — CTPA 판별 규칙을 단계 2 전에 정하기 위한 어휘 조사.

## 단계 2 — run_07.py(2026-11-28 23:2x 고정, 재분석 결과 확인 전)
근거(단계 1): poe 영상 주문 세부 종류 = CT Scan·General Xray·MRI·Ultrasound 등, **poe_detail 에 영상 주문 항목 0개** → CTPA 를 다른 CT 와 구분할 원천 없음.
- CTPA 주문 판별: 불가. 대신 T_PRECT = 창(ED 도착~T1) 안 첫 'CT Scan'·transaction New 주문 −1초(CTPA 가 CT 주문 중 하나라면 항상 CTPA 주문 전 — 보수적 하한). T_SCAN 원천 없음(판독 시각으로 대체하지 않음).
- 시점: T0·T1(재현), T_ED, T_30, T_60, T_PRECT(주문 있는 환자만 — 선택 편향 명시). 고정 시점이 첫 CT 주문 이후면 AFTER_FIRST_CT_ORDER 로 따로 셈.
- R0 = EXP-DO-06 R3 결과(T0·T1). R1 = 가용 시각 감사: 파이프라인은 storetime(가용) 기준 — charttime ≤ T 인데 storetime > T 또는 없음인 결과 수만 집계(입력 불변). R2 = 새 시점(R1 입력). R3 = R2 + eGFR 계산(CKD-EPI 2021: Inker NEJM 2021·NKF 계수, 성인·F/M·mg/dL·anchor_age 91 상한 제외, 안정 상태 미평가 표시, 원 크레아티닌에 parents 연결, available_at = 크레아티닌 storetime). R4 = 규칙 추가 없음(NT-proBNP·트로포닌은 위험도 평가 역할 — 지침 원문 대조 전). R5 = R3.
- Geneva 심박수 상호 배타(0/3/5) 수정, Wells·Geneva 범위 기반 범주(미결정 허용).
- 평가: 시점별 COPD·PE·CKD·당뇨 결정 분포, REVIEW 행동 수, 항목 가용성(EGFR·DDIMER·NTPROBNP·TROPONIN·HR·RR·CREATININE), R2 대 R3 차이 유형, 행동 범주, 점수 범주. 참조 라벨 미사용.

## 변경 1(2026-11-28 23:3x — R3 결과 확인 후, 재실행 전 기록)
- 관찰: R3 에서 계산 eGFR 171명 중 T1 '사용 가능' 37명. 원인(합성 재현): 값·단위가 빈 기록 eGFR(MDRD, UNINTERPRETABLE)이 같은 시각에 있으면 해석 계층이 NEWER_RESULT_PENDING 으로 읽어 계산값을 UNCERTAIN 으로 만든다.
- 변경: 조건 R3b = R3 + 값·단위가 모두 빈 기록 eGFR 을 보존 전용 개념(RAW:EGFR_RECORDED_NO_STRUCTURED_VALUE)으로 이동(삭제 아님). R2·R3 는 그대로 함께 보고. 참조 라벨과 무관, 성능 최적화 아님.
- 이 변경은 결과를 본 뒤의 변경이므로 R3b 결과는 '사후 수정 조건'으로 표시한다.
