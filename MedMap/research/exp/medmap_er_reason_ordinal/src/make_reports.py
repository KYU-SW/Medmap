"""EXP-MAI-008 보고서 00~06 생성(공개 v2 기준). 모든 수치는 공개 집계 JSON(outputs/s1_<RUN_ID>/s1_ordinal_public_v2.json,
reidentification_check_v2.json)과 RG lock 에서 읽는다(손으로 옮겨 적지 않음). 봉인 파일·원문·계수 단어는 읽지 않는다.
공개 v1(s1_ordinal.json)은 역산 위험으로 SUPERSEDED — 인용하지 않는다. 사용: python make_reports.py <RUN_ID>
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

OR = Path(__file__).resolve().parents[1]
ROOT = OR.parents[1]


def pct(x):
    return "없음" if x is None else f"{x:.2f}"


def ci(c):
    return "구간 없음" if not c else f"({c[0]:.2f} ~ {c[1]:.2f})"


def dfmt(v):
    if isinstance(v, str):
        return v
    d = v["diff(ORDINAL−BASE)"]
    return d if isinstance(d, str) else f"{d:+.2f}"


def preservation(run: str) -> tuple[str, int]:
    snap = OR / "logs" / f"preservation_sha256_pre_s1_{run}.txt"
    n = sum(1 for _ in snap.open())
    r = subprocess.run(["sha256sum", "-c", "--quiet", str(snap)], cwd=Path.home(), capture_output=True, text=True)
    return ("PASS" if r.returncode == 0 else "FAIL"), n


def main(run: str):
    od = OR / "outputs" / f"s1_{run}"
    R = json.loads((od / "s1_ordinal_public_v2.json").read_text(encoding="utf-8"))
    RC = json.loads((od / "reidentification_check_v2.json").read_text(encoding="utf-8"))["scenarios"]
    lock = json.loads((ROOT / ".research-guardian" / "experiments" / "EXP-MAI-008" / "protocol.lock.json").read_text(encoding="utf-8"))
    pres, npres = preservation(run)
    P, M, E = R["primary"], R["methods"], R["errors"]
    S = R[[k for k in R if k.startswith("secondary_paired")][0]]
    SR, X = R["sensitivity_repeated_cv"], R["sensitivity_exclude_evidence_with_final_dx"]
    Q8 = R["prediction_change(Q8)"]
    Q7 = R[[k for k in R if k.startswith("patient_concentration") and not k.endswith("_unit")][0]]
    rep = R["reproduction"]
    B, O = M["BASE"], M["ORDINAL"]
    EB, EO = E["BASE"], E["ORDINAL"]
    ref = P["reference_006_constant_baselines_mae(공개값 인용)"]
    conv = R["convergence(max_iter 도달 수)"]
    imp = R["final_verdict"].startswith("개선")
    n_neg = sum(d["diff"] < 0 for d in SR["detail"])
    shB, shO = EB["prediction_share(0.05 단위)"], EO["prediction_share(0.05 단위)"]
    pm1 = lambda d: d["-1"] + d["1"]
    pm2 = lambda d: d["-2"] + d["2"]
    shift_txt = ("ORDINAL 예측이 ±1 쪽으로 더 모이고 ±2 비중이 줄었다(0.05 단위 비중 기준)" if pm1(shO) > pm1(shB) and pm2(shO) < pm2(shB)
                 else "예측 비중의 ±1/±2 이동은 0.05 단위에서 한 방향으로 정리되지 않는다")
    ex_ci = S["exact"]["ci95"]
    exact_txt = ("정확 일치가 BASE 보다 낮다(구간 상한 < 0, 탐색·비보정)" if ex_ci and ex_ci[1] < 0 else "정확 일치 차이는 구간이 0 을 포함한다")
    rc_new = max(RC[k]["recovered_1to9_cells"] for k in ("V2", "V27"))
    rc_same = RC["V27"]["narrowed_1to9_cells_width_le2"] == RC["P067"]["narrowed_1to9_cells_width_le2"]
    reid_ok = rc_new == 0 and rc_same and all(RC[k]["truth_satisfies_all"] and RC[k]["all_solved"] for k in RC)
    head = (f"> EXP-MAI-008 · RUN_ID {run} · 공개 집계 v2 `outputs/s1_{run}/s1_ordinal_public_v2.json` 에서 생성(make_reports.py). "
            f"공개 v1 은 역산 위험으로 SUPERSEDED. 사후 설계 탐색 실험 — ER-REASON 단일 기관, 환자 {R['patients']}명, 평가 행 {R['rows']}개. 임상 성능 NOT_EVALUATED.\n\n")

    docs = {}
    docs["00_SCOPE_AND_GATES.md"] = head + f"""# 00. 범위와 승인

