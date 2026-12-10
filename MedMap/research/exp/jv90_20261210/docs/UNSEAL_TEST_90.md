# 봉인 TEST 해제 기록 (90회차, 2026-12-10)

- 결정: 사용자("봉인된 시험 분할을 열어 세 기능을 한 번에 최종 확인할까요?" → "진행해", 2026-12-10).
- 대상: label_wo_nbi == "TEST" 환자(jv87 cohort87.label_wo_nbi — NBI 와 겹친 TEST 포함). TEST2·SEALED_EXTPE_TEST 는 그대로 봉인.
- 노출 이력(87회차 UNSEAL_NBI_87 정정): NBI∩TEST 586명은 87회차 추출 단계에서 행이 읽혔고 개발 300건 집계에 일부 포함 — 결과 보고에 함께 적는다.
- 용도: docs/PREREG_TEST90.md 의 고정 모델·지표로 1회 평가. 이후 TEST 는 독립 평가 자료로 쓸 수 없음.
- 저장: jv90 local_protected/sealedT90/ (원 jv87 파일은 건드리지 않음).
