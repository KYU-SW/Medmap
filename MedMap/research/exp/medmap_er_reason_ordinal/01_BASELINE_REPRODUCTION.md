> EXP-MAI-008 · RUN_ID 20261113_01 · 공개 집계 v2 `outputs/s1_20261113_01/s1_ordinal_public_v2.json` 에서 생성(make_reports.py). 공개 v1 은 역산 위험으로 SUPERSEDED. 사후 설계 탐색 실험 — ER-REASON 단일 기관, 환자 192명, 평가 행 782개. 임상 성능 NOT_EVALUATED.

# 01. 기준 모델(EXP-MAI-006 D) 재현

## 설정(실제 코드 대조)
- 006 코드(`medmap_er_reason_baselines/src/bl1_models.py`)의 `load`·`with_folds`·`make_model` 을 import 해 그대로 사용(복사·수정 없음).
- EXP-MAI-006 D: 열별 TF-IDF {"analyzer": "word", "ngram_range": [1, 2], "lowercase": true, "sublinear_tf": true, "min_df": 1} → LogisticRegression {"C": 1.0, "solver": "lbfgs", "max_iter": 5000} (다항)
- 겹: sha256('EXP-MAI-005|환자키') mod 5 — 겹 사이 환자 중복 0, 내원 중복 0. 겹별 평가 행 172, 189, 146, 117, 158 / 시험 환자 39, 50, 35, 28, 40.
- 보고서 기재 설정과 실제 코드: 일치(차이 없음).

## 건별 비교(006 봉인 겹 밖 예측 vs 재학습)
| 항목 | 결과 |
|---|---|
| 행 순서 · 환자 키 · 겹 · 정답 일치 | True · True · True · True |
| 예측이 다른 행 | 0 / 782 |
| predict() 와 공통 argmax 규칙이 다른 행 | 0 |
| 확률 동점 행(BASE / ORDINAL) | 0 / 0 |
| 판정 | **REPRODUCED_EXACT** (독립 검증자가 봉인 예측으로 건별 재계산해 같은 결과 확인) |

- 성능 수치 유사성이 아니라 782행 건별 일치로 판정했다. 재학습 BASE 의 정확 일치 0.41·방향 일치 0.65·MAE 1.06 는 006 공개값과 같은 예측에서 나온 값이다.
- 같은 프로세스 2회 학습: 예측·확률 비트 일치 True. lbfgs 최대 반복 도달 — BASE 겹 0, 순서형 경계 모델 0.
- 006 실행 당시 버전·코드 해시는 기록돼 있지 않았다. 이번 실행의 버전·코드 sha256 은 봉인 `config.json` 에 남겼다.
