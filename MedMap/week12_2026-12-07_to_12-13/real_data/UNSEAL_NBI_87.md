# SEALED_NBI 봉인 해제 기록 (87회차, 2026-12-09)

- 결정: 사용자 (질문 응답 "봉인 해제하고 사용", 2026-12-09 02:5x KST)
- 대상: b19_guard.mimic4_label == "SEALED_NBI" 환자(EXP-SN-NBI 13~16회차 평가용 봉인군). MIMIC-IV-ED 에서 폐색전증·심근경색 응급실 진단 환자 전원이 이 군에 있음.
- 범위: jv87 실제 자료 평가(real87/)에서 개발·평가 분할(환자 단위 해시, seed 87)로 사용. TEST·TEST2·봉인 경로(FORBIDDEN_SUBSTR)는 그대로 봉인.
- 결과: 이후 이 환자군은 EXP-SN-NBI 의 독립 평가 자료로 쓸 수 없음(노출됨).

## 정정(2026-12-09 03:3x) — 심사(medical-ai-reviewer)로 발견
- b19_guard.mimic4_label 은 SEALED_NBI 를 다른 봉인보다 먼저 반환한다. cohort87.allowed87 이 'NBI 이면 허용' 으로 구현돼 NBI∩(SEALED_EXTPE_TEST·TEST·TEST2) 환자까지 들어갔다.
- 규모: NBI 3,362명 중 1,332명(체류 1,865) — SEALED_EXTPE_TEST 736 · TEST 586 · TEST2 <11(환자 수).
- 노출: 코호트·검사·영상·심전도 추출 스크립트가 이들 행을 읽음, 개발 분할 300건 집계(사람이 본 숫자)에 일부 포함. 평가 분할 실행(ev1)은 집계 전에 중단·무효(local_protected/invalid_ev1/).
- 조치: 허용 = NBI 를 뺀 기존 라벨이 DEV2·EXTPE_DEV·DEMO 인 NBI 환자만. 위 1,332명은 이후 모든 실행에서 제외. 해당 봉인군(SEALED_EXTPE_TEST·TEST·TEST2)의 이후 사용 시 이 노출 사실을 함께 보고해야 함.
