# BASE-03-AVAIL 사전 등록(초안 — 결과 전 고정, 2026-11-29)

상태: **실행 전**. 사용자 승인 파일이 없으면 실행기가 데이터에 접근하지 않는다(관문 C01). 에이전트는 승인 파일을 쓰지 않는다.

## 1. 목적
신기능 영역(AKI·CKD) 기준을 실제 로컬 DEV 자료에 적용할 수 있는지 **자료 적합성**만 본다. 진단 성능·정확도 평가 아님(라벨 미사용).

## 2. 자료·범위
- 분석 단위: MIMIC-IV-Ext-PE 1.0.0 의 DEV 해시 분할 환자(`run_dev_pilot.is_dev`). TEST 분할 행은 읽는 즉시 버리고 세지 않는다.
- 읽는 열: Ext-PE `subject_id` 만(다른 열 읽지 않음) · ED `edstays(subject_id, intime)` · hosp `labevents`(아래 itemid 만: subject_id·itemid·charttime·storetime·valuenum) · `admissions(hadm_id, subject_id, dischtime)` · `diagnoses_icd`(투석 코드 판정).
- itemid(d_labitems 사전 확인, BASE-02): 크레아티닌 50912·52546 / eGFR 보고 50920·52026·53161·53180 / UACR 51070 / 요 혈 51466·요 단백 51492·비중 51498 / Na 50983·K 50971·HCO3 50882·BUN 51006.
- 기준 시각 T: 환자의 첫 ED 방문 도착(라벨 무관). 지표 크레아티닌: T~T+24h 채취·가용 첫 결과.
- 쓰지 않는 것: 약물 표(prescriptions·emar·pharmacy — 승인 범위 밖), 판독문 본문, 새 다운로드(omr·outputevents·procedures_icd), Ext-PE 라벨.

## 3. 지표(정의 = `avail_core.py` 머리말, 결과 본 뒤 변경 금지)
scr_any · scr_index_24h · aki_delta_evaluable · aki_ratio_7d_baseline · aki_ratio_older_baseline_only · aki_no_prior_scr · aki_scr_criterion_evaluable ·
ckd_egfr_chronicity_evaluable · egfr_reported_numeric · uacr_any · uacr_chronicity_evaluable · urinalysis_any · electrolytes_index_24h ·
ref_scr_48h · ref_scr_7d · ref_scr_90_365d(판단 시점 이후 값 — 참조 기준 구성 가능성) · krt_dx_code_before_T(청구 코드).
소변량 기준 적용 가능 수는 세지 않는다(원천 로컬 없음 → '원천 없음'으로 보고).

## 4. 출력·공개
- 봉인: `~/medmap_base03_avail_sealed/<RUN>/avail_sealed.json`(항목별 YES/NO 환자 수만, 식별자 없음). 실행기 표준출력 한 줄.
- 공개: `public_avail.py` — EXP-DO-08 public_08 가림(1~9 칸 `<10`, 같은 묶음 차분, 보완 가림 complementary) + 기계 점검 통과 시에만 파일 생성.
- 외부 AI 에 원본·환자별 결과 전달 금지. 공개 집계만 보고서·ZIP 에 넣는다.

## 5. 승인 조건(사용자)
`governance/USER_APPROVAL_BASE-03-AVAIL.json` — 초안 `USER_APPROVAL_DRAFT_AVAIL.json` 을 사용자가 검토·작성(승인 문구, 데이터 이용 조건 확인, 기관·IRB 기록). RG 규칙 7: 이 실험에 대한 사용자 서면 승인이 별도로 필요.
