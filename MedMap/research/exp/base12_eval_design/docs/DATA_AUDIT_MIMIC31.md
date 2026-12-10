# DATA_AUDIT_MIMIC31 — 로컬 MIMIC 자료 실측 감사 (2026-12-03)

위치: `<WINDOWS_HOME>/Downloads/` (WSL). 해시: 다운로드 로그의 SHA_OK 기록 또는 이번 계산(`outputs/hash_audit_b12c.tsv`)을 PhysioNet 공식 SHA256SUMS 와 대조.
접근 조건: 사용자 PhysioNet 자격·CITI 교육 이수 후 사용자가 직접 받은 자료(사용자 진술, 2026-12-03). 에이전트는 자격 상태를 PhysioNet 에서 직접 확인하지 않았다. 약관: 로컬 처리만, 외부 전송·외부 LLM API 전송·재배포·환자 단위 공개 금지.

## 1. 보유 파일

| 자료 | 파일 | 크기 | 해시 대조 | 환자 키 | 입원 키 | 시간 열 |
|---|---|---|---|---|---|---|
| hosp 3.1 | admissions | 19.9MB | SHA_OK(다운로드 로그) | subject_id | hadm_id | admittime·dischtime·edregtime |
| | patients | 2.8MB | SHA_OK(로그) | subject_id | — | anchor_year(나이 = anchor_age) |
| | diagnoses_icd · d_icd_diagnoses | 33.6MB · 0.9MB | SHA_OK(이번) | subject_id | hadm_id | 없음(입원 단위) |
| | labevents · d_labitems | 2.59GB · 13KB | SHA_OK(로그) | subject_id | hadm_id(외래 공란 있음) | charttime·storetime |
| | prescriptions | 606MB | SHA_OK(이번) | subject_id | hadm_id | starttime·stoptime |
| | pharmacy | 526MB | SHA_OK(이번) | subject_id | hadm_id | starttime·entertime·verifiedtime |
| | poe · poe_detail | 667MB · 55MB | SHA_OK(이번) | subject_id | hadm_id | ordertime |
| | emar · emar_detail | 811MB · 748MB | SHA_OK(이번) | subject_id | hadm_id | charttime·scheduletime·storetime |
| Note 2.2 | discharge | 1.14GB | SHA_OK(이번) | subject_id | hadm_id | charttime·storetime(퇴원 후 작성) |
| | radiology · radiology_detail | 782MB · 39MB | SHA_OK(로그) | subject_id | hadm_id | charttime·storetime |
| ED 2.2 | mimic-iv-ed-2.2.zip(edstays·triage·vitalsign·diagnosis·medrecon·pyxis) | 122MB | 공식 해시 없음(zip) — 계산값 기록 | subject_id | stay_id→hadm_id | intime·outtime·charttime(triage 는 시각 없음 = 도착 직후) |
| ECG 1.0 | machine_measurements·record_list | 183MB · 70MB | 로그 기록 | subject_id | 없음(study_id) | ecg_time |
| Ext-PE | MIMIC-IV-Ext-PE.csv | 57MB | 공식 해시 없음 — 계산값 기록 | subject_id | hadm_id | charttime·storetime |
| MC-MED | visits·labs·meds·numerics·orders·pmh·rads·split | 4.0GB | 미확인 | MRN·CSN | — | 각 시각 | 

**없음(로컬)**: icu 모듈 전체(chartevents 활력·outputevents 소변량·inputevents), hosp omr(외래 혈압·체중), microbiologyevents, procedures_icd, transfers, Note discharge_detail. → `Downloads/mimic_raw/dl_mimic_b12c.ps1`(사용자 실행, 아이디·비밀번호 입력, 임시 인증 파일 즉시 삭제)로 소형 표 확보 가능. chartevents(약 3GB 이상)는 이전 다운로드 속도(약 50KB/s)로 토요일까지 불가.
**MC-MED**: 접근 조건·DUA 문서 로컬 미확인 → 이번 범위에서 환자 단위 사용 안 함.

## 2. 필요 정보별 확보 가능성

| 정보 | 출처 | 판단 시점 이전 가용성 | 입력 연결(현재 MedMap) |
|---|---|---|---|
| 기존 만성질환 | 이전 입원 diagnoses_icd(이전 입원 퇴원 시각 이후 가용) · ED medrecon(복용약 — 간접) | 가능 | BASE-11 known_conditions 로 가능 |
| 내원 증상 | ED triage chiefcomplaint(자유 문장) | 가능(도착 직후) | 없음 — 관찰 코드 변환 필요(자연어) |
| 활력징후 | ED triage·vitalsign | 가능 | 제품 LAB_CODES 에 HR·RR·SAO2 있음(SpO2≠SaO2 주의) — 연결 미구현 |
| 혈액검사 | labevents | 가능(storetime) | 8종만 연결(BASE-10B 평가) — 항목 확장은 매핑만 추가 |
| 소변검사·UACR | labevents 51070 등 | 가능 | 엔진 개념 있음, 평가 입력 미연결 |
| 소변량 | icu outputevents | **로컬 없음** | 엔진 urine_output 입력 있음 |
| 영상 판독 | radiology(흉부 CTA 33,311건) | storetime 기준 가능 | 없음(판독 → 관찰 코드 변환 필요) |
| 심초음파 LVEF | 구조화 자료 없음. 판독문 일부(확인 필요) | — | OBS:LVEF 입력 있음, 추출 없음 |
| 투약·치료 | prescriptions·pharmacy·emar·poe | 가능 | 안전성 flags 일부만 |
| 과거 입원 | admissions·diagnoses_icd | 가능 | known_conditions |
| 응급실 기록 | ED 2.2 | 가능 | 없음 |
| 진단 기록 | diagnoses_icd(퇴원 후 행정) | **판단 시점 이후** — 입력 금지, 정답으로만 | — |

## 3. 결론

- 구조화 검사·투약·과거 진단·ED 활력은 판단 시점 맞춰 입력 가능 → 검사 기반 새 질환(AKI·철결핍성 빈혈·MI·HF) 평가 가능.
- 증상·영상·심초음파는 자유 문장이라 변환기 없이는 입력 불가 → 폐렴·PE·COPD 악화·폐암 판단 근거를 MedMap 에 넣을 수 없다(이번 금지 범위).
