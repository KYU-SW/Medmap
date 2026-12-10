# ICU 추가 자료 확보 현황(BASE-07A §8) — 2026-11-30

## 1. 확인 결과

| 항목 | 확인 내용 | 근거 |
|---|---|---|
| 로컬 보유 | **없음** — `<다운로드 폴더>/mimic_raw/mimiciv_3.1/` 에 `hosp/` 만 있고 `icu/` 폴더 없음. hosp 의 `omr`·`procedures_icd` 도 없음 | `ls` 결과 |
| 공식 파일명 | 공식 체크섬 목록(`mimiciv_3.1_SHA256SUMS.txt`, PhysioNet 배포)에 `icu/icustays.csv.gz`, `icu/d_items.csv.gz`, `icu/outputevents.csv.gz`, `icu/procedureevents.csv.gz`, `icu/chartevents.csv.gz`, `icu/inputevents.csv.gz`, `icu/datetimeevents.csv.gz`, `icu/ingredientevents.csv.gz`, `icu/caregiver.csv.gz`, `hosp/omr.csv.gz`, `hosp/procedures_icd.csv.gz` 와 SHA256 있음 | 로컬 SHA256SUMS |
| 파일 크기 | **확인 못 함** — PhysioNet 파일 목록·HEAD 응답은 자격 로그인 필요(이전 BASE-04 확인: 403). 추정하지 않음 | — |
| 다운로드 위치 | `https://physionet.org/files/mimiciv/3.1/<경로>` (이전 다운로드 스크립트 `dl_mimic.ps1` 의 기준 주소) | dl_mimic.ps1 |
| 기존 인증 | 이전 스크립트가 쓰던 인증 파일(`<사용자 홈>\_netrc_physionet.txt`)이 **현재 없음** — 에이전트는 자격 정보를 요구·생성하지 않음 | 존재 여부만 확인(내용 미열람) |
| 프로젝트 기록 범위 | `PROJECT_DATA_GOVERNANCE.json` 허용 목록에 **MIMIC-IV 3.1 icu 모듈 없음**(hosp·ED·Ext-PE DEV·판독문 시각만) → 재검토 계기 `new_dataset`. 사용자가 프로젝트 기록을 갱신해야 관문 통과 | governance_project.check_record P04 |
| 저장 공간 | C: 여유 185 GB(2026-11-30 `df`) | df |

## 2. 실제 필요한 자료·필드(신기능 평가)

| 목적 | 테이블 | 필드 | 대안·비고 |
|---|---|---|---|
| ICU 체류 단위(mimic-code E 원 구현) | icu/icustays | subject_id·hadm_id·stay_id·intime·outtime | 작음(크기 확인 필요) |
| 소변량(KDIGO 소변량 기준·2·3단계) | icu/outputevents | subject_id·stay_id·charttime·itemid·value·valueuom | mimic-code kdigo_uo 가 쓰는 항목 id 목록은 d_items 로 대조 |
| 항목 사전 | icu/d_items | itemid·label·category·unitname | 작음 |
| 투석 시각(3단계 신대체요법) | icu/procedureevents | subject_id·stay_id·starttime·endtime·itemid | hosp/procedures_icd(코드·날짜) 보조 |
| 체중 | hosp/omr(외래·입원 측정, result_name='Weight (Lbs)' 등 — 데이터 사전 확인 필요) · icu/chartevents(입원 체중 항목) | chartevents 는 대용량 — **먼저 omr·inputevents(patientweight 열) 로 충분한지 확인**, 부족할 때만 chartevents | chartevents 전체를 무조건 받지 않음 |
| CRRT(mimic-code kdigo_stages) | mimic-code crrt 개념이 쓰는 icu 테이블(chartevents 기반) | — | BASE-07B 에서 SQL 원문 대조 후 결정 |

## 3. 사용자 절차(자격 로그인 필요 — 에이전트가 대신하지 않음)

1. 프로젝트 기록 갱신(사용자가 사실 확인 후 직접): `exp/project_governance/PROJECT_DATA_GOVERNANCE.json` 의 `allowed_datasets` 에 `"MIMIC-IV 3.1 icu (icustays·d_items·outputevents·procedureevents — 신기능 평가)"` 와 `"MIMIC-IV 3.1 hosp"`(이미 있음 — omr·procedures_icd 포함) 를 반영. 갱신하면 기존 승인 파일의 `project_record_sha256` 이 바뀌므로 그 뒤 실험은 새 승인 파일이 필요(P08).
2. PhysioNet 로그인 후 브라우저로 `https://physionet.org/content/mimiciv/3.1/` 의 Files 에서 위 파일을 받거나, 인증 파일을 다시 만든 뒤 기존 `dl_mimic.ps1` 의 `$Items` 에 아래를 추가해 실행(이어받기·SHA256 대조 포함):
   ```
   @{p="mimiciv/3.1"; f="icu/icustays.csv.gz"; auth=$true},
   @{p="mimiciv/3.1"; f="icu/d_items.csv.gz"; auth=$true},
   @{p="mimiciv/3.1"; f="icu/outputevents.csv.gz"; auth=$true},
   @{p="mimiciv/3.1"; f="icu/procedureevents.csv.gz"; auth=$true},
   @{p="mimiciv/3.1"; f="hosp/omr.csv.gz"; auth=$true},
   @{p="mimiciv/3.1"; f="hosp/procedures_icd.csv.gz"; auth=$true},
   ```
   스크립트는 `MinFreeGB`(기본 40 GB) 아래로 내려가면 받지 않고, 끝나면 공식 SHA256SUMS 로 대조한다. chartevents 는 omr 로 체중이 부족할 때만 추가.
3. 받은 뒤 에이전트가 할 일(BASE-07B): 데이터 사전 대조(열·단위), BASE-07B 사전 등록, 관문 동결, ICU 부분집합 평가.

## 4. BASE-07A 에 미치는 영향

소변량 0(원천 없음) → AKI 소변량 기준·2·3단계 소변량 기준 평가 불가, MedMap AKI 병기는 '크레아티닌 기준 최소 병기'. 독립 KDIGO 도 크레아티닌만 — 같은 조건 비교. mimic-code 원 구현(ICU·소변량·CRRT)은 BASE-07B.
