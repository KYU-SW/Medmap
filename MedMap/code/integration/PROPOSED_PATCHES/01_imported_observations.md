# 승인 대상 01 — 가져온 관측을 '쓴 질문'으로 세지 않기 (미적용)

- 대상 파일(기존): `medmap/api.py` `_questions_used`, `medmap/serialization.py`(세션 필드 추가 시)
- 문제(시험 `S11.test_known_gap_imported_observations_count_as_questions` 로 재현): MM2 에서 관측 6개 → `questions_used=3`, `BUDGET_REACHED`. 엔진은 질문하지 않았다.
- 원인: 제품은 "세션 시작 = 정확히 k개 관측"을 가정하고 `n_additional − k` 로 질문 수를 센다(`api.py` 주석에 한계로 명시).
- 선택지(하나를 팀이 결정):
  1. 세션에 `imported_question_ids`(선택 필드)를 추가하고 `_questions_used = n_additional − k − len(imported)` 로 계산. 세션 스키마 변경 → `medmap-session-v1` 호환 유지 여부 결정 필요.
  2. 제품 코드는 그대로 두고, 의사 화면에서 MM2 세션은 '가져온 자료 — 질문 예산 해당 없음'으로 표시만(통합 계층에서 `next_information` 을 덮어씀). 엔진 학습 조건 밖이라는 표시는 유지.
  3. 현행 유지 + 문서화(지금 상태).
- 영향: 1은 세션 직렬화·프런트 sanitize·기존 시험 수정 필요(범위 큼). 2는 통합 계층 새 파일만. 
- 권고: 2(기말 전), 1은 기말 이후.
- 이 문서는 diff 를 적용하지 않았다.
