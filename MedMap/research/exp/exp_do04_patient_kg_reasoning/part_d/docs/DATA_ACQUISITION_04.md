# EXP-DO-04 PART D3 — 실제 데이터·지식 확보 전략 (2026-11-25)

- 작성: 담당 D. 환자 데이터 열람·다운로드·DUA 동의 없음. 로컬은 **폴더·파일 이름만** `ls` 로 확인(2026-11-25).
- 재사용: 03A-R1 `research_d/DATA_CANDIDATES.md`(이하 DC), 02A `DATA_AVAILABILITY.md`(이하 DA). 이 두 문서의 [공식] 확인 결과를 다시 조사하지 않고 인용한다. 이번에 새로 확인한 것은 [신규] 로 표시.
- 원칙: **한 데이터셋으로 모든 질문을 해결할 수 있다고 가정하지 않는다.** 목적별로 역할을 나눈다.

## 0. 검증 목적(과제 정의)

| 코드 | 목적 | 핵심 요구 |
|---|---|---|
| A | 임상 문장 추출 검증 | 사람 주석이 있는 임상 문장(개념·부정·시점) |
| B | 환자별 그래프 검증 | 환자 단위 구조화 사건 + 사건별 시각(관측·결과 가용) |
| C | 다중질병 판단 검증 | 여러 질병이 공존하는 환자 + 신뢰할 만한 진단 참조 |
| D | 지침 충돌 검증 | 실제 충돌 지식이 적용되는 환자 상태(예: T2D+CKD, eGFR 추이, 약물 처방 시각) |
| E | 경고 적절성 검증 | 판단 시점 이전 근거(ED 초진 기록) + 정확한 정보 가용 시점 + 전문가 판정 |

## 1. 데이터셋 표 — 공식 설명·접근 조건·시점 정확도·로컬 상태

