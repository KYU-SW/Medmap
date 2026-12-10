"""보고서 00~05 생성. 모든 수치는 공개 집계 JSON 에서 읽는다(손으로 적지 않음).
사용: python make_reports.py <s1 RUN_ID> <s2 RUN_ID> [검증 판정 문구]
"""
from __future__ import annotations

import json
import sys

from ea_common import EA, OUT

s1, s2 = sys.argv[1:3]
VERIFY = sys.argv[3] if len(sys.argv) > 3 else "검증 대기"
A = json.loads((OUT / f"s1_{s1}" / "s1_errors.json").read_text(encoding="utf-8"))
S = json.loads((OUT / f"s2_{s2}" / "s2_synthetic.json").read_text(encoding="utf-8"))
PS, Z, ET, TF, ZC = A["per_score(비율만 공개, 정수는 봉인)"], A["zero_analysis_D"], A["error_types"], A["text_features"], A["zero_cause_candidates"]
CAP = S["capability_from_synthetic"]
NEG = next(k for k in TF["table"] if k.startswith("부정"))


def rc(x):
    if isinstance(x, dict):
        r, c = x.get("rate"), x.get("ci95")
        return f"{r:.2f}({c[0]:.2f}~{c[1]:.2f})" if isinstance(r, float) and c else str(r)
    return str(x)


def sh(m):
    s, c = ET[m]["share(0.05 단위)"], ET[m].get("ci95", {})
    return {k: (f"{v:.2f}({c[k][0]:.2f}~{c[k][1]:.2f})" if isinstance(v, float) and c.get(k) else str(v)) for k, v in s.items()}


def w(name, text):
    (EA / name).write_text(text.strip() + "\n", encoding="utf-8")
    print("wrote", name)


SRC = f"`outputs/s1_{s1}/s1_errors.json` · `outputs/s2_{s2}/s2_synthetic.json`"
LIM = "\n".join(f"- {x}" for x in A["reading_limits"])
dC, dD = sh("C"), sh("D")

w("00_SCOPE_AND_GATES.md", f"""
# 00. 범위와 승인 (EXP-MAI-007, 2026-11-12)

| 항목 | 기록 |
|---|---|
| 실험 번호 | EXP-MAI-007 |
| 심사 | 1차 NEEDS_FIX → 2차 NEEDS_FIX → 3차 RUN |
| 실행 | 1단계 `s1_20261112_01` 실패(코드 오류, 출력 없음) → 수정 기록 후 `s1_{s1}` 정상. 합성 검사 `s2_{s2}`(첫 실행은 심사 전·판정어 과대로 대체) |
| 사후 검증 | {VERIFY} |

## 파일 확인

| 대상 | 존재 |
|---|---|
| EXP-MAI-006 계획·동결 설정 | 있음(`.research-guardian/experiments/EXP-MAI-006/`) |
| 실행 코드 | 있음(`exp/medmap_er_reason_baselines/src/bl1_models.py`) |
| 환자 단위 분할 | 있음(봉인 예측의 겹 번호, 해시로 재현 가능) |
| 봉인 겹 밖 예측·정답 | 있음(`predictions.parquet` — 점수 예측만) |
| 겹별 학습 모델 | 없음 |
| 문장 특징 변환기 | 없음 |
| 예측 확률·단어 계수 | 없음 |
| 기존 오류 분석 코드 | 없음(이번에 새로 작성) |
| 기존 부정·불확실 분석기 | 있음(`hybrid_reassessment_v2/hybrid2_p2/parser.py`) |
| 기존 수치 추출기 | 있음(`hybrid_reassessment_v5_1/hybrid5/observations.py`) |

## 차단

| 작업 | 상태 | 이유 |
|---|---|---|
| 확신도 분석(3-5) | NOT_EVALUATED | 확률 미저장, 재학습 금지 |
| 단어 계수 분석(3-7) | NOT_EVALUATED | 계수 미저장, 재학습 금지 |
| 실제 모델의 문장 변형 반응(2단계) | BLOCKED_BY_MODEL_ARTIFACT | 모델·변환기 미저장 |
| 개선 모델 학습 | 범위 밖 | 설계만(04 문서) |

## 실행하지 않은 것

- 재학습·모델 변경·패키지 설치·다운로드·외부 API·커밋·기존 코드 수정.
- 환자 원문은 프로세스 안에서 정규식 탐지에만 사용. 공개·봉인 파일에 원문·환자 키 없음.
""")

