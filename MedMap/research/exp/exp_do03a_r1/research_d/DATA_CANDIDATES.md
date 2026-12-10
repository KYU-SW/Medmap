# EXP-DO-03A-R1 PART D §20 — 추가 실데이터 후보 (2026-11-24)

## 0. 조사 범위·근거 표기
- 범위: 공식 페이지 읽기 + 로컬 **파일명** 확인만. 다운로드·로그인·접근 신청·과금 행위·환자 데이터 열람 없음.
- 로컬 확인: `find`/`ls` 로 `~/medmap/data`, `<WINDOWS_HOME>/Downloads` 의 파일·폴더 이름만 확인(2026-11-24).
- 근거 표기
  - [공식] PhysioNet·mimic.mit.edu·Stanford AIMI·데이터셋 공식 사이트·arXiv 초록에서 이번에 직접 확인
  - [공식-요약] 공식 페이지가 검색 요약으로만 확인됨(원문 재확인 필요)
  - [기존] 02A `DATA_AVAILABILITY.md`, 01B `docs/INDEPENDENT_DATA_STRATEGY.md`, `DATA_INVENTORY_20261123.md`
  - [로컬] 파일명 확인
  - **확인 필요**: 공식 자료로 확인하지 못함
- 판정 기준(02A 병목): **판단 시점 이전에 작성·저장된 것이 시각으로 입증되는 ED 의사 초진 노트**(HPI·ROS·신체검사·잠정 진단)가 있는가.

## 1. 결론 요약
- **02A 병목 해결 후보: 공개 데이터 중에서는 확인되지 않음.**
  - 시각 있는 의사 노트: MIMIC-III NOTEEVENTS(Physician 범주, CHARTTIME·STORETIME) → **ICU 노트**이며 ED 초진 노트 아님.
  - ED 의사 초진 노트: ER-REASON → **연도만** 있어 시점 입증 불가.
  - 나머지(INSPECT·EHRSHOT·MC-MED)는 의사 노트가 없거나 파일에 포함되지 않음.
- 부분 해결(조건부): ER-REASON 을 '문서 종류 기반 순서 가정(ASSUMED)' 하위 분석으로만 사용. strict 시점 모드에서는 계속 TIME_UNCERTAIN.
- 완전 해결 경로: 시각 있는 ED 의사 노트를 가진 **기관 데이터(IRB·협력 기관)** — 공개 데이터셋 아님, 사용자 결정 사항.

## 2. 후보 비교표 A — 보유·접근·노트·시각

