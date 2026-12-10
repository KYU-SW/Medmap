# EXP-DO-01B PHASE 0~12 상태표 (2026-11-24)

기호: PASS / PARTIAL / BLOCKED / NOT_STARTED. 독립 검증 진행 중 — VERIFIED 선언 없음.

| PHASE | 내용 | 상태 | 근거·산출물 |
|---|---|---|---|
| 0 | 범위·작업 폴더·안전 규칙 확인 | PASS | 01A 파일·봉인·lock 무수정. knowledge/·PRIOR_ART·INDEPENDENT_DATA_STRATEGY 는 다른 담당 작성 |
| 1 | 01A 잔여 6항목 검토 + 실행 증적 기록기 | PASS(잔여 2항목 NOT_VERIFIABLE 그대로) | `docs/DO01A_RESIDUAL_AUDIT.md` 의 6항목. `provenance.py` 는 01B 두 실행 모두 INTACT 로 기록 |
| 2 | 의학 지식 출처 감사 | PASS(지식 담당) | `knowledge/relations.yaml` 46관계(USE 23), `KNOWLEDGE_AUDIT.md`, `NOT_ADDED.md`, 재현 경로 `knowledge/SOURCES_ACCESS.md` |
| 3 | 실패 분리(지식 공백 vs 구조 한계) | PASS(합성·코드 수준, 실데이터 순환 제한 명시) | `docs/GAP_SEPARATION.md` §1~6 |
| 4 | M1 기준선(원 엔진 + USE 관계) | PASS | `baseline_m1.py` 의 M1(주 설정 + 민감도 2), M0, M4(PCT, 소견만 덮개) |
| 5 | M3 설계 | PASS | `docs/DESIGN.md` §0~13(선행기술 대비 차이 = 보류 규칙 2개) |
| 6 | M3 구현 | PASS | `coexistence_audit.py`, `knowledge_loader.py`(v1 변환표) |
| 7 | 합성 테스트 + 회귀 | PASS | 01B 82개, 01A 90개(1개 건너뜀, 의도됨), 기존 엔진 3종. 사고 이후 코디네이터가 실행기 테스트 2개를 수정 |
| 8 | 합성 비교 A·B | PASS | `docs/SYNTHETIC_COMPARISON.md`(재생성), 이전 판 `_v1_20261124_0509_STALE.md` 보존, `NOISY_OR_SWEEP_DEMO.md` |
| 9 | PROTOCOL·manifest·RUN_PLAN·사전 고정 | PASS | gate 1·2차 NEEDS_FIX → 3차 RUN, lock 57a0f60b8a87, `FREEZE.json` |
| 10 | 실데이터 재적용 | PASS(실행) / **사고 실행** | 주 결과 = UNITTEST_NEVER(1단계 테스트가 실행 호출 — deviation APPROVED). 재현 점검 1회의 봉인 결과가 완전히 같음. provenance INTACT, FREEZE 일치, 01A 대조 CONSISTENT |
| 11 | 결과 분석 | PASS | 봉인 `RESULTS_SEALED.md`(600), 공개 `RESULTS_DO01B.md`(1~9 가림 + 교차 역산 점검 0). §0 동치 점검 0. **중단 조건 5 = BLOCKED_NEW_ALGORITHM_CLAIM** |
| 12 | 최종 답·다음 실험 | PASS | `docs/FINAL_ANSWERS.md`(5질문 증거 수준, 다음 실험 3개) |
| — | 새 알고리즘 주장 | **BLOCKED** | 중단 조건 5: PE_POS 검토 표시 0/10, PE_NEG 경고 감소 |
| — | 독립 데이터 평가 | NOT_STARTED | Ext-PE TEST 봉인 유지. INSPECT 는 '확인 필요' |
| — | 공개 요약 일반 역산 점검(정수 계획 수준) | PARTIAL | 이번 공개 칸은 합집합 쌍 포함 점검 + 행 보완 가림으로 0 확인. 정수 계획 수준 점검은 미구현 |

## 01A 잔여 감사 요약(DO01A_RESIDUAL_AUDIT)
| 항목 | 상태 |
|---|---|
| 실행 시점 run_dev_pilot.py SHA | NOT_VERIFIABLE |
| 1단계 테스트 로그 | NOT_VERIFIABLE(01B 는 로그 파일 규칙 추가 — 단 주 결과 사고 실행에는 적용되지 않음, 재현 점검 실행에는 적용) |
| labevents_malformed_rows 등 키 부재 | CODE_EVIDENCED(= 0) |
| Geneva·C2 원문 대조 | [초록] 수준 완료: Geneva 일치, C2 는 출처 다변량보다 넓음(AF·부동 포함) |
| 가림 문서·코드 불일치 | DOC_MISMATCH(수치 영향 없음) |
| 교차 가림 일반화 한계 | LIMITATION(01A v2 는 독립 MILP 로 0 확인) |