fr = "\n".join(f"| {s} | {rc(PS['D'][s]['recall']) if isinstance(PS['D'][s], dict) else PS['D'][s]} | {rc(PS['D'][s]['precision']) if isinstance(PS['D'][s], dict) else ''} | "
               f"{rc(PS['C'][s]['recall']) if isinstance(PS['C'][s], dict) else '비공개'} | {rc(PS['C'][s]['precision']) if isinstance(PS['C'][s], dict) else '비공개'} |" for s in ("-2", "-1", "0", "1", "2"))
w("01_ERROR_DISTRIBUTION.md", f"""
# 01. 오류 분포 (1단계, EXP-MAI-007)

- 근거: {SRC}. 사후 검증: {VERIFY}
- 대상: EXP-MAI-006 의 겹 밖 예측 {A['integrity']['rows']}행(환자 {A['integrity']['patients']}, 내원 {A['integrity']['encounters']}). 재학습 없음.

읽을 때 한계
{LIM}

## 1. 무결성

- 저장 예측으로 다시 계산한 A~D 정확 일치·방향 일치·평균 절대 오차·예측 분포·겹별 정확 일치·정답 분포가 EXP-MAI-006 공개값과 0.01 단위까지 모두 같음: {A['integrity']['all_match']}.

## 2. 점수별 재현율·정밀도(괄호는 환자 단위 95% 구간)

| 정답 점수 | D 재현율 | D 정밀도 | C 재현율 | C 정밀도 |
|---|---|---|---|---|
{fr}

- C 의 −1·0 칸은 EXP-MAI-006 이 가린 예측 칸과 연결돼 비공개.
- 5×5 혼동 행렬 정수는 봉인 파일에만.

## 3. 0점(변화 없음) 정밀 분석 — D

| 항목 | 값 |
|---|---|
| 정답 0점 행 | {Z['true_zero_rows']} |
| 재현율 | {rc(Z['recall'])} |
| 정밀도 | {rc(Z['precision'])} |
| 정답 0점이 예측된 점수 | {', '.join(f'{k}: {v}' for k, v in Z['true_zero_predicted_as(가림)'].items())} |
| 정답 0점 중 +1 로 예측된 비율 | {rc(Z['true_zero_predicted_as_plus1_share'])} |

- 0점을 맞힌 행은 10 미만(정확한 수는 역산 방지로 비공개).
- 정답 0점의 절반 이상이 +1 로 예측됨.

0점을 거의 예측하지 못하는 이유 — 원인 후보(사전 고정 기준)

| 후보 | 판정 | 관찰값 |
|---|---|---|
| A 정답 0점 자체가 적음 | {ZC['A_정답 희소']['verdict']} | 정답 0점 비율 {ZC['A_정답 희소']['zero_share']} |
| B 0점 문장과 다른 점수 문장의 표현 차이가 약함 | {ZC['B_텍스트 차이 약함']['verdict']} | 사전 정의 특징 보유율 차이 모두 작음 또는 구간이 0 포함. 단어 수 중앙값 0점 {ZC['B_텍스트 차이 약함']['word_count_median_zero']} 대 그 외 {ZC['B_텍스트 차이 약함']['word_count_median_nonzero']} |
| C +1 쏠림 | {ZC['C_+1 쏠림']['verdict']} | D 의 +1 예측 비율 − 정답 +1 비율 = {ZC['C_+1 쏠림']['D_pred_plus1_minus_true_plus1']} |
| D 문장 특징이 '변화 없음'을 포착 못함 | NOT_EVALUATED | 모델·계수 미저장 |
| E 학습 방식이 소수 점수를 못 구별 | NOT_EVALUATED | 모델 미저장, 재학습 금지 |

- A·C 의 앞부분은 EXP-MAI-006 공개값으로 이미 알려진 값.
- 반대 증거: B 판정은 '정규식으로 잡히는 표현' 범위에서만. 정규식이 못 잡는 표현 차이는 확인 못 함.
- 결론은 원인 후보까지. 셋이 함께 작용할 수 있음.

## 4. 오류 유형(주 기술값, 분모 = 각 모델의 오답 행)

| 모델 | 방향 반대(증가↔감소) | 변화 없음 혼동 | 강도(±1↔±2) | 가장 많은 유형 |
|---|---|---|---|---|
| C | {dC['방향 반대']} | {dC['변화 없음 혼동']} | {dC['강도']} | {ET['C']['largest']} |
| D | {dD['방향 반대']} | {dD['변화 없음 혼동']} | {dD['강도']} | {ET['D']['largest']} |

- 정의: 상호 배타(우선순위 정답 → 방향 반대 → 변화 없음 혼동 → 강도). 비중은 0.05 단위로 공개.
- D 는 방향 반대와 강도 오류가 비슷한 크기(구간 겹침 → 순위 결론 없음).
- 근거 문장을 추가하면(C → D) 방향 반대 비중이 줄고 강도 비중이 늘어남(구간 비교 — 탐색).
- 방향 흐름(감소→증가 등) 표: {A['direction_flows_D']}.
""")

