# EXP-DO-02A 데이터 가용성 보고서 (PHASE A1, 산출물 1) — 2026-11-24

## 조사 방법과 범위
- 환자 행·노트 본문은 열지 않았다.
- 근거는 세 가지뿐이다.
  - 공식 문서: PhysioNet MIMIC-IV-Note 2.2 페이지, mimic.mit.edu note/discharge·radiology 표 페이지, MC-MED 1.0.1 페이지, MIMIC-IV-ED zip 안의 공식 README.txt, ER-REASON zip 안의 README.md
  - 기존 집계 문서: `~/medmap-exp-do01-prep/DATA_INVENTORY_20261123.md`, `FINAL_DATA_VALIDATION_REPORT.md`
  - 파일 목록·크기·**헤더 첫 줄**: MC-MED 분할표는 헤더가 없어(첫 줄이 ID) 읽지 않았다.
- 근거 표기: [공식]=공식 문서, [헤더]=실제 파일 헤더, [집계]=기존 집계 문서, [확인 필요]=본문을 열어야 알 수 있음

## 1. 데이터셋별 실제 문서 종류

| 데이터셋 / 파일 | 문서·정보 유형 | 포함 정보(헤더) | 환자 키 | 방문 키 | 관측 / 작성 / 저장 / 결과가용 시각 | 판단 시점 이전 사용 | 제한 | 보유 | 추가 다운로드 |
|---|---|---|---|---|---|---|---|---|---|
| MIMIC-IV-ED 2.2 `triage` | ED 주호소(자유 텍스트, 쉼표 목록) + 분류 활력징후·acuity·pain | subject_id, stay_id, temperature, heartrate, resprate, o2sat, sbp, dbp, pain, acuity, chiefcomplaint [헤더] | subject_id | stay_id | **시각 열 없음**. README: "All patients ... are immediately triaged" [공식] | 도착 시각 가정(ASSUMED)으로만 가능. strict 모드에서는 TIME_UNCERTAIN | 자격 인증 DUA | 보유 | 없음 |
| MIMIC-IV-ED `vitalsign` | 반복 활력징후·리듬 | charttime, …, rhythm, pain [헤더] | subject_id | stay_id | charttime = 기록 시각 [공식] | 가능(charttime ≤ T) | DUA | 보유 | 없음 |
| MIMIC-IV-ED `diagnosis` | ED 진단 코드 | seq_num, icd_code, icd_version, icd_title [헤더] | subject_id | stay_id | 퇴원 후 코더가 부여 [공식] | **불가**(같은 방문) | DUA | 보유 | 없음 |
| MIMIC-IV-ED `medrecon` / `pyxis` | 내원 전 복용약 정리 / ED 투약 분배 | charttime, name, gsn, ndc, etc* [헤더] | subject_id | stay_id | medrecon charttime = 정리 기록 시각, pyxis = 분배 시각 [공식] | 가능(시각 비교). 확진 후 항응고제는 결과 누수 | DUA | 보유 | 없음 |
| MIMIC-IV-ED `edstays` | 체류 추적 | intime, outtime, disposition 등 [헤더] | subject_id | stay_id, hadm_id | intime·outtime | T0/T1 기준 시각 | DUA | 보유 | 없음 |
| MIMIC-IV-Note 2.2 `discharge` | **퇴원 요약**(입원 사유·입원 경과·퇴원 지시) [공식] | note_id, subject_id, hadm_id, note_type, note_seq, charttime, storetime, text [헤더] | subject_id | hadm_id | charttime = 차트 시각("not necessarily when ... fully written"), storetime = "usually when the note was completed and signed" [공식] | 같은 방문은 **불가**(퇴원 시 작성), 이전 입원 문서만 가능 | DUA | 보유(1.14 GB) | `discharge_detail`(작성자 자리표시)은 미보유 — 필요 없음 |
| MIMIC-IV-Note `radiology` | 영상 판독문(RR) + 추가 판독(AR) [공식] | 위와 같은 열 [헤더] | subject_id | hadm_id(없을 수 있음) | charttime = 검사 시각, storetime = 판독 서명 시각 | storetime ≤ T 인 이전 판독문만. **색인 CTPA 판독문은 금지** | DUA | 보유(782 MB) | 없음 |
| MIMIC-IV-Note `radiology_detail` | CPT·검사명·추가 판독 연결 [공식] | note_id, subject_id, field_name, field_value, field_ordinal [헤더] | subject_id | — | — | 메타데이터 | DUA | 보유 | 없음 |
| MIMIC-IV hosp 3.1 (labevents, poe, emar, prescriptions, diagnoses_icd 등 12표) | 구조화 자료(노트 아님) | [집계] DATA_INVENTORY | subject_id | hadm_id | labevents charttime·storetime, poe ordertime | 01A 어댑터가 담당(이번 추출 범위 아님) | DUA | 보유 | omr·transfers 등 미보유 |
| MIMIC-IV-Ext-PE 1.0.0 | **CTPA 판독문 + 의사 2인 PE 라벨**(참조 기준) | note_id, subject_id, hadm_id, text, Type_of_PE, charttime, storetime [헤더] | subject_id | hadm_id | Ext-PE 자체 시각은 두 자리 연도라 사용 불가 [집계] | **어떤 시점에도 입력 금지** | DUA, TEST(약 75%) 봉인 | 보유 | 없음 |
| MC-MED `visits` | ED 주호소(CC, "Chief complaint(s) at triage") + 분류 활력징후 + 시각 [공식] | CC, Triage_*, Arrival_time, Roomed_time, Dispo_time, Dx_* [헤더] | MRN | CSN | Arrival·Roomed 시각, 주호소 자체 시각 없음 | 도착 시각 가정으로만 가능 | DUA, **TRAIN 만**(VAL/TEST 금지) | 보유 | SHA256SUMS(로그인 필요) |
| MC-MED `rads` | 영상 **Impression 만**(전체 판독문·의뢰 사유 없음) [공식][집계] | CSN, Order_time, Result_time, Study, Impression [헤더] | (CSN→MRN) | CSN | Result_time = "when the attending radiologist's impression was posted" [공식] | 가능(Result_time ≤ T) | TRAIN 만 | 보유 | 없음 |
| MC-MED `pmh` / `meds` / `labs` / `orders` / `numerics` | 구조화(과거력 코드 + Noted_date, 복용약, 검사, 오더, 연속 활력징후) | [헤더] | MRN / CSN | CSN | Noted_date, Order/Result_time | 01A 형 구조화 어댑터 대상 | TRAIN 만 | 보유 | 없음 |
| ER-REASON 1.1.0 `er_reason.csv` | **ED Provider Note, H&P, Progress, Consult, Discharge Summary, Imaging, Echo, ECG 본문** + 주호소명 + 최종 ED 진단명 [헤더][공식] | *_Key, *_Text, primarychiefcomplaintname, primaryeddiagnosisname, acuitylevel, eddisposition, **\*_Year** [헤더] | patientdurablekey | encounterkey | **연도만**(ArrivalYearKey, \*_Year) — 시·분 없음 [헤더] | **증명 불가 → TIME_UNCERTAIN** | DUA, 재배포 금지 [공식] | 보유 | 없음 |
| ER-REASON `sct_test.csv` / `sct_reasoning.csv` | 의사 작성 감별진단·근거 갱신 주석(194 사례) | 실제 헤더: encounterkey, One_Sentence_Extracted, differential_1..5, evidence_1..5 [헤더]. README 에 적힌 HPI·PE 필드 열은 실제 헤더에 없음(문서-파일 불일치, 확인 필요) | — | encounterkey | 없음 | 해당 없음(주석 자료) | DUA | 보유 | 없음 |
| MIMIC-IV-ECG(일부), ECG Ext ICD, cardiac disease ext | 기계 측정·라벨 | [집계] | subject_id | — | — | 이번 추출 대상 아님 | DUA | 보유 | — |
| DDXPlus, MIMIC demo | 합성 문진 / 데모 구조화 | [집계] | — | — | — | 임상 노트 아님 | CC BY / ODbL | 보유 | — |

