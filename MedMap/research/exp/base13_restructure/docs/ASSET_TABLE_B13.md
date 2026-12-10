# BASE-13 ① 기존 자산 통합표 (2026-12-03, 76회차)

새 감사 아님. 기존 감사 6개를 합친 표.
- 기준표: BASE-01 25기능 감사 `exp/base01_audit/FEATURE_STATUS.csv`(2026-11-29)
- 갱신 근거: BASE-02~12F 결과(인수인계 §131~§137), BASE-12A/B 감사(§137-3), 75회차 전체 진단·과거 실험 자산 목록(§137-1), 제품 #/consult 1일차(프로젝트 메모리 consult-demo-day1-2026-12-03)
- 이전 감사 중 §33 통합 제품 감사(2026-09-26)·§93 EXP-00 준비 감사(2026-10-26)는 BASE-01 이 대체(내용 포함)
- 수치는 기존 결과 문서에서 옮김(이번 재실행 없음). 성능 칸의 '합성'·'개발 자료'는 독립 성능 아님.

열 정의
- **작동**: 실행 가능 코드가 있고 시험 통과 기록이 있음(O) / 일부(△) / 없음(X)
- **성능 확인**: 실데이터 독립 시험(독립) / 실데이터 개발 자료(개발) / 합성(합성) / 없음
- **연결**: 다른 기능·제품 화면과 실제로 이어짐(연결) / 연구 안에서만(연구 내) / 없음
- **재사용**: 이번 시간순 CDSS 연구에 그대로(재사용) / 수정 후(수정) / 쓰지 않음(폐기·보류)

## 1. 기본 CDSS 25기능