| 후보 | 확보 여부 [로컬] | 신청 필요 | 다운로드 가능 | 의사 초진 노트 | 작성·저장 시점 |
|---|---|---|---|---|---|
| MIMIC-III 1.4 (NOTEEVENTS) | **미보유**(파일명 `mimic-iii`·`noteevents` 없음) | 예. PhysioNet credentialed + CITI "Data or Specimens Only Research" + Credentialed DUA 1.5.0 [공식] | 승인 후 가능 [공식] | **아니오.** ICU 성인 입원 2001–2012, BIDMC [공식]. 공식 페이지에 ED 노트 언급 없음 [공식]. Physician 범주 = ICU 진행 노트(CareVue·MetaVision) [공식] | CHARTDATE(모든 노트, 시각 00:00), CHARTTIME(일부 결측), STORETIME("saved into the system") [공식]. Discharge Summary·ECG·Echo·Radiology 는 STORETIME 없음 [공식-요약, 원문 재확인 필요]. ED 등록·퇴실 시각은 admissions 에만 있음(v1.2 릴리스 노트) [공식] |
| MIMIC-III 노트 확장: MIMIC-III-Ext-Notes 1.0.0 | 미보유 | 예(credentialed, CITI, DUA 1.5.0) [공식] | 승인 후 | 아니오. **간호 노트 150건** [공식] | 확인 필요(notes.csv 열 구성 상세 미공개) |
| MIMIC-III 노트 확장: Phenotype Annotations 1.20.3 | 미보유 | 예(credentialed + MIMIC-III 접근 요건) [공식] | 승인 후 | 아니오(MIMIC-III 노트, 노트 종류 명시 없음) [공식] | MIMIC-III 결합 시 그쪽 시각 사용 |
| MIMIC-III 노트 확장: n2c2 2022 Track 3 (A&P 추론) | 미보유 | 예(n2c2 경유 + MIMIC DUA 동의) [공식-요약] | 확인 필요(포털 접근 불가, 아래 n2c2) | 아니오. ICU SOAP 진행 노트(MIMIC-III) [공식-요약, 2차 논문] | 확인 필요 |
| INSPECT (Stanford) | **미보유** | 예. 연구 DUA, 비상업 [공식] | 영상: AIMI. EHR: Redivis. AIMI 페이지는 "EHR 은 Redivis 에 업로드 예정, PHI 검토로 1차 공개" [공식] → **EHR 현재 공개 상태 확인 필요** | 아니오. 노트는 "radiology reports" 비정형 자료만 [공식] | OMOP 사건 시각 있음 [기존]. 날짜 이동·시각 해상도 확인 필요 |
| EHRSHOT (Stanford) | **미보유** | 예. Stanford 연구 이용 동의(비상업) [공식-요약] | 승인 후(Redivis) [공식-요약] | **아니오. 구조화 자료만, 임상 노트 미공개** [공식-요약, 논문] | 구조화 사건 시각(해상도 확인 필요) |
| MC-MED 1.0.1 | **보유** `mc-med/` [로컬]. 판본(1.0.0/1.0.1) 확인 필요 [기존] | 이미 충족(credentialed DUA 1.5.0) [공식] | 보유. SHA256SUMS 미보유 [기존] | **아니오.** 제공 파일: visits·orders·meds·pmh·labs·rads·numerics·waveform·분할표 [공식]. 소개문에 "free-text notes" 문구가 있으나 파일 목록에 의사 노트 표 없음 → 자유 텍스트는 주호소(CC)·영상 판독 [공식] | Arrival·Roomed 시각, rads Result_time [공식][기존]. 주호소 자체 시각 없음 |
| ER-REASON 1.1.0 (UCSF) | **보유** `er-reason-1.1.0/` [로컬] | 이미 보유. Contributor Review 라이선스 — **사용 연구마다 기여자 검토 필요** [공식] → 03A-R1·전문가 검증 용도가 기존 검토 범위에 포함되는지 확인 필요 | 보유 | **예.** ED Provider Note, H&P, Progress, Consult, Discharge Summary, Imaging, Echo [공식] | **연도만**(입원·퇴원·노트 날짜, 1970 = 결측 자리표시) [공식] → 시점 입증 불가 |
| MIMIC-IV-Ext-DiReCT 1.0.0 (참고) | 미보유 | 예. **Restricted** Health Data License 1.5.0(등록 사용자 + DUA) [공식] | 승인 후 | 아니오. 퇴원 요약 발췌(주호소·HPI·과거력·가족력·신체검사·주요 결과) 511건 [공식] | 사후 문서(퇴원 요약 발췌) |
| MIMIC-IV-Ext-CDM 1.1 (참고) | 미보유 | 예(credentialed, CITI, DUA) [공식] | 승인 후 | 아니오. HPI·신체검사는 **퇴원 요약에서 추출** [공식] | 검사는 입원 1일 전까지, 영상 24시간 전까지 포함 [공식]. HPI 시각 없음 |
| 기관 데이터(협력 병원, IRB) | 없음 | IRB·기관 DUA | 해당 없음 | 기관 EHR 에 따라 가능(확인 필요) | 기관 EHR 감사 로그 시각(확인 필요) |

## 3. 후보 비교표 B — 진단·라벨·조건·독립성·병목