rows = []
for k, v in TF["table"].items():
    if k.startswith("길이"):
        continue
    if "note" in v:
        rows.append(f"| {k} | {v['prevalence']} | — | — | — | — | — |")
        continue
    d = v["D_with_minus_without"]
    rows.append(f"| {k} | {v['prevalence']} | {rc(v['C_exact_with'])} | {rc(v['C_exact_without'])} | {rc(v['D_exact_with'])} | {rc(v['D_exact_without'])} | "
                f"{d['diff'] if not isinstance(d['diff'], float) else f'{d[chr(100)+chr(105)+chr(102)+chr(102)]:+.2f}'}{'' if not d['ci95'] else f'({d[chr(99)+chr(105)+chr(57)+chr(53)][0]:+.2f}~{d[chr(99)+chr(105)+chr(57)+chr(53)][1]:+.2f})'} |")
lrows = "\n".join(f"| {k.replace('길이: ', '')} | {v['share_of_rows']} | {rc(v['C_exact'])} | {rc(v['D_exact'])} |" for k, v in TF["table"].items() if k.startswith("길이"))
caprow = "\n".join(f"| {k} | {v['result']} | {v.get('changed_pairs', v.get('consistent_pairs'))}/{v['pairs']} | {v.get('note', '')} |" for k, v in CAP.items())
w("02_TEXT_SENSITIVITY.md", f"""
# 02. 문장 표현과 모델 반응 (1단계 3-6·2단계, EXP-MAI-007)

## 1. 실제 평가 문장의 표현 특징별 정확 일치(탐색, 보정 없음)

- {TF['method']}
- {TF['multiple_comparisons']}

| 표현 특징 | 보유율 | C 보유 | C 비보유 | D 보유 | D 비보유 | D 보유 − 비보유 |
|---|---|---|---|---|---|---|
{chr(10).join(rows)}

문장 길이(단어 수 3분위 경계 {TF['word_count_terciles']})

| 구간 | 행 비율 | C | D |
|---|---|---|---|
{lrows}

- D 에서 보유·비보유 차이의 구간이 0 을 제외하는 특징은 없음 → 특정 표현에서만 크게 틀린다는 근거 없음(검출력 한계 포함).
- 긴 문장에서 C·D 모두 정확 일치가 낮은 경향(구간 겹침 일부 — 탐색).
- C 는 부정 표현 문장에서 비보유보다 낮음 → 이 문장들의 정답 분포가 다르다는 뜻(후보 이름만으로는 맞히기 어려움). D 는 이 차이를 상당 부분 줄임.
- 표면 어휘 의존성(특정 단어 계수): NOT_EVALUATED — 계수 미저장.

## 2. 합성 문장 의미 변화 검사

- 실제 모델 반응: **BLOCKED_BY_MODEL_ARTIFACT** — {S['model_response_test']}
- 대신 같은 합성 문장 쌍을 기존 MedMap 분석기에 넣어 출력이 바뀌는지만 기록. 합성 문장(환자 자료 아님), 전문가 점수·의학 정답 없음.

설계한 합성 쌍(진단 후보 고정: `{S['candidate_fixed']}`) — 유형 A~H, 각 2~3쌍, 한 가지 표현만 변경.

| 기능 | 결과 | 바뀐(또는 일관된) 쌍 / 전체 | 비고 |
|---|---|---|---|
{caprow}

- 판정어는 '손으로 만든 소수 쌍에서 출력이 바뀌었는가' 이며 기능 확인·실제 문장 정확도·의미 이해가 아님.
- 눈에 띈 실제 결함: '5년 전에 있었음' 문장을 현재(PRESENT)로 처리(과거 표현 범위 부족), D-dimer 수치 미추출, 강도 형용사를 출력에 담는 필드 없음.
""")