## 2. 사양의 확인 대상 문서 — 있음/없음

| 문서 | MIMIC-IV(+ED, Note) | MC-MED | ER-REASON | 판정 |
|---|---|---|---|---|
| ED 주호소 | 있음(triage, 시각 열 없음) | 있음(visits.CC) | 있음(주호소명) | 존재 |
| triage | 있음(활력징후·acuity·pain) | 있음 | acuity 만 | 존재 |
| ED 의사 초진 노트 | **없음**(공식 Note 는 퇴원 요약·영상 판독문 2종뿐) | **없음** | 있음(시각 없음) | MIMIC·MC-MED 없음 |
| HPI / ROS / 신체검사 | 퇴원 요약 안에만 있을 수 있음(섹션 존재율은 [확인 필요]) — 같은 방문은 사후 문서 | 없음 | ED provider note 안(시각 없음) | 판단 시점 기준 사용 가능한 원천 없음 |
| 간호 기록 | 없음 | 없음 | 없음 | 없음 |
| 영상 의뢰 | poe 오더 시각(판독문과 직접 연결 키 없음 [집계]), 판독문 INDICATION 섹션(DEV CTPA 83.6% [집계]) | orders.Order_time, 의뢰 사유 필드 없음 | Imaging_Text(시각 없음) | 시각만 또는 사유만 |
| 영상 판독문 | 있음(storetime) | Impression 만(Result_time) | 있음(시각 없음) | 존재 |
| 검사 결과 | labevents(storetime) | labs(Result_time) | — | 구조화로 존재 |
| 퇴원 요약 | 있음(사후) | 없음 | 있음(시각 없음) | 사후 문서 |
| 입원 경과 | 퇴원 요약 Hospital Course 안 | 없음 | Progress note(시각 없음) | 사후 |
| 의사 잠정 진단 | 명시 필드 없음. CTPA 의뢰 사유만 대리 [집계] | 없음 | sct 주석(194 사례, 연구 주석) | 실질적으로 없음 |
| Wells / Geneva / 검사 전 확률 | 전용 필드 없음. 본문 기재 여부 [확인 필요] | 없음 | 본문 기재 여부 [확인 필요] | 구조화 원천 없음 |

