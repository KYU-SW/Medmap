# 기준선 재현 가능성 감사 (80회차, 2026-12-05, 읽기 전용)

판정: **부분 재현** — 공통 380사례 상위20 .2343 은 현재 코드 + 환경 설정으로 성분 단위까지 재현됨. 나머지 결과는 생성 코드 시점 미확정 또는 조건 혼재.

## 1. 실행 환경·저장소 상태
| 항목 | 값 |
|---|---|
| Python | 3.12.3 (`~/ai_env`) · numpy 2.1.2 |
| Git | worktree HEAD `d1b8acc`(2026-11-23) · `exp/base19_engine/`·`exp/base19_eval/` 전체 **미추적(untracked)** → 커밋 기준 코드 버전 없음 |
| 코드 이전 판 | 79회차 시작 전 백업 2개만: `base19_eval/local_protected/engine_b19_before_79th_20261205.py.bak`(00:39) · `base19_eval/backup_s8_diagbench_before_79th.py`(00:40). 그 뒤 중간 판 없음 |
| DB 상태 | 활성 작성 프로세스 0(lsof·ps), journal_mode=delete, `-wal`/`-journal` 파일 없음 → 읽기 전용(`mode=ro`) 접근, 별도 스냅샷 불필요·미생성 |

## 2. 파일 해시(SHA-256, 전체 88개 = `work/file_hashes.csv`)
| 파일 | 수정 시각 | SHA-256 앞 16자 |
|---|---|---|
| base19_engine/engine_b19.py | 12-05 18:46:05 | e381c143eb2f5ff1 |
| base19_engine/extract/extractor_b19.py | 12-05 15:29:00 | d08947baad96efab |
| base19_engine/ENGINE_CONFIG_B19.md | 12-05 15:35:00 | 5fed12316576b693 |
| base19_engine/stats/k_selected_dev.json | 12-05 02:23 | 1fd44a966bc6f89e |
| base19_engine/stats/k_selected_dev_v5.json | 12-05 18:23 | b1ed21479ec1b179 |
| base19_eval/tools/s8_diagbench.py | 12-05 13:35:58 | ec11c0acad6b2bd3 |
| base18_eval/outputs/g/multidx_truth_public.jsonl(정답) | 12-04 17:40 | ee942f0ee145ea50 |
| ~/medmap_ext_data/diagbench_raw/DiagBench_PMCOA.json(입력) | 12-04 14:20 | fa5d442e3b7a1048 |
| ~/medmap_ext_data/diagbench_raw/DiagBench_MTSamples.json(입력) | 12-04 14:20 | 2384695d7b9036cd |
| b19_kb/kb.sqlite(지식 DB, 1.65GB) | 12-04 21:42 | 7404aa9852375974 |
| b19_stats/prior.sqlite(통계 DB, 40.3GB) | **12-05 17:08** | 048afa3a79e5959f |
| b19_stats/labcorr.sqlite | 12-05 01:58 | 9e4fa40e52d729de |

prior.sqlite 는 R0(15:03 시작)·R4(16:06 시작) 이후 17:08 에 다시 쓰였다(v4·v5·미생물·S_C 표 추가). 과거 실행 당시 DB 해시는 없음 → 기존 표가 바뀌지 않았다는 직접 증거 없음.