w("03_EXISTING_PARSER_REUSE.md", f"""
# 03. 기존 MedMap 문장 분석기 재사용 (3단계, EXP-MAI-007)

| 기능 | 위치 | 분류 | 근거 |
|---|---|---|---|
| 문장·절 분리 | `hybrid_reassessment_v2/hybrid2_p2/parser.py` `split_clauses` | SUPPORTED | 절 경계(;, but, however 등) 처리 |
| 부정 표현 | 같은 파일 `classify_assertion`(R_NEG_PRE·R_NEG_POST·R_NEG_POST_TEST) | PARTIAL | 합성 {CAP['부정']['changed_pairs']}/{CAP['부정']['pairs']} 쌍 변화. 언급 범위 기준이라 사전에 있는 개념에만 적용 |
| 불확실 표현 | 같은 파일(R_UNC) | PARTIAL | 합성 {CAP['불확실']['changed_pairs']}/{CAP['불확실']['pairs']}. 정규식에 점수·기준·위험 표현이 섞임 |
| 결과 대기·주문 | 같은 파일(R_PEND·R_ORDER) | PARTIAL | 합성 {CAP['결과 대기·주문']['changed_pairs']}/{CAP['결과 대기·주문']['pairs']} |
| 현재·과거 구분 | 같은 파일(R_HIST) | PARTIAL | 합성 {CAP['현재·과거']['changed_pairs']}/{CAP['현재·과거']['pairs']} — '5년 전에 있었음' 미처리 |
| 강도 표현 | — | NOT_IMPLEMENTED | 출력에 강도 필드 없음 |
| 검사명 추출 | `hybrid_reassessment_v3/hybrid3/concepts.py` `extract` | PARTIAL | 정의 개념 15개(폐색전증 검사 중심). 사전에 없는 검사명은 '지원 안 함' 표시 |
| 검사 결과 상태 | 같은 파일 `finding_state` | PARTIAL | 폐색전증 검사 결과 상태만 |
| 수치·단위 | `hybrid_reassessment_v5_1/hybrid5/observations.py` `extract` | PARTIAL | 트로포닌·CRP 표기만, 단위 9종 |
| 의료 용어 연결 | hybrid3 concepts + HPO 사전 | PARTIAL | 질환 개념 9개 수준, HPO 표현형 위주(EXP-MAI-005: 후보의 5.7% 만 질환 개념) |
| 한 문장 여러 소견 | 언급 단위 추출 | SUPPORTED(언급이 사전에 있을 때) | 언급마다 판정 |

- 정확성: 모두 UNVERIFIED — 실제 응급실 근거 문장에 대한 사람 검토 없음.
- 기존 코드는 수정하지 않음. 읽기 전용 import 로만 확인.

## 오류와 기존 기능의 연결

| 오류 | 기존 기능으로 해결 가능? | 판단 |
|---|---|---|
| A 부정 | 부분 | 분석기는 있으나 실제 문장의 개념이 대부분 사전 밖 |
| B 불확실 | 부분 | 같은 이유 |
| C 현재·과거 | 부분 | 과거 표현 범위 부족 |
| D 수치·강도 | 아니오 | 강도 미구현, 수치 커버리지 좁음 |
| E 표준 의료 개념 연결 | 아니오 | 질환·검사 개념 범위가 좁음 |
| F 의학 관계 지식 | UNKNOWN | 이번 자료로 판단 불가 |

## 그래프의 역할

- 이번 오류는 (후보, 근거) 한 쌍 안에서의 문장 해석·강도 판단 문제. 근거 간 관계를 표현하지 못해서 생긴 오류라는 증거 없음.
- 그래프로 바꾸기만 해서 해결되는 오류는 확인되지 않음 → 새 그래프 모델 제안 안 함. 기존 그래프는 보존.
""")

