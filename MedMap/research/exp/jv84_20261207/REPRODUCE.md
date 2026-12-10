# 84회차 재현 명령 (`exp/jv84_20261207`, Python = `~/ai_env/bin/python -I`)
전제: 같은 worktree 의 b19fp_engine_20261206·base10b_general·base04_lab_interp·base05_dx_review, 통계 DB `~/medmap_ext_data/cache/b19_stats/prior.sqlite`.
제한 자료는 `tools/safe_run.py` 로만. 코드 해시 `logs/frozen_code_hash_84c.txt`(바뀐 것은 보고서 표 도구 make_report84.py 뿐).

| 목적 | 명령 |
|---|---|
| P0 결함 시험(수정 전 결과 = outputs/test_p0_defects_BEFORE.json) | `python -I tests/test_p0_defects.py` |
| 16절 반례 | `python -I tests/test_acquire84.py` |
| 83회차 시험 전부 | `bash logs/run_final84b.sh`(평가·출력 사례 포함) |
| 양방향·질문검사·대안 평가(개발) | `python -I tools/eval84.py eval84_r4` |
| 보류 사례 | `python -I tools/eval84.py eval84_holdout_postfix2 holdout` (정답 해시 logs/holdout_gold_sha256.txt) |
| 우도비 적용 범위 | `python -I tools/d2_coverage.py` |
| 표적 변이 | `MUT_TAG=_F2 python -I tools/mutation84.py` |
| MIMIC 재검 재평가(제한) | `JV_FOLLOWUP_RULE=v2 python -I tools/safe_run.py mimic_T2D_84 -- python -I tools/real/run_mimic.py T2D 400 T2D_rule_84` |
| 실제 환자 150명(제한) | `python -I tools/safe_run.py real84 -- python -I tools/real84.py 150` |
| 전문가 시트 | `python -I tools/make_expert_sheet.py template` · `python -I tools/safe_run.py expert_sheet -- python -I tools/make_expert_sheet.py mimic 20 2` |
| 제품 예시 | `python -I tools/api_example.py` |
| 출력 사례·핵심 표 | `python -I tools/examples84.py` · `python -I tools/make_report84.py` |
| ZIP | `python -I tools/build_zip84.py` |
