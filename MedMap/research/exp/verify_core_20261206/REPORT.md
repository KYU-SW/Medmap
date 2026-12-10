# 의료진 판단 근거 검증 코어 v0.1 — 최종 보고 (81회차, 2026-12-06)

기여: 의사 판단 검증 정확성(연구 기여 후보 1). 범위 = 전체 기술 1(구조화)·2(사실 검증·의학적 근거 검토) 구현 + 3~7 재사용 조사.
**조사한 것**(`docs/1_REUSE_INVENTORY.md`, `docs/3_NEXT_STEPS.md`)과 **구현한 것**(`vcore/`, `tests/`, `tools/`)을 구분한다. 기존 코드·DB·결과 수정 없음(import·읽기 전용). 봉인 자료 미사용. 임상 검증 아님.

## 1. 구현 — `vcore/` (순위 계산과 분리: BASE-19 finish·순위를 읽지도 쓰지도 않음)

| 파일 | 역할 | 재사용한 기존 코드 |
|---|---|---|
| `judgment.py` | 판단 구조화(질환·단계·시점·이유·원문) · 질환 개념 연결 · 이유 없으면 NOT_GIVEN | extractor_b19.extract |
| `record.py` | 환자 관측 구조화(개념·유형·극성·수치·단위·검사 상태·관측/확인 시각·원문 위치·본인 여부) · 제외 사유 기록 | extractor_b19 · labs_b19(interpret·qual_state·text_lexicon) |
| `factcheck.py` | 인용 근거 ↔ 기록 대조 6상태 | knowledge_b19 equiv · crel UNCERTAIN |
| `evidence.py` | 의학적 근거 분류(직접·간접·명시적 반대·보조·관계 미확인·비교 불가·지식 부족) · 관측 묶음 단위 중복 제거 | knowledge_b19 disease_profile·finding_family |
| `criteria.py` | 출처 확인 진단 기준(10질환) 판정 결과 기록 | criteria_b09_bridge → BASE-11 → BASE-10B |
| `core.py` | `verify(case)` → 근거 장부 · 상태 플래그 · `with_hypothetical()` | — |
| `product_adapter.py` | 제품 `ReviewBody` JSON → case → 장부 | bridge PACK_EN·OBS_EN·LAB_EN |

### 근거 장부 구조(`verify()` 출력)
- **A_judgment**: 질환(cid·연결 상태·후보) · 단계 · 시점 · 원문 · reasons_status(GIVEN/NOT_GIVEN) · 의료진이 직접 말한 이유만
- **B_cited_reason_check**: 이유별 원문 · 대응 개념 · 대응 관측(oid) · 판단 이후 정보(later_info) · 상태(MATCH/MISMATCH/UNCONFIRMED_AT_TIME/RECORD_CONFLICT/CONCEPT_LINK_FAILED/NOT_COMPARABLE) · 이유
- **C_independent_evidence**: 분류별 항목(eid) — 관측 묶음 · 대표 관측 · 관계 근거(relations_basis)와 전체 관계(relations_all: 종류·출처·연결 방식·지식 개념) · 원문 위치 · 시점 변화·상충·비임상 후보 표시
- **C_kept_separately**: 같은 질환 언급(근거 아님) · 같은 질환 과거 병력 · 판단 이후 정보 · 제외(사유 포함)
- **D_information_gaps**: 환자 정보 부족 · 지식 부족 · 개념 연결 실패 · 검사 대기 · 기록 상충
- **E_trace**: 전체 관측(원문·시각·출처) · 지식 상태
- **status_flags**(겹침 허용, 서로 가리지 않음): JUDGMENT_LINK_FAILED · KNOWLEDGE_MISSING · PATIENT_EVIDENCE_INSUFFICIENT · SUPPORT_FOUND · CONFLICT_FOUND · NEEDS_FURTHER_CHECK + 각 이유 · `sufficiency = NOT_ASSESSED`(개수로 타당성 판정 안 함)

### 구현 중 고정한 규칙(계획 범위 안 결정 — 근거 포함)
1. 직접 지지 = 양성 현재 관측 + 동의 개념 일치 + 표현형 관계(PHENO_FREQ·PHENO·UMLS_FINDING). 상·하위·불확실 이름 연결은 간접. 문헌(LIT)만 = 관계 미확인. 관계 없음 ≠ 반대.
2. 빈도 ≥80% 소견의 음성 = 보조 정보(필수 조건 아님, 반대로 쓰지 않음).
3. 기록 상충 = **관측 시각이 명시되고 같을 때만**. 시각 없는 기록끼리 값이 다르면 `time_unknown_disagreement`(비교 불가) — 회귀 점검에서 서술 기록의 가짜 상충 31~34건을 보고 바꿈.
4. 비임상 표현: 의미 유형만으로는 실제 소견('Mass of left adrenal gland' 등)과 구별되지 않아 **제외하지 않고 표시만**(지지로 안 셈). 제외는 부정형 개념·다의(의미 다름)·제목('X:' 뒤가 값이 아닐 때)만.
5. 다의 표현은 후보가 모두 같은 의미(이름·동의 묶음·불확실 연결·용어표 동의어)일 때만 연결.