| 항목 | 내용 |
|---|---|
| 실험 번호 | EXP-MAI-008(중복 없음 확인 — 기존 001·003~007) |
| 승인 | RG gate 1차 NEEDS_FIX(설계·통계·의료 AI 3명, 2026-11-13 14:21) → 지적 반영 → 2차 RUN(14:30) |
| 동결 protocol | `.research-guardian/experiments/EXP-MAI-008/protocol.lock.json` sha256 `{lock['sha256'][:12]}` (동결 {lock['frozen_at']}) |
| 실행 | `or1_run.py {run}` 백그라운드 + RAM 감시 90%, 정상 종료 |
| 사후 검증 1차 | FAILED_VERIFICATION(14:50) — 과학적 결론은 독립 재계산으로 재현, 공개 v1 집계에서 1~9 가림 칸 역산 → 재학습 없이 공개 v2 작성, 역산 재검사 |
| 사후 검증 2차·3차 | 2차 FAILED_VERIFICATION(15:07, v2 역산 PASS·05 의 v1 위치 서술 불일치) → 서술 정정·v1 권한 600 → 3차 VERIFIED(변경분, 한계 기재). 기록 `.research-guardian/audits/EXP-MAI-008/verify/` |
| 허용 범위(사용자 GPT 프롬프트) | 006 D 재학습 재현, 순서형 모델 학습, 같은 조건 비교, 건별 예측 비교, 오류 분석, 신뢰구간, 저장 모델 기술 분석, 새 폴더 코드 |
| 하지 않은 것 | 기존 005~007 코드·데이터·결과 수정, 다운로드, 패키지 설치, 외부 AI API, 근거 설명 입력, 하이퍼파라미터 탐색, 추가 순서형 후보, git 커밋 |
| 원본 보존 | 해시 {npres}개 파일(005~007 코드·문서·공개·봉인 산출물·RG 기록) 재대조 **{pres}**. 단, 해시 스냅숏은 실행 직후(14:34)에 만들었다 — 실행 전 상태는 파일 수정 시각(모두 2026-11-12 이하, 검증자 확인)으로 뒷받침 |

## 1차 심사에서 고친 것(실행 전, 결과 미확인 상태)
- 공개 집계 역산 차단(합 제약 묶음 봉인, 3×3 비공개 모델 세부 봉인, 오답 수 비공개) — 그래도 v1 에서 역산이 확인돼 v2 로 강화.
- CASE 를 최종 결론(분할 반복 반영) 기준으로 부여.
- 주 판정에 사전 고정 최소 실용 차이 δ = {P['delta']} 추가(4단계: 개선 / 통계적으로만 구분됨 / 악화 / 차이 불확실).
- 모델 파일·행 단위 예측·계수 단어 = 제한 자료 파생물 — 권한 600, git·ZIP·외부 공유 제외.
- 중앙 쏠림 해석 규칙, 006 상수 기준선 MAE 병기, 입력 두 열만 전달, 재현 실패 시 비교 범위 표기.
"""

    docs["01_BASELINE_REPRODUCTION.md"] = head + f"""# 01. 기준 모델(EXP-MAI-006 D) 재현

## 설정(실제 코드 대조)
- 006 코드(`medmap_er_reason_baselines/src/bl1_models.py`)의 `load`·`with_folds`·`make_model` 을 import 해 그대로 사용(복사·수정 없음).
- {R['model']['BASE']}
- 겹: {R['folds']['assignment']} — 겹 사이 환자 중복 {R['folds']['patients_in_multiple_folds']}, 내원 중복 {R['folds']['encounters_in_multiple_folds']}. 겹별 평가 행 {', '.join(R['folds']['rows_per_fold'])} / 시험 환자 {', '.join(R['folds']['test_patients_per_fold'])}.
- 보고서 기재 설정과 실제 코드: 일치(차이 없음).