| 후보 | 잠정 진단 | 최종 진단 참조 | 기존 만성질환 | 신규 질병 공존 사례 | 전문가 라벨 | 이용·재배포 조건 | 독립 검증 가능 | 02A 병목 해결 |
|---|---|---|---|---|---|---|---|---|
| MIMIC-III NOTEEVENTS | 명시 필드 없음. 진행 노트 Assessment 서술 가능(확인 필요) | 진단 코드(청구) — 검증 라벨 아님 | 진단 코드·노트 서술 | 가능성 있음, 수 확인 필요(ICU 대상) | 없음(원 자료) | 재배포 금지(DUA 3항 "will not share access") [공식], 결과 공개 시 코드 공개(9항) [공식] | **제한.** MIMIC-IV·Ext-PE 와 같은 BIDMC, 기간 일부 겹침 → 환자 중복 가능(연결 불가). 외부 검증 아님 | **아니오**(ICU, ED 초진 아님). 시각 있는 의사 노트 구조 시험용으로만 부분 |
| MIMIC-III-Ext-Notes | 없음 | 없음 | 없음 | 해당 없음 | 개념 탐지·방문 관련성·부정(yes/no/unsure), 개념당 임상의 ≥2인, 불일치 조정 [공식] | DUA 1.5.0 | 개념 추출 벤치마크로만 | 아니오 |
| Phenotype Annotations | 없음 | 없음 | **13개 표현형**(진행 암·진행 심질환·치매 등) [공식] | 해당 없음 | 노트당 2인(임상 연구자 + 레지던트), 중환자 전문의 자문 [공식]. 일치도 통계 미보고 [공식] | DUA 1.5.0 | 만성질환 추출 정확도 참고용 | 아니오 |
| n2c2 (전체) | 과제별 상이 | 과제별 상이 | 2018 Track 1(코호트 선정, 종단 기록)에 기준 라벨 [공식-요약] | 확인 필요 | 과제별 전문가 주석 | DBMI 포털 개인 DUA, 사용자별 개별 접근 [공식-요약]. 포털에 "temporarily unavailable" 문구 보고됨 — **현재 가용성 확인 필요**. 공식 사이트·포털이 이번 조회에서 403/인증서 오류 | 과제별 | **확인된 것 없음**(ED 초진 노트 + 시각 과제 확인 못 함) |
| n2c2 2022 Track 3 | Assessment 절 | 없음 | Assessment 서술 | 해당 없음 | Assessment↔Plan 관계 라벨(관계 범주 상세 확인 필요) [공식-요약] | n2c2 + MIMIC DUA [공식-요약] | 근거 귀속 주석 설계 참고 | 아니오 |
| INSPECT | 없음 | **PE 라벨 = 판독 impression 에 NLP 모델 적용**(수작업 아님) [기존] | OMOP condition_occurrence | COPD 동반 수 **근거 없음 — 추정 안 함** | 없음(학습용 수작업 일부만) [기존] | 비상업 연구, 연구 DUA [공식]. 링크 공유 금지 [기존]. Redivis 계산·내보내기 과금 확인 필요 | **예(기관 외부)** — 단 라벨 독립성 중간, MC-MED·EHRSHOT 와 같은 Stanford | **아니오**(노트 없음). 구조화 as-of PE 외부 검증용 |
| EHRSHOT | 없음 | 15개 예측 과제 라벨 [공식] | 구조화 진단 | 확인 필요 | 없음 | Stanford 연구 이용 동의, 비상업, 상업·판매 금지 [공식-요약] | 제한(Stanford, 과제가 PE 진단 아님) | 아니오 |
| MC-MED | 없음 [기존] | 방문 Dx 코드 — 검증 라벨 아님 [기존] | pmh(Noted_date) | TRAIN COPD 방문 2,238 [기존], PE 양성 수 미확인 | 없음 | DUA 1.5.0. **TRAIN 만**(VAL/TEST 금지 — 이번 사양 §23) | 라벨링 필요(01B §B) | 아니오 |
| ER-REASON | **sct 주석: 의사 감별진단 5개·근거 갱신(-2~+2)·순위**(194 사례) [공식] | **최종 ED 진단명**(주 ED 진단 있는 방문만 포함) [공식] | 노트 서술(H&P·과거력) | 확인 필요(COPD+PE 사례 수 미집계 — 본문 열람 필요, 이번 범위 아님) | **응급의학 전문의 2인 + 3인째 조정**(194), 레지던트·전문의 근거 서술 72건 [공식] | Contributor Review DUA — 연구별 기여자 검토 [공식]. "research use only, not for clinical decision-making" [공식] | 다른 기관(UCSF). 단 시점 입증 불가 | **부분**(노트·잠정 판단 있음, 시각 없음 → ASSUMED 순서만) |
| MIMIC-IV-Ext-DiReCT | 없음 | 퇴원 주진단 | 과거력 절 | 확인 필요 | **의사 9인 주석 + 선임 3인 검증**: 관찰 → 진단 귀속 entailment tree [공식]. 근거 부족 시 그럴듯한 관찰을 **추가**(원문 충실도 저하) [공식] | Restricted DUA | 같은 BIDMC | 아니오(사후 문서) — 단 **질병별 근거 귀속 라벨 설계 참고 가치 높음** |
| MIMIC-IV-Ext-CDM | 없음 | 4개 복부 질환(충수염·담낭염·게실염·췌장염) [공식] | 퇴원 요약 과거력 | 해당 질환 범위 밖 | 없음(진단 코드 기반 선정) | DUA 1.5.0 | 같은 BIDMC | 아니오(HPI 가 퇴원 요약에서 추출) |
| 기관 데이터 | 기관 EHR 에 따라 | 기관 판정 | 기관 EHR | 기관 규모에 따라 | 협력 의사 | IRB·기관 DUA | 예 | **유일한 완전 해결 경로**(확인 필요) |

