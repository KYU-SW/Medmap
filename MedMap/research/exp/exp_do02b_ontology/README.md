# EXP-DO-02B 범용 의료 온톨로지 (연구용, 임상 성능 주장 없음, 합성 환자만)

테스트: `cd tests && PYTHONDONTWRITEBYTECODE=1 ~/ai_env/bin/python -m unittest discover -s . -p "test_*.py"` (88개)

| 산출물 | 파일 |
|---|---|
| 1 기존 구현 감사 | docs/EXISTING_AUDIT.md |
| 2 공식 온톨로지·표준 비교표 | docs/OFFICIAL_ONTOLOGY_COMPARISON.md |
| 3·4·5 스키마·관계 제약·출처 구조(+기술 비교) | ontology/schema.py, docs/SCHEMA.md |
| 6 46개 관계 변환기 | ontology/migrate_relations.py, docs/MIGRATION_REPORT.md |
| 7 표준 코드 매핑 인터페이스 | ontology/codes.py, tools/extract_official_ids.py, modules/official_ids_20261124.json |
| 8 질병 계층 로더 | ontology/store.py, ontology/builder.py, modules/*.yaml |
| 9 환자별 KG 생성기 | ontology/patient_kg.py |
| 10 질의·추론 Q1~Q15 | ontology/query.py |
| 11 M3·M4 어댑터 | ontology/m3m4_adapter.py |
| 12 검증기 A~G | ontology/validators.py |
| 13 다른 질병 모듈 | modules/lung_cancer.yaml, ckd_iron_deficiency.yaml, other_combinations.yaml |
| 14 합성·회귀 테스트 | tests/ |
| 15 확장성 | scalability/bench_scalability.py, scalability/results_20261124_181137.json, docs/SCALABILITY.md |
| 16 구현 수준·한계 | docs/IMPLEMENTATION_LEVEL.md |
| 기타 | ontology/data_guard.py(감사 훅 차단), ontology/export_rdf.py(Turtle 내보내기, 추론 없음) |
