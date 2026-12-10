"""EXP-DO-07 보고서 — 공개 가림 집계만 읽는다(봉인 결과 미열람)."""
import json
import sys
from math import sqrt
from pathlib import Path

H = Path(__file__).resolve().parent
RUN = sys.argv[1] if len(sys.argv) > 1 else "RUN_07B_20261128c"
A = json.loads((H / "outputs/audit07a_public_RUN_07A_20261128.json").read_text(encoding="utf-8"))
R = json.loads((H / f"outputs/run07_public_{RUN}.json").read_text(encoding="utf-8"))["groups"]
N = 178


def g(sec, tp, item=""):
    v = R.get(f"{sec}|{tp}|{item}", {})
    if not v:
        return "없음"
    if "MASKED_GROUP" in v:
        return "가림(1~9 칸) — 상태: " + ",".join(sorted({x.split(":")[-1] for x in v["MASKED_GROUP"]}))
    return ", ".join(f"{k.split(':')[-1]} {n}" for k, n in sorted(v.items(), key=lambda t: -t[1]))


def gv(sec, tp, item, key):
    v = R.get(f"{sec}|{tp}|{item}", {})
    return None if "MASKED_GROUP" in v else v.get(key)


def wilson(k, n, z=1.959964):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


P = A["patients"]
O = A["orders"]
Rp = A["reports"]
groups = [("COPD", "COPD"), ("심부전", "HF"), ("천식", "ASTHMA"), ("CKD", "CKD"), ("4개 중 1개 이상", "ANY_CHRONIC"), ("복수 만성질환", "MULTI_CHRONIC"), ("4개 모두 없음", "NONE_OF_4")]
ct = "\n".join(f"| {a} | {P.get(f'patients:{b}:PE_POS')} | {P.get(f'patients:{b}:PE_NEG')} | "
               + (lambda n: f"{wilson(round(.8*n), n)[0]:.2f}–{wilson(round(.8*n), n)[1]:.2f}" if isinstance(n, int) and n else "—")(P.get(f'patients:{b}:PE_POS')) + " |"
               for a, b in groups)
tps = ("T_ED", "T_30", "T_60", "T0", "T_PRECT", "T1")
pre = "\n".join(f"| {tp} | {g('pretest', tp)} | {g('R2_status', tp, 'copd')} | {g('R2_status', tp, 'pe')} | {g('R2_review', tp, 'review_actions')} |" for tp in tps)
lab = "\n".join(f"| {lc} | {g('avail_time', 'T_60', lc)} | {g('avail_time', 'T_PRECT', lc)} | {g('avail_time', 'T1', lc)} |"
                for lc in ("DDIMER", "NTPROBNP", "TROPONIN", "CREATININE", "CRP", "SAO2"))
