# 신기능 영역 데이터 확보 가능성(BASE-02 §7, 2026-11-29)

확인 방법: 로컬 파일 목록, 릴리스 SHA256SUMS 파일 목록, 표 **머리글(열 이름)만**, 검사 사전 `d_labitems`(검사 이름 목록 — 환자 정보 아님). **환자 행 집계는 하지 않았다** — 빈도·확보율은 '확인 필요'.
기존 COPD 코호트 크레아티닌 확보율(EXP-DO-06 감사: 178명 중 174명)은 다른 코호트·신기능 연구 전체로 일반화하지 않는다.

| 항목 | 원천(MIMIC-IV) | 로컬 보유 | 기존 승인 범위 | 확인된 사실 | 남은 일 |
|---|---|---|---|---|---|
| 혈청 크레아티닌 | hosp labevents | ○ | ○(EXP-DO-06~08 사용) | d_labitems 50912 Creatinine(Blood), 52546 Creatinine(Blood) | 코호트별 빈도 — 확인 필요 |
| 반복 크레아티닌 | 같은 표(여러 시각) | ○ | ○ | storetime 가용 시각 처리 기존 구현 | 48시간·7일 창 반복 측정 비율 — 확인 필요 |
| 과거 신장 기능(기저치) | labevents 이전 입원·외래 | ○(입원·ED 검사만) | ○ | 외래 검사 포함 여부 — 확인 필요(MIMIC 범위는 병원 기록) | 기저치 정의(예: 7~365일 전 최저값)는 BASE-03 에서 지침 근거로 고정 |
| eGFR | labevents(보고값) + 계산 | ○ | ○ | 50920·52026 MDRD, 53161 CKD-EPI Refit, 53180 CKD-EPI 2021(검사실 보고), 계산식 lib_07(NKF 계수 일치) | 보고값과 계산값 일치 정도 — 확인 필요 |
| 소변량 | icu outputevents | × | × | 릴리스 목록에 outputevents 있음, ICU 체류 환자만 | 새 다운로드(PhysioNet 자격 데이터, 무료) + 데이터 이용 조건 확인 + 승인 필요. ED·일반 병동 소변량은 원천 없음 |
| 체중 | hosp omr / icu chartevents | × | × | 릴리스 목록에 omr·chartevents 있음 | 새 다운로드 필요(소변량 mL/kg/h 계산에 필수) |
| 요검사 | labevents(Urine) | ○ | ○(같은 표) | 51466 Blood(Urine), 51498 Specific Gravity, 51492 Protein(Urine) 등 | 빈도 — 확인 필요 |
| 알부민뇨·UACR | labevents | ○ | ○ | 51070 Albumin/Creatinine(Urine), 51069·52703 Albumin(Urine), 51099 Protein/Creatinine Ratio | 입원 중 측정 드묾 가능성 — 확인 필요 |
| 전해질 | labevents | ○ | ○ | 50983 Sodium, 50971 Potassium, 50882 Bicarbonate, 51006 Urea Nitrogen, 요 나트륨 51100·삼투압 51093 | 04A lab_concepts 에 아직 개념 없음(BASE-04) |
| 관련 약물 | hosp prescriptions·pharmacy·emar, ED medrecon·pyxis | ○ | △ 기존 승인 데이터셋 목록에 미포함(로더가 읽지 않음) | prescriptions: drug·ndc·dose·route·starttime/stoptime, emar: charttime·storetime(투약 기록), ED medrecon: 복용 중 약(가정), pyxis: ED 투약 | 새 실험 승인 범위에 표 추가 필요. 약 이름 → 성분 표준화(RxNorm) 미구현 |
| 신장 영상·판독 | note radiology(본문), radiology_detail | ○ | △ 지금까지 시각·라벨만 승인 | 판독 본문 사용은 승인 범위 밖 | 신장 초음파 판독 본문 사용은 별도 계획·승인(텍스트 처리 + 비공개 원칙) |
| 투석 기록 | hosp procedures_icd·hcpcsevents, icu procedureevents, diagnoses_icd(Z99.2 등) | △(diagnoses_icd 만) | △ | procedures_icd·hcpcsevents 로컬 없음 | 새 다운로드 필요. 진단 코드만으로는 시행 시각 불명 |
| 조영제 관련 | poe(영상 주문 CT Scan 등 — 조영 여부 항목 없음 EXP-DO-07), radiology 본문 | △ | △ | poe_detail 에 영상 세부 항목 0(EXP-DO-07) → 조영 사용 여부 구조화 원천 없음 | 판독문 본문의 조영 표현 추출은 승인 범위 밖 — 별도 계획 필요 |
| 시스타틴 C | labevents | × | — | d_labitems 에 시스타틴 C 항목 없음 | eGFRcys 계산 불가 |

## 판단
- **지금 승인 범위로 바로 가능**: 크레아티닌(단일·반복·기저치 후보)·eGFR(보고·계산)·요검사·UACR·전해질 — 전부 labevents. AKI 크레아티닌 기준·CKD G/A 범주 시험의 입력은 확보 가능성이 높다(빈도는 확인 필요).
- **새 승인이 필요**: 약물 표(이미 로컬, 승인 범위 추가), 판독문 본문(영상·조영).
- **새 다운로드 + 승인 필요**: 소변량·체중(ICU·omr), 시술 코드(투석). 소변량 기준 AKI 는 ICU 환자로 한정됨.
- 정답 순환 방지: AKI·CKD 참조 기준을 입력과 같은 크레아티닌으로 만들면 순환 → 판단 시점 T 이후 값(48시간·7일·3개월)으로만 참조를 정의(BASE-07 사전 등록).

## 다음 실데이터 확인(계획 — 실행 전 별도 사전 등록·사용자 승인 필요)
1. 승인 범위 안(labevents): DEV 범위 환자에서 위 검사 itemid 별 '환자 수·측정 시각 분포'만 봉인 집계(공개 가림). 새 표 없음.
2. 승인 범위 추가: prescriptions·emar(약 이름 목록·빈도 집계, 메트포르민·SGLT2i·NSAID·조영 관련 약).
3. 다운로드 판단: omr·outputevents·procedures_icd — 필요 시 사용자가 PhysioNet 이용 조건 확인 후 결정.
