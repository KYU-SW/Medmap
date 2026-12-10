# 의료진 판단 검증 코어 v0.2 — 결함 수정 · 진단 기준 논리 평가 · 최소 결손 집합 · 가상 응답 재평가 (2026-12-06)

v0.1(`exp/verify_core_20261206`, 보존·수정 없음)을 복사해 `exp/verify_core_v02_20261206` 에서 수정. 기존 BASE-10B·추출기·엔진·DB 원본 수정 없음(vcore 내부 어댑터). 봉인 자료 미사용.
모든 시험은 **합성 사례 또는 시간 정보 없는 공개 자료** — 임상 검증 아님. 시험은 구현한 세션의 자체 검증이다.
숫자 출처: `outputs/TEST_V02.md`(48건) · `outputs/TEST_RESULTS.md`(기존 17건) · `outputs/test_mds.json` · `outputs/consistency_summary.json` · `docs/REGRESSION_TABLE_v02.md` · `outputs/regress_compare_regress_v02b.json` · `docs/BEFORE_AFTER.md`.

## 1. 기존 검증 코어 수정 (수정 전후 같은 입력 비교 = `docs/BEFORE_AFTER.md`)

| 결함 | 실제 원인 | 수정 파일·함수 | 전 → 후 |
|---|---|---|---|
| 1-1 환자·가족 혼합 | v0.1 `evidence._canon` 이 개념만으로 묶음(대상 미반영) | 신규 `instances.py`(키 = 대상·개념·검체/시각), `evidence.review`(가족·타인 → other_subject) | 환자+가족 양성: 대표가 가족(S001, 비교 불가) → 환자(S000, 직접 지지) · 가족 음성: 가짜 상충 → 없음 |
| 1-1 추출기 가족력 | 추출기가 'Family history of DVT in her father' 를 환자 병력으로 냄 | `record.from_text` 어댑터(가족 표현 뒤·'in her father' 뒤·'Family history of …' 개념만, 사이에 환자 지칭 있으면 적용 안 함) | PATIENT → FAMILY. 과적용 반례('He has tachypnea and a family history of…')는 회귀 점검에서 찾아 범위 축소 |
| 1-2 시점 불일치 | v0.1 은 확인 시각 없으면 관측 시각으로 대체·모듈마다 비교 방식 다름·tz 혼합 시 비교 | 신규 `timepolicy.py`(공통 상태 AVAILABLE/AFTER/UNKNOWN/TZ_INCOMPARABLE/NO_JT/HYPOTHETICAL) — factcheck·evidence·b10_adapter 가 같은 함수 사용, `record`(기본값 대체 제거) | 확인 시각 없음: 지지 인정 → 시점 불명(지지로 안 셈) · tz 혼합: **TypeError 중단** → 비교 불가 상태 |
| 1-3 수치 상충 | v0.1 은 상태(극성)만 비교, 값 차이 무시 | `instances.build`(검체 ID > 명시 시각, 정정 CORRECTED·FINAL>PRELIMINARY 해소 출처 보존) — 사실 대조·장부·기준 변환 공통 | 같은 검체 100/120 인용 120: MATCH → RECORD_CONFLICT · 다른 검체 같은 시각: 별개 인스턴스 · 정정 결과: RESOLVED(출처 보존) |
| 1-4 단위·의미 | 단위 없어도 값 비교 · NEG≡NORMAL · 불확실 연결도 일치 | `factcheck._lab_compare`(단위 없음 = 확인 필요, 변환은 BASE-04 b04_normalize 가 변환한 경우만) · `link_level`(SAME/SYNONYM/AMBIGUOUS_CANDIDATE 만 일치, HIER·UNCERTAIN_LINK = 비교 불가) | 단위 없음·음성/정상·HPO↔UMLS 불확실 연결: MATCH → NOT_COMPARABLE |
| 1-5 판단 단계 | 단계를 받아도 쓰지 않음 | `core.stage_review` — A(질환 근거)·B(단계)·C(검토 사유) 분리 | 배제 단계 + 직접 지지: 출력 없음 → '배제 판단 재검토 사유'(틀렸다는 뜻 아님) · 확정 단계 기준 미충족·직접 지지 없음 표시 |
| 1-6 추출 입력 | 'CT pending' 미추출 · 검사 줄 'Hemoglobin: 10 g/dL' 을 v0.1 제목 규칙이 제외 위험 | `record.pending_tests` 어댑터(추출기가 검사 개념을 안 낸 대기 표현만) · 제목 규칙은 검사·값 뒤따름 제외(v0.1 에서 수정) | 'CT pending': 대기 0 → 1 |

