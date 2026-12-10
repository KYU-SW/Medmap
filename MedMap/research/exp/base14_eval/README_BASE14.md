# MedMap BASE-14 제출본 (2026-12-04)
- REPORT_BASE14.md — 최종 보고(결론·표·한계·발표 문구)
- outputs/TABLES_B14.md — 전체 표(결과 JSON 에서 자동 생성: tools/make_report_b14.py)
- figures/fig1~5 — 발표·판넬 그래프(평가 자료 종류 표기)
- tools/ — e1_basic(기본 CDSS) · e2_combo(복합질환 합성 v2) · e3_build/e3_add_ed/e3_model(MIMIC PE 시간 기반) · e4_question(다음 질문) · make_report_b14
- outputs/e1·e2·e3·e4 — 집계 결과 JSON(환자 단위 없음)
제외: local_protected/(MIMIC 환자 단위), 예측 원본 jsonl·표본 CSV(용량·DDXPlus 원자료 행), MIMIC 원문.
재현: BASD 포획은 ~/medmap_b11_external(공식 구현, BASE-11 가중치) — infer_b14*.sh · shim/infer_basd_capture_nocheck.py(복합 합성용 입력 검사 우회).