## 4. 우선순위

| 순위 | 후보 | 용도 | 이유 | 선행 조건 |
|---|---|---|---|---|
| 1 | ER-REASON(보유) | ED 의사 초진 노트 기반 **ASSUMED 시점** 하위 분석, 전문가 검증 도구 시험(이미 있는 전문의 감별·근거 갱신 주석과 형식 대응) | 이미 보유, 유일하게 ED 의사 노트 + 의사 잠정 판단 주석 + 최종 ED 진단 보유 | 기여자 검토 범위 확인, 새 실험 승인·RG gate. strict 결과와 분리 보고. COPD+PE 사례 수는 본문 집계 승인 후 |
| 2 | INSPECT | 기관 외부 **구조화** as-of PE 검증(노트 병목과 무관) | 다른 기관, CTPA 연결 EHR | 사용자 본인 DUA, EHR 공개 상태·Redivis 과금 확인, 비상업 조건과 MedMap 성격 판단 |
| 3 | MIMIC-III NOTEEVENTS | 시각(CHARTTIME·STORETIME) 있는 **의사 노트**로 02A 시간 정책·추출기 구조 시험(ICU 단계) | 같은 PhysioNet 자격으로 신청 가능, 시각 열 공식 확인 | DUA 서명, 다운로드 승인. ED 초진 대체 아님 명시, BIDMC 중복 → 독립 평가 사용 금지 |
| 4 | MIMIC-IV-Ext-DiReCT / n2c2 2022 T3 / MIMIC-III-Ext-Notes / Phenotype | 라벨 스키마·판정 지침 **설계 참고**(근거 귀속, 부정·관련성, 만성질환 표현형) | 의사 주석 형식이 §21 추가 판정 항목과 대응 | 내용 열람은 DUA 후. 지금은 공식 설명만 참고 |
| 5 | MC-MED(보유) | 구조화 + 판독 Impression, TRAIN 만 | 노트 없음, 참조 라벨 없음 | 기존 01B §B 라벨링 계획 |
| 6 | EHRSHOT | 사용 보류 | 노트 없음, PE 과제 아님 | — |
| 별도 | 기관 데이터 | 병목 완전 해결 | 공개 자료로 해결 후보 없음 | IRB·협력 의사(사용자 결정) |

## 5. 사용자가 직접 해야 할 절차(자동 수행 금지 — 모두 본인 계정·본인 서명)
1. **ER-REASON 기여자 검토 범위 확인**
   - PhysioNet 의 기존 ER-REASON 접근 승인 시 제출한 연구 목적에 '03A-R1 구조 검증·전문가 검증 도구 시험'이 포함되는지 본인 계정에서 확인.
   - 포함 안 되면 기여자에게 새 연구 검토 요청(Contributor Review 라이선스 [공식]).
2. **MIMIC-III 1.4**
   - PhysioNet 로그인 → `physionet.org/content/mimiciii/1.4/` → Credentialed DUA 1.5.0 서명.
   - CITI "Data or Specimens Only Research" 수료증: MIMIC-IV 용 기존 수료가 그대로 인정되는지 확인 필요.
   - 다운로드는 PhysioNet 직접 다운로드만. BigQuery·클라우드 경로는 과금 가능성 → 과금 규칙 1-1 대상.
   - 다운로드 자체는 이번 승인 범위 밖("승인되지 않은 외부 데이터 다운로드" 금지) → 별도 승인 필요.
3. **INSPECT**
   - Stanford AIMI 등록 → 연구 DUA(비상업) 개인 서명 → Redivis 계정(EHR).
   - 확인할 것: EHR 현재 공개 여부, Redivis 계산·내보내기 과금, CITI 요구, 비상업 조건이 MedMap(제품화 가능성)과 맞는지.