질환명 언급·부정형 개념·비임상 표시는 v0.1 동작 유지(시험 A18·A20·A21 재통과).

## 2. 검증된 근거 장부 → BASE-10B 연결 (`vcore/b10_adapter.py`, `vcore/criteria_logic.py`)
- 기존 `criteria_b09_bridge.build_request`(합성 시각 2150-…, 질환 언급 전달)는 **호출하지 않음**(대응표 `maps/pack_of/LAB_EN` 과 상주 실행기 `_review` 만 재사용). v0.1 `vcore/criteria.py` 는 사용 중단 표시만(보존).
- 전달 규칙: as_of = 판단 시점(없으면 실행 안 함 — 시각 생성 금지) · 환자 본인 · timepolicy AVAILABLE(재평가 때만 HYPOTHETICAL) · 제외 아님 · 판단 대상 질환 언급·의심/배제 상태 질환 언급 아님 · 해소 안 된 상충 인스턴스는 미전달(withheld, 조건 상태 C) · 관찰은 대상별 최신 1개 · **검사는 시점별 전부**(ADA '같은 검사 다른 시점' 계수) · 실제 관측 시각·확인 시각 그대로.
- 보존 상태: 양성·음성·수치·불확실(미전달)·대기(미전달 + 대기 표시)·상충(C)·시점 불명·비교 불가·제외(사유) — `criteria_run.info.withheld` 에 관측별 사유.
- 실제 BASE-10B 로 확인(모의 객체 없음): B1 가설 미전달·hypothesis_leaks 0 · B2 상충 관찰 미전달·조건 C · B3 제외 관측 withheld · B4 판단 이후 검사가 세 모듈에서 같은 oid 로 제외 · B5 요청 as_of = 판단 시점, '2150-' 없음 · B6 BASE-10B 가 보낸 값으로 기준 판정(HbA1c 7.0 + FPG 130 → 충족).

## 3. 최소 결손 집합 탐색 (`vcore/mds.py`)
- 기준 정의: BASE-10B YAML 을 읽기만(criteria = 경로 OR · all_of = AND · ANY = OR · COUNT_DISTINCT = ATLEAST · '-' = NOT). 조건 상태 T/F/U/C.
- 알고리즘: Kleene 3값 평가 + 같은 검사·관찰 수치 조건끼리 구간 함의·모순 검사 → 충족(T)·불충족(F) 경로를 구문 재귀로 생성(AND 곱·OR 합·NOT 교환·ATLEAST k-조합, 수치 조건은 같은 값의 다른 조건으로 대체하는 경로 포함) → 중간 단계는 중복·모순만 제거 → **의미론적 충분성**(남은 미확인 조건의 모든 일관된 완성, 미확인 ≤ 14) 으로 확인·최소화 → 포함 관계 상위집합 제거. 충족 경로가 없으면 불충족 확정(반대도 동일).
- 출력: 상태 · 충족/불충족 조건 · 미확인 · 상충 · 포함 최소 경로(sat_paths/unsat_paths) · 개수 최소 경로(sat_min_cardinality) · 미확인 조건별 T/F 가정 결과(상태·남은 경로·decides_alone) · 핵심 확인 후보(이유·확인 방법 — 대기 검사는 '결과 확인', 상충은 '기록 재확인', STATE 조건은 직접 확인 항목 아님) · 근거 관측 oid · 출처 · 적용 조건·적용 제외.
- 충족 경로 vs 판정 결정: 예 A∧(B∨C), A 충족 → 충족 경로 {B},{C}, B 음성이면 C 남음(decides_alone=False) — C18·F6 로 확인.
- 완전 탐색 비교: 고정 사례 C1–C18(C12 는 실제 폐렴 묶음 적용 제외로 통합 시험) 전부 일치 + **무작위 논리식 597개 불일치 0**(seed 20261206) · 시험 장부 전체 58개 기준 평가에서 완전 탐색 일치 58/58 · 경로 계산 불완전 0.
  - 1차 구현은 무작위 31개 불일치 → 원인(같은 조건 반복 시 3값 평가 한계 · 중간 상위집합 제거 · 수치 함의 대체 경로 없음) 수정 후 81개 → 논리식 밖 조건을 수치 대체에 쓴 결함 수정 후 0.