| 데이터셋 | 접근·라이선스 | 포함 변수(목적 관련) | 정보 가용 시점 정확도 | 로컬 확보(이름만) | 근거 |
|---|---|---|---|---|---|
| MIMIC-IV 3.1 (hosp/icu) | PhysioNet credentialed + CITI + DUA 1.5.0 | labevents(eGFR 계산용 크레아티닌 등), prescriptions·emar·poe(처방·투약), diagnoses_icd(퇴원 후 코딩) | labevents charttime·storetime, poe ordertime, emar charttime — 분 단위. 진단 코드는 **사후** | `Downloads/mimic_raw/mimiciv_3.1` + SHA256SUMS **있음** | DA §1, [신규 ls] |
| MIMIC-IV-Note 2.2 | 같은 DUA | discharge(퇴원 요약), radiology(판독문) | storetime = "usually when the note was completed and signed"; 퇴원 요약은 같은 입원에 **사후 문서** | `mimic_raw/mimic-iv-note_2.2` **있음** | DA §1 |
| MIMIC-IV-ED 2.2 | 같은 DUA | edstays(intime/outtime), triage(주호소·활력·acuity), vitalsign, medrecon, pyxis, diagnosis | triage **시각 열 없음**(도착 시각 가정만), vitalsign·pyxis charttime 있음, diagnosis 사후 | `Downloads/mimic-iv-ed-2.2.zip` **있음** | DA §1 |
| MIMIC-IV-Ext-PE 1.0.0 | 같은 DUA | CTPA 판독문 + 의사 2인 PE 라벨 | 자체 시각 사용 불가(두 자리 연도) | `Downloads/MIMIC-IV-Ext-PE.csv` **있음**(TEST 봉인) | DA §1 |
| MIMIC-IV-Ext-DiReCT / CDM | DiReCT: Restricted DUA, CDM: credentialed DUA | 퇴원 요약 발췌 + 의사 근거 귀속 트리(DiReCT), 복부 4질환(CDM) | 사후 문서 | 미보유 | DC §2 |
| MIMIC-III 1.4 (NOTEEVENTS) | credentialed + CITI + DUA 1.5.0 | ICU 의사·간호 노트 | CHARTTIME(일부 결측)·STORETIME. ED 초진 노트 아님 | 미보유(이름 없음) | DC §2 |
| MIMIC-III-Ext 계열(Ext-Notes, Phenotype Annotations, n2c2 2022 T3) | credentialed DUA | 간호 노트 150건 개념 주석 / 13 표현형 / Assessment-Plan 관계 | MIMIC-III 시각 | 미보유 | DC §2–3 |
| MC-MED 1.0.x | credentialed DUA 1.5.0, **TRAIN 만 사용**(VAL/TEST 금지) | visits(주호소, Arrival/Roomed 시각), labs·meds·orders(Result/Order time), pmh(Noted_date), rads(Impression, Result_time) | 결과 시각 있음, 의사 노트 없음 | `Downloads/mc-med` **있음** | DA §1, DC §2 |
| ER-REASON 1.1.0 | Contributor Review DUA(연구마다 기여자 검토), 연구용·임상 결정 사용 금지 | ED Provider Note·H&P·Progress 등 본문, 최종 ED 진단, 응급의학 전문의 감별 주석(194 사례) | **연도만** → 시점 입증 불가 | `Downloads/er-reason-1.1.0` **있음** | DC §2, DA §1 |
| INSPECT (Stanford) | 연구 DUA, 비상업. EHR 은 Redivis(공개 상태·과금 확인 필요) | CTPA 영상·판독문 impression, OMOP EHR | OMOP 사건 시각(날짜 이동·해상도 확인 필요) | 미보유 | DC §2 |
| EHRSHOT (Stanford) | Stanford 연구 이용 동의, 비상업 | 구조화 EHR, 15 예측 과제, 노트 없음 | 구조화 사건 시각(해상도 확인 필요) | 미보유 | DC §2 [공식-요약] |
| n2c2/i2b2 2010 | DBMI 포털 개인 DUA(현재 가용성 확인 필요) | 개념 추출·assertion(부정 등)·관계 주석 | 시점 없음(문서 단위) | 미보유 | [신규] Uzuner Ö 등 JAMIA 2011. doi:10.1136/amiajnl-2011-000203 (ABSTRACT) |
| n2c2/i2b2 2012 | 같음 | 퇴원 요약의 사건·시간 표현·**시간 관계(TLINK)** 주석 | 문서 내 상대 시간 | 미보유 | [신규] Sun W, Rumshisky A, Uzuner Ö. JAMIA 2013. doi:10.1136/amiajnl-2013-001628 (ABSTRACT) |
| n2c2 2018 Track 1 | 같음 | 288명 종단 기록, 임상시험 선정 기준 13개 충족 여부(시간 추론 포함) | 기록 날짜(형식 확인 필요) | 미보유 | [신규] Stubbs A 등 JAMIA 2019. doi:10.1093/jamia/ocz163 (ABSTRACT) |
| n2c2 2018 Track 2 | 같음 | 퇴원 요약의 약물·ADE 개념·관계 | 없음 | 미보유 | [신규] Henry S 등 JAMIA 2020. doi:10.1093/jamia/ocz166 (ABSTRACT) |
| 기관 데이터 | IRB·기관 DUA | 기관 EHR | 감사 로그 시각(기관에 따라) | 없음 | `INSTITUTION_DATA_SPEC.md` |

- 로컬 확인 범위: `~/medmap/data`(공개 용어 자료: umls·snomed·hpo 등, 환자 데이터 폴더 없음), `<WINDOWS_HOME>/Downloads`(위 표의 이름). `~/medmap_restricted`·`~/medmap_external_data` 는 **이번 세션에서 목록 조회가 거부됨 → 확인 안 함**.
- 보유 여부 ≠ 사용 승인. 이번 EXP-DO-04 범위는 합성·공개 비환자 자료뿐(INTERFACES.md). 아래 역할은 **향후 별도 승인·RG gate 를 전제로 한 계획**이다.

## 2. 목적별 역할 배정

