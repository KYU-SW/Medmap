# BASE-19 엔진 설정 목록 (79회차, 2026-12-05)

기본값은 '기존 평가와 같은 조건'을 지키기 위해 바꾸지 않은 값. 최종 후보는 연결을 모두 켠 값(모듈 제거 실행 tools/run_79_modabl.sh 와 같음).
최종 확정은 DEV 비교 결과로 사용자 지시 순서(원인 분리 → 연결 완료 → 제거 실험 → 순위·결합 선택 → G0~G8 → 성능 유지)에 따른다.

| 설정(환경변수 / 속성) | 기본값 | 최종 후보 | 뜻 |
|---|---|---|---|
| B19_LAB_VERSION | v3 | v5 | 검사 통계 표(v1 lab_lik 78회차 · v2 · v3 정성 상태·부등호 구간 · v4 부등호 관측 최솟값 하한(보존용) · v5 근거 확인 하한만 + 미생물 MICRO) |
| B19_KSEL | stats/k_selected_dev.json | stats/k_selected_dev_v5.json | 환자군별 k(개발 자료 5분할 선택) |
| B19_LAB_K · B19_CC_K · B19_SC_K | 없음(DEV 선택 k) | 없음 | 고정 k(원인 분리 전용) |
| B19_QUAL | 0 | 1 | 정성 검사 결과 추론 연결 · 자유문 부등호 보존 · 검사명 잘림 방지 · 미생물 대응 |
| B19_SENSE_CTX | 1 | 1 | 검사 결과 문맥의 약물 다의어 → 검사(13:4x 부터 적용) |
| B19_SC | 0 | 1 | 증상 기록 통계 S_C(질문·근거 비교) |
| B19_GRAPH | 없음 | DEV G0~G8 비교 후 결정 | 환자 그래프(설명 기준 = 의사 판단 + 기존 질환) 판단 연결 |
| doctor_link (B19_DOCLINK) | prefer_kb | prefer_kb2 | 의사 판단 연결(모호 표현은 의미 묶음이 1개일 때만) |
| lit_mode | exclude | DEV 비교 결과(현재 이점 없음) | 문헌 단독 후보 |
| dedup_mode | exact | exact | 공식 동일 관계만 중복 정리 |
| dep_mode | indep(같은 관측 1개는 항상) | DEV 비교 후 | 근거 의존성(raw 는 원인 분리 전용, 최종 금지) |
| prior_lambda | 0.25 | 연결 완료 뒤 DEV 재선택 | 기록 빈도 가중 |
| use_criteria | True | True | BASE-11 경로 |
| ablate · B19_ABLATE_MODULES · B19_EF_METHOD | 없음 · 없음 · 04B-B0 | 제거 실험 전용 | 출력 단위·내부 모듈 제거, 판정 방식(B6s 비교) |
| as_of (입력) | 없음 | 판단 시점 있는 자료에서 사용 | 04B 공통 시간 처리(temporal_b19) |
| use_kg_generic | True | True | EXP-DO-04 일반화 환자 그래프 출력(판단 반영은 B19_GRAPH) |
