# EXP-01 병렬화 점검 요약(가상 환자, 자동 생성)

원자료: `parallel_check/20261028_0301/equiv/equiv.json`, `parallel_check/20261028_0233/perf/perf.json`, `parallel_check/20261028_0301/scale/scale.json`, `parallel_check/20261028_0301/mutation/mutation.json`

## 1. 직렬·병렬 동일성

- 세계: ddx_world(가상 환자, DDXPlus 근거 정의·STEP16B 우도표·A 모델), 사례 120, 기록 10320, 판정 **IDENTICAL**
- BLAS 스레드 환경: {'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
- 경로 통과량: {"trace_runs": 10320, "steps_with_active_set": 66240, "neg_answers": 36844, "value_answers": 655, "reactivations_total": 9262, "prune_steps_total": 23108, "leak_pass": 9360, "severe_miss_records": 159, "aref_steps": 2520, "reference_steps": 66240}

| 작업자 | 기록 불일치 | 실수 최대 abs 차 | 추적 동일 | 카운터 동일 | 사례 ID 동일 | τ 선택 동일 | 확인적 분석 동일 | per_case(ms 제외) | metrics(ms 제외) | subgroups | graph_stats | ms 다른 기록 수 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 0.0 | True | True | True | True | True | True | True | True | True | 10320 |
| 2 | 0 | 0.0 | True | True | True | True | True | True | True | True | True | 10320 |
| 4 | 0 | 0.0 | True | True | True | True | True | True | True | True | True | 10320 |

- 직렬 τ 선택(가상 세계, 의미 없음 — 동일성 확인용): {"tau": 0.001, "status": "SELECTED", "eligible": [0.0001, 0.001, 0.01], "tied": [0.001, 0.01]}

## 2. 실행시간·메모리(가상 환자, 같은 머신)

사례 240, 논리 CPU 12

| 조건 | 벽시계 s | 사례/s | s/사례 | 직렬 대비 배속 | 병렬 효율 | 부모 RSS MB | 작업자 PSS 합 MB | 작업자 RSS 합 MB | 시스템 사용 증가 MB |
|---|---|---|---|---|---|---|---|---|---|
| serial | 152.48 | 1.574 | 0.6353 | 1.0 | - | 215.9 | 0.0 | 0.0 | 0.2 |
| w1 | 151.14 | 1.588 | 0.6298 | 1.009 | 1.009 | 217.3 | 83.6 | 153.1 | 46.8 |
| w2 | 83.52 | 2.873 | 0.348 | 1.826 | 0.913 | 218.1 | 126.9 | 309.0 | 58.7 |
| w4 | 43.63 | 5.501 | 0.1818 | 3.495 | 0.874 | 219.1 | 182.6 | 620.6 | 112.1 |
| w6 | 31.17 | 7.7 | 0.1299 | 4.892 | 0.815 | 220.5 | 228.0 | 936.2 | 132.9 |

### SELECT 전체 예상(측정 × 가정)

| 조건 | 측정 s/사례(가상) | 가정: 실제 사례 비용 = 가상과 같음 → 평가 시간 h |
|---|---|---|
| serial | 0.6353 | 18.08 |
| w1 | 0.6298 | 17.92 |
| w2 | 0.348 | 9.9 |
| w4 | 0.1818 | 5.17 |
| w6 | 0.1299 | 3.7 |

가정: 실제 DDXPlus 사례의 사례당 비용이 가상 환자와 같다(측정 아님). 데이터 적재·집계 시간 별도.

## 3. SELECT 전체 규모 집계 메모리(가상 기록 복제)

- 기록 8811560(사례 102460 × 86)
- 열 단위 표 구성 최대: {"parent_rss_mb": 4101.1, "children_pss_mb": 0.0, "children_rss_mb": 0.0, "total_pss_mb": 4060.6, "system_used_delta_mb": 3987.0}
- 산출물 쓰기(write_all) 163.5 s, 최대: {"parent_rss_mb": 5479.6, "children_pss_mb": 0.0, "children_rss_mb": 0.0, "total_pss_mb": 5422.4, "system_used_delta_mb": 1127.0}
- per_case.parquet 65.2 MB
- 확인적 분석(B=200) 37.9 s, 최대: {"parent_rss_mb": 5014.4, "children_pss_mb": 0.0, "children_rss_mb": 0.0, "total_pss_mb": 4957.1, "system_used_delta_mb": 236.8}
- 프로세스 최대 RSS 5479.1 MB

## 4. 변이 검사

- 1차: 19/23 검출, 깨끗한 코드 rc=0

| 변이 | 상태 | 비고 |
|---|---|---|
| M01_no_dup_check | KILLED |  |
| M02_no_sort_check | KILLED |  |
| M03_no_chunk_check | KILLED |  |
| M04_counter_overwrite | KILLED |  |
| M05_aref_last_not_max | KILLED | 실제 실행 |차| 가 모두 0 이면 결과 동일 — 주입 테스트(test_aref_max_is_max_over_chunks)로 검출해야 함 |
| M06_chunk_overlap | KILLED |  |
| M07_trace_not_cleared | KILLED |  |
| M08_plans_formula | KILLED |  |
| M09_drop_noise_kw | KILLED |  |
| M10_record_key_check | KILLED |  |
| M11_row_get_default | SURVIVED |  |
| M12_record_order_check | SURVIVED |  |
| M13_count_check | SURVIVED |  |
| M14_chunk_ids_check | KILLED |  |
| M15_frame_col_order | KILLED |  |
| M16_cfg_workers_bound | KILLED |  |
| M17_cfg_check_not_called | KILLED |  |
| M18_final_no_carry | KILLED |  |
| M19_cfg_int_type | KILLED |  |
| M20_aref_reset_shared | SURVIVED | 작업자 내 누적 최대가 구간 최대보다 크거나 같을 뿐 전체 최대는 같음 — 동치 변이 가능(전체 최대 불변) |
| M21_slice_index | KILLED |  |
| M23_group_write_slice | KILLED |  |
| M22_index_bounds | KILLED | list 자체가 IndexError — 음수/초과 인덱스 동치 가능 |

- 생존 변이 테스트 보강 후 재검사: 3/4 검출, 깨끗한 코드 rc=0

| 변이 | 상태 | 비고 |
|---|---|---|
| M11_row_get_default | KILLED |  |
| M12_record_order_check | KILLED |  |
| M13_count_check | KILLED |  |
| M20_aref_reset_shared | SURVIVED | 작업자 내 누적 최대가 구간 최대보다 크거나 같을 뿐 전체 최대는 같음 — 동치 변이 가능(전체 최대 불변) |