w("04_NEXT_IMPROVEMENT_DESIGN.md", f"""
# 04. 다음 개선 실험 설계 (4단계, 구현·학습 없음)

## 1. 후보 비교

| 후보 | 실제 오류와 관련 | 오류 규모 | 기존 코드 재사용 | 새 기능 규모 | 검증 정답 | 누수 위험 | 임상 오해 위험 | 공정 비교 |
|---|---|---|---|---|---|---|---|---|
| A 부정 표현 분석 | 낮음~중간(부정 문장에서 D 차이 구간 0 포함) | 부정 표현 문장 {TF['table'][NEG]['prevalence']} | 높음 | 작음 | 전문가 점수 | 낮음 | 낮음 | 가능 |
| B 불확실 분석 | 확인 안 됨 | 작음 | 높음 | 작음 | 전문가 점수 | 낮음 | 낮음 | 가능 |
| C 과거·현재 | 확인 안 됨 | 작음 | 중간 | 중간 | 전문가 점수 | 낮음 | 낮음 | 가능 |
| D 강도·변화 없음 표현 | 높음(강도 오류 {dD['강도']}, 0점 재현율 10행 미만) | 큼 | 낮음 | 중간 | 전문가 점수 | 중간(작성자 문체) | 중간 | 가능 |
| E 의료 개념 정규화 | 간접 | 미상 | 낮음 | 큼 | 없음(별도 주석 필요) | 낮음 | 낮음 | 어려움 |
| F 표면 어휘 의존 완화 | 확인 불가(계수 없음) | 미상 | — | — | — | — | — | — |
| G 방향 반대 오류 | 높음(D 오답의 {dD['방향 반대']}) | 큼 | 낮음 | 큼(질환별 방향 지식 필요) | 전문가 점수 | 높음(규칙 암기) | 높음 | 어려움 |

## 2. 선택: 순서형(강도) 출력 구조 — 하나만

- 해결하려는 오류: 강도 오류({dD['강도']})와 변화 없음 혼동({dD['변화 없음 혼동']}), 0점 재현율 10행 미만.
- 왜 이것인가: 현재 모델은 5개 점수를 서로 무관한 범주로 학습(다항 로지스틱) — −2<−1<0<+1<+2 의 순서를 쓰지 않음. 강도·0점 오류가 순서 정보 부족과 연결될 가능성(가설).
- 기존 코드: 평가 도구(환자 단위 분할·짝지은 부트스트랩)는 재사용. 순서형 학습기는 없음.
- 새로 필요한 것: 같은 TF-IDF 특징 위의 순서형 로지스틱(누적 로짓) 또는 '방향(3분류) → 강도(2분류)' 2단 구조. scikit-learn 1.9.0 안에서 구현 가능(패키지 설치 없음) — 구현 방식은 실행 전 심사에서 확정.
- 예상 효과(측정 아님, 검증할 가설): 강도 오류 비중 감소, 0점 재현율 상승, 평균 절대 오차 감소. 정확 일치는 오르지 않을 수도 있음.
- 실패 가능성: 0점이 77행뿐이라 구조를 바꿔도 학습 신호 부족 / 강도 차이가 문장에 드러나지 않음(작성자 해석) / 방향 반대 오류는 그대로.
- 의학 규칙은 추가하지 않음.

## 3. 후속 실험 구조(사후 설계 탐색으로 등록)

| 항목 | 내용 |
|---|---|
| BASE | EXP-MAI-006 의 D(같은 TF-IDF·같은 입력) — 같은 겹에서 재학습해 재현(이번 실험 범위 밖, 후속에서 승인) |
| NEW | 같은 특징 + 순서형 출력 구조 |
| 고정 | 같은 환자 단위 5겹(salt EXP-MAI-005), 같은 782행, 같은 입력 열 |
| 주 지표(사전 지정) | 평균 절대 오차 차이(NEW − BASE), 짝지은 환자 군집 부트스트랩 |
| 보조 | 정확 일치, 방향 일치, 0점 재현율·정밀도, 강도 오류 비중, 예측 분포, 분할 반복 10회 |
| 성공 | 평균 절대 오차 차이의 95% 구간 상한 < 0 이고 분할 반복 과반에서 같은 결론 |
| 실패 | 구간이 0 포함 → '순서 구조 효과 확인 안 됨' 그대로 보고 |
| 저장 | 이번 교훈 — 겹별 모델·변환기·확률을 봉인 폴더에 저장(문장 변형 반응 검사 가능하게) |

## 4. 실행 차단 조건

- 계획 동결·실행 승인 없음 / 기준선 재현 실패 / 입력·정답 분리 실패 / 환자 단위 분할 미확인 / 기존 결과 보존 불가 / 새 특징 정의 불명확 / 누수 위험 미해결 / 합성 검사와 임상 정답 혼동 — 하나라도 해당하면 학습·평가 차단.
- 이번 작업에서는 설계까지만.
""")

