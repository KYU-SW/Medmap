# BASE-07A 사전 등록 — 실제 환자 신기능 기준 적용 평가·기존 알고리즘 직접 비교(결과 보기 전 고정, 2026-11-30)

결과 확인 뒤 정의를 바꾸면 '변경' 절에 사유·시각을 적고 새 RUN 으로만 실행한다. 이 문서의 SHA256 은 관문 동결 파일(governance/FROZEN_B07A.json)과 승인 파일에 기록된다.

## 1. 질문(주 분석)

Q1 실제 적용 가능 환자 수 · Q2 기준별 적용 가능 수(가용성 v3) · Q3 MedMap(K_B06) 판정과 독립 단순 KDIGO 구현의 환자별 일치(규칙 구현 일치도) · Q4 기존 논문 기준선(Ehmann 3종·NHS 변형·Chen 부분·mimic 변형)과 독립 KDIGO 의 차이와 원인 · Q5 BASE-05 검토·BASE-06 선택이 실제 입력에서 오류 없이 동작하는지(동작 지표).
**진단 정확도(B 영역) 정답 없음 → NOT_EVALUABLE.** 청구 진단 코드(N17·584)는 탐색적 '코드 일치도'로만 보고(정답 아님).

## 2. 자료·코호트

- 원천(프로젝트 기록 허용 범위 안): MIMIC-IV-ED 2.2 edstays · MIMIC-IV 3.1 hosp patients·admissions·diagnoses_icd·labevents(카탈로그 itemid 만)·d_labitems · MIMIC-IV-Ext-PE 1.0.0 subject_id 열(제외 판정만).
- 모집단: edstays 의 환자별 첫 ED 방문(intime 최소, 같은 시각이면 stay_id 최소 — 환자 단위 중복 제거). 성인 = 도착 시 나이(anchor_age + 도착 연도 − anchor_year) ≥ 18.
- 제외(분석 전, 개수만 셈 — 단 Ext-PE TEST 는 세지 않음): ① Ext-PE 대상자 중 DEV 아님(run_dev_pilot.is_dev 거짓 = TEST — subject_id 열만 읽고 즉시 제외 집합에만 넣음, 다른 열·라벨 읽지 않음, 개수 공개 안 함) ② 신기능 독립 평가용 보류 집합: sha256("RENAL07|"+subject_id) 첫 16진 문자 ∈ {c,d,e,f}(≈25%) — 이번에 읽지도 세지도 않음(봉인·미래 독립 평가용).
- 분석 대상 = 개발 코호트(DEV-RENAL): 위 제외 후 성인 첫 ED 방문.
- 판단 시점 T = 도착 + 24시간. 퇴실(ED outtime)·입원 종료가 T 보다 이르면 T 는 그대로 두되 '퇴실 후 정보 없음' 층으로 따로 보고(DEPARTED_BEFORE_T). 결과 가용 = storetime ≤ T(채취 ≤ T 이고 저장 > T = '결과 대기' 층).
- 사후 틀(RETRO72, 보조): min(같은 입원(없으면 ED 체류) 종료, 도착+72시간) — 가용성 v3 에만 쓰고 주 분석 판단에는 쓰지 않음(검사 행 저장 범위 = 도착+72시간까지).
- 크레아티닌 참조 기간: 도착 전 730일 ~ T. 그 밖 검사(전해질·BUN·딥스틱·혈액가스·Hb 등): 도착 전 7일 ~ T. UACR·eGFR 보고값: 도착 전 730일 ~ T.
- 투석: 도착 이전 입원 진단 코드(KRT_CODES) 있는 환자 = 층으로 보고(제외 안 함). ICU 투석 시각(procedureevents)은 로컬 없음 → BASE-07B.

## 3. 표본(엔진 실행 비용 — 결과 보기 전 고정)

- 기준선 A~E'(독립 구현): DEV-RENAL 전원.
- F(MedMap 질병 규칙 K_B06)·G(BASE-05 검토): DEV-RENAL 중 도착~T 크레아티닌 ≥1 인 환자에서 sha256("B07A-F|"+subject_id) 오름차순 앞 2,000명.
- H(BASE-06 추가 정보 선택, 조건부 판단 변화 포함): 같은 F 표본의 앞 150명.
- 구현: 해시 순 앞 8,000명의 원 검사 행을 보존하고, 그중 크레아티닌(도착~T 가용)이 있는 환자를 해시 순으로 2,000명까지 F 표본으로 쓴다(부족하면 있는 만큼 — 실제 수 보고).
- 연구용 가설(G·H): 모든 표본 환자에 '연구용 가설: 급성 신손상'·'연구용 가설: 만성 신장병'을 T−1분에 부여(실제 의사 진단 아님 — 출력에 RESEARCH_ASSIGNED 표시).

## 4. 알고리즘(정의는 baselines_b07a.py 머리말 — 결과 보기 전 고정)

A 독립 단순 KDIGO(공통 입력, B03-OPDEF 와 같은 조작적 정의) · B Ehmann 2023 기저치 3종(원 연구 선정: ED 중 SCr + 이전 180일 ≥1 — 원 선정 부분집합과 전체 둘 다 보고) · C NHS 가이드 수치 + Ehmann 기술 기저치 변형(원 사양 미확인 — 재현 아님) · D Chen 2025 본문 정의(D1 정상 가정 / D2 보류, 원 선정 >20세·SCr >1.3 부분집합 함께) · E' mimic-code 크레아티닌 논리 ED 적용 변형(재현 아님 — 원 코드 ICU 단위) · F MedMap K_B06 · G BASE-05 검토 · H BASE-06 선택(B 단순 목록 / C 지침 등급 / D 조건부 판단 변화).
비교 조건: (1) 공통 입력 — 같은 가용 크레아티닌(storetime ≤ T, mg/dL 환산), 같은 T. (2) 원래 구현 — 각 기준선 고유 규칙(mimic 변형 = storetime 미사용·같은 시각 평균·50912 만).

