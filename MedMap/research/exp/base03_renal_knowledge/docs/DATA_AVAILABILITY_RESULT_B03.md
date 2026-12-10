# 신기능 자료 가용성 결과(RUN_B03AVAIL_01, Ext-PE DEV, 환자 단위 — 공개 가림본)

봉인 실행: 사용자 승인 파일(USER_APPROVAL_BASE-03-AVAIL.json, 2026-11-29 사용자 생성) → 관문 통과 → 봉인 파일만 출력(SEALED_WRITTEN) → 공개 가림(1~9 칸·차분·보완 가림) 기계 점검 통과.
TEST 분할 행은 세지 않음. 진단 성능 평가 아님(라벨 미사용).

- Ext-PE DEV 환자 3947 중 ED 방문 있는 환자 3227(분모). labevents 이상 행 0.
- 주의: AKI·참조 지표의 NO 에는 지표 크레아티닌이 없는 환자도 포함된다(분모 = ED 방문 환자 전체).

| 지표 | YES | NO |
|---|---|---|
| 크레아티닌 수치 한 번 이상 (`scr_any`) | <10 | <10 |
| 지표 크레아티닌(도착~24h 채취·가용) (`scr_index_24h`) | 2853 | 374 |
| AKI 정의 1 비교 가능(지표 앞뒤 48h 다른 SCr) (`aki_delta_evaluable`) | 1857 | 1370 |
| AKI 정의 2 측정 기저치(지표 전 7일) (`aki_ratio_7d_baseline`) | 332 | 2895 |
| 7~365일 전 기저치만 (`aki_ratio_older_baseline_only`) | 1031 | 2196 |
| 지표 이전 SCr 없음 (`aki_no_prior_scr`) | 1205 | 2022 |
| AKI 크레아티닌 기준 적용 가능(정의 1 또는 2) (`aki_scr_criterion_evaluable`) | <10 | <10 |
| CKD 만성성 평가 가능(지표 전 ≥90일 SCr) (`ckd_egfr_chronicity_evaluable`) | 1360 | 1867 |
| eGFR 보고값 수치 (`egfr_reported_numeric`) | 388 | 2839 |
| UACR 한 번 이상 (`uacr_any`) | 562 | 2665 |
| UACR 90일 간격 2회 이상 (`uacr_chronicity_evaluable`) | 320 | 2907 |
| 요검사(혈·단백·비중) (`urinalysis_any`) | 2928 | 299 |
| 도착~24h Na·K·HCO3·BUN 모두 (`electrolytes_index_24h`) | 2830 | 397 |
| 지표 후 48h SCr(AKI 참조 후보) (`ref_scr_48h`) | 1819 | 1408 |
| 지표 후 7일 SCr (`ref_scr_7d`) | <10 | <10 |
| 지표 후 90~365일 SCr(CKD 참조 후보) (`ref_scr_90_365d`) | 1456 | 1771 |
| T 이전 투석 진단 코드(청구 코드) (`krt_dx_code_before_T`) | 24 | 3203 |
| 소변량 기준 적용 가능 | 원천 없음(icu outputevents 로컬 없음) | — |
| 체중 | 원천 없음(omr·chartevents 로컬 없음) | — |
| 약물·영상 소견 | 승인 범위 밖(세지 않음) | — |

`<10` = 1~9 또는 같은 묶음 역산 방지를 위한 보완 가림.

## 해석(이 집계로 말할 수 있는 것만)
- AKI 크레아티닌 기준: 지표 크레아티닌 2853명 중 48시간 비교 가능 1857명, 7일 측정 기저치 332명, 이전 측정 없음 1205명 — 비율 기준은 측정 기저치가 적어 대부분 '추정 필요(UNCERTAIN)'가 될 것.
- AKI 소변량 기준: 이 자료로는 0명(원천 없음) — 소변량 기준 AKI·병기는 실데이터에서 평가 불가.
- CKD 만성성(지표 전 ≥90일 SCr) 1360명, UACR 지속 평가 320명 — G 범주 평가 후보는 있으나 A 범주는 소수.
- 참조 기준 구성 후보: 지표 후 48h SCr 1819명, 90~365일 SCr 1456명(판단 시점 이후 값 — 입력과 같은 크레아티닌이라 순환 위험은 사전 등록에서 따로 다룰 것).
- eGFR 보고값은 388명만 — 대부분 계산값(CKD-EPI 2021)에 의존.
