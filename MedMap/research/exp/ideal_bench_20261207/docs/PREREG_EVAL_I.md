# EVAL_I 실행 전 고정 사항(2026-12-07, DEV_I 결과만 본 상태에서 작성)

- EVAL_I(holdout B 새 표본 2,000)는 아래 방법을 **한 번만** 실행한다. 결과를 본 뒤 방법·문턱·조합·학습 모델을 바꾸지 않는다.
- 실행 방법(전부): RANDOM · IG_ALL · IG_HALT · DISC · MEDMAP · MEDMAP_NOHYP · HBIN_LR · SIM_HBIN · SIM_MARGIN · LOOK2 · HBIN2_IG · SIMH2_IG · LEARN_LIN · LEARN_TREE · LEARN_GBM · LEARN_RANK · LEARN_MLP · ORACLE1(참고).
- 문턱: 방법·질문 수별 DEV_I CORRECT 90% 분위(반박 10%) — EVAL_I 에 그대로 적용.
- 주 비교(사전 지정): 각 방법 vs MEDMAP(기존 BASE-15/16 핵심)·IG_HALT(일반 정보이득 계열) — 질문 1·3·5개 탐지율·AUROC, 사례 부트스트랩 95%.
- 대가 지표(사전 지정): 정답 대안 제시(WRONG 중 경고 & 엔진 최선 대안 = 정답).
- 학습 모델 대표 = DEV_I 질문 3개 AUROC 최고인 LEARN_*(나머지도 모두 보고). 다중 비교 보정 없음 — 최고값 선택 낙관 편향을 보고서에 명시.
- 독립 외부 평가 아님: 같은 DDXPlus 생성기·같은 k10 엔진의 내부 새 표본.
- (01:4x 추가) DEV_I 결과: 학습 대표 = LEARN_RANK(질문 3개 AUROC 0.990, 최고). EVAL_I 실행 직전 기록.
