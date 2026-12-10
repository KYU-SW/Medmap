# 추가 데이터 다운로드 목록(BASE-04 §11 — 다운로드는 하지 않음, 사용자 결정)

공식 데이터 사전: MIMIC-IV documentation(mimic.mit.edu/docs/iv/modules, 2026-11-29 접근). 공식 다운로드 위치: PhysioNet MIMIC-IV 3.1 `https://physionet.org/content/mimiciv/3.1/`(자격 승인·DUA 서명 필요, 무료).
새 파일의 크기: PhysioNet 파일 목록은 로그인 필요(403) — **확인 필요**(추측하지 않음). 로컬 디스크 여유: `/mnt/c` 184G, `/` 674G(2026-11-29 `df`).

## 1. 이미 보유(로컬 `mimiciv_3.1/hosp`, 크기 = `ls -la` 바이트)
| 파일 | 크기(바이트) | BASE-04 활용 | 이용 범위 |
|---|---|---|---|
| labevents.csv.gz | 2,592,909,134 | 신기능 검사 전체 | 승인된 열만 |
| d_labitems.csv.gz | 13,169 | itemid→fluid·라벨 | 사전 |
| admissions.csv.gz | 19,928,140 | 입원 종료 시각 | 승인 필요(BASE-04-AVAIL) |
| diagnoses_icd.csv.gz | 33,564,802 | 투석 진단 코드(시각 없음) | 승인됨(BASE-03) |
| patients.csv.gz | 2,835,586 | 나이·성별 | 승인 필요(BASE-04-AVAIL) |
| prescriptions.csv.gz | 606,298,611 | 약물(drug·ndc·dose·route·starttime·stoptime) | **범위 밖 — 별도 승인 필요** |
| emar.csv.gz | 811,305,629 | 투약 시행(charttime·medication·event_txt) | **범위 밖** |
| emar_detail.csv.gz | 748,158,322 | 투약 세부(dose_given·route) | **범위 밖** |
| pharmacy.csv.gz | 525,708,076 | 약국 주문 | **범위 밖** |
열 이름은 로컬 머리글(첫 줄)로 확인.

## 2. 새로 필요(로컬 없음)
| 파일 | 목적 | 공식 사전 확인 필드 | 비고 |
|---|---|---|---|
| icu/outputevents | 소변량(AKI 소변량 기준) | subject_id·hadm_id·stay_id·charttime·storetime·itemid·value·valueuom — "value ... recorded at charttime, usually reflecting up to an hour earlier" | 소변 항목 itemid 는 d_items 로만 알 수 있음(사전 페이지에 소변 항목 명시 없음). ICU 체류 환자만 |
| icu/d_items | 출력·차트 항목 정의(소변·체중 itemid) | (페이지 별도 — 확인 필요) | 필수 |
| icu/icustays | stay_id ↔ hadm_id 연결 | (확인 필요) | 필수 |
| icu/chartevents | 체중(ICU) | charttime·storetime·itemid·value·valuenum·valueuom·warning | 체중 itemid 는 d_items 로 확인 필요 |
| hosp/omr | 외래·입원 체중 | chartdate(DATE — 시각 없음)·seq_num·result_name('Weight (Lbs)'·'Weight' 등)·result_value | 날짜만 — 시간당 소변량 계산에 시각 정밀도 부족 |
| icu/procedureevents | 신대체요법 시작·종료 시각 | starttime·endtime·storetime·itemid·value·valueuom·patientweight | 사전 페이지에 투석·CRRT 명시 없음 → d_items 로 항목 확인 필요 |
| hosp/procedures_icd | 투석 시술 코드 | (확인 필요 — chartdate 수준) | 시각 정밀도 확인 필요 |
| hosp/hcpcsevents | 시술 청구 코드 | (확인 필요) | 선택 |
영상 판독 본문(note/radiology)은 로컬 보유하나 승인 범위 밖 — 신장 초음파·조영 사용 추출은 별도 계획·승인 필요.