- BASE-10B 대조(계산층 3값 평가 ↔ BASE-10B 경로·조건 상태): 44개 비교, **차이 1건**(A10) — n개 이상 조건에서 측정된 결과에 이상이 0개면 BASE-10B 는 ABSENT(`finding_interp_b09.py` COUNT_DISTINCT: 측정 결과만 보고 '이상 0개 → ABSENT', 경로 'NOT_MET_OBSERVED(배제 아님)'), 계산층은 미측정 검사(HbA1c·OGTT)가 남아 미확인. ADA 원문('두 개의 이상 결과 필요')상 아직 충족 가능하므로 결손 계산에는 계산층 정의를 쓰고, 차이는 정의 차이로 기록(강제로 맞추지 않음).
- 실제 기준 적용(F1–F10): T2D 충족·불충족·정보 부족(최소 1개: FPG 또는 OGTT)·단일 응답 결정(고혈당 증상)·추가 확인 필요(FPG 음성 → OGTT)·상충 보류(HbA1c 같은 검체 6.0/7.0)·같은 검사 다른 시점(HbA1c 2회 → 충족, BASE-10B 일치) · PE(ESC) 범주형 관찰(CTPA·임상 확률) · 철결핍(WHO) 페리틴 + 염증 OR. 진단 기준만 평가(기각 규칙은 따로, 위험도·검사 권고 항목은 평가 안 함).

## 4. 가상 응답 재평가
- 관측 수준: `core.with_hypothetical(case, obs)` → 같은 `verify()` 전 단계 재계산(사실 검증·근거·BASE-10B·최소 결손). 가상 관측은 origin=HYPOTHETICAL·time_status=HYPOTHETICAL 임시 상태, 원 case 미변경.
- 조건 수준: `core.reevaluate_conditions(ledger, {조건: T/F/U})` — 수치 검사처럼 값을 만들 수 없을 때 경계 기준 결과(예: fpg_ge_126=T)만 가정해 같은 평가기(`criteria_logic.evaluate_pack`)로 재계산. 임의 수치·확률 생성 없음.
- 시험 D1–D8: 양성 → 충족 · 음성 → 미확정(남은 OGTT) · 미확인 → 현재와 동일 · 원 case·장부 불변 · 응답 순서 독립 · 실제/가상 분리 · outcomes 의 남은 경로 = 재평가 결과 경로 · 반복 실행 동일.
- 다음 질문 선택 알고리즘 입력: `criteria[].criteria_eval.{unknown_leaves, outcomes[x][T|F], sat_paths, unsat_paths, sat_min_cardinality, key_info_candidates}` · 출력 계약은 `docs/3_NEXT_STEPS_v02.md`.

## 5. 시험 결과 요약
| 묶음 | 결과 | 파일 |
|---|---|---|
| 기존 17건(v0.1) | 17/17 통과 — 3·8·12·13 은 구조화 관측에 확인 시각 입력 보완(정책 변경), 16 은 범주형 OBS 코드 전달로 기대 1개 변경(사유 시험 코드 주석) | outputs/TEST_RESULTS.md |
| v0.2 반례·연결·가상·실제 기준·제품(A1–A21 + A3.1, B1–B6, C12, D1–D8, F1–F10, P1) | 48/48 통과 — 1차 9건 실패: 코드 결함 4(가족력 추출, 코드만 있는 관측 묶기, 결과 표현 포함 연결 범위, 검사 코드 대조) 수정 · 시험 입력 오류 5(검사 사전에 없는 검사명·제외 경로 미포함·OR 의 다른 조건 미지정) 입력 보정, 기대값 유지 | outputs/TEST_V02.md |
| 최소 결손 | 고정 18 통과 · 무작위 597 불일치 0 | outputs/test_mds.json |
| BASE-10B 대조 | 44 비교 · 차이 1(정의 차이) · 완전 탐색 58/58 | outputs/consistency_summary.json |
| 정적 검사 | pyflakes·ruff 미설치(설치 안 함) → ast 검사: 미사용 import 0 · 미정의 이름 0(`__file__` 오탐 제외) · 전 모듈 import 성공 | — |

