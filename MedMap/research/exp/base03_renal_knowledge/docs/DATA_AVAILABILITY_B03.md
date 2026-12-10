# 실제 의료 데이터 확보율 조사(BASE-03 §8)

판정(갱신): **가용성 집계 완료** — 처음에는 승인 파일이 없어 관문 차단(`GATE_BLOCKED C01`), 사용자가 승인 파일을 생성(2026-11-29 20:04)한 뒤 RUN_B03AVAIL_01 실행(SEALED_WRITTEN). 결과는 `DATA_AVAILABILITY_RESULT_B03.md`.
이유: 지난 회차 결정(§2 69회차) "신기능 검사·약물 빈도 등 환자 행 집계는 새 사전 등록·사용자 승인 전에 하지 않는다", RG 규칙 7(사용자 서면 승인 경로는 실험마다 별도 승인), 에이전트는 승인 파일을 쓰지 않는다.

## 1. 파일 존재(파일 목록만 — 환자 정보 아님, 2026-11-29 `ls`)
로컬 `mimiciv_3.1/hosp`: admissions · d_icd_diagnoses · d_labitems · diagnoses_icd · emar · emar_detail · labevents · patients · pharmacy · poe · poe_detail · prescriptions. `icu/` 모듈 없음.

| 정보 | 원천 | 로컬 | 기존 승인 범위 | 이번 집계 계획 | 공식 다운로드 위치(무료·자격 필요) |
|---|---|---|---|---|---|
| 크레아티닌·반복·48시간·7일·3개월 | hosp labevents 50912·52546 | ○ | ○ | scr_* · aki_* · ckd_egfr_chronicity_evaluable · ref_scr_* | — |
| eGFR(보고) | labevents 50920·52026·53161·53180 | ○ | ○ | egfr_reported_numeric(+계산값은 lib_07) | — |
| 요검사 | labevents 51466·51492·51498 | ○ | ○ | urinalysis_any | — |
| UACR | labevents 51070 | ○ | ○ | uacr_any · uacr_chronicity_evaluable | — |
| 전해질 | labevents 50983·50971·50882·51006 | ○ | ○ | electrolytes_index_24h | — |
| 투석 | diagnoses_icd(Z99.2·N18.6·V45.11·585.6 — 청구 코드, 시행 시각 없음) | ○ | ○ | krt_dx_code_before_T | 시술 시각: hosp procedures_icd·hcpcsevents, icu procedureevents — https://physionet.org/content/mimiciv/3.1/ |
| 체중 | hosp omr · icu chartevents | × | × | 세지 않음(원천 없음) | 같은 MIMIC-IV 3.1 페이지(hosp/omr, icu/chartevents) |
| 소변량 | icu outputevents | × | × | 세지 않음 — 소변량 기준 적용 가능 0 으로 확정(원천 없음) | 같은 페이지(icu/outputevents) — ICU 체류 환자만 |
| 약물 | hosp prescriptions·emar·pharmacy | ○(파일) | × | 세지 않음(승인 범위 밖) | — |
| 영상 소견 | note radiology 본문 | ○(파일) | × (시각만 승인) | 세지 않음 | — |

추가 테이블이 필요한 이유: 소변량 기준(A03·A12·A16·A17)·체중당 계산 → outputevents·omr/chartevents, 신대체요법 시작 시각(A15) → procedures_icd·procedureevents. 다운로드는 PhysioNet 자격 데이터 이용 조건 확인 후 사용자 결정(새 다운로드는 이번에 하지 않음).

## 2. 준비된 봉인 집계(`avail/`)
- `avail_core.py`(지표 정의) · `run_avail.py`(관문 → 봉인 파일, 표준출력 한 줄) · `public_avail.py`(public_08 가림 재사용 + 기계 점검) · `governance_avail.py`(governance_v5 재사용) · `PREREG_B03_AVAIL.md` · `tests/test_avail.py`(합성 8개 — TEST 분할 미계수, 식별자 없음, 승인 없이 거부, 가림 보완 확인).
- 동결: `governance/FROZEN_AVAIL.json`, 안전 시험 `governance/SAFETY_TESTS_AVAIL.json`(통과), 승인 초안 `governance/USER_APPROVAL_DRAFT_AVAIL.json`(승인 아님).
- 개발 코호트·참조 기준 구성 가능성: ref_scr_48h·7d(AKI 참조 — 판단 시점 이후 값), ref_scr_90_365d·ckd_egfr_chronicity_evaluable(CKD 참조) 집계로 판단 — 집계 전이라 **확인 필요**.

## 3. 실행 순서(사용자)
1. 초안 검토 → `avail/governance/USER_APPROVAL_BASE-03-AVAIL.json` 을 직접 작성(승인 문구 `나는 BASE-03-AVAIL 실데이터 가용성 집계를 위 범위로 직접 승인한다`, 데이터 이용 조건 확인, 기관·IRB 기록).
2. `bash avail/run_avail.sh run` → 완료 후 `bash avail/run_avail.sh status`(공개 집계 생성).
