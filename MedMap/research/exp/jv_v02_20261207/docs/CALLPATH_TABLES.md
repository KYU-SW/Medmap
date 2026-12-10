# 공통 함수 실제 호출 경로(계수기, 합성 사례 실행)

| 공통 함수 | 호출한 곳(모듈:함수 → 횟수) |
|---|---|
| vcore.core.verify | vcore/qvalue.py:simulate → 42<br>jv/differential.py:_alt_ledger → 20<br>jv/pipeline.py:run2 → 3<br>jv/pipeline.py:cited_only_ledger → 2 |
| vcore.timepolicy.parse | vcore/timepolicy.py:cmp → 1128<br>vcore/timepolicy.py:status → 1108<br>vcore/b10_adapter.py:build_request → 662<br>vcore/timepolicy.py:sort_key → 462<br>vcore/instances.py:instance_id → 436<br>vcore/factcheck.py:check → 67<br>vcore/core.py:verify → 67<br>jv/followup.py:<lambda> → 4<br>jv/followup.py:_plus_hours → 2 |
| vcore.timepolicy.annotate | vcore/evidence.py:review → 67<br>vcore/b10_adapter.py:build_request → 67<br>vcore/core.py:validated_view → 67<br>vcore/factcheck.py:check_one → 26 |
| vcore.timepolicy.status | vcore/timepolicy.py:annotate → 702 |
| vcore.timepolicy.time_order | vcore/timepolicy.py:status → 554<br>vcore/instances.py:repeat_status → 5 |
| vcore.timepolicy.cmp | vcore/timepolicy.py:time_order → 559<br>jv/followup.py:find_followup → 4<br>vcore/instances.py:repeat_status → 2 |
| vcore.instances.build | vcore/evidence.py:review → 67<br>vcore/b10_adapter.py:build_request → 67<br>vcore/factcheck.py:check_one → 26 |
| vcore.core.validated_view | vcore/core.py:verify → 67 |
| vcore.criteria_logic.criterion_roles | jv/pipeline.py:reasons_of → 3 |
| vcore.criteria_logic._repeat_count | vcore/criteria_logic.py:expand_repeats → 1 |
| vcore.instances.distinct_collections | jv/followup.py:find_followup → 2<br>vcore/criteria_logic.py:_repeat_count → 1 |
| vcore.instances.repeat_status | vcore/instances.py:distinct_collections → 3<br>jv/followup.py:find_followup → 2 |