## 건별 비교(006 봉인 겹 밖 예측 vs 재학습)
| 항목 | 결과 |
|---|---|
| 행 순서 · 환자 키 · 겹 · 정답 일치 | {rep['same_row_order']} · {rep['same_patient_keys']} · {rep['same_folds']} · {rep['same_gold']} |
| 예측이 다른 행 | {rep['mismatch_rows_vs_006']} / {R['rows']} |
| predict() 와 공통 argmax 규칙이 다른 행 | {rep['predict_vs_argmax_rule_disagree']} |
| 확률 동점 행(BASE / ORDINAL) | {rep['ties']['BASE']} / {rep['ties']['ORDINAL']} |
| 판정 | **{rep['status']}** (독립 검증자가 봉인 예측으로 건별 재계산해 같은 결과 확인) |

- 성능 수치 유사성이 아니라 {R['rows']}행 건별 일치로 판정했다. 재학습 BASE 의 정확 일치 {pct(B['exact'])}·방향 일치 {pct(B['direction'])}·MAE {pct(B['mae'])} 는 006 공개값과 같은 예측에서 나온 값이다.
- 같은 프로세스 2회 학습: 예측·확률 비트 일치 {R['determinism_two_runs']['PASS']}. lbfgs 최대 반복 도달 — BASE 겹 {conv['BASE_folds_hit_max_iter']}, 순서형 경계 모델 {conv['ORDINAL_boundary_models_hit_max_iter']}.
- 006 실행 당시 버전·코드 해시는 기록돼 있지 않았다. 이번 실행의 버전·코드 sha256 은 봉인 `config.json` 에 남겼다.
"""

    docs["02_ORDINAL_MODEL_DESIGN.md"] = head + f"""# 02. 순서형 모델 설계

- 구조: {R['model']['ORDINAL']}.
- 경계 A·B·C·D = 정답이 −2·−1·0·+1 보다 큰가. 경계마다 계수가 따로인 이진 로지스틱 4개 — 공통 계수 비례오즈 모형이 아님.
- 특징: 같은 겹에서 학습된 BASE 의 TF-IDF 변환기 객체를 재적합 없이 공유 → 특징 공간 동일.
- 단조성 보정(사전 고정): 누적 확률을 같은 가중치 PAVA 로 비증가 보정. 보정이 필요했던 행 {Q8['raw_cumulative_monotonicity_violations(PAVA 전, 행)']}/{R['rows']}, 최대 보정량 {Q8['max_pava_adjustment']}.
- 점수 확률: P(−2)=1−q1, P(−1)=q1−q2, P(0)=q2−q3, P(+1)=q3−q4, P(+2)=q4. 합 1·음수 없음·누적 단조성은 합성 단위 테스트로 확인.
- 예측 규칙(두 모델 공통): {R['model']['prediction_rule']}.
- 기존 D 와 다른 점: 출력 학습 구조뿐. 단, 같은 C=1.0 이라도 이진 4개와 다항 1개의 정규화 강도는 실질적으로 다르다(구조만 바뀌었다는 것은 근사).
- 하지 않은 것: 기대 점수·중앙값 예측, 클래스 가중치, 추가 특징, 하이퍼파라미터 탐색, 다른 순서형 후보.
- 저장: 겹별 `models/fold{{k}}.joblib`(BASE 파이프라인 + 순서형, 변환기 공유). 다시 불러와 합성 입력 확률 비트 일치 {R['saved_model_reload']['all_equal']} — 다음 실험에서 재학습 없이 문장 반응 검사 가능.
"""

    sec_rows = "\n".join(f"| {k} | {dfmt(v)} | {ci(v['ci95']) if isinstance(v, dict) else '—'} | {v.get('note', '') if isinstance(v, dict) else ''} |" for k, v in S.items())
    rep_rows = "\n".join(f"| {d['rep']} | {d['BASE_mae']:.2f} | {d['ORDINAL_mae']:.2f} | {d['diff']:+.2f} | {ci(d['ci95'])} | {d['verdict'].split('(')[0]} |" for d in SR["detail"])
    docs["03_MODEL_COMPARISON.md"] = head + f"""# 03. 모델 비교