## 6. 개발 자료 회귀(DiagBench 공개 DEV 505, 시간 정보 없음 → TIME_UNVERIFIED 모드, 기준 평가는 판단 시점 없어 미실행, 시각 생성 안 함)
- v0.1 ↔ v0.2 플래그 변화: '추가 확인 필요' −16 · +1, 그 밖 변화 없음(지지 확인 28·16·0·2 동일). −16 원인: v0.1 이 '비교 불가(환자 본인 관측 아님)'로 두던 가족 관측을 v0.2 는 other_subject 로 분리(사례 확인: PMC11718280).
- 기존 근거 없는 SUPPORTED 141 → 지지 확인 1. 그 1건(sample_2866) 원인 확인: 직접 지지 2개(Mental Depression/UMLS, Sleep disturbances/DisMech)가 추출기 '다의' 관측 — 기존 엔진 `evidence_view` 는 다의 관측을 버리고, 새 코어는 후보가 같은 의미일 때만 연결.
- 기존 지지 있었으나 지지 확인 아닌 17: 기존 지지 항목 = 계층(HIER) 16 → 새 코어 간접 지지 15·비교 불가 1, 정확(EXACT) 9 → 새 장부에 근거로 없음 — 9개 모두 질환 개념(판단 질환 자신 또는 하위 질환, 예: WPW 판단에 WPW 언급, 염증성 장질환 판단에 크론병 언급) → 새 코어는 판단 질환 언급으로 분리(독립 근거 아님).
- 새 '지지 확인'과 기존 SUPPORTED 는 같은 의미가 아니므로 증감을 성능 변화로 해석하지 않음.

## 7. 해결 안 된 문제·영향
- 시간 정보 없는 자료(DiagBench)는 시점 검증·기준 평가 불가(자료 한계 — 엔진 결함 아님). 시간 검증은 합성 시험으로만.
- n개 이상 조건의 반복 측정 계수는 기준 단위와 같은 단위만(변환 안 함). 다른 단위 반복 측정은 1회로 셈.
- SERIAL_CHANGE(시간 창 변화)는 BASE-10B 판정 입력(assert_code)에 의존 — 계산층은 잎 조건으로만 다룸.
- 추출기 어댑터(가족력·검사 대기)는 규칙 기반 — 문장 구조가 다르면 놓칠 수 있음(실제 추출기 경유 시험 A3·A3.1·A19 만).
- 같은 의미 다의 연결은 이름·동의·불확실 연결·용어표 동의어 기준 — UMLS↔HPO 불확실 연결은 직접 근거로 올리지 않음(기존 지식 구축 결정 유지).
- 제품 서버 연결 안 함(제품 worktree 수정 금지) — 호출 함수·요청/응답 시험(P1·16)까지만.

## 8. 재현(로컬)
`cd ~/medmap-worktrees/main-ai/exp/verify_core_v02_20261206 && ~/ai_env/bin/python -I tests/run_cases.py && ~/ai_env/bin/python -I tests/test_v02.py && ~/ai_env/bin/python -I tests/test_mds.py` (각 종료 코드 = 실패 수) · 회귀 `REG_OUT=<새 폴더> ~/ai_env/bin/python -I tools/regress_diagbench.py` · 비교 `REG_V2=<폴더> ~/ai_env/bin/python -I tools/regress_compare.py` · 전후 `tools/before_after.py` · 대조 `tools/consistency_summary.py`.
의존: `exp/b19fp_engine_20261206`(extractor_b19·labs_b19·knowledge_b19·criteria_b09_bridge·b09_worker) · `exp/base10b_general`(+ base11_combo·base03/05/06/07/08 경로) · 지식 DB `~/medmap_ext_data/cache/b19_kb/kb.sqlite`(UMLS 파생, 재배포 불가) · `~/ai_env`(Python 3.12, PyYAML 6.0.3).
