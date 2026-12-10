# PREREG_B07B — pyAKI 공개 자료 직접 비교 사전 등록 (2026-11-30, 정답 열람 전 작성)

작성 시점 상태: 정답 열(human·machine·vote·comment)은 확보 프로그램이 분리했고, 에이전트는 열 이름·행 수·체류 수만 봄(값 미열람). 입력 열은 형식 점검만(결측 비율·앞값 채움·체중 상수·rrt 값 종류).

## 1. 질문
같은 시간 단위 입력(크레아티닌·소변량·체중·신대체요법)에서 A 독립 KDIGO · B 공식 pyAKI · C 기존 MedMap · D 결함 수정 MedMap 의 AKI 기준별·전체 병기가 의사 최초 판정(R1)·조정 판정(R2)과 얼마나 일치하는가.

## 2. 자료
- pyAKI 공개 자료 public_data.xlsx (datastore.uni-muenster.de/records/4wp8d-tzy85, ODbL 1.0, md5 a3a957b4…): MIMIC-IV Demo ICU 체류 15개, 시간 단위 2,666행.
- 독립성 분류(§7 사전 판단): **전체 OVERLAP_OR_UNKNOWN** — MIMIC Demo 환자 100명은 이전 MedMap 개발(lab-gap 파일럿, patient_split.json)에 쓰였다. 따라서 이 평가는 '독립 외부 시험'이 아니라 '개발 노출 자료에서의 재현·일치도'(최종표 4번)로만 보고한다.

## 3. 분리·동결
- 확보(acquire_b07b) → 추론(infer_b07b, 정답 폴더 감사 훅 차단) → 채점(score_b07b, FREEZE.json 해시 검증 후에만 정답 읽음).
- 동결 대상: BASE-07B 코드 전부 + 사용 엔진 폴더(base02~07a) *.py·knowledge yaml + 입력 파일 + 예측 파일.
- 결과를 본 뒤 코드·정의를 바꾸면 이 자료는 사후 분석으로만 표시한다(같은 RUN 재사용 금지).

## 4. 조작적 정의(고정)
- 시각: hour_index(체류 첫 행 기준). 결과 가용 시각 정보 없음 → 채취 = 가용(참조 판정과 같은 표 조건). 실시간 가용 평가 NOT_EVALUABLE.
- 크레아티닌 측정 = 값이 바뀐 시점(첫 행 포함). 같은 값 반복 측정 구분 불가(한계).
- 소변량: 시간 h 의 값 = 구간 [h−1, h]. 결측 시간 대체 없음.
- 신대체요법: rrt_status=1 → 있음, 0·결측 → 없음(원 자료 설명).
- A: kdigo_icu_ref_b07b.py 머리말 정의(현재 시점 기준 — h 에서 끝나는 창).
- C·D: MedMap K_B06(runner_b06) — 평가 창 7일, 병기 = stage_at_least. 기준 대응: medmap_icu_b07b.criterion_stages.
  MedMap 'OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN'·'INSUFFICIENT_DATA' → 전체 병기 판정 불가(None).
- D: BASE-07B 수정(CKD 보고 층·보고 eGFR 분류·원인 분류)은 AKI 경로를 바꾸지 않음 → D 의 AKI 출력 = C 코드 경로. 같음을 확인해 보고(차이가 있으면 결함).
- B1 = 자료의 machine_* 열(2024 발표 당시 pyAKI). B2 = 공식 pyAKI 커밋 7b82978 기본 설정 재실행(전용 가상환경, pandas 2.3.3).

## 5. 참조 정답
- R1(의사 최초): human_* 열.
- R2(조정): *_vote 가 있으면 vote, 없으면 human == machine 일 때 human, human ≠ machine 이고 vote 없음 → UNRESOLVED(R2 분모에서 제외, 개수 보고).
- 주의(F 항목): R2 는 알고리즘(pyAKI) 결과를 본 뒤 정해진 판정이 섞임 → B 에 유리할 수 있음. pyAKI 저장소 tests/data/validation_data.csv(2,666행, 병기 열 포함)는 공식 코드가 이 병기와 맞도록 시험됐을 가능성 → B 는 정답 독립 비교 대상이 아님(일치 여부만 채점 단계에서 확인).
- 기준: abs(절대 크레아티닌)·rel(상대)·uo(소변량)·rrt(신대체요법)·stage(전체).

## 6. 지표(고정)
- 시간 단위(군집 = 체류): 양쪽 판정된 행에서 AKI(병기 ≥1) 민감도·특이도·PPV·NPV·F1, 병기 정확 일치율, 이차 가중 카파, 0~3 혼동행렬. 판단 보류율 = 참조 판정 있는 행 중 시스템 None 비율.
  95% 신뢰구간 = 체류 단위 군집 붓스트랩 2,000회(seed 20261130). 체류 15개 → 불안정 추정으로 명시.
- 체류 단위: 체류 최대 병기(시스템 None 시간 무시, 모두 None 이면 None) — AKI 탐지·병기 일치. 최초 AKI 시점 차이 = 시스템 최초 병기 ≥1 시각 − 참조 최초 시각(둘 다 탐지한 체류).
- 소변량 추가 기여: 참조에서 uo 만 ≥1 이고 abs·rel·rrt 모두 0 인 시간·체류 수, 시스템별 같은 수.
- 환자별 오류: 체류×기준별 불일치 시간 수.
- 검토 시험(R): 탐지(C)와 판정 불일치 행 수(0 이어야 함), hypothesis_leaks 합(0 이어야 함), safety_items 분포.
- 비교 쌍: A·B1·B2·C·D 각각 vs R1, vs R2. 시스템 간 순위·우월성 검정 없음(n=15).

## 7. 누출 감사(채점 전 실행)
환자 중복(Demo icustays 로 stay→subject, lab-gap 분할표·RENAL07 보류 해시 대조), 증례 중복 N/A(단일 자료), 미래 정보(입력 h 이하만 — 어댑터 시험), 정답 열·ID·파일명, 가설 독립, 정답 파일 접근 차단, 해시 동결, 분모 완전성, 전처리 통계(상수만).

## 변경 1 (2026-11-30, 정답 열람 전 — 중복 감사 결과 반영)
- audit_overlap_b07b: 체류 15 → Demo 환자 15명 전부 대응, 15명 전원 lab-gap 파일럿(개발) 사용 → 환자 중복 FAIL, 독립성 OVERLAP_OR_UNKNOWN 확정.
- 15명 중 3명이 RENAL07 보류 해시(BASE-07 독립 평가용 보류 집합)에 속함. 이 3명의 AKI 정답을 채점하면 보류 집합이 추가 노출되므로
  **채점에서 제외**한다(추론은 공개 입력만으로 실행하되 채점 프로그램이 정답을 읽기 전에 키를 제외). 주 분석 = 나머지 12체류.
  보류 집합 쪽 조치 권고: 이 3명은 Demo 공개·lab-gap 사용으로 이미 검사값이 노출됐으므로 RENAL07 독립 평가에서 제외 표시 필요(사용자 결정).