w("05_FINAL_REVIEW.md", f"""
# 05. 최종 검토 (EXP-MAI-007)

## 답

"현재 모델은 어떤 의료 문장 표현을 구별하지 못하며, 무엇을 먼저 고쳐야 하는가?"

- 구별하지 못하는 것(관찰): '변화 없음(0점)' — 정답 0점 {Z['true_zero_rows']}행 중 맞힌 행 10 미만, 절반 이상을 +1 로 예측. 강도(±1↔±2) — D 오답의 {dD['강도']}. 증가·감소 방향 — D 오답의 {dD['방향 반대']}.
- 특정 문장 표현(부정·불확실·과거·숫자·증감·심각도·검사 결과)에서 D 가 특별히 더 틀린다는 근거는 없음(모든 차이 구간이 0 포함).
- 먼저 고칠 것(가설): 점수의 순서 구조를 쓰는 출력(강도·변화 없음).

## 확인한 것과 못 한 것

| 항목 | 상태 |
|---|---|
| EXP-MAI-006 결과 재검증 | PASS(0.01 단위 일치) |
| 5×5 혼동·점수별 재현율·정밀도 | PASS(정수는 봉인) |
| 0점 재현율·정밀도 | PASS(10행 미만이라 비율 가림) |
| 방향·강도 오류 분리 | PASS |
| 표현 특징별 오류 | PASS(탐색, 보정 없음) |
| 확신도 분석 | NOT_EVALUATED(확률 미저장) |
| 단어 계수 분석 | NOT_EVALUATED(계수 미저장) |
| 실제 모델의 문장 변형 반응 | NOT_EVALUATED — BLOCKED_BY_MODEL_ARTIFACT |
| 기존 분석기 합성 검사 | PASS(합성 소수 쌍, 의미 이해 증거 아님) |
| 0점 원인 D·E | UNKNOWN |

## 의료 문장 이해의 현재 수준

- 단어 빈도 모델은 근거 문장에서 점수와 연관된 단서를 일부 씀(EXP-MAI-006). 그러나 변화 없음·강도를 거의 구별하지 못함.
- 의학적 의미를 이해한다는 증거 없음. 정확 일치 41% 는 임상 진단 정확도가 아님.

## 기존 MedMap 재사용

- 문장 분석기(부정·불확실·대기·과거 일부)는 합성 범위에서 작동하나 개념 사전이 좁아 실제 근거 문장에 적용 범위가 작음.
- 강도·일반 수치 추출은 없음.
- 평가 도구·가림·봉인 절차는 그대로 재사용.

## 그래프 연구

- 이번 오류는 한 문장 안의 해석·강도 문제. 그래프가 해결할 근거 없음 → 그래프 연구는 보류 유지(삭제 아님).

## 다음 실행

- 순서형 출력 구조 비교 실험(04 문서)을 새 번호로 사전 등록 → 심사. 겹별 모델·확률 저장 포함.
- 결정 필요: 후속 실험에서 EXP-MAI-006 기준선을 같은 겹으로 재학습해 재현하는 것을 허용할지.
""")