## 2. 기능 시험 — `tests/run_cases.py` → `outputs/TEST_RESULTS.md`, `outputs/test_results.json`
필수 15유형 + 제품 요청 형식 1 + 회귀 점검에서 발견한 1 = **17건 통과, 실패 0**(최종 실행 2026-12-06 14:05, 19초). 합성 사례(실제 지식 DB 개념).
시험 중 실패 → 수정 → 재시험한 결함: ① 'shortness of breath' 다의 처리로 관측 탈락(1번) ② 'sign' 한 단어만 일반 개념에 연결(10번 — 부분 연결 판정 추가) ③ 'Hemoglobin: 10.0 g/dL' 을 제목으로 제외(15번 — 회귀 표본에서 발견, 수정 후 표본 300 사례 제목 제외 0) ④ 시각 없는 기록의 가짜 상충(17번 추가).

## 3. 기존 결함 재발 확인 — DiagBench 공개 DEV 505(`docs/REGRESSION_TABLE.md`, `outputs/regress_v3`)
같은 입력·기존 엔진이 연결한 같은 의사 판단 개념. 시간 정보 없음(모든 관측을 판단 이전으로 봄). 진단 기준 호출 끔. 오류 0, 8초.
- 기존 SUPPORTED 185 → 새 코어 SUPPORT_FOUND 28 · 환자 근거 부족 124 · 지식 부족 23 · 판단 연결 실패 10(판단이 질환이 아닌 소견 개념).
- 기존 '임상 지지 0 인데 SUPPORTED' 141 중 지지 확인 1(sample_2866: 새 코어가 직접 표현형 관계 2개 — Mental Depression/UMLS·Sleep disturbances/DisMech — 를 찾음. 기존 엔진이 놓친 원인은 확인 필요) · '언급만으로 SUPPORTED' 64 중 1(같은 사례).
- 기존 SUPPORTED 중 임상 지지 ≥1 이던 44 → 지지 확인 27(나머지는 계층·주호소 통계 등 간접 근거뿐).
- 기존 OPPOSE 17 → CONFLICT_FOUND 14 · 기존 INSUFFICIENT 126 → 지식 부족 112 · 판단 연결 실패 14.
- 참고(판단 오류 지표 아님): 최종 진단 일치는 SUPPORT_FOUND 24/28, 그 외 75/157(기존 SUPPORTED 안에서).

## 4. 제품 연결 준비
- `product_adapter.review_product_body(body)` — 제품 POST `/v1/integration/cdss/review` 와 같은 JSON 을 받아 근거 장부 반환(시험 16 통과: 판단 '폐색전증' → 질환 개념 연결 · MM 관찰 코드 → 개념(Syncope 직접 지지) · 범주형 OBS 코드는 '대응 없음'으로 제외 표시. TNT 검사 → 검사 그룹 CUI_REDACTED 연결(시험 후 결과 파일로 확인), 기준 범위가 없어 결과 판정 UNKNOWN).
- **실제 연결 안 함**: 제품 worktree 수정 금지 규칙. 연결에는 사용자 승인 + 계약 변경(판단 단계·이유 필드) 필요 → `docs/3_NEXT_STEPS.md` E.

## 5. 한계
- 합성 시험 + 시간 정보 없는 공개 자료 회귀뿐 — 시간 검증·임상 타당성 미검증.
- 지식 DB 의 UMLS↔HPO 연결 불완전(예: 호흡곤란) → 직접 지지가 간접으로 내려가는 경우 있음(기존 결정 존중).
- 판단 이유 자동 추출 없음(입력 구조로만). 한국어 대화 추출 미연결.
- 진단 기준은 10질환·bridge 합성 시각 한계 그대로.

## 6. 재현
`cd ~/medmap-worktrees/main-ai/exp/verify_core_20261206 && ~/ai_env/bin/python -I tests/run_cases.py` (종료 코드 = 실패 수) · `REG_OUT=<새 폴더> ~/ai_env/bin/python -I tools/regress_diagbench.py` · `~/ai_env/bin/python -I tools/table_regress.py <폴더>`.
