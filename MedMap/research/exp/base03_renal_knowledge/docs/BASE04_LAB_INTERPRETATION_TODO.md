# BASE-04 에서 보완할 검사 해석 기능(BASE-03 에서 드러난 것)

| # | 기능 | BASE-03 근거 | 이유 |
|---|---|---|---|
| 1 | 크레아티닌 단위 환산 후 eGFR 계산(μmol/L → mg/dL, 88.4) | 사례 I — lib_07 이 mg/dL 전용, NEWER_SCR_WITHOUT_EGFR | CKD 병기가 오래된 eGFR 로 계산되는 문제 |
| 2 | 04A PERSISTENCE 가 '더 새 크레아티닌 없는 오래된 eGFR' 을 최신으로 쓰는 문제 | K01 literal(egfr_persistent_lt_60_ge_3mo) | 해석 계층 공통 규칙(모든 지속 기준)으로 고쳐야 함 |
| 3 | 소급 기저치(판단 시점에 가용한 '이후' 최저값) | AKI-K10(KDIGO p.28 Case F) | 기저치 없는 입원 환자의 AKI 진단 지연 |
| 4 | 검사실 보고 eGFR 의 계산식 표시(MDRD·CKD-EPI Refit·2021) 해석 | MIMIC itemid 50920·52026·53161·53180, 보고/계산 범주 불일치 표시만 구현 | PP 1.2.4.1 같은 식 사용 원칙 |
| 5 | 요검사 해석(혈뇨·단백뇨·침사·비중) | CKD-K02 손상 표지, Table 5 GN·AIN 감별 | 정성 결과(1+ 등) 해석 규칙 없음 |
| 6 | 전해질 해석(K·Na·HCO3·BUN) | lab_concepts 에 개념 없음(BASE-02) | 출처 있는 임계값 확보 필요 |
| 7 | 시스타틴 C·eGFRcr-cys | PP 1.2.2.x·Rec 1.2.2.1, MIMIC 사전에 시스타틴 C 없음 | 원천 없음 — 다른 자료 필요 |
| 8 | 소변량 해석 방식 민감도(평균 vs 지속, 실측 vs 이상체중) | KDIGO 2012 p.22 연구 권고 | 지침 미정 — 두 방식 병렬 보고 후보 |
| 9 | 검사 정성 결과(POSITIVE/NEGATIVE)의 엔진 개념 대응 | BASE-02 QUALITATIVE_NOT_ENGINE_MAPPED | 요 딥스틱 등 |
| 10 | 같은 시각 다른 값 충돌의 원천별 우선순위(검사실 vs 이송 자료) | 구간 [최소, 최대] 처리만 | 출처 있는 우선순위 없음 — 보존만 |
