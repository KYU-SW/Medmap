> EXP-MAI-010 · RUN_ID 20261116_02 · 공개 집계 `outputs/rc1_20261116_02/rc1_public.json` 에서 생성(make_reports.py). 연구용 점수 — ER-REASON 전문가 점수 예측 모델(EXP-MAI-006 D, 정확 일치 약 0.41) 출력, 임상 판단 아님. 합성 문장에 정답 없음. '증가 쪽'은 사전 지정 언어적 참조 방향이며 임상 정답이 아니다. 사후 설계 읽기 전용 분석.

# 01. 실제 모델 입력 및 점수 선택 경로

경로: CT 판독 정정 → 유효 버전 선택(replay) → `used.content` → `DModel.predict()` → 열별 TF-IDF(후보·근거) → 다항 로지스틱 → 다섯 점수 확률 → 최대 확률 점수(동점이면 더 음수).

## 재현
| 문장 | 저장 대비 최대 확률 차 | 저장 점수 | 재현 점수 |
|---|---|---|---|
| R1 | 0.000000 | -2 | -2 |
| R2 | 0.000000 | -2 | -2 |

저장 결과 파일 sha256 `023d30917e6f7040ae7e2917140254364d87b6278f43f625bbfa91d1c5f81cb7`. 모델: EXP-MAI-006 D (EXP-MAI-008 재현 저장본) fold0 sha256:0f6baf0aa36b. 겹 1~4 상태: {'1': 'LOADED', '2': 'LOADED', '3': 'LOADED', '4': 'LOADED'}.

## 점검 항목(11/11 참)
| 항목 | 결과 |
|---|---|
| stored_probs_reproduced(|Δ|≤5e-5) | True |
| demo_call_path(assess∘replay)_equals_stored | True |
| replay_used_content_R1_R2_distinct | True |
| candidate_text_same | True |
| class_order_-2..2 | True |
| manual_softmax_equals_predict_proba | True |
| argmax_equals_pipe_predict | True |
| evidence_feature_vectors_differ | True |
| candidate_block_identical | True |
| adapter_repeat_identical | True |
| fold0_hash_two_sources_equal | True |

판정 H7 실제 입력·특징 변환 구현 오류: **CONTRADICTED** — 점검한 항목에서 구현 오류 없음(오류 없음의 증명 아님); DModel.predict 는 입력마다 새 DataFrame 을 만들고 상태를 저장하지 않음(코드 검토 메모, 판정 항목 아님).

- 두 문장은 실제로 다르게 전달됐고, 후보 이름은 같으며, 근거 특징 벡터는 다르고 후보 블록은 같다. 이전 문장이 남는 캐시 경로는 없다(코드 검토). 클래스 순서와 최대 확률 선택이 실제 `predict` 와 일치한다.
- 입력 경로·변환·점수 선택에서 구현 오류는 발견되지 않았다(점검 항목 한정).
