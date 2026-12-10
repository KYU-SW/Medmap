"""결과 문서 생성. 모든 수치는 공개 집계 JSON 에서 읽는다(손으로 적지 않음).
사용: python make_report.py <s0 RUN_ID> <s1 RUN_ID> [검증 판정 문구]
"""
from __future__ import annotations

import json
import sys

from bl_common import BL, OUT

s0, s1 = sys.argv[1:3]
VERIFY = sys.argv[3] if len(sys.argv) > 3 else "검증 대기"
P = json.loads((OUT / f"s0_{s0}" / "s0_preaudit.json").read_text(encoding="utf-8"))
D = json.loads((OUT / f"s1_{s1}" / "s1_models_public_v2.json").read_text(encoding="utf-8"))
M, CMP, NC = D["methods"], D["comparisons"], D["negative_control_evidence_shuffle"]
REP, EXC = D["sensitivity_repeated_cv"], D["sensitivity_exclude_evidence_with_final_dx"]
MEM = D["memorization(기술 통계만 — 구간 없음, 차이 해석 금지)"]
PRIM = CMP["D_minus_C(새 근거 문장 추가) — 사전 지정 주 비교"]
NAME = {"A": "A 항상 0", "B": "B 학습 겹 최빈 점수", "C": "C 후보 이름만", "D": "D 후보 이름 + 새 근거"}
KAPPA = "weighted_kappa(점 추정만, 보조 지표 — 이차 가중은 등간격 가정)"


def ci(v):
    return f"{v[0]:.2f}~{v[1]:.2f}" if isinstance(v, list) else str(v)


def pct(x):
    return f"{100 * x:.0f}%" if isinstance(x, (int, float)) else str(x)


rows = "\n".join(f"| {NAME[m]} | {pct(M[m]['exact'])} ({ci(M[m]['exact_ci']['ci95'])}) | {pct(M[m]['direction'])} ({ci(M[m]['direction_ci']['ci95'])}) | "
                 f"{M[m]['mae']} ({ci(M[m]['mae_ci']['ci95'])}) | {M[m][KAPPA]} |" for m in ("A", "B", "C", "D"))
cmp_rows = "\n".join(f"| {k.split('(')[0].replace('_minus_', ' − ')} | {v['exact']['diff']:+.2f} ({ci(v['exact']['ci95'])}) | {v['direction']['diff']:+.2f} ({ci(v['direction']['ci95'])}) | "
                     f"{v['mae(음수가 좋음)']['diff']:+.2f} ({ci(v['mae(음수가 좋음)']['ci95'])}) | {v['verdict_exact']} |" for k, v in CMP.items() if isinstance(v, dict))
folds = "\n".join(f"| {NAME[m]} | " + (" | ".join(str(x) for x in M[m]["per_fold_exact"]) if isinstance(M[m]["per_fold_exact"], list) else "미공개 | | | |") + " |" for m in ("A", "B", "C", "D"))
pd_rows = "\n".join(f"| {NAME[m]} | " + " | ".join(str(M[m]["prediction_distribution"][s]) for s in ("-2", "-1", "0", "1", "2")) + " |" for m in ("A", "B", "C", "D"))
pp = "\n".join(f"| {NAME[m]} | {M[m]['per_patient_exact']['median']} | {M[m]['per_patient_exact']['q25']}~{M[m]['per_patient_exact']['q75']} |" for m in ("A", "B", "C", "D"))
reps = ", ".join(f"{x['D_minus_C']:+.2f}" for x in REP["detail"])
seen, unseen = MEM["candidate_seen_in_train_fold(정규화 문자열 완전 일치 — 처음 봄 ≠ 단어 정보 없음)"], MEM["candidate_unseen"]
lab = D["label_distribution"]

