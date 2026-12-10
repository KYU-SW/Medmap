# EXP-DO-04-R1 사전 등록(초안 — RG 미등록, 실데이터 미실행)

- 상태: BLOCKED. RG 관문(/rg-gate)은 심사 에이전트가 필수이고 직접 판정을 금지한다. 사용자는 심사 에이전트 호출을 금지했다. RUN 을 직접 기록하지 않았고 `.research-guardian/`·`current` 는 건드리지 않았다(rg.py new-exp 는 current 를 바꾸므로 미사용).
- 사용자 승인 범위(2026-11-25 프롬프트): 기존 로컬 MIMIC-IV·MIMIC-IV-ED·Ext-PE DEV, 01A/03A-R1 기존 COPD 코호트, T0·T1 이전 정보. Ext-PE TEST·MC-MED VALIDATION/TEST·holdout·참조 라벨 평가·학습·외부 전송 금지.
- 코호트: 03A-R1 `r1/cohort.py load_cohort` 그대로(새 선정 규칙 없음), 01A 대조 불일치 시 중단.
- 판단 시점: T0 = min(ED 도착+60분, T1), T1 = 첫 CTPA 시행 − 1초. 01A `run_dev_pilot.py`·03A-R1 `r1/structural.py` 구현이 같다. 04 `R1_REALDATA_PLAN.md` 의 "T0(도착)" 표기는 부정확하며 구현을 우선한다.
- 매핑: MAP-R1 / MAP-04(M4A-MAP1) / MAP-04A(M4A-MAP2) / MAP-SENS(연구자 목록, 민감도 전용). 주 분석 MAP-04A.
- 가설: 주 분석 H0, H1 은 재현·가설 영향 분석, H2 는 원천 확인 전 NOT_AVAILABLE.
- 비교군: B0(03A-R1) B1(기존 지식·전체) B2(확장·독립) B3(확장·전체) B4(확장·B6s) B5(증분). R1-FLAT 미구현.
- 효과 분리: F1=매핑 변형(같은 지식), F2=B0↔B1, F3=B1↔B3, F5=B2↔B3, F6=B3↔B4, F7=B3↔B5, F9=H0↔H1. F4·F8 은 실데이터 비교군 없음.
- 입력 안전: 01A 검사 범주(검사실 flag)는 임상 배제·상승 기준으로 쓰지 않고 UNCERTAIN. 원 값·단위만 전달, 기준 종류·FEU/DDU·방법은 추정하지 않음.
- 평가: compare_fix.classify. C·D·E·F 차이가 1건이라도 있으면 실패. 오류율 0, 환자 혼입·참조 누수는 전체 중단.
- 자원: CPU, RAM 90%(ram_guard). 실행 명령: `~/ai_env/bin/python -I run_04r1.py --real <RUN_ID> --i-have-approval`(관문 통과 뒤에만).
- 공개: 봉인 폴더(600), 공개는 판정 라벨만. 작은 셀·차분 역산 점검 전 수치 공개 없음.
- 실행기 한계: 실데이터 분기는 실행된 적 없음. eGFR·CRP·NT-proBNP·트로포닌·크레아티닌·HbA1c·흉막성 흉통 등 01A 로더 밖 항목의 원천 추출기 없음(EXTRACTION_MISSING).