## 주 지표(사전 지정 1개): MAE(ORDINAL) − MAE(BASE)
| 항목 | 값 |
|---|---|
| BASE MAE | {pct(P['BASE_mae'])} {ci(B['mae_ci95'])} |
| ORDINAL MAE | {pct(P['ORDINAL_mae'])} {ci(O['mae_ci95'])} |
| 참고: 006 상수 기준선 MAE(공개값) | 항상 0 = {ref['A 항상 0']}, 학습 겹 최빈값 = {ref['B 학습 겹 최빈값']} |
| 차이(짝지은 환자 군집 부트스트랩 2,000) | **{P['diff']:+.2f} {ci(P['ci95'])}** |
| 예측이 바뀐 행(비중, 0.05 단위) | {P['rows_prediction_changed']} |
| 이 분할 판정 | {P['verdict_this_split']} |
| 분할 반복 10회 | 개선 {SR['repeats_improved']}, 통계적으로만 {SR['repeats_statistical_only']}, 악화 {SR['repeats_worse']}; 차이 중앙값 {SR['diff_median']:+.2f}(범위 {SR['diff_min']:+.2f} ~ {SR['diff_max']:+.2f}) |
| **최종 결론** | **{R['final_verdict']}** |
| CASE | **{R['case']}** |

- MAE 는 점수 등간격을 가정한다(방향 반대 −1→+1 과 같은 방향 −2→0 이 같은 오차 2).
- '차이 불확실'은 동등·효과 없음이 아니다. 분할 반복 개선 판정 {SR['repeats_improved']} 로 과반(>5/10) 규칙 미달. 반복의 점 추정 부호(음수 {n_neg}/10)는 같은 192명 재분할이라 독립 반복이 아니며 결론 근거가 아니다.

## 모델별 지표(환자 군집 95% 구간)
| 지표 | BASE | ORDINAL |
|---|---|---|
| 5단계 정확 일치 | {pct(B['exact'])} {ci(B['exact_ci95'])} | {pct(O['exact'])} {ci(O['exact_ci95'])} |
| 방향 일치 | {pct(B['direction'])} {ci(B['direction_ci95'])} | {pct(O['direction'])} {ci(O['direction_ci95'])} |
| MAE | {pct(B['mae'])} {ci(B['mae_ci95'])} | {pct(O['mae'])} {ci(O['mae_ci95'])} |
| 방향 반대 오류율(전체 행, 구간만 — v2) | {ci(B['reversal_of_all_ci95'])} | {ci(O['reversal_of_all_ci95'])} |

## 보조 짝지은 차이(ORDINAL − BASE, 탐색·비보정 — 판정 없음)
| 지표 | 차이 | 95% 구간 | 비고 |
|---|---|---|---|
{sec_rows}

## 분할 반복 10회(salt EXP-MAI-006-rep1..10, 006 에서 이미 사용한 salt)
| 반복 | BASE MAE | ORDINAL MAE | 차이 | 95% 구간 | 판정 |
|---|---|---|---|---|---|
{rep_rows}

- 경계 사례: 공개값만으로는 판정 경계(점 추정 −δ, 구간 상한 0)에 걸친 반복이 있을 수 있다(0.01 반올림). 원값 대조는 RG 사후 검증 기록(.research-guardian/audits/EXP-MAI-008/verify/) 참조 — 경계 반복이 모두 개선으로 바뀌어도 최종 결론이 같은지는 그 기록에서 확인됨.
"""

    docs["04_ERROR_ANALYSIS.md"] = head + f"""# 04. 오류 분석

공개 v2 원칙: 전체 행 기준 오류 유형 점 추정·전환 건수·정수 예측 분포는 1~9 칸 역산에 쓰여 비공개. 아래는 구간과 0.05 단위 비중만.

## 오류 유형(짝지은 차이, ORDINAL − BASE)
| 유형 | 95% 구간 |
|---|---|
| 방향 반대(정답·예측 부호 반대) | {ci(S['reversal_of_all']['ci95'])} |
| 강도(방향 같음, 크기 틀림) | {ci(S['strength_of_all']['ci95'])} |
| 변화 없음 혼동(한쪽이 0) | {ci(S['zero_confusion_of_all']['ci95'])} |

