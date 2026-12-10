# JV v0.2 재현 명령 (작업 공간 `exp/jv_v02_20261207`, Python = `~/ai_env/bin/python -I`)

전제: 같은 worktree 의 `exp/b19fp_engine_20261206`(B19 지식·엔진·sc_lik 통계 DB `~/medmap_ext_data/cache/b19_stats/prior.sqlite`)·`exp/base10b_general`·`exp/base04_lab_interp`·`exp/base05_dx_review`(검사 카탈로그) 존재.
제한 자료(MIMIC-IV)는 `tools/safe_run.py` 로만 실행(표준출력은 `local_protected/logs/` — 세션에 표시하지 않음). 코드 해시: `logs/final_code_hash.txt`(`sha256sum -c`).

| 목적 | 명령 | 출력 |
|---|---|---|
| 후속 연결 반례 | `python -I tests/test_followup_v2.py` | outputs/test_followup_v2.json |
| 조건 역할(3-2) | `python -I tests/test_roles.py` | outputs/test_roles.json |
| 구조적 논증 | `python -I tests/test_argumentation.py` | outputs/test_argumentation.json |
| 평가 코드 자체 검증 | `python -I tests/test_evaluator.py` | 종료 코드 |
| 검사 카탈로그 대조 | `python -I tests/test_catalog.py` | 종료 코드 |
| 속성·변형 관계 | `python -I tests/test_properties.py 40` | outputs/test_properties.json |
| 전체 통합 | `python -I tests/test_integration.py` | outputs/test_integration.json |
| 판단 타당성 비교 V0–V6 | `python -I tools/eval_validity.py validity_eval_r4` | outputs/validity_eval_r4.json · docs/VALIDITY_EVAL_R4_TABLES.md |
| 통합 통제(대안 모드) | `python -I tools/eval_ctrl2.py ctrl2_final_B19 B19` (LIST·SCAN·SETCOVER 동일) | outputs/ctrl2_final_*.json |
| 기준선 JV v0.1 | `python -I tools/eval_ctrl.py`(사본 원 코드 기준 — 수정 전 사본에서 실행한 결과가 outputs/ctrl_eval.json) | outputs/ctrl_eval.json |
| 공통 함수 호출 경로 | `python -I tools/callpath_check.py` | docs/CALLPATH_TABLES.md |
| 변이 시험 | `MUT_TAG=_F2 python -I tools/mutation.py` | outputs/mutation_F2.json · docs/MUTATION_F2_TABLES.md |
| 검체 번호 추출(제한) | `python -I tools/safe_run.py extract_specimen -- python -I tools/extract_specimen.py` | local_protected/t2d_id_labs_raw.parquet · outputs/extract_specimen.json |
| MIMIC 재평가(제한) | `JV_FOLLOWUP_RULE=v03 python -I tools/safe_run.py mimic_T2D_v03 -- python -I tools/real/run_mimic.py T2D 400 T2D_rule_v03` 다음 `JV_FOLLOWUP_RULE=v2 … T2D_rule_v2` | outputs/real/agg_T2D_rule_*.json |
| MIMIC 사례별 대조(제한) | `python -I tools/safe_run.py compare_mimic -- python -I tools/compare_mimic_rules.py` | outputs/real/compare_T2D_rules.json |
| 실제 환자 변형 새 분할(제한) | `python -I tools/safe_run.py real_ctrl_v02 -- python -I tools/real_ctrl.py 150 300` | outputs/real_ctrl_v02_off300.json |
| 출력 사례 | `python -I tools/examples.py` | docs/OUTPUT_EXAMPLES.md |
| 핵심 표 | `python -I tools/make_report_tables.py` | docs/KEY_TABLES_V02.md |
| ZIP | `python -I tools/build_zip.py` | Windows Downloads |

장시간 실행은 `~/scripts/run_with_done_marker.sh` + `ram_guard.sh 88`(이번 실행과 같은 방식).
