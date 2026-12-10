# BASE-07B 작업 계획(제안)

1. **ICU 자료 확보(사용자 절차)** — docs/ICU_DATA_ACQUISITION_B07A.md: 프로젝트 기록 갱신(ICU 모듈) → icustays·d_items·outputevents·procedureevents·omr·procedures_icd 다운로드(SHA256 대조) → 파일 크기·열 데이터 사전 대조.
2. **mimic-code 원 구현 비교** — kdigo_creatinine(76289ce8)·kdigo_uo·kdigo_stages(d274159b)·crrt 개념 SQL 을 로컬 DuckDB 등으로 옮겨 ICU 체류 단위로 실행(가능한 범위). 원 SQL 과 번역본의 결과 일치 시험(작은 합성 체류) 먼저.
3. **ICU 부분집합 평가** — 같은 체류·같은 시점에서 독립 KDIGO(소변량 포함)·MedMap(소변량·체중·투석 입력)·mimic-code 비교. 소변량 기준으로만 AKI 인 환자, 병기 변화(크레아티닌 최소 병기 → 소변량 포함 병기) 보고.
4. **BASE-07A 에서 드러난 결함 수정** — 최종 보고서 §12 목록(실데이터 불일치 원인 '설명 안 됨'·엔진 예외 유형)부터.
5. **전문가 검수** — docs/EXPERT_REVIEW_PLAN_B07A.md: 검수자 2인 확보·자격 확인, 층화 표본 200명, 양식 A·B·C. 판정 전 정답 생성 금지.
6. **독립 평가(RENAL07 보류 집합)** — 위 수정·동결 뒤 1회만(사전 등록).