eg = "\n".join(f"| {tp} | {g('R2_avail', tp, 'EGFR')} | {g('R3_avail', tp, 'EGFR')} | {g('R3b_avail', tp, 'EGFR')} | {g('R2_vs_R3b', tp)} |" for tp in tps)
sub = {k: v for k, v in O.items() if k.startswith("subtype:")}
txt = f"""# EXP-DO-07 검사 전 판단 시점 재구축·개발 코호트 확대 — 보고서(2026-11-28)

자체 검증이며 독립 검증 아님. 실제 실행 3회(단계 1 감사 1회, 단계 2 재분석 3회 중 1회 실패·1회 사후 수정 전 결과). 봉인 결과는 에이전트가 읽지 않았고 아래 수치는 공개 가림 집계(1~9 칸 묶음·시점 간·조건 간 차분 가림)에서 생성. 참조 라벨은 코호트 규모 집계에만 사용, 성능 평가·최적화 없음. Ext-PE TEST 미사용. 커밋 없음.

## 0. 실행 기록(실패 포함)
| 실행 | 결과 | 처리 |
|---|---|---|
| RUN_07A(감사) | 성공 | 공개본 1차는 '아분절 단독' 칸을 양성·음성과 같은 묶음에 넣어 과도하게 가림 → 묶음 분리 후 봉인 결과에서 공개본만 재생성(1차본 보존) |
| RUN_07B | FAILED:TypeError | 01A ts() 의 시간대 없는 주문 시각을 UTC 방문 시각과 비교 → UTC 해석(01A 규칙) + 재현 시험 |
| RUN_07B b | 성공 | eGFR 계산 171명 중 T1 사용 가능 37명 → 원인 조사(아래 §4) |
| {RUN} | 성공 | 사전 등록 변경 1(R3b — 결과 확인 후 변경으로 표시) |

## 1. 질문별 답
| # | 질문 | 판정 | 결과 |
|---|---|---|---|
| 1 | CTPA 주문 식별 | 실제 확인 완료 — 불가 | poe 영상 주문 세부 종류 {dict(sorted(sub.items(), key=lambda t: -t[1] if isinstance(t[1], int) else 0))}. **poe_detail 에 영상 주문 항목 0개**({A['poe_detail_fields'] or '없음'}) → CTPA 와 다른 CT 구분 근거 없음. 처리 유형 New {O.get('transaction:New')}·Change {O.get('transaction:Change')}·D/C {O.get('transaction:D/C')}, 중단 연결 {O.get('has_discontinue_of')}/{O.get('has_discontinued_by')} |
| 2 | T1 이전 영상 주문 중 CTPA | 판단 불가 | 위와 같은 이유. EXP-DO-06 의 123명은 모든 영상 주문, 이번 T_PRECT 는 'CT Scan' New 주문만 |
| 3 | 주문 전 판단 시점 확보 | 부분 확인 | 첫 CT 주문이 창 안에 있는 환자 {gv('cohort', '', '', 'has_first_ct_order_in_window')}명 → T_PRECT(첫 CT 주문 −1초, CTPA 주문 전의 보수적 하한). 고정 시점의 주문 전 비율은 §2 |
| 4 | 가용 시각 엄격 처리 시 감소 | 실제 확인 완료 | 파이프라인은 이미 storetime(가용) 기준. 검체 채취(charttime)는 됐지만 결과 미저장인 환자: T_60 트로포닌 {gv('avail_time', 'T_60', 'TROPONIN', 'T_60:TROPONIN:charted_not_yet_stored')}·NT-proBNP {gv('avail_time', 'T_60', 'NTPROBNP', 'T_60:NTPROBNP:charted_not_yet_stored')}·D-dimer {gv('avail_time', 'T_60', 'DDIMER', 'T_60:DDIMER:charted_not_yet_stored')}명 — charttime 기준이었다면 들어왔을 결과(§3) |
| 5 | eGFR 계산 가능 | 실제 확인 완료 | 창 안 계산 eGFR 있는 환자 {gv('egfr_cohort', '', '', 'patients_with_computed_egfr_any_time_in_window')}명(나이 상한 비식별 환자는 제외 — 칸 가림). 판단 시점별 사용 가능은 §4 |
| 6 | eGFR 이 안전성 판단을 바꾸나 | 실제 확인 완료 | R2 대 R3b 차이 유형은 §4. REVIEW 행동은 모든 시점·조건에서 0 |
| 7 | D-dimer·임상 확률 개선 | 해결 실패(원천 부족) | Wells·Geneva(심박수 상호 배타 수정 후) 모든 시점 UNDETERMINED: {g('scores', 'T_PRECT', 'geneva')} / {g('scores', 'T1', 'wells')}. D-dimer 상태 집합에 AVAILABLE 없음 |
| 8 | 새로 활용 가능한 정보 | 부분 확인 | 계산 eGFR(R3b). 나머지 규칙 추가 없음(위험도 평가 역할 정보는 발생 근거로 쓰지 않음) |
| 9 | COPD 178명 판단 변화 | 실제 확인 완료 | COPD 는 모든 시점 SUPPORTED(H0 기록), PE 상태는 소수 칸으로 비공개, CKD·당뇨 모듈 UNKNOWN 유지 여부 §4 |
| 10 | DEV 급성 PE 고유 환자 | 실제 확인 완료 | CTPA 판독이 있는 DEV 환자 {Rp['dev_subjects_with_ctpa_report']}명(판독 {Rp['dev_reports']}건, 2건 이상 {Rp['subject_ge2_reports']}명). 급성 판독이 있는 환자 {Rp['subject_any_acute']}명, 급성 없이 아분절만 {Rp['subject_subsegmental_without_acute']}명, 만성만 {Rp['subject_chronic_only']}명, 불확실 포함 {Rp['subject_any_equivocal']}명, 음성만 {Rp['subject_negative_only']}명 |
| 11 | 만성질환별 코호트 | 실제 확인 완료 | §2 표(01A 규칙: 24시간 안 첫 CTPA, 환자당 1방문) |
| 12 | COPD 외 적합 질환 | 판단 | 단일 질환은 양성 10~17명으로 비슷. 통합(4개 중 1개 이상)이 양성 35명으로 가장 큼. 심부전은 Ly 외(2023)와 같은 가림 구조 — 재현 대상으로 적합 |
| 13 | 검사 전 정보 충분? | 원천 자료 부족 | 주문 전 시점에는 트로포닌·NT-proBNP 대부분 미저장(§3), 의사 가설·검사 전 확률·일측 하지 소견 없음 |
| 14 | 성능 평가 표본 | 부분 | §2 신뢰구간 — 만성질환 하위군 단독은 부족, 통합 또는 DEV 전체에서만 의미 있는 폭 |
| 15 | TEST 접근 사고 범위 | 실제 확인 완료(코드·기록) | 01A 로더가 TEST 행의 subject_id 만 판정 후 버리며 '버린 행 수' 1개 집계를 봉인 흐름표에 남김 → EXP-DO-06 감사 1차 공개본(공유 금지 보존)·대화 문맥에 그 수 1개 노출. TEST 라벨·판독문 열 참조·저장, 환자별 추론, 결과 집계, 개발 판단 활용 없음(코드 근거). 영향: 분할 크기 노출 — 라벨 정보 없음, 독립 평가 자격 유지로 판단(사용자 확인 권장). 이번 실행기는 TEST 행을 세지도 않음(시험 고정) |
| 16 | EXP-DO-08 비교 대상 | 제안 | §5 |

## 2. 개발 코호트(DEV, 환자당 1방문)
| 군 | PE 양성 환자 | PE 음성 환자 | 민감도 0.8 가정 시 95% CI |
|---|---|---|---|
{ct}
- 군은 겹친다(합산 금지). '4개 중 1개 이상'과 '4개 모두 없음'은 서로 배타. 아분절 단독 양성은 별도 칸(일부 가림). CTPA 를 받지 않은 방문은 PE 음성이 아니라 '참조 검사 미시행'(예: 4개 모두 없음 군 방문 중 CTPA 없음 {A['visits'].get('visits:NONE_OF_4:no_ctpa_in_visit')}건). CTPA 시행 환자 결과를 전체 ED 환자로 일반화하지 않음.

## 3. 판단 시점(COPD 178명)
| 시점 | 첫 CT 주문과의 관계 | COPD | PE | REVIEW 행동 수 |
|---|---|---|---|---|
{pre}

결과 저장 시각 기준 검사 가용(환자 수, 검체 채취 여부·결과 저장 여부):
| 검사 | T_60 | T_PRECT | T1 |
|---|---|---|---|
{lab}

- T1 은 첫 CT 주문 이후(주문 있는 123명 전부). T_60 도 일부는 이미 주문 이후. T_PRECT 는 주문이 있는 환자만 정의 — 선택 편향.

## 4. eGFR(CKD-EPI 2021 계산)
| 시점 | R2(계산 없음) | R3(계산 추가) | R3b(변경 1: 값 없는 기록 eGFR 해석 제외) | R2 대 R3b 차이 유형 |
|---|---|---|---|---|
{eg}
- R3 에서 사용 가능이 적었던 원인: 값·단위가 빈 기록 eGFR 이 같은 시각에 있으면 해석 계층이 '더 새로운 결과 대기'(NEWER_RESULT_PENDING)로 읽음(합성 재현). R3b 는 결과 확인 후 변경 — 사후 조건으로 표시.
- CKD 모듈(ckd04a) 결정: R2 T1 {g('R2_status', 'T1', 'ckd04a')} / R3b T1 {g('R3b_status', 'T1', 'ckd04a')} / R3b T_PRECT {g('R3b_status', 'T_PRECT', 'ckd04a')} — 계산 eGFR 이 생겨도 CKD 판단은 변하지 않음(지속 3개월 기준 미충족·이전 기록 부족 추정, 사유 비공개 — 확인 필요). 판단 변화 유형은 발화(TYPE4)만.
- 계산값은 안정 상태 미평가, 단일 측정으로 CKD 진단하지 않음, PE 근거 아님.

## 5. 다음 연구(EXP-DO-08) 제안
- 코호트: DEV 의 CTPA 시행 환자 전체(만성질환 4종 유무로 층화), 환자 단위 교차검증, TEST 는 최종 1회.
- 시점: 고정 시점(T_ED·T_30)을 주 분석(CTPA 미시행 환자에도 적용 가능), T_PRECT 는 주문 있는 환자 보조 분석.
- 기준선: 질병별 독립 CDSS, FLAT, 개정 Geneva(완전 점수 가능 환자 — 현재 0명이므로 계획상 '적용 불가'로 보고), 활력·검사 기반 단순 통계 기준선(로지스틱 등, 환자 단위 교차검증), 기존 M_ADI(독립 CDSS 대비 결정 우위 없음 유지).
- 주 지표: 같은 경고 수에서 PE 발견, 민감도·특이도·AUROC·AUPRC, 판단 보류율, 환자 단위 신뢰구간. 결과를 보기 전 사전 등록.
- 병목: 검사 전 시점에는 핵심 검사 결과가 대부분 아직 없음 → 정보 선택 연구(연구 E)는 '아직 모르는 결과를 미리 알고 고르지 않도록' 관측 시점 기준 설계 필요.
"""
(H / "REPORT_07.md").write_text(txt, encoding="utf-8")
print("written", len(txt))