## 5. 지표(주 분석)

- 가용성 v3(avail_core_b05.subject_stages_v3): AKI 48h·7일 기저치·크레아티닌 병기, CKD 만성성 자료·G(안정 상태 확인)·A·G+A, 보고 eGFR 기록/수치 해석/하한만/단위 없음, 전해질 ANY/ALL4 — ED24·RETRO.
- 일치: 기준선 X 대 A 의 환자별 상태 교차표(MET·NOT_MET·UNDETERMINED), 판정 가능(둘 다 MET/NOT_MET) 환자에서 일치율·'KDIGO 일치 민감도·특이도'(A 를 참조로 한 일치 지표, 진단 정확도 아님), 판단 보류율, 적용 가능 비율. 95% 신뢰구간 = 환자 단위 Wilson. 기준선 간 MET 비율 차 = 같은 환자 짝지은 붓스트랩(1,000회, seed 20261130) 95% 구간.
- F 대 A(표본): AKI 3범주·병기(둘 다 MET), CKD 4범주(MET·ABNORMAL_UNPROVEN·NOT_MET·UNDETERMINED)·G·A. MedMap 표기 대응: CRITERIA_MET→MET, OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN·CRITERIA_NOT_MET_IN_OBSERVED_DATA→NOT_MET, INSUFFICIENT_DATA→UNDETERMINED / CHRONICITY_CRITERIA_MET→MET, ABNORMAL_MARKER_CHRONICITY_UNPROVEN→ABNORMAL_UNPROVEN, CRITERIA_NOT_MET_IN_OBSERVED_DATA→NOT_MET, INSUFFICIENT_DATA…→UNDETERMINED.
- 불일치 원인(첫 해당 원인 하나, 순서 고정): 결과 대기(채취 ≤T·저장 >T) · μmol/L 환산 · 단위 불명·해석 불가 값 · 같은 시각 충돌 · 7일보다 오래된 기저치만 · 기저치 선택 방식 차이(기준선별) · 지표 측정 선택 차이 · 시간 기준 차이(storetime 미사용) · eGFR 계산 불가(나이 비식별·성별) · 보고 eGFR 사용 · 엔진 예외 · 설명 안 됨(구현 결함 의심 — 로컬 점검).
- G 동작: 예외 수, 가설 누출 수(0 이어야), 소견 범주 분포, 원본 ID 정확 연결률(검토 출력의 사건 ID 가 기록에 정확히 있는 비율), 감별 후보 수, 안전성 항목 수.
- H 동작: 방식 B·C·D 별 항목 수, 이미 확보 정보 재요청 수(유효 결과·반복 불필요 항목이 목록에 있음), 대기 검사 재권고 수, 반복 필요 유지 수, 안전성 규칙 위반(복용 기록 없는 메트포르민 결론 표시) 수. 후향 순차 공개: T2 = min(도착+72h, 입원·ED 종료)에 다시 판정 — 후보 전체(핵심·안전성 표시 여부 구분) 중 실제로 (T, T2] 에 결과가 생긴 항목(크레아티닌·UACR·칼륨만 판정 가능, 기록·문진 항목은 평가 불가), 판정 변화 비율(최적 검사 선택 능력 아님).
- 탐색: index 입원 진단 코드(ICD-10 N17*, ICD-9 584*) 와의 일치(정답 아님, 사후 청구 정보).

## 6. 공개

봉인 폴더 `~/medmap_base07a_sealed/<RUN>/`(권한 700)에 환자 단위 결과·집계. 공개는 집계 개수만, 1~9 가림 + 같은 묶음 보완 가림(public_08 재사용) + 비율은 분자·분모·차가 모두 ≥10 일 때만 + 이전 공개본(BASE-03·04 release)과 역산 점검. 원인 분석 사례는 봉인 안에서만.

## 7. 금지

Ext-PE TEST 열·라벨·개수, 보류 집합(RENAL07 c–f), 기존 봉인 평가 자료, PE 라벨, 약물·판독문 본문·ICU 모듈, 외부 전송, 환자 단위 공개, 결과 본 뒤 정의 변경.

## 변경

### 변경 1(2026-11-30 18:0x, RUN_B07A_01 공개 집계 열람 뒤 — 지표 정의는 바꾸지 않음)
- 사유 1(구현 결함 D10): RUN_01 MedMap 표본에서 엔진 예외(ContractError)로 검토된 환자가 표본보다 크게 적음(공개 집계: 검토 846/2000). 합성 재현 — 요 비중 단위가 공백 문자열(MIMIC valueuom " ")이면 통합 근거 계약이 '단위 없는 숫자'로 환자 전체를 중단. 수정: 공백 단위 = 단위 없음(UNIT_UNKNOWN, 해당 값만 해석 불가). 판정 규칙·지표 변경 없음.
- 사유 2(공개 가림 설계): 보완 가림이 무관한 표끼리 섞여 연쇄(가린 칸 '<10' 이 실제 10 이상인 칸 포함), 표 사이 합계 관계로 역산 가능성. 수정: 표 단위 보완 가림 + 표 사이 합계 관계 보호 + 비율은 공개된 칸만으로 + 교차표와 겹치는 상태 합계·Ehmann 원 선정 표 비공개 + 가용성 v3 '전체−YES' 1~9 이면 가림.
- RUN_01 공개본은 로컬 보존(outputs/archive_local_RUN01, 외부 공유·ZIP 제외), 새 RUN_B07A_02 로 전체 재실행. 주 분석·표본·알고리즘·지표 정의 동일.