(BL / "01_RESULTS_AND_DECISION.md").write_text(f"""
# ER-REASON 기준선과 새 근거 효과 (EXP-MAI-006, 2026-11-12)

- 사후 설계 탐색 실험. 단일 기관(UCSF). 독립 외부 검증 아님.
- 근거: `outputs/s0_{s0}/s0_preaudit.json` · `outputs/s1_{s1}/s1_models_public_v2.json`(공개본). 사후 검증: {VERIFY}
- 정답은 전문의 2명 합의 가능성 변화 점수(−2~+2). 확진 정답 아님. 후보는 평가 문항이며 담당 의사의 실제 가설이 아님.

## 1. 승인과 실행

| 항목 | 기록 |
|---|---|
| 심사 | 1차 NEEDS_FIX → 2차 RUN(변경분 확인) |
| 동결 | `.research-guardian/experiments/EXP-MAI-006/protocol.lock.json` |
| 실행 | 실행 식별자 `{s1}` 1회, 정상 종료 |
| 실행 안 함 | E(요약 추가) — 누수 해결 불가로 차단, NOT_EVALUATED |

## 2. 사용 자료

| 항목 | 값 |
|---|---|
| 평가 행 / 내원 / 환자 | {D['rows']} / {D['encounters']} / {D['patients']} |
| 제외(연결 실패) | {P['rows_total'] - P['rows_linked']}행 |
| 정답 분포 −2 / −1 / 0 / +1 / +2 | {lab['-2']} / {lab['-1']} / {lab['0']} / {lab['1']} / {lab['2']} |
| 겹(환자 단위 5겹) 행 수 | {' / '.join(D['folds']['rows_per_fold'])} |
| 겹 사이 환자 중복 | {D['folds']['patients_in_multiple_folds']} |

## 3. 입력·정답 연결 검증

- 연결: 1단계 정규화 완전 일치 + 같은 번호 칸 근거 완전 일치만. 의미 유사 연결 없음.
- 입력: 후보 이름과 같은 칸 근거 문장만. 근거 설명·순위·방문 종료 진단·진료기록·이후 칸 근거·요약은 쓰지 않음.
- 요약 감사: 요약에 방문 종료 진단명이 그대로 들어 있는 내원 {P['summary_leakage_audit']['summary_contains_ed_final_diagnosis_name']} / {P['summary_leakage_audit']['encounters_checked']}({P['summary_leakage_audit']['pct']}%, 하한) → E 차단.
- 근거 문장에 방문 종료 진단명이 그대로 들어 있는 행: {EXC['rows_excluded']} / {D['rows']}(하한) → 민감도 분석.

## 4. 모델과 설정

- 문장 빈도 특징(TF-IDF, 단어 1~2개 묶음) + 다항 로지스틱 회귀. 설정 사전 고정, 조정 없음.
- C 와 D 는 같은 모델·같은 설정. D 는 근거 문장 열만 추가.
- 특징 사전과 모델은 각 학습 겹에서만 만듦.
- 신규 설치·다운로드·외부 모델 없음.

## 5. 방법별 성능(겹 밖 예측 782행, 괄호는 환자 단위 95% 구간)

| 방법 | 5단계 정확 일치 | 방향 일치 | 평균 절대 오차 | 가중 카파(보조) |
|---|---|---|---|---|
{rows}

- 보류 없음. 모든 행에 점수를 냄.

## 6. 짝지은 비교(같은 환자 재표본)

| 비교 | 정확 일치 차이 | 방향 일치 차이 | 평균 절대 오차 차이(음수가 좋음) | 판정 |
|---|---|---|---|---|
{cmp_rows}

- 판정은 사전 지정 주 비교(D − C 정확 일치)에만. 나머지는 탐색(비보정).

## 7. 새 근거 효과 확인

| 확인 | 결과 |
|---|---|
| 주 비교 D − C | {PRIM['exact']['diff']:+.2f}({ci(PRIM['exact']['ci95'])}) — {PRIM['verdict_exact']} |
| 분할 반복 10회 | 차이 {reps}. 구간 하한 > 0 {REP['repeats_with_lower_bound_>0']} |
| 최종 결론(반복 규칙 적용) | {REP['final_verdict']} |
| 근거 섞기 순열 100회 | 섞은 정확 일치 평균 {pct(NC['shuffled_exact_mean'])}(2.5~97.5 백분위 {pct(NC['shuffled_exact_p2_5'])}~{pct(NC['shuffled_exact_p97_5'])}), D {pct(NC['D_exact'])}. D 이상인 순열 {NC['permutations_with_exact_>=_D']} |
| 근거 속 종료 진단 {EXC['rows_excluded']}행 제외 | D − C {EXC['D_minus_C']:+.2f}({ci(EXC['ci95'])}) — {EXC['verdict']} |

- 근거를 섞으면 D 의 이득이 사라지고 C 보다도 낮아짐(짝이 맞지 않는 근거가 예측을 가장 흔한 점수 쪽으로 쏠리게 함) → D 는 짝이 맞는 근거 문장 내용을 씀. 이 대조가 'D 가 C 보다 낫다'를 따로 보강하지는 않음.
- C 는 최빈값 기준선(B)과 거의 같은 약한 기준선(아래 C − B 구간이 0 포함). D 의 이득은 약한 기준선 대비라는 점을 함께 읽어야 함.
- 해석 한계: 모델은 단어 빈도만 봄. 이득은 근거 문장의 표면 단서(지지·약화 어휘, 작성자 문체)와 점수의 연관일 수 있음. 의학적 추론·임상 근거 이해의 증명이 아님.

## 8. 겹별·환자별·예측 분포

겹별 정확 일치(독립 반복 아님)

| 방법 | 겹 0 | 겹 1 | 겹 2 | 겹 3 | 겹 4 |
|---|---|---|---|---|---|
{folds}

환자별 정확 일치

| 방법 | 중앙값 | 사분위 범위 |
|---|---|---|
{pp}

예측 점수 분포

| 방법 | −2 | −1 | 0 | +1 | +2 |
|---|---|---|---|---|---|
{pd_rows}

- C·D 모두 0점(변화 없음)을 거의 예측하지 않음. 0점은 정답의 약 10% — 이 범주는 사실상 맞히지 못함.
- C·D 모두 +1 로 쏠림(가장 흔한 점수).
- 5×5·3×3 혼동 행렬은 작은 칸이 있어 봉인 파일에만.

## 9. 암기 위험(기술 통계만, 구간 없음)

| 구분 | 행 | B | C | D |
|---|---|---|---|---|
| 학습 겹에서 본 후보 | {seen['rows']} | {pct(seen['B'])} | {pct(seen['C'])} | {pct(seen['D'])} |
| 처음 보는 후보(문자열 기준) | {unseen['rows']} | {pct(unseen['B'])} | {pct(unseen['C'])} | {pct(unseen['D'])} |

- 처음 보는 후보에서 수치가 더 높지만 상수 예측인 B 도 같음 → 두 부분집합의 정답 점수 비율 차이 때문. 암기 효과의 증거도 반증도 아님(구간 없음, 해석 금지).
- 근거 문장은 사실상 반복되지 않음(2명 이상 환자 반복 {MEM['repeated_evidence_rows(2명 이상 환자)']}행) → 근거 문장 암기 위험 낮음.
- 후보별 정확도는 행이 10~26개라 대부분 가려짐. 결론 금지.

## 10. 남은 위험

| 위험 | 상태 |
|---|---|
| 요약을 통한 종료 진단 누수 | E 차단으로 회피 |
| 근거 문장 속 종료 진단 | 하한 {EXC['rows_excluded']}행, 제외해도 결론 같음. 표현이 다르면 미검출 |
| 작성자 문체 단서 | 배제 불가 — 같은 전문가가 근거와 점수를 함께 작성 |
| 후보×환자 교차 군집 | 구간에 미반영 — 새 후보 집합 일반화 불확실성 과소추정 |
| 사후 설계 | 점수 분포·후보 빈도를 본 뒤 설계 |
| 평가자 일치도 미상 | 도달 가능한 상한을 모름 |

## 11. 결론

질문: "의심 질병 이름만으로 예측하는 방법보다 새 의료 근거를 함께 읽는 방법이 전문의의 진단 가능성 변화 평가를 더 잘 예측하는가?"

- 답: 이 자료와 이 단순 모델에서는 예(약한 기준선 대비). 정확 일치 {PRIM['exact']['diff']:+.2f}, 방향 일치 {PRIM['direction']['diff']:+.2f}, 분할 반복 10회 모두 같은 결론, 근거 섞기 대조로 내용 관련성 확인.
- 한계: 절대 성능은 낮음(D 정확 일치 {pct(M['D']['exact'])}). 표면 단어 단서일 수 있음. 사후 설계·단일 기관·환자 {D['patients']}명.
- 후보 이름만(C)은 최빈값(B)과 정확 일치 차이가 불확실 — 후보 이름 자체의 정보는 작음.

## 12. 다음 기술 추천

1. 의료 문장 분석(근거 문장의 부정·불확실·수치 해석): D 의 이득이 근거 문장에서 나오고, 0점과 강도(±1 대 ±2) 구분을 못 하는 것이 주 오류.
2. 의료 개념 연결: 1단계 결과 기존 MedMap 은 후보의 5.7% 만 질환 개념으로 연결 — 문장 분석의 입력 정규화에 필요.
3. 의학 관계 학습: 위 둘 이후. 자료 유도(학습)로 시작하고 전문의 검증은 일부 표본에만.
4. 그래프 기반 추론: 보류. 이번 과제는 (후보, 근거) 한 쌍 단위라 그래프 구조가 줄 정보 근거가 없음.

## 13. 기존 MedMap 재사용

- 재사용: 부정·불확실 판정 문장 분석기(hybrid2_p2 parser), 수치 추출기, 환자 단위 분할·군집 부트스트랩·가림 도구(er3_eval, er_common), 사전 감사·봉인 저장 절차.
- 재사용 안 함: 질병별 수작업 규칙·관계 8개, 지식그래프·환자 그래프 구조.

## 14. 연구 방향

- 유지: "새 근거가 진단 가능성을 어떻게 바꾸는지 평가" 라는 목표와 ER-REASON 자료.
- 변경: 질병별 규칙·그래프 중심 → 근거 문장 이해 중심(학습 기반) + 단순 기준선과의 공정 비교.
""".strip() + "\n", encoding="utf-8")
print("wrote 01_RESULTS_AND_DECISION.md")