- 전체 행 기준 방향 반대 오류율 구간: BASE {ci(B['reversal_of_all_ci95'])}, ORDINAL {ci(O['reversal_of_all_ci95'])}.
- 오답 내부 비중·3×3·5×5·0점 세부·강도 혼동 칸·점수별 재현율: 봉인.

## 0점(정답 {EB['gold_zero_rows']}행)
| 항목 | BASE | ORDINAL |
|---|---|---|
| 0점 재현율 | {EB['zero_recall']} | {EO['zero_recall']} |
| 0점 정밀도 | {EB['zero_precision']} | {EO['zero_precision']} |
| 0 예측 비중(0.05 단위 반올림 — 0.0 은 0.025 미만이지 0건이 아님) | {shB['0']} | {shO['0']} |

- 순서형 구조로 0점 문제가 개선됐다는 근거 없음 — 두 모델 모두 0점 맞힘이 10건 미만.

## 예측 비중(0.05 단위 반올림)
| 점수 | −2 | −1 | 0 | +1 | +2 |
|---|---|---|---|---|---|
| BASE | {' | '.join(str(shB[s]) for s in ('-2', '-1', '0', '1', '2'))} |
| ORDINAL | {' | '.join(str(shO[s]) for s in ('-2', '-1', '0', '1', '2'))} |

- {shift_txt}.

