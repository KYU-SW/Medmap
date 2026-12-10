# BASE-03 결함 재현·수정(BASE-04 §1, 자동 생성)

수정 전 = `outputs/base03_before_fix/` 사본으로 실행(`repro/repro_base03_defects.py before`), 수정 후 = 현재 코드(`after`). 합성 입력만.

| 결함 | 수정 전 | 수정 후 | 수정 위치 |
|---|---|---|---|
| G1_old_calculated_over_latest_lab_egfr | OBSERVED | NOT_OBSERVED | renal_interp.select_egfr(관측 시각 기준, 계산값 자동 우선 제거, 같은 시각 범주 충돌 = UNCERTAIN) |
| G2_uacr_units_same_threshold | OBSERVED | NOT_OBSERVED | renal_interp._persist·_acr_abnormal(각 값 자기 단위 기준 30 mg/g·3 mg/mmol) |
| G3_scr_zero_division | OBSERVED_CRASH | NOT_OBSERVED_NO_CRASH | renal_interp._scr_points(0·음수·NaN·무한대 제외) + 계약 INVALID_INPUT |
| G4_hypothesis_unknown_in_engine | OBSERVED | NOT_OBSERVED | bridge: 의사 가설 사건에 입력 시각(asserted_at) = 관측·가용 시각 |
| G5_cause_tests_fire_without_clue | OBSERVED | NOT_OBSERVED | renal_modules_v2 A21–A23 적용 조건 cause_suspected_* (원인 의심 기록 시에만) |
| G6_egfr_calc_mgdl_only | OBSERVED | NOT_OBSERVED | egfr_b04.egfr_events(계약 정규화 후 lib_07) + bridge egfr_fn·pre_normalize 연결점 |

| 가용성 집계 결함(GPT 재현 5건 + 로더) | 수정 전(v1 avail_core) | 수정 후(v2 avail_core_b04) |
|---|---|---|
| A1_future_scr_counted_as_comparable | OBSERVED | FIXED |
| A2_baseline_without_storetime | OBSERVED | FIXED |
| A3_future_uacr_in_chronicity | OBSERVED | FIXED |
| A4_empty_electrolytes_counted | OBSERVED | FIXED |
| A5_zero_nan_scr_valid | OBSERVED | FIXED |
| A6_loader_reads_unit_method_specimen | OBSERVED | FIXED |

G7(가용성 집계가 미래·빈 값·단위 불명을 포함)은 위 A1~A6 과 같은 결함 — v2 단계 A~H 로 분리 집계.
