# BASE-06 잔여 결함 수정(BASE-07A §1) — 수정 전·후(합성)

재현: `base06_info_select/repro/repro_b06_defects.py before|after` → `outputs/repro_b07a_{before,after}.json`. 수정 전 코드 사본: `base06_info_select/outputs/before_b07a/`.

| 결함 | 수정 전 | 수정 후 |
|---|---|---|
| E1 실제 체중(50 kg)이 있어도 소변량 시나리오 70 kg | ≥0.5 mL/kg/h 8h→ABSENT; <0.5 mL/kg/h 8h→ABSENT; <0.5 mL/kg/h 13h→ABSENT; <0.3 mL/kg/h 25h→PRESENT; 무뇨 13h→PRESENT | ≥0.5 mL/kg/h 8h→ABSENT; <0.5 mL/kg/h 8h→PRESENT; <0.5 mL/kg/h 13h→PRESENT; <0.3 mL/kg/h 25h→PRESENT; 무뇨 13h→PRESENT |
| E2 CKD 만성성에 AKI 7일 기저치 항목(PAST_SCR) 사용 | 후보 ['PAST_EGFR', 'PAST_SCR'] | ['PAST_EGFR'] |
| E3 전해질 안전성 확인이 판단 변화 없음으로 4등급 | S05 [{'tier': 4, 'value': 'NO_CHANGE_ANY_SCENARIO', 'state': 'UNKNOWN'}], S12 [{'tier': 4, 'value': 'NO_CHANGE_ANY_SCENARIO', 'state': 'UNKNOWN'}] | S05 [{'tier': 'S', 'value': 'NO_CHANGE_ANY_SCENARIO', 'state': 'UNKNOWN'}], S12 [{'tier': 'S', 'value': 'NO_CHANGE_ANY_SCENARIO', 'state': 'UNKNOWN'}] |
| E4 근거·가설 혼합 검토 권고 누락 | [] | ['do:CONSIDER:test_mixed_review_b07@HYP'] |
| E5 같은 등급 id 순 상위 3개 | top [['URINE_OUTPUT', 1, 'RECORD_REVIEW'], ['DIALYSIS_HISTORY', 2, 'RECORD_REVIEW'], ['REPEAT_SCR', 2, 'REPEAT_TEST']], 묶음 표시 없음 | 묶음 [(1, ['URINE_OUTPUT'], False), (2, ['DIALYSIS_HISTORY'], False), (2, ['REPEAT_SCR'], False)] |

시험: BASE-06 29개 통과(E1~E5 시험 4개 추가, S12 기대값 변경 — 사유 tests/expected_b06.yaml 머리). 변이 20/20(N16~N20 = E1~E5 되돌림, N11 은 E5 이후 등가 변이가 되어 '재사용 묶음 뒤집기'로 교체 — 이전 결과 outputs/mutation_b06_run3_19of20.json 보존).