## 3. 답 (사양 질문)
- **구별 소견이 데이터에 존재하는가**
  - 흉막성 흉통·일측 하지 증상·객혈·Wells 같은 서술형 구별 소견은 MIMIC 에서 **퇴원 요약(사후)과 판독문 의뢰 사유**에만 있을 수 있다.
  - ER-REASON 에서는 ED 의사 노트에 있을 수 있다.
  - 실제 존재 비율은 본문을 열어야 알 수 있다 → [확인 필요]. `PROTOCOL_REALDATA_DRAFT.md` Stage 1 이 승인 대기 중이다.
- **진단 이전에 입증 가능한가**
  - MIMIC·MC-MED 에서 판단 시점 이전 입증이 가능한 서술 정보는 세 가지다.
    - 주호소(도착 시각 가정)
    - 이전 방문 문서(이전 입원 퇴원 요약·이전 판독문 — 과거력, 암 상태, 과거 VTE)
    - T 이전 저장 판독문의 의뢰 사유(REFERENCE_ONLY)
  - ER-REASON 노트는 연도만 있어 증명할 수 없다.
- **추출 가능한 정보**
  - 주호소 핵심어 + 부정(드묾) + 좌우(드묾)
  - 이전 문서의 과거력: 악성종양 상태, 과거 DVT/PE, COPD
  - 판독문 의뢰 사유의 증상(참고용)
- **원천적으로 없는 정보**: MIMIC·MC-MED 에서는 다음이 없다.
  - 판단 시점 이전의 ED 의사 HPI·ROS·신체검사·간호 기록
  - 의사 잠정 진단
  - 기록된 Wells/Geneva(구조화)
  - MC-MED 판독문 전체 본문·의뢰 사유
- **사람 검증 가능성**: 도구·지침은 준비했다. 다만 의료 전문가가 없고 검증자의 데이터 이용 권한(DUA)도 확인되지 않아 **BLOCKED**.
- **추가 데이터 필요**
  - 시각이 있는 ED 초진 노트가 들어 있는 데이터. MIMIC 공개본에는 없다. 다른 공개 자료가 있는지는 [확인 필요].
  - ER-REASON 노트 시각 정밀도: 공개본은 연도만 있다.
  - MC-MED SHA256SUMS.
