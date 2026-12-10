# 85회차 재현 명령 (`exp/jv85_20261207`, Python = `~/ai_env/bin/python -I`)

전제: 같은 worktree 의 b19fp_engine_20261206 · base10b_general · base11_combo · verify_core_v03_20261206(local_protected 추출본), 통계 DB `~/medmap_ext_data/cache/b19_stats/prior.sqlite`,
ESC HF 2021 PDF·텍스트 `~/medmap_ext_data/guidelines/esc_hf_2021_dl/`(공개 HFA PDF, sha256 은 knowledge/sources_85.yaml). 제한 자료는 `tools/safe_run.py` 로만.

| 목적 | 명령 |
|---|---|
| 85회차 결함 재현·회귀(27+) | `python -I tests/test_r85.py` (수정 전 재현: `JV_CODE_ROOT=<JV84 사본> R85_TAG=_BEFORE python -I tests/test_r85.py`) |
| 채점기 반례 | `python -I tests/test_scoring85.py` |
| 계약·설명 주장 검사기 시험 | `python -I tests/test_contract85.py` |
| 통합 시험 A–Q | `python -I tests/test_e2e85.py` |
| 누적 회귀 전체 + 결함 등록부 대조 | `python -I tests/run_regression85.py <태그>` → docs/REGRESSION85_<태그>.md |
| 표적 변이(대조 사본 필수) | `python -I tools/mutation85.py [ID…]` → docs/MUTATION85_TABLES.md |
| 정책 비교 T0–T3 | `python -I eval85/eval_policies85.py eval85_pol_dev` · `... eval85_pol_hold holdout` |
| ER-REASON 활용 범위·축 2(제한) | `python -I tools/safe_run.py er_reason_feas85 -- python -I tools/real/er_reason_feas85.py` → `... er_reason_axis2_85 -- python -I tools/real/er_reason_axis2_85.py` |
| MIMIC Ext-PE 추출·트랙(제한) | `python -I tools/safe_run.py extract_extpe_labs85 -- python -I eval85/real/extract_extpe_labs85.py` → `... mimic85_tracks_<k> -- python -I eval85/real/mimic_tracks85.py <k> 2 60` → `... mimic85_agg -- python -I eval85/real/mimic_agg85.py` |
| 전문가 시트 | `python -I eval85/make_expert_sheet85.py template` · `python -I tools/safe_run.py sheet85 -- python -I eval85/make_expert_sheet85.py build 2` |
| 보고서 | `python -I eval85/make_report85.py` |
| 제품 서버(개발 사본) | `cd ~/medmap_product_jv85/cdss-jv85 && PYTHONPATH=integration MEDMAP_RESEARCH_JV=1 MEDMAP_SERVE_WEB_DIST=medmap-web/dist MEDMAP_VISIT_STORE=~/medmap_product_jv85/runtime MEDMAP_DB_PATH=~/medmap_product_jv85/runtime/jv85_dev.sqlite3 python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8778` → `http://127.0.0.1:8778/#/verify` |
| 웹 시험 | `cd medmap-web && npx vitest run` |
