# 다음 단계(5 가상 응답 기반 질문 선택 · 6 대안·추가 질환 · 7 제품 연결) 준비 — v0.2 기준

## 1. 재사용 가능한 질문 선택 기술(코드 확인 범위)
- BASE-19 `engine_b19.medmap_core()` / `questions()`(850–900행): 의사 가설 h vs 대안 P(x|·) 대칭 로그비 가중합(BASE-16 b16_sim 수식). 수치 질문은 h·모든 대안에 빈도(HPO band)가 있을 때만 — 81회차 감사에서 질문 생성 SUPPORTED 5/185.
- 서열 모드(한쪽 지지·다른 쪽 명시 반대일 때만) · S_C 기록 통계 보조.
- BASE-10B `info_items`(YAML, purpose CRITERIA/DIFFERENTIAL/…·resolves) + `_info_selection` — 기준 해소용 정보 항목 목록(이번에 평가 안 함).
- 일반 정보이득 비교군: `exp/base16_eval/tools/b16_sim.py`(이름만 확인 — 착수 시 본문 확인).

## 2. 이번에 확보한 재평가 구조(질문 가치 계산 입력)
- 기준별 `criteria_eval`: unknown_leaves · outcomes[x] = {T: 상태·남은 sat/unsat, F: …, decides_alone, in_min_sat} · sat_paths · unsat_paths · sat_min_cardinality · key_info_candidates(이유·확인 방법·askable)
- 전 단계 재계산: `with_hypothetical(case, obs)` → `verify()` · 조건 수준: `reevaluate_conditions(ledger, answers)`
- 확률 없음이 기본(만들지 않음). 확률이 있는 조건(HPO band, S_C)만 따로 표시해 쓰는 구조 필요.

## 3. 추가할 알고리즘
1. **결정 기반 질문 가치(확률 없이)**: 각 미확인 조건 x 의 (T 결과, F 결과)로 '판정이 확정되는 답의 수' · '남은 최소 결손 크기 감소' · 최악 경우 남은 질문 수(게임 트리 깊이, 작은 기준은 완전 탐색).
2. **확률이 있을 때**: 기대 남은 결손 크기 · 기준 상태 엔트로피 감소 — BASE-16 수식과 같은 사례에서 비교(같은 질문 예산·같은 정보).
3. **기준 밖 근거**: 진단 기준 묶음이 없는 질환은 근거 장부(직접 지지·관계 미확인)로 질문 후보 — 기준 묶음 질환과 구분 표시.
4. **상충·대기 우선 규칙**: C(상충)는 기록 재확인, 대기는 결과 확인 — 환자 질문 순위에서 분리.
5. 6단계: 근거 장부를 후보 질환마다 적용(설명 부족 소견은 비임상 후보 표시 제외 후) → 유지·대체·공존 가설.

## 4. 제품 호출에 남은 작업
- 함수: `vcore.product_adapter.review_product_body(body)` → `{…ledger, view}` (계약 `vcore-product-0.2`). 요청 = 제품 ReviewBody + 선택 `verification: {stage, reasons[]}`. 시험 P1·16.
- 남은 것: ① 제품 서버 경로 추가(사용자 승인 필요 — 제품 worktree 수정 금지 규칙) ② `verification` 필드를 의사 웹 계약에 추가(의사 웹·친구 앱 동의) ③ 화면에 view(사실 대조·근거·기준 상태·부족 조건·핵심 확인 정보) 표시 ④ 한국어 대화 추출 → 근거 장부 연결(현재 제품 추출은 시연 어휘 24개) ⑤ `previous` 이력 → 판단 갱신 비교.