| 목적 | 1순위 | 2순위 | 쓰지 않음(이유) | 남는 공백 |
|---|---|---|---|---|
| A 문장 추출 | n2c2 2010(개념·부정)·2012(시간 관계) — 사람 주석 기준 | MIMIC-III-Ext-Notes(개념·관련성·부정, 임상의 ≥2인) | MIMIC-IV-Note(주석 없음 → 자체 주석 필요) | ED 초진 노트 주석 자료 없음 |
| B 환자별 그래프 | MIMIC-IV 3.1 hosp + ED(분 단위 사건 시각, 같은 환자 키) | MC-MED TRAIN(결과 시각) | ER-REASON(연도만) | 진단 코드가 사후라 그래프의 '진단 노드' 시각 없음 |
| C 다중질병 판단 | MIMIC-IV-Ext-PE DEV(의사 PE 라벨) + MIMIC-IV 공존 진단 코드(참조 아님, 층화용) | ER-REASON(전문의 감별 주석, 시점 ASSUMED) | EHRSHOT(PE 과제 없음) | 공존 질병 전부에 대한 의사 참조 라벨 없음 |
| D 지침 충돌(T2D+CKD) | MIMIC-IV 3.1: labevents(크레아티닌 → eGFR 계산은 공식·인종 계수 등 **별도 결정 필요**) + prescriptions/emar(metformin·SGLT2i·ACEi/ARB 처방 시각) | MC-MED TRAIN(labs·meds) — ED 체류 단위라 장기 추이 약함 | 노트 자료(충돌 검증엔 구조화가 핵심) | 처방 '이유'·의사 판단 기록 없음 → 충돌 해결 정답 없음. 전문가 판정 필요 |
| E 경고 적절성 | **공개 자료 중 적합한 것 없음**(DC §1 결론 유지) | ER-REASON(ASSUMED 순서 하위 분석만) | MIMIC-IV-Note(사후), MC-MED(의사 노트 없음) | 시각 있는 ED 초진 기록 → **기관 데이터 필요**(`INSTITUTION_DATA_SPEC.md`) |

## 3. 목적 D(지침 충돌)용 추가 메모

- 시험할 환자 상태(모듈 `part_d/knowledge/t2d_ckd_pharmacotherapy.yaml`): eGFR 30–44 에서 metformin 미복용(실제 원문 충돌 구간), eGFR<30 에서 metformin 처방 지속(강제 제약 위반 탐지), SGLT2i 복용 중 eGFR<20, ACEi+ARB 동시 처방.
- 이 상태의 **존재 빈도는 데이터를 열어야 알 수 있음 → 확인 필요**. 지금 추정하지 않는다.
- 위반 탐지 = 오류라는 뜻이 아님(처방 이유·시점 불명). 결과 보고는 '제약 위반 후보 수'까지만, 적절성은 전문가 판정(EXPERT_VALIDATION_04.md Q4–Q6).

## 4. 사용자가 직접 해야 할 절차(자동 수행 금지)

1. MIMIC-IV·Note·ED 를 EXP-DO-04 목적 B·D 에 쓰려면: 새 실험 승인 + RG plan/gate. 기존 DUA 범위 안이지만 **연구 목적 변경 기록**을 남긴다.
2. n2c2: DBMI 포털 개인 계정·과제별 DUA(현재 가용성 확인 필요 — DC §5-4).
3. ER-REASON: 기여자 검토 범위 확인(DC §5-1).
4. 기관 데이터: IRB·협력 기관(INSTITUTION_DATA_SPEC.md).
5. 클라우드 경로(BigQuery·Redivis)는 과금 가능 → 사용자 규칙 1-1 대상.

## 5. 미확인 목록

- MIMIC-IV 3.1 에 eGFR 값 자체가 labevents 항목으로 있는지(계산 필요 여부) — 데이터 열람 필요.
- n2c2 2010/2012/2018 데이터 원천 기관·현재 배포 상태·라이선스 원문(포털 403 이력).
- INSPECT EHR 공개 상태, EHRSHOT 이용 조건 원문.
- `~/medmap_restricted`, `~/medmap_external_data` 보유 목록.
- 시각 있는 ED 의사 초진 노트를 가진 다른 공개 데이터(검색에서 찾지 못함 — 부재 증명 아님).