## 3. 결과 ↔ 코드·설정·데이터 대응표
| 결과(출력 폴더·태그) | 사례/성분 | 상위20 | 실행 시각 | 설정(실행 명령) | 생성 코드와 현재 코드 | 판정 |
|---|---|---|---|---|---|---|
| 이전 λ `s8_lambda_dev` w0.25 | 535/873 | .2199 | 12-04 23:23–23:48 | `B19_LAMBDA_GRID=1`(lam.done) | 실행 **rc=1**(NameError `errs`, 행 기록 뒤 종료) · 집계 JSON 은 00:01 별도 재생성 · 엔진은 00:39 백업과 같은지 미확인 | 행 파일 완전(535, 오류 행 0). 380사례는 R4 로 재현됨, 155사례는 재현 미확인 |
| 기존 설정 복원 R4 `s8_factor_R4_all_prev` | 380/623 | **.2343** | 12-05 16:06–16:55 | `B19_LAB_VERSION=v1 B19_CC_K=10 B19_LAB_COHORT=MCMED_ED B19_CC_COHORT=MCMED_ED`, 2 프로세스 | 16:06 시점 코드(엔진 그 뒤 18:46 수정) | **재현 확인**: 이전 λ w0.25 와 623 성분 순위 **623/623 동일** |
| 현재 R0 `s8_factor_R0_cur` F_base | 535/873 · 380/623 | .2016 · **.2119** | 12-05 15:03–15:19 | `B19_VARIANTS=factor`(문헌 exclude·이름 중복 정리·indep) | 15:03 시점 코드. 추출기 15:29·엔진 18:46 수정 → 현재 소스와 다름 | 재현 여부 미확인 |
| 변경 설정 비교(380) | 380/623 | R4 .2343 → R0 .2119 | — | 차이 = 검사 v1→v3 · 주호소 k10→DEV 선택 · 통계 환자군 MC-MED 고정→진료 환경별 선택(3개 동시) | 같은 코드 시점 아님(R0 15:03, R4 16:06) | 차이 −.0225 [−.0387, −.0064] — **설정 3개 묶음 효과**(단일 원인 아님) |
| 최신 DEV `s8_modabl_base` L0 | 535/873 | .2016 | 12-05 18:34–18:45 | `B19_QUAL=1 B19_SC=1 B19_DOCLINK=prefer_kb2 B19_LAB_VERSION=v5 B19_KSEL=k_selected_dev_v5.json` | **18:46 엔진 수정 이전 코드**(prefer_kb2 결함 판 — 의사 판단 없음 43) | 현재 소스로 재현 불가(코드 바뀜) |
| 최신 의사 판단 매핑 적용 결과 | — | 없음 | — | — | 18:46 수정판으로 '연결 모두 켬 + B6s 없음' 실행 **없음** | **결과 없음** |
| `s8_modabl_no04b` | 535 | .2016 | 18:45–18:56 | + `B19_ABLATE_MODULES=04B` | 시작이 18:46 수정 직전 — 의사 판단 없음 43(수정 전과 같음) | 수정 전 코드로 판단(간접) |
| `s8_modabl_b6s` | 535 | .2016 | 18:56–19:06 | + `B19_EF_METHOD=04B-B6s` | **18:46 수정판** — 의사 판단 없음 22(43→22) | **조건 혼재**: B6s 효과(검토 바뀜 3.9%·민감도 .578→.609)에 의사 판단 연결 수정이 섞였을 가능성 높음 |
| 기존 EVAL(`outputs/s8`, 1010사례 nf/ef/pc/off) | 1010 | nf .2142 등(ALL) | 12-04 22:49 | 이전 순위 방식 4종 | 79회차 이전 코드 | 현재 엔진 성능으로 쓸 수 없음 |
| 그래프 G0~G8(`outputs/s7`) | DEV 504 · EVAL 463 | F1 지표 | 12-04 23:09 | — | 79회차 이전 코드 | 현재 통합 엔진 성능 아님 |

## 4. 비교 가능 / 불가
- 비교 가능(같은 사례·같은 채점, 코드 시점 차이는 명시): 이전 λ ↔ R4(380, 재현 확인) · R4 ↔ R0(380, 설정 3개 묶음) · R0 ↔ litdedup L0_name(535, 872/873 순위 동일 — 재실행 차이 참고값).
- 직접 비교 불가: 이전 λ(535) ↔ R0(535)를 '하나의 변경 효과'로 해석(코드·설정 다수 변경) · modabl_base ↔ modabl_b6s(엔진 수정 혼재) · s7·s8(1010) ↔ 현재 엔진.
- 155사례(R4 DB 잠김)는 R4 결과가 없어 380 기준 비교에서 빠짐 — `FINAL_AUDIT_REPORT.md` §3.

## 5. 실행 연결 스크립트 신뢰성(재현성 관련 사실)
- R4: 155사례 `OperationalError: database is locked` 인데 종료 코드 **rc=0**(`s8_diagbench.py:74-79` 사례 예외를 행으로 기록하고 계속, 끝에 실패 판정 없음).
- 이전 λ: rc=1 로 끝난 실행의 행 파일을 기준선으로 씀(행 자체는 완전).
- 상세·안전 동작 제안은 `FIX_PRIORITY.md` D2.