4. **n2c2**
   - DBMI Data Portal(`portal.dbmi.hms.harvard.edu`) 개인 계정 → 과제별 DUA 개인 서명. 2022 Track 3 은 MIMIC DUA 동의도 필요 [공식-요약].
   - 현재 데이터 제공 여부 확인 필요(포털 '일시 중단' 문구 보고).
5. **EHRSHOT**: 보류 권고. 쓰게 되면 Redivis + Stanford 연구 이용 동의.
6. **MIMIC-IV-Ext-DiReCT / CDM / MIMIC-III-Ext-Notes / Phenotype**: 각각 PhysioNet 페이지에서 DUA 서명(DiReCT 는 Restricted 라이선스).
7. **공통 금지·주의**
   - PhysioNet 2025 공지: 자격 데이터를 API·온라인 서비스로 보내는 것은 제3자 접근 공유로 금지, 로컬 모델 권장 [공식-요약: physionet.org/news/post/llm-responsible-use/]. → 이번 사양 §23(외부 LLM 금지)과 일치.
   - DUA 3항 "I will not share access ... with anyone else" [공식] → **전문가 검증자에게 원문을 보여 주려면 검증자도 본인 자격·DUA 필요**(EXPERT_VALIDATION_PLAN.md §8).

## 6. 확인 필요 목록
- MIMIC-III NOTEEVENTS 전체 CATEGORY 목록·범주별 CHARTTIME/STORETIME 결측(공식 페이지는 Discharge Summary·ECG·Echo·Radiology 만 명시, 문서 간 불일치 보고).
- MIMIC-III 에 ED 의사 노트가 전혀 없는지(공식 페이지에 ED 노트 언급 없음 — 부재 명시도 없음).
- MIMIC-III 와 MIMIC-IV 환자 중복 범위.
- ER-REASON 노트 순서(같은 방문 내 노트 순서 필드 존재 여부), sct 주석의 'timestep' 정의, COPD+PE 사례 수.
- INSPECT EHR 공개 상태, 날짜 이동·시각 해상도, Redivis 과금.
- n2c2 현재 가용성, 2018 Track 1 기록 날짜 형식, 2022 Track 3 관계 범주.
- EHRSHOT 공식 이용 조건 원문(이번엔 검색 요약으로만 확인).
- MC-MED "free-text notes" 문구와 실제 파일(의사 노트 없음)의 차이 — README·data-descriptor 확인.
- 시각 있는 ED 의사 초진 노트를 가진 다른 공개 데이터 — 이번 검색에서 찾지 못함(부재 증명 아님).

## 출처
- MIMIC-III NOTEEVENTS: https://mimic.mit.edu/docs/iii/tables/noteevents
- MIMIC-III 1.4: https://physionet.org/content/mimiciii/1.4/ ; DUA https://physionet.org/content/mimiciii/view-dua/1.4/ ; 논문 https://pmc.ncbi.nlm.nih.gov/articles/PMC4878278/
- MIMIC-III-Ext-Notes: https://physionet.org/content/mimic-iii-ext-notes/1.0.0/
- Phenotype Annotations: https://www.physionet.org/content/phenotype-annotations-mimic/
- n2c2: https://n2c2.dbmi.hms.harvard.edu/ (이번 조회 403), https://portal.dbmi.hms.harvard.edu/projects/n2c2-nlp (인증서 오류), 2022 Track 3 개요 https://arxiv.org/abs/2303.08038 , https://pmc.ncbi.nlm.nih.gov/articles/PMC10197152
- INSPECT: https://som-shahlab.github.io/inspect-website/ ; https://aimi.stanford.edu/datasets/inspect-Multimodal-Dataset-for-Pulmonary-Embolism-Diagnosis-and-Prognosis
- EHRSHOT: https://arxiv.org/abs/2307.02028v3 ; https://github.com/som-shahlab/ehrshot-benchmark
- MC-MED: https://physionet.org/content/mc-med/ ; https://physionet.org/content/mc-med/1.0.0/
- ER-REASON: https://physionet.org/content/er-reason/1.1.0/
- MIMIC-IV-Ext-DiReCT: https://physionet.org/content/mimic-iv-ext-direct/
- MIMIC-IV-Ext-CDM: https://physionet.org/content/mimic-iv-ext-cdm/
- PhysioNet LLM 이용 공지: https://physionet.org/news/post/llm-responsible-use/