| # | 기능 | 작동 | 코드 위치(주) | 성능 확인 | 연결 | 재사용 |
|---|---|---|---|---|---|---|
| 1 | 환자 음성·텍스트 입력 | O | `~/medmap/medmap/{speech,stt_stream,stt_worker}.py` | 지연 게이트 PASS · 실환자 인식 정확도 없음 | 제품 연결 | 보류(이번 연구는 음성 없이 시간순 재생) |
| 2 | 증상 추출·구조화(한국어) | △ | `~/medmap/medmap/intake/mapper.py` · STEP29.2 NLU | 합성 P 0.963·R 0.611 · STEP29.2 RECOVERY_PASS(합성) | 제품 연결(DDXPlus 문항 공간) | 보류(MIMIC 은 영문 구조화 자료) |
| 3 | 문맥·부정·과거·불확실성 | △ | mapper · 02A · context_cc(v3) | 합성 NEG P 0.958 | 제품 일부 | 보류 |
| 4 | 기존 질병·과거 병력 | △ | `exp/base12_eval_design/tools/prior_codes_b12c.py`(이전 입원 ICD as-of) | 개발·독립 시험(BASE-12C)에 입력으로 사용 | 연구 내 | **재사용**(T0 정보) |
| 5 | 가족력·약물·생활습관 | △ | 02A 표지 · t2d04a 약 전제 | 없음 | 없음 | 수정(처방·emar 시각 입력 필요) |
| 6 | 49질환 감별 모델(DDXPlus) | O | `~/medmap/medmap/diagnosis.py` | STEP16B holdout(합성) · BASE-11 상위1/3 1.00(MODEL_k10, 공식 입력) | 제품 연결 | **재사용**(DDXPlus 정적 기준선) |
| 7 | 의사 잠정 진단 입력 | △ | `~/medmap/medmap/doctor_view.py` · `exp/base02_integration/hypothesis.py` | 없음(실데이터에 의사 가설 원천 없음) | 제품은 입력·잠금만 | 수정(정답 원천 확보가 선결 — ③) |
| 8 | 검사 결과 입력 | △ | `exp/base04_lab_interp/{labresult_b04,adapter_lab_b04}.py` · `exp/base12_eval_design/tools/build_t24_inputs_b12c.py` | 개발·독립 시험 입력(storetime ≤ T) | 연구 내 · 제품 #/consult 는 시뮬레이션 | **재사용**(시점별 입력) |
| 9 | 검사 단위·기준값 해석 | O | `exp/base04_lab_interp/{lab_interp_b04,egfr_b04,lab_trend_b04}.py` · 카탈로그 30개념 | 합성 시험 39·변이 21 · 실데이터 가용성 집계 | 연구 내 | **재사용** |
| 10 | 영상·병리 소견 | X | 없음(판독문 시각·라벨만) | 없음 | 없음 | 보류 |
| 11 | 의료 온톨로지 | △ | 02B 온톨로지(55종·관계 41) | 합성 시험 88 | 연구 내 | 보류 |
| 12 | 환자별 지식 그래프 | △ | 02B patient_kg · 03A · md04(3벌 중복) | 실데이터 실행(DO-04~08) · 판별력 없음(DO-08 AUROC 0.496) | 연구 내 | 폐기(중복 · 성능 없음) |
| 13 | 질병별 진단 기준·지식 | O | `exp/base10b_general/{registry_b09,engine_b09}.py` · L3 11질환 | 개발(Demo 5질환 민감 0.39/특이 0.93) | 제품 api_cdss(BASE-11) | **재사용**(정적 CDSS 본체) |
| 14 | 세부 유형·중증도 | △ | AKI 병기(base03·07b2) · COPD 악화 중등도 | pyAKI 공개 12체류 병기 일치 0.926(D2, 개발 노출) | 연구 내 | 재사용(AKI 한정) |
| 15 | 의사 진단 지지 근거 | △ | `exp/base05_dx_review/dx_review_b05.py` | 합성 · DO-08 PE SUPPORTED 판별력 없음 | 연구 내 | 수정 |
| 16 | 의사 진단 반박 근거 | △ | 같은 곳(WEAKENS) · B11F refute | 합성 · F1 제거 효과 0 | 연구 내 | 수정 |
| 17 | 진단과 모순되는 검사 | △ | B11F contra(`exp/base11_combo/combo_b11.py`) | F1: 효과 = CKD 한정 단순 규칙과 동일 | 제품 api_cdss | 폐기(독자 주장) · 단순 규칙은 대조군으로 재사용 |
| 18 | 아직 확인 안 한 정보 | △ | 가용성 v3(SOURCE_UNCHECKED vs ABSENT) · `exp/base06_info_select` | 실데이터 가용성 집계 · BASE-07A 150명 | 연구 내 | **재사용**(미관측 ≠ 음성 규칙) |
| 19 | 감별진단(대안) | △ | `exp/base10b_general/suspicion_b10b.py` · `exp/base11_combo/suspicion_b11.py` | 개발 Demo 의심 포함 0.52 · DDXPlus 상위3 0.32(공식 입력) | 제품 api_cdss | 재사용(기준선) |
| 20 | 추가 질문 선택 | O | `~/medmap/medmap/next_information.py`(정보이득) | STEP16B 1문항 회복 0.459 vs 무작위 0.053(합성 holdout) | 제품 연결 | **재사용**(DDXPlus 다음 질문 기준선) |
| 21 | 추가 검사 선택·목적 설명 | △ | `exp/base06_info_select/info_select_b06.py` · `exp/base10b_general/info_select_b10a.py` | 합성 13사례(연구자 기준 — 순환 위험) · BASE-07A 150명 집계 | 연구 내 · 제품 #/consult 시뮬레이션 | 수정(MIMIC 에서 안 한 검사 결과 없음 — 평가 설계 필요) |
| 22 | 검사·치료 안전성 | △ | t2d04a · base03 renal_safety | 합성만 | 연구 내 | 보류 |
| 23 | 시간별 상태 변화 | △ | `exp/base05_dx_review/timeline_b05.py` · as-of 정책(storetime) · EXP-03 시간순 증거 | 합성(8시점 소급 0) · DO-07 시점 감사 | 연구 내 | **재사용**(시간순 재생 골격) |
| 24 | 진단 재평가 | △ | IG 답변 후 재계산(제품) · 하이브리드 v1~v5(합성) · DO-06~08 시점별 | 합성 · 개발 집계 | 일부 | 수정(반복 CDSS 기준선으로) |
| 25 | 환자·의사 화면·백엔드 | O | `~/medmap-worktrees/cdss-integration/medmap-web/src/consult/` · `integration/medmap_integration/api_cdss.py` | 브라우저 23/23 · 웹 326 · 통합 81(UI 시험) | 연구 엔진(BASE-11) 실제 호출 | 제품 세션 담당 — 인터페이스만 |