## 예측 변경
- 예측이 바뀐 행 비중 {Q8['rows_prediction_changed_share(0.05 단위)']}(0.05 단위). 전환 건수는 v2 비공개.
- 평균 최대 확률 BASE {Q8['mean_max_prob']['BASE']} / ORDINAL {Q8['mean_max_prob']['ORDINAL']}, 평균 기대 점수 BASE {Q8['mean_expected_score']['BASE']} / ORDINAL {Q8['mean_expected_score']['ORDINAL']}.
- 중앙 쏠림 표시 규칙(최종 개선일 때만 적용): 해당 없음(최종 '{R['final_verdict'].split('(')[0]}').

## 환자 단위(Q7, 기술 통계, 환자 비중 0.05 단위)
- ORDINAL 이 나은 환자 {Q7.get('ord_better', '봉인')}, 나쁜 환자 {Q7.get('ord_worse', '봉인')}, 같은 환자 {Q7.get('same', '봉인')} — 개선이 특정 환자군에 몰렸다고 볼 근거는 공개 집계로 확인 불가.

## 모델별 주요 실패 유형
- 두 모델 공통: 0점 맞힘 10건 미만, 방향 반대 오류율 구간이 두 모델에서 겹침.
- ORDINAL: {exact_txt}. {shift_txt}.
"""

    docs["05_SENSITIVITY_AND_LEAKAGE.md"] = head + f"""# 05. 민감도·누수·정보 보호

| 항목 | 결과 |
|---|---|
| 재현성(같은 설정 2회) | 예측·확률 비트 일치 {R['determinism_two_runs']['PASS']} |
| 저장 모델 재로드 | 합성 입력 확률 비트 일치 {R['saved_model_reload']['all_equal']}(겹 {R['saved_model_reload']['folds']}개) |
| 분할 민감도(10회) | 차이 중앙값 {SR['diff_median']:+.2f}, 개선 {SR['repeats_improved']} · 통계적으로만 {SR['repeats_statistical_only']} · 악화 {SR['repeats_worse']} → 최종 '{R['final_verdict'].split('(')[0]}'. 같은 192명 재분할 — 외부 검증 아님 |
| 근거 속 방문 종료 진단명 행 제외({X['rows_excluded']}행, 문자열 일치 하한) | 차이 {X['diff']:+.2f} {ci(X['ci95'])} — 구간만 본 민감도, 주 판정 아님. 시험 행만 제외해 학습 측 영향은 남음 |

## 사후 정보 누수
- 모델 입력은 후보·같은 칸 근거 두 열만(코드에서 두 열만 전달 + 나머지 열 제외 assert). 전문가 점수·근거 설명·순위·방문 종료 진단·진료기록·한 문장 요약·이후 칸 근거 미사용. E(요약 입력) 차단 유지.
- 문자열 일치 탐지는 누수 전체 규모가 아니다(표현이 다르면 미검출).

## 데이터 편향·한계
- 단일 기관, 환자 192명, 사후 설계(006 결과와 007 오류 분포를 본 뒤 설계, 같은 782행 반복 분석 — 005~008).
- 정답은 전문가 합의 점수(확진 아님). 판정자 수·합의 방식은 원문서 재확인 필요, 평가자 간 일치도 미상 — 작은 MAE 차이는 판정자 잡음 범위일 수 있음.
- 근거 문장과 점수를 같은 전문가가 작성 — TF-IDF 는 표면 단어만 본다.

## 정보 보호 · 역산 검사
- 공개 v1 은 정수 계획 역산으로 1~9 가림 칸이 복원돼 SUPERSEDED(사후 검증 FAILED_VERIFICATION). 공개·인용은 v2 만.
- v2 역산 재검사(정수 선형계획, 칸 이름·값 미기록):

| 시나리오 | 제약 수 | 1~9 칸 복원 | 폭 ≤2 로 좁혀진 1~9 칸 |
|---|---|---|---|
""" + "\n".join(f"| {v['desc']} | {v['constraints']} | {v['recovered_1to9_cells']} | {v['narrowed_1to9_cells_width_le2']} |" for v in RC.values()) + f"""

- 읽기: 008 v2 를 더해도 1~9 칸 복원 {rc_new}, 좁혀지는 칸 수는 006+007 기존 공개본만으로의 상태와 {'같다' if rc_same else '다르다'}. 006+007 기존 공개본만으로 1~9 칸이 폭 2 이내로 좁혀지는 것은 008 이전부터 있던 상태 — 기존 결과는 수정하지 않았고 사용자 판단 필요.
- 봉인(권한 700/600, git 작업 트리 밖): 행 단위 예측(환자·내원 키), 모델 파일(TF-IDF 어휘 = 원문 1~2gram), 계수 단어, 가리지 않은 지표 — 제한 자료 파생물, git·ZIP·외부 LLM·타인 공유 제외.
- 공개 v1(`outputs/s1_{run}/s1_ordinal.json`): 봉인 폴더가 아니라 산출물 폴더(git 작업 트리 안, untracked)에 남아 있음 — SUPERSEDED 표시 + 권한 600 으로 제한. 봉인 폴더 이동 여부는 사용자 판단. git·ZIP·외부 공유 대상에서 제외.
- 역산 검사 한계: 부트스트랩 구간은 기본 검사에 넣지 않았고(검증자가 구간 안 점 추정 가정으로 추가해도 결과 같음), 환자 단위 비중은 환자 키가 공개되지 않아 인코딩 불가 — 이 두 값을 쓴 역산은 확인 범위 밖.
- 후보 이름별 성능 미공개. 원문·식별번호 출력 없음.
"""

    docs["06_FINAL_RESEARCH_DECISION.md"] = head + f"""# 06. 최종 판단

## 판정: {R['case']}
- 주 지표 MAE 차이 {P['diff']:+.2f} {ci(P['ci95'])}, 최종 결론 '{R['final_verdict']}'.
- 기준 모델 재현: {rep['status']}(불일치 {rep['mismatch_rows_vs_006']}행) → 006 D 와의 직접 비교로 유효.

## 개선이 확인된 부분
- {'주 지표 개선' if imp else '없음(사전 규칙 기준).'}

## 개선이 확인되지 않은 부분
- MAE: 최종 '{R['final_verdict'].split('(')[0]}'. 분할 반복 개선 판정 {SR['repeats_improved']} — 과반 미달.
- 0점 재현율: 두 모델 모두 10건 미만 맞힘 — 개선 근거 없음.
- 방향 반대 오류율: 차이 구간 {ci(S['reversal_of_all']['ci95'])} — 변화 확인 안 됨(비악화 증명 아님).
- 강도 오류율: 차이 구간 {ci(S['strength_of_all']['ci95'])} — 감소 근거 없음.

## 부작용·새로운 오류(탐색, 비보정)
- 5단계 정확 일치 차이 {S['exact']['diff(ORDINAL−BASE)']:+.2f} {ci(S['exact']['ci95'])} — {exact_txt}.
- 변화 없음 혼동률 차이 구간 {ci(S['zero_confusion_of_all']['ci95'])}.
- {shift_txt}.

## 기존 MedMap 에 재사용 가능한 부분
- 006 D 의 정확 재현 경로와 겹별 저장 모델 — 재학습 없이 문장 변형 반응 검사(007 에서 차단됐던 것)를 할 수 있게 됐다.
- 환자 군집 짝지은 비교·분할 반복·역산 방지 가림 코드와 정수 계획 역산 검사.
- 순서형 출력 자체를 MedMap 에 붙일 근거는 없다.

## 다음 연구 방향(하나)
- 저장된 006 D 모델로 문장 민감도 검사(부정·강도·변화 없음 표현을 바꾼 합성 문장에 대한 예측 반응) — 출력 구조가 아니라 입력 표현의 한계를 먼저 확인한다. 실행은 새 번호·rg-plan→rg-gate 후.

## 최종 질문에 대한 답
"점수 순서를 고려해 학습하는 것이 더 정확하고 안정적인 판단을 만드는가" → 이 자료·이 설정에서는 **{"확인되지 않았다" if not imp else "MAE 기준 개선이 관찰됐다"}.** 주 지표 평균 절대 오차 {P['BASE_mae']:.2f} → {P['ORDINAL_mae']:.2f}, 차이 {P['diff']:+.2f} {ci(P['ci95'])}, 최종 '{R['final_verdict'].split('(')[0]}'. {'순서형 구조를 주 모델로 유지할 근거 없음' if not imp else '순서형 구조를 다음 후보로 유지할 근거'}. 사후 설계 탐색, 단일 기관, 임상 성능·환자 안전성 평가 아님.

## 최종 검토(PASS / FAIL / UNKNOWN / NOT_EVALUATED)
| 구분 | 항목 | 판정 |
|---|---|---|
| 기존 결과 | 006 코드·예측, 007 코드·보고서, 005~007 RG 기록 변경 없음(해시 {npres}개 — 스냅숏은 실행 직후 생성, 수정 시각으로 보완) | {pres} |
| 재현 | 행 연결·환자 분할·특징·분류기 설정 일치, 건별 예측 일치 | {'PASS' if rep['status'] == 'REPRODUCED_EXACT' else 'FAIL'} |
| 순서형 | 다섯 점수 순서·확률 합 1·음수 없음·누적 단조성(합성 테스트 + PAVA) | PASS |
| 순서형 | 훈련·시험 누수 없음, 기준선과 같은 입력·변환기 | PASS |
| 순서형 | 구조 외 다른 요소 불변 | PASS(정규화 강도 차이는 한계로 기재) |
| 평가 | MAE·정확 일치·방향 일치·방향 반대·강도·환자 단위 구간 | PASS |
| 평가 | 0점 재현율 차이 | NOT_EVALUATED(분자 10 미만 — 가림·해석 금지) |
| 안전 | 사후 정보 누수 차단(입력 두 열) | PASS |
| 안전 | 문자열 일치 밖 누수 | UNKNOWN |
| 안전 | 원문·식별번호 비공개 | PASS |
| 안전 | 작은 칸 가림·역산(공개 v1) | FAIL(SUPERSEDED) |
| 안전 | 작은 칸 가림·역산(공개 v2, 정수 계획 재검사) | {'PASS' if reid_ok else 'FAIL'} |
| 안전 | 006+007 기존 공개본만으로의 칸 좁힘 | UNKNOWN(008 이전 상태, 사용자 판단) |
| 안전 | 승인 범위 준수 | PASS |
| 해석 | 전문가 점수≠확진, 탐색 실험, 단일 기관·192명, 성능≠임상 안전성, 그래프 주장 없음, 개선 없음 그대로 보고 | PASS |
| 해석 | 참조표준 판정자 수 | UNKNOWN |
"""
    for name, txt in docs.items():
        (OR / name).write_text(txt, encoding="utf-8")
        print("wrote", name)


if __name__ == "__main__":
    main(sys.argv[1])
