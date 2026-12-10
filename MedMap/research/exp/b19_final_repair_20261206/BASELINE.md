# 기준선 (80회차 최종 수정 작업, 2026-12-05 23:26 ~ 12-06 03:06)

## 1. 보존·작업 공간
| 항목 | 값 |
|---|---|
| 원본 엔진 | `exp/base19_engine/`(무수정 — 시작·종료 파일 해시 47개 동일, `diff/orig_engine_sha256.txt`) |
| 원본 사본 | `snapshot/base19_engine_orig/` · `snapshot/s8_diagbench_orig.py` |
| 수정 엔진(사본) | `exp/b19fr_engine_20261206/`(엔진 내부 상대 경로 때문에 exp 바로 아래). 수정 기록 `diff/engine_orig_vs_b19fr.diff`, 수정 도구 `tools/patch_engine_fr*.py` |
| 평가 | `tools/s8_fr.py`(원본 s8_diagbench 기반, 차이 `diff/s8_orig_vs_s8_fr.diff`) · 실행 연결 `tools/run_chain.sh`(단계 rc 확인·실패 즉시 중단) |
| Git | worktree HEAD d1b8acc, base19 폴더 전체 미추적 → 브랜치 대신 폴더 사본·해시로 보존. commit/push 없음 |
| 실행 환경 | Python 3.12.3(`~/ai_env`), numpy 2.1.2, 4 프로세스. pytest 미설치(전역 변경 금지) → `tests/run_tests_nopytest.py` |

## 2. 데이터·DB(읽기 전용)
| 파일 | SHA-256 앞 16자 | 시작 | 종료 |
|---|---|---|---|
| kb.sqlite(지식) | 7404aa9852375974 | 같음 | 같음(03:06) |
| prior.sqlite(통계, 40GB) | 048afa3a79e5959f | 같음(12-05 20:30) | 같음(03:06) |
| labcorr.sqlite | 9e4fa40e52d729de | 같음 | 같음 |
| 정답 multidx_truth_public.jsonl | ee942f0ee145ea50 | | |
| 입력 DiagBench_PMCOA / MTSamples | fa5d442e3b7a1048 / 2384695d7b9036cd | | |
- 쓰기 프로세스 0, WAL·journal 없음(journal_mode=delete). 실행마다 DB 수정 시각 기록(`logs/chain*.log`) — 전 실행 동안 변경 없음. DB 스냅샷은 만들지 않음(해시 일치는 복구 가능한 스냅샷이 아님).

## 3. 평가 대상(원본 정답 파일에서 재확인)
| 항목 | 값 | 설명 |
|---|---|---|
| DEV 사례 | 535 | 모든 실행 535/535 완료, 오류 0 |
| 채점 성분 | 873 | 원 분해 1,059 중 CUI 있는 842 + CUI 없는 31 사례의 '최종 진단 문자열' 31. CUI 있는 성분이 있는 사례의 CUI 없는 성분 169개는 원 평가 정의(`s8_diagbench.py:93`)상 채점 제외 — 바꾸지 않음 |
| CUI 성분 | 842 | 별도 분모로만 보고 |
| 추가 질환(정의 1, s8) | 430 | 복합 사례 · 의사 판단과 문자열/동의 매칭 불일치(원 평가 코드 정의) |
| 추가 질환(정의 2, CUI) | 453 | 복합 사례 · CUI 성분 · 정답 동의 집합 ∩ 의사 판단 CUI = ∅(80회차 탐색 정의) |
두 추가 질환 정의는 섞지 않고 각각 보고.

## 4. 기준선 실행
| 실행 | 명령(환경) | 결과 |
|---|---|---|
| A1_base / A2_base | `B19FR_SET=base`(엔진 기본값: 문헌 exclude·중복 exact·λ .25·indep·prefer_kb, 정성·S_C 끔) | 535/535. **두 실행 결과 다름**: 74 사례 가설 목록 순서, 1 사례 후보 집합·순위 |
| T1_trace | `B19FR_SET=trace`(BASE + BASE_T 추적 켬) | 같은 실행 안 추적 ON/OFF **535 사례 완전 동일**(후보·순위·검토·질문·가설·경고) |
| D1_det / D2_det | `B19FR_DETERM=1`(400 자르기·하위 300 정렬, 동률 가설 정렬) | 1 사례 남음(BASE-11 후보 `list(set)[:1]`) |
| **E0_det / E0b_det** | `B19FR_DETERM=1` + BASE-11 정렬 추가 | **535 사례 완전 동일 → 비교 기준선** |
- 기준선(E0_det BASE_T): 상위 1/5/10/20/60 = .0481/.1157/.1558/.2005/.2967, 상위20 95% CI [.1728, .2305], MRR .0838, 후보 포함 .7995, 후보 수 중앙 4,747, 추가 질환(CUI) 상위20 .1766, 표시율 .5514, alert_new .0598.
- 과거 R0(.2016)·R4(380 .2343)는 역사적 참고 — 코드·DB 시점이 달라 이 기준선과 같은 조건 아님(재현 주장 안 함).