요약: 작동 O 6 · △ 18 · X 1. **실데이터 독립 시험을 거친 기능 = 0**(BASE-12C 독립 시험은 AKI 규칙 묶음 M12 의 결과이지 개별 기능 검증 아님, 성공 조건 완전 충족 아님).

## 2. 기능 밖 연구 자산(평가·재현)

| 자산 | 위치 | 상태 | 재사용 |
|---|---|---|---|
| MIMIC-IV 3.1 시험군 잠금·분할 가드 | `exp/base12_eval_design/tools/{split_guard_b12c,split_guard_test2}.py` | TEST 사용 완료(재사용 금지) · TEST2 잠금·미개봉 | **재사용**(새 실험도 이 가드 통과) |
| T24 입력 생성·채점·환자 군집 붓스트랩 | `exp/base12_eval_design/tools/{build_t24_inputs,predict_t24,score_t24}_b12c.py` | 작동 | **재사용**(단일 시점 → 다시점으로 확장) |
| KDIGO-SCr 정답(a 이전·b 이후) | `exp/base12e_aki/tools/e3_kdigo_ref_b12e.py` | 작동 · (a)는 입원 초기 SCr 규칙과 순환 | 재사용((b) 이후 발생만) |
| NHS AKI 알고리즘(부분 구현) | `exp/base12f_novelty/tools/f2_score.py` | 개발 a 0.684/정밀 0.98 | 재사용(외부 기준선 — '부분 구현' 표기) |
| BASD 재현(DDXPlus) | `exp/base11_combo` · BASD 학습 기록 §136-2 | holdout A GTPA@1 66.11 vs 논문 67.71 | 재사용(탐색적 비교만) |
| pyAKI 재현 | `exp/base07b2_aki_state` · `exp/base07b_public_eval` | 공개 12체류 병기 0.9686 vs 논문 0.9771 | 재사용(AKI 과제 한정) |
| BASE-12D 증거 연결·증상 의심 규칙 | `exp/base12d_ddxplus` | 개발 상위3 0.32 → 0.80 | 재사용(DDXPlus 기준선 후보) |
| STEP16B 분할·IG 엔진 | `exp/step16b_next_information_validation` · `~/medmap/medmap/next_information.py` | holdout 1회 소진 | **재사용**(개발 분할만) |

## 3. 시험 자료 상태(정정 포함)

| 자료 | 상태 | 이번 연구 |
|---|---|---|
| MIMIC BASE-12C TEST(86,337명) | 1회 사용 완료 | 사용 금지 |
| MIMIC TEST2(128,704명) | 잠금·미개봉 | 설계 확정 전 열지 않음 |
| DDXPlus 공식 test | **STEP13B 에서 1회 개봉됨**(인수인계 §2 2026-10-26 행) — 75회차 '미개봉' 기록은 오류 | 독립 시험으로 재사용 금지 |
| DDXPlus 공식 validate | STEP14·15·16A 반복 사용 | 사용 금지 |
| DDXPlus STEP16B holdout | 1회 소진 · STEP17A holdout 별도 | 개발용만 |
| 새 독립 비교 | 미사용 자료 별도 확보 필요 | 미정 |
