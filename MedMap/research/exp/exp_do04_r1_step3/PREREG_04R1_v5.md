# EXP-DO-04-R1 v5 사전 등록(2026-11-27, 실데이터 결과 확인 전 고정) — 실데이터 미실행

- 실험 ID: EXP-DO-04-R1 (실행기 v5). RG 미등록(`.research-guardian/current` = EXP-DO-03A 유지). 승인 유형: USER_AUTHORIZED_AUTOMATED_VALIDATION(governance/POLICY_USER_AUTHORIZED_V1.md).
- 목적: 실제 COPD 코호트의 판단 시점 의료정보 가용성(원천 존재·미확인·추출·매핑·시점·메타데이터·규칙)과 실행 경로 의미 일치. **진단 정확도 평가 아님**, 참조 라벨 기반 성능·임계값·규칙 수정 없음.
- 데이터 버전: MIMIC-IV 3.1 hosp(d_labitems·labevents·admissions·diagnoses_icd), MIMIC-IV-ED 2.2(edstays·triage·vitalsign). 코호트·T1 산정(01A 로더 그대로, 추론 입력 아님): MIMIC-IV-Ext-PE 1.0.0 DEV(subject_id·note_id·Type_of_PE — 코호트 구분), MIMIC-IV-Note 2.2 radiology(note_id·charttime·storetime 만). v5 추출기·그래프 입력에는 note·판독문·Type_of_PE 를 넣지 않는다. (2026-11-28: Note 2.2 시각 사용이 등록에서 빠져 있던 것을 정정 — 결과 확인 전)
- DEV 코호트: 01A run_dev_pilot.real_cases(DEV 해시 규칙, 이전 COPD 엄격, 환자당 1방문) → 03A-R1 cohort.to_struct(T1 < 참조 가용 시각만). 01A 보고 집계와 불일치 → 중단.
- 판단 시점(코드 확인): T0 = min(ED 도착 + 60분, T1) (`run_dev_pilot.py:42`, `structural.py:78`). T1 = 첫 CTPA 판독 charttime(24시간 창) − 1초 (`run_dev_pilot.py:43,129`). 04 계획서의 도착 시점 표기는 쓰지 않음.
- 시간 정책: R2(가용·작성·정정·철회 시각, 시각 없음 = 미확인).
- 입력: 01A 사례 + 추출기 v3 병합(merge_v3: 01A 보존, 같은 사건 중복 제거, 같은 주호소 문장의 문맥 재해석만 대체·감사 기록).
- 가설: H0(실제 기록 COPD 진단) 주 분석. H1(연구자 부여) = 재현·민감도. H2(판단 시점 이전 실제 의사 COPD 악화 가설) = 구조화 원천 없음 → NOT_AVAILABLE(원문 확인 전).
- 비교군: B0(03A-R1) · B1(기존 지식) · B2(확장 지식·질병별 독립) · B3(확장·전체 그래프) · B4(B6s-v2) · B5(PERF-B4 증분 + 선택 v2) · FLAT(같은 지식 단일 엔진). 조합 F0(추출기 01a↔v3) F1(매핑 4종) F2(B0↔B1) F3(B1↔B3) F5(B2↔B3↔FLAT) F6(B3↔B4) F7(B3↔B5) F9(H0↔H1). 요인 하나씩.
- 평가 기준: 가용성 상태 9종 + 추가 사유(availability_v3), L0~L5e, 차이 유형 TYPE1~7, B4·B5 대 B3 의미 일치, 전체 기준선 복귀 수. 시간·메모리는 보조 지표.
- 중단: B4·B5 대 B3 중요 불일치(C·D·E·F), 환자 혼입(MergeError·PatientMixError), 참조 누수, 코호트 불일치, 방문 대응 실패, RAM 90%(ram_guard).
- 공개 제한: 판정 라벨만. 수치는 셀 ≥ 10 + 이전 공개물과의 차분 역산 점검 통과 시. 표준 출력 = SEALED_WRITTEN / REFUSED:<코드> / FAILED:<예외 종류>. 봉인 결과·오류 전문은 에이전트가 읽지 않는다.
- 실행 환경: 사용자 본인 터미널(Claude Code 등 에이전트 세션 밖 — 관문 C12), `~/ai_env/bin/python -I run_04r1_v5.py --real <RUN_ID> --i-have-approval`, ram_guard 동반.
- 사전 등록 이후 추출기 수정이 필요하면 별도 실행 ID·변경 기록, 이 사전 등록 결과는 보존.
