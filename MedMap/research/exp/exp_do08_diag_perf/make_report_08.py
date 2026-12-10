"""EXP-DO-08 보고서 생성 — 공개 가림 집계(기계 점검 통과본)에서만 숫자를 가져온다. 봉인 파일은 읽지 않는다.
사용: python -I make_report_08.py outputs/run08_public_RUN_08_20261129_v3.json REPORT_08.md"""
from __future__ import annotations

import json
import sys
from pathlib import Path

D = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
OUT = Path(sys.argv[2])
NAMES = {"B0": "B0 발생률", "B1": "B1 질병별 독립 CDSS", "B2": "B2 MedMap 통합", "B3": "B3 FLAT", "B6": "B6 M_ADI", "B7": "B7 근거 우선순위",
         "M0": "M0 LR 원본", "M1": "M1 LR 원본+MedMap", "M2": "M2 LightGBM 원본", "M3": "M3 LightGBM 원본+MedMap"}
VK = {"IMPROVED": "개선 확인", "WORSENED": "악화 확인", "NO_DIFFERENCE_CONFIRMED": "차이 미확인", "INSUFFICIENT_SAMPLE": "표본 부족", "NOT_APPLICABLE": "적용 불가"}


def f(x, n=3):
    if isinstance(x, float):
        return f"{x:.{n}f}"
    return "가림" if x == "<10" else ("없음" if x is None else str(x))


def pct(x):
    return f"{100 * x:.1f}%" if isinstance(x, float) else f(x)


def ci(t):
    return "—" if not t or t[0] is None else f"{t[0]:.3f}–{t[1]:.3f}"


def dci(d):
    if not d or d.get("diff") is None:
        return "적용 불가"
    return f"{d['diff']:+.3f} ({f(d.get('lo'))}–{f(d.get('hi'))})"


L = []
w = L.append
P, CI = D["primary"], D["ci"]
fl, lo = D["flow"], D["cohort_flow_loader"]
pos = fl["primary_set:True:1"]
neg = fl["primary_set:True:0"]
n = pos + neg
w("# EXP-DO-08 실제 환자 기반 진단 성능 비교 및 실패 원인 분석 — 보고서(2026-11-29)\n")
w("자체 검증이며 독립 검증 아님. DEV 환자 단위 5-fold 교차검증(외부 임상 검증 아님). 실제 실행 1회(RUN_08_20261129, 13:31→13:48, 종료 코드 0, 최대 RSS "
  f"{D['runtime']['max_rss_kib'] // 1024} MiB). 봉인 결과는 에이전트가 읽지 않았고 아래 숫자는 공개 가림 집계(3차본, 기계 점검 통과)에서 생성. Ext-PE TEST 미사용. 커밋 없음.\n")
w("'가림' = 1~9 칸, 또는 다른 공개 칸과의 합·차로 1~9 칸이 계산되지 않도록 추가로 가린 칸(실제 값이 클 수 있음).\n")
w("## 0. 실행·공개 기록(실패 포함)")
w("| 항목 | 결과 |\n|---|---|")
w("| 실행 | 관문 통과(사용자 생성 승인 파일) → SEALED_WRITTEN. 봉인 로그가 한 줄보다 길어 표시 불가로 판정(열지 않음 — 경고 출력 추정, 확인 필요) |")
w("| 공개 1차본 | 로더 흐름표 묶음 가림 누락 → index 라벨 1~9 칸이 합계 차로 역산 가능 → 공유 금지 보존 |")
w("| 공개 2차본 | T_60 라벨별 시점 칸이 전체 양성 수와의 차로 역산 가능 → 재생성 중 삭제(보존 원칙 위반, 재현 가능) |")
w("| 공개 3차본 | 시점 행 라벨 합침 + 보완 가림 + 실패 쌍 가림 → 점검 통과. 대가: T_60 검사 가용성 표 대부분 가림 |")
w("| 사전 등록 | PREREG_08.md(실행 전 고정) + 변경 1(실행 후, 공개 가림만) |\n")
w("## 1. 코호트(질문 1·2·3)")
w("| 단계 | 수 |\n|---|---|")
for k, lab in (("s1_dev_reports", "DEV 판독 기록"), ("s2_dev_subjects", "고유 환자"), ("s3_dev_ed_visits", "DEV 환자의 ED 방문"),
               ("s4_visits_with_ctpa_in_visit", "방문 기간 안 CTPA 연결 방문"), ("s4_subjects_with_ctpa_in_visit", "그런 방문이 있는 환자"),
               ("s5_subjects_first_eligible_visit", "도착 24시간 안 CTPA 첫 방문(환자당 1, 라벨 무관)")):
    w(f"| {lab} | {f(lo[k])} |")
w(f"| index 라벨 분류 | 묶음 가림(1~9 칸 포함) — 아래 주 분석 집합 표로 대체 |")
w(f"| 주 분석 집합(T_60 참조 전·첫 CT 주문 이후 아님) | {n}명(급성 PE {pos}, 음성 {neg}) |")
w(f"| T_60 에서 제외: 첫 CT 주문 이후 또는 참조 검사 이미 시행 | 급성 {fl['primary_set:False:1']}, 음성 {fl['primary_set:False:0']} |")
w(f"| 주 분석 정의 밖(아분절 단독·만성 단독·불확실 등) | 주 분석 집합 안 {fl['primary_set:True:None']}, 밖 {fl['primary_set:False:None']} |\n")
w("- 라벨 무관 첫 방문 선택으로 급성 PE 환자 수가 EXP-DO-07 집계(급성 판독 환자 349)보다 적다: 급성 판독이 첫 적격 방문이 아닌 환자는 그 방문 라벨(대개 음성)로 들어가거나 제외된다. 양성 우선 선택 편향을 없앤 결과.")
sg = D["subgroups"]
w("\n| 층(주 분석 집합) | 환자 | 급성 PE |\n|---|---|---|")
for g, lab in (("G0", "G0 4개 기록 없음"), ("G1", "G1 1개 이상"), ("G2", "G2 복수"), ("G3", "G3 COPD"), ("G4", "G4 심부전"), ("G5", "G5 천식"), ("G6", "G6 CKD"), ("G7", "G7 전체")):
    r = sg.get(g, {})
    w(f"| {lab} | {f(r.get('n'))} | {f(r.get('pos'))}{' (표본 부족)' if r.get('status') else ''} |")
w("- 층은 겹친다(합산 금지). 질환은 이전 청구 코드 기준(활성·악화 미판정).\n")
w("## 2. 판단 시점(질문 4)")
w("| 시점 | 첫 CT 주문 전 | 주문 시각 미확인 | 주문 이후 / 참조 이미 시행 |\n|---|---|---|---|")
for t in ("T_ED", "T_30", "T_60"):
    w(f"| {t} | {f(fl.get(f'{t}:PRE_REFERENCE:BEFORE_FIRST_CT_ORDER'))} | {f(fl.get(f'{t}:PRE_REFERENCE:FIRST_CT_ORDER_TIME_UNKNOWN'))} | "
      f"{f(fl.get(f'{t}:PRE_REFERENCE:AFTER_FIRST_CT_ORDER', 0))} / {f(fl.get(f'{t}:REFERENCE_PERFORMED_BEFORE_T:AFTER_FIRST_CT_ORDER', 0))}+{f(fl.get(f'{t}:REFERENCE_PERFORMED_BEFORE_T:FIRST_CT_ORDER_TIME_UNKNOWN', 0))} |")
w("- 전체 코호트(라벨 정의 밖 포함) 기준. EXP-DO-07 의 T_30·T_60 = min(도착+n분, T1) 절단을 제거 — 참조 검사가 이미 시행된 환자는 그 시점에서 제외.")
w("- 신뢰할 수 있는 검사 전 범위: 도착~60분 중 첫 CT 주문 전. CTPA 주문 자체는 식별 불가 → '첫 CT 주문 전'이 상한. 주문 시각 미확인 환자는 주 분석에 포함(민감도: 확인된 주문 전만 = before_only_T_60).\n")
w("## 3. 전체 성능(주 분석, T_60, 환자 단위 OOF)(질문 5~11)")
w(f"분모: {n}명, 급성 PE {pos}명(유병률 {pct(pos / n)}).\n")
w("| 비교군 | AUROC (95% CI) | AUPRC (95% CI) | 10% 예산 발견율 (95% CI) | 20% | 30% | 50% | 서로 다른 점수 수 |\n|---|---|---|---|---|---|---|---|")
for m in ("B0", "B1", "B2", "B3", "B6", "B7", "M0", "M1", "M2", "M3"):
    x, b = P[m], P[m]["budgets"]
    w(f"| {NAMES[m]} | {f(x['auroc'])} ({ci(CI[m]['auroc'])}) | {f(x['auprc'])} ({ci(CI[m]['auprc'])}) | {pct(b['0.10']['detection_rate'])} ({ci(CI[m]['det_0.10'])}) | "
      f"{pct(b['0.20']['detection_rate'])} | {pct(b['0.30']['detection_rate'])} | {pct(b['0.50']['detection_rate'])} | {f(x['n_distinct_scores'])} |")
w("- 경고 예산 = 풀링 OOF 상위 ⌈pN⌉, CDSS 동점은 무작위 순위 기대값. 10% 예산에서 동점 경계 묶음 크기: "
  + ", ".join(f"{m} {f(P[m]['budgets']['0.10']['boundary_tie_group'])}" for m in ("B1", "B3", "B6")) + "명.")
w("\n기본 운영점(CDSS: PE SUPPORTED·CONFLICT = 경고 / ML: 학습 fold 양성률 이상 = 경고 / M_ADI: REVIEWED):\n")
w("| 비교군 | 경고 수 | 민감도 | 특이도 | PPV | NPV | 균형 정확도 | 판단 보류율 |\n|---|---|---|---|---|---|---|---|")
for m in ("B1", "B3", "B6", "M0", "M1", "M2", "M3"):
    d = P[m].get("default", {})
    w(f"| {NAMES[m]} | {f(d.get('alerts'))} | {f(d.get('sens'))} | {f(d.get('spec'))} | {f(d.get('ppv'))} | {f(d.get('npv'))} | {f(d.get('bal_acc'))} | {f(d.get('abstain_rate'))} |")
w(f"- B1·B2 는 경고 {P['B1']['default']['alerts']}명뿐이고 나머지는 판단 보류(UNKNOWN) — 혼동표 칸이 1~9 라 비율은 가림. B3(FLAT)은 경고 {P['B3']['default']['alerts']}명(만성 모듈의 PE 위험 규칙이 FLAT 에서는 PE 주장에 합류하는 구조 차이로 추정 — 확인 필요).\n")
w("확률 보정(OOF):\n")
w("| 모델 | Brier | 보정 절편 | 보정 기울기 |\n|---|---|---|---|")
for m in ("M0", "M1", "M2", "M3"):
    c = P[m]["calibration"]
    w(f"| {NAMES[m]} | {f(c['brier'])} | {f(c['cal_intercept'])} | {f(c['cal_slope'])} |")
w(f"- 기울기 {min(P[m]['calibration']['cal_slope'] for m in ('M0','M1','M2','M3')):.2f}~{max(P[m]['calibration']['cal_slope'] for m in ('M0','M1','M2','M3')):.2f}: 예측이 지나치게 극단적(과적합·신호 약함). 확률 그대로 임상 사용 불가.\n")
w("## 4. 주 비교(사전 등록 4개, 10% 예산 발견율, Holm)")
w("| 비교 | 10% 발견율 차 (95% CI) | p | Holm | 판정 | AUROC 차 | AUPRC 차 |\n|---|---|---|---|---|---|---|")
for k, v in D["primary_comparisons"].items():
    w(f"| {k} | {dci(v['det_0.10'])} | {f(v['det_0.10'].get('p_two_sided'))} | {D['holm'].get(k)} | {VK[D['primary_verdicts'][k]]} | {dci(v['auroc'])} | {dci(v['auprc'])} |")
w("\n보조 비교(다중비교 보정 없음 — 탐색):\n")
w("| 비교 | 10% 발견율 차 | AUROC 차 | AUPRC 차 |\n|---|---|---|---|")
for k, v in D["secondary_comparisons"].items():
    w(f"| {k} | {dci(v['det_0.10'])} | {dci(v['auroc'])} | {dci(v['auprc'])} |")
eq = D["cdss_equality"]
w("\nCDSS 판단 일치(주 분석 집합): " + "; ".join(f"{k} {f(v)}" for k, v in eq.items()) + ". Wells·개정 Geneva: " +
  ", ".join(f"{k} {f(v)}" for k, v in D["clinical_scores"].items()) + " → NOT_APPLICABLE.\n")
w("## 5. 목표 민감도·고정 임계값(학습 fold 안에서 선정)")
w("| 모델 | 목표 80%: 달성 민감도 / 경고 수 | 90% | 95% | 고정 10% 임계값: 민감도 / 경고 수 / PPV |\n|---|---|---|---|---|")
for m in ("M0", "M1", "M2", "M3", "B3", "B6"):
    ts, fb = P[m].get("target_sens", {}), P[m].get("fixed_budget", {})
    cell = lambda t: f"{f(ts[t]['sens'])} / {f(ts[t]['alerts'])}" if t in ts else "—"
    fbb = fb.get("0.10", {})
    w(f"| {NAMES[m]} | {cell('0.80')} | {cell('0.90')} | {cell('0.95')} | {f(fbb.get('sens'))} / {f(fbb.get('alerts'))} / {f(fbb.get('ppv'))} |")
w(f"- CDSS 는 점수 수준이 몇 개뿐이라 목표 민감도가 '거의 전원 경고'로만 달성된다(B1 목표 80% 경고 {f(P['B1']['target_sens']['0.80']['alerts'])}명).\n")
w("## 6. 만성질환 층(질문 13·14) — 공통 임계값")
w("| 층 | 환자 / 양성 | 모델: AUROC · AUPRC/유병률 · 10% 공통 컷 발견율 |\n|---|---|---|")
for g in ("G0", "G1", "G5", "G7"):
    r = sg[g]
    w(f"| {g} | {r['n']} / {r['pos']} | " + "; ".join(f"{m} {f(r[m]['auroc'])} · {f(r[m].get('auprc_lift'), 2)} · {pct(r[m]['det_0.10_common_cut'])}" for m in ("B1", "B6", "M0", "M2", "M3")) + " |")
w(f"- G1 양성 {sg['G1']['pos']}명, G5 {sg['G5']['pos']}명 — 신뢰구간이 넓다. G2·G3·G4·G6 은 양성 또는 음성 < 10 으로 표본 부족(지표 비공개, 일부 n 은 역산 방지 가림). 질문 14(복수 만성질환)는 판단 불가.")
w(f"- G1 에서 M2 {pct(sg['G1']['M2']['det_0.10_common_cut'])}·M3 {pct(sg['G1']['M3']['det_0.10_common_cut'])}(10% 공통 컷 발견율). M0 {pct(sg['G1']['M0']['det_0.10_common_cut'])}, B6 {pct(sg['G1']['B6']['det_0.10_common_cut'])}. 소표본이라 방향만 참고.\n")
w("MedMap 파생 특징의 층별 효과(질문 F):\n")
w("| 층 | M1−M0 AUROC | M1−M0 AUPRC | M3−M2 AUROC | M3−M2 AUPRC |\n|---|---|---|---|---|")
for g, v in D["f6_by_group"].items():
    w(f"| {g} | {dci(v['M1_vs_M0']['auroc'])} | {dci(v['M1_vs_M0']['auprc'])} | {dci(v['M3_vs_M2']['auroc'])} | {dci(v['M3_vs_M2']['auprc'])} |")
w("\n## 7. 입력 구성·제거(질문 15·19, 탐색)")
ab, av = D["ablation"], D["ablation_vs_F"]
w("| 구성 | LR AUROC / AUPRC / 10% | LR 대 F(AUROC 차) | LightGBM AUROC / AUPRC / 10% | LightGBM 대 F(AUROC 차) |\n|---|---|---|---|---|")
lab = {"cum_A": "A 인구학", "cum_B": "B +과거력", "cum_C": "C +주호소", "cum_D": "D +활력", "cum_E": "E +검사", "cum_F": "F +파생(기준)", "cum_G": "G +MedMap",
       "minus_chronic": "F − 만성질환", "minus_hx_vte": "F − 이전 VTE", "minus_cc": "F − 주호소", "minus_vitals": "F − 활력", "minus_labs": "F − 검사",
       "minus_missing_indicators": "F − 결측 표시"}
for k, nm in lab.items():
    a, b = ab[f"LR:{k}"], ab[f"LGBM:{k}"]
    ca = av.get(f"LR:{k}_vs_LR:F", {}).get("auroc")
    cb = av.get(f"LGBM:{k}_vs_LGBM:F", {}).get("auroc")
    w(f"| {nm} | {f(a['auroc'])} / {f(a['auprc'])} / {pct(a['det_0.10'])} | {dci(ca) if ca else '—'} | {f(b['auroc'])} / {f(b['auprc'])} / {pct(b['det_0.10'])} | {dci(cb) if cb else '—'} |")
c = ab["LR:chronic_interaction"]
w(f"| F + 만성×증상·활력 상호작용(LR) | {f(c['auroc'])} / {f(c['auprc'])} / {pct(c['det_0.10'])} | {dci(av['LR:chronic_interaction_vs_LR:F']['auroc'])} | — | — |")
w("- 검사 제거와 결측 표시 제거에서 AUROC 가 떨어졌다(CI 가 0 아래). 결측 여부 자체가 예측 정보 — 진료 과정(누구에게 검사를 냈나)을 반영할 수 있어 인과로 해석하지 않는다.")
w("- 활력 제거 시 오히려 AUPRC·발견율이 올랐다(LR AUPRC 차 CI 0 위). 고정 하이퍼파라미터에서 활력 열(마지막 값·횟수·결측)이 잡음으로 작동한 것으로 추정 — 탐색 결과, 확인 필요.")
w("- 만성질환 정보 제거·상호작용 추가: 차이 미확인(층별도 동일). 기존 질환 정보가 신규 PE 탐지를 개선하거나 악화시킨다는 근거 없음(질문 19).\n")
ce = D["chronic_effect"]["by_group"]
w("| 만성질환 정보 비교(층별) | AUROC 차 | AUPRC 차 |\n|---|---|---|")
for k, v in ce.items():
    w(f"| {k} | {dci(v['auroc'])} | {dci(v['auprc'])} |")
w("\n## 8. 시간별(질문 18) — 같은 환자 집합(주 분석 집합)")
ts = D["time_same_set"]
w("| 시점 | B1 AUROC / 10% | M0 AUROC / 10% | M2 AUROC / 10% |\n|---|---|---|---|")
for t in ("T_ED", "T_30", "T_60"):
    w(f"| {t} | {f(ts[t]['B1']['auroc'])} / {pct(ts[t]['B1']['det_0.10'])} | {f(ts[t]['M0']['auroc'])} / {pct(ts[t]['M0']['det_0.10'])} | {f(ts[t]['M2']['auroc'])} / {pct(ts[t]['M2']['det_0.10'])} |")
tc = D["time_same_set_cmp"]
w("\n| 모델 | T_60−T_ED AUROC | T_60−T_30 AUROC | T_60−T_ED 10% 발견율 |\n|---|---|---|---|")
for m in ("B1", "M0", "M2"):
    w(f"| {m} | {dci(tc[m]['T_60_vs_T_ED']['auroc'])} | {dci(tc[m]['T_60_vs_T_30']['auroc'])} | {dci(tc[m]['T_60_vs_T_ED']['det_0.10'])} |")
w("- B1 은 시간에 따라 판단이 전혀 변하지 않음(차 0). M0 는 T_ED→T_60 AUROC 소폭 증가(CI 0 위), 발견율 차이 미확인.")
la = D["lab_availability_primary_set"]["T_30"]
w(f"- T_30 검사 가용(주 분석 집합): NT-proBNP 미채취 G0 {f(la.get('G0:NTPROBNP:NOT_CHARTED_BY_T'))}/{sg['G0']['n']}·G1 {f(la.get('G1:NTPROBNP:NOT_CHARTED_BY_T'))}/{sg['G1']['n']}, 트로포닌 T 채취 후 미저장 G0 {f(la.get('G0:TROPONIN_T:CHARTED_NOT_STORED_BY_T'))}·G1 {f(la.get('G1:TROPONIN_T:CHARTED_NOT_STORED_BY_T'))}. T_60 가용성 표는 보완 가림으로 대부분 비공개.\n")
w("## 9. 보조 시점·민감도 분석")
w("| 분석 | 환자 / 양성 | B1 AUROC / 10% | M0 AUROC / 10% | M2 AUROC / 10% | M0−B1 10% 차 |\n|---|---|---|---|---|---|")
lab2 = {"own_T_ED": "T_ED 자체 집합", "own_T_30": "T_30 자체 집합", "own_T_60": "T_60 자체 집합(= 주 분석)", "before_only_T_60": "T_60 확인된 주문 전만",
        "T_PRECT": "T_PRECT(주문 있는 환자, 선택 편향)", "T_REPORT_not_pretest": "T_REPORT(검사 직전 — 검사 전 성능 아님)",
        "S1_SUBSEG_POS": "S1 아분절 양성", "S2_CHRONIC_NEG": "S2 만성 음성", "S3_DISCORDANT_POS": "S3 불일치 양성", "H1_history_sufficient": "H1 이전 기록 있는 환자만"}
for k, nm in lab2.items():
    v = D["other_analyses"][k]
    if v.get("status"):
        w(f"| {nm} | {f(v.get('n'))} / {f(v.get('pos'))} | 표본 부족 | | | |")
        continue
    mo = v["models"]
    w(f"| {nm} | {f(v['n'])} / {f(v['pos'])} | {f(mo['B1']['auroc'])} / {pct(mo['B1']['det_0.10'])} | {f(mo['M0']['auroc'])} / {pct(mo['M0']['det_0.10'])} | "
      f"{f(mo['M2']['auroc'])} / {pct(mo['M2']['det_0.10'])} | {dci(v['cmp']['M0_vs_B1']['det_0.10'])} |")
w(f"- S3 = 주 분석과 같음(로더 index 분류에 DISCORDANT 칸 없음 = 0건: {'s6_index_status:DISCORDANT' not in lo}). 시점이 늦을수록(T_PRECT, T_REPORT) ML 성능이 크게 오르지만 T_REPORT 는 첫 CT 주문 이후 정보(검사값 등)를 포함 — 검사 전 성능으로 해석 금지.\n")
w("## 10. 실패 사례(10% 예산, 봉인 안 집계 — 관측 특성이며 인과 아님)(질문 16·17)")
fa = D["failures"]
keys = ["n", "obs:only_nonspecific_cc", "obs:no_pe_cue_risk_fired_B2", "obs:chronic_recorded", "obs:no_key_lab_charted", "obs:any_key_lab_charted_not_stored",
        "obs:NTPROBNP:NOT_CHARTED_BY_T", "obs:M2_score_below_median", "obs:ddimer_uninterpretable_in_engine", "est:knowledge_gap_unobservable"]
w("| 군 | " + " | ".join(keys) + " |\n|" + "---|" * (len(keys) + 1))
for g in ("F1_B1miss_M2hit", "F2_M2miss_B1hit", "F3_all_miss", "F4_all_hit", "F5_M2miss_M3hit", "F6_M2hit_M3miss", "F7_G1_M2miss", "F8_G0_M2miss"):
    c = fa.get(g, {})
    w(f"| {g} | " + " | ".join(f(c.get(k, 0 if c else 0)) for k in keys) + " |")
F3 = fa["F3_all_miss"]
w(f"- 양성 {fa['_n_pos']}명 중 5개 방법(B1·B2·M0·M2·B6) 모두 놓친 사례 {F3['n']}명, 모두 발견 {fa['F4_all_hit'].get('n', 0)}명.")
w(f"- '모두 놓침' {F3['n']}명 중 NT-proBNP 미채취 {f(F3.get('obs:NTPROBNP:NOT_CHARTED_BY_T'))}, 핵심 검사 채취 후 미저장 {f(F3.get('obs:any_key_lab_charted_not_stored'))}, 만성질환 기록 {f(F3.get('obs:chronic_recorded'))}. est:knowledge_gap_unobservable(B2 PE 단서·위험 규칙 발화 0 + 특이 주호소·이전 VTE 없음)는 {f(F3.get('est:knowledge_gap_unobservable'))} — '구별 근거가 관측되지 않음'이며 지식 부족과 정보 부족을 구분할 수 없다(추정 범주).")
w(f"- G1 양성 {sg['G1']['pos']}명 중 M2 10% 경고 밖 {fa['F7_G1_M2miss']['n']}명.\n")
w("## 11. 질문별 답")
pv = D["primary_verdicts"]
G1r, F8 = sg["G1"], fa["F8_G0_M2miss"]
tm0 = D["time_same_set_cmp"]["M0"]["T_60_vs_T_ED"]["auroc"]
rows = [
    ("1 최종 평가 환자", f"주 분석 {n}명(전체 첫 적격 방문 {lo['s5_subjects_first_eligible_visit']}명 중)."),
    ("2 급성 PE 양성", f"주 분석 {pos}명(유병률 {pct(pos / n)})."),
    ("3 만성질환군 규모", f"G1 {sg['G1']['n']}명(양성 {sg['G1']['pos']}), G0 {sg['G0']['n']}명(양성 {sg['G0']['pos']}), 천식 {sg['G5']['n']}(양성 {sg['G5']['pos']}). COPD·심부전·CKD·복수는 양성 < 10."),
    ("4 검사 전 신뢰 범위", "도착~60분, 첫 CT 주문 전(CTPA 주문 식별 불가 — 상한). 주문 시각 미확인 환자 포함이 한계."),
    ("5 독립 CDSS 성능", f"AUROC {f(P['B1']['auroc'])}, 10% 발견율 {pct(P['B1']['budgets']['0.10']['detection_rate'])} — 무작위 수준. {P['B1']['default']['alerts']}명만 경고, 나머지 판단 보류."),
    ("6 MedMap 통합 > 독립?", "아니오 — 주 분석 집합 전원에서 B1 = B2 판단 동일(차 0)."),
    ("7 MedMap > FLAT?", f"아니오 — FLAT 이 더 많이 경고({P['B3']['default']['alerts']}명)하나 성능 차이 미확인(10% 차 {dci(D['secondary_comparisons']['B3_vs_B2']['det_0.10'])})."),
    ("8 LR 대비", f"M0 가 B1 보다 10% 발견율 {dci(D['primary_comparisons']['M0_vs_B1']['det_0.10'])} — 개선 확인(Holm 통과). 다만 M0 자체도 AUROC {f(P['M0']['auroc'])}로 약함."),
    ("9 트리 대비", f"M2 대 B1: {VK[pv['M2_vs_B1']]}(10% 차 {dci(D['primary_comparisons']['M2_vs_B1']['det_0.10'])}), AUROC 차는 CI 0 위(보조). M2 는 M0 보다 낮음(AUROC 차 {dci(D['secondary_comparisons']['M2_vs_M0']['auroc'])})."),
    ("10 M_ADI 개선?", f"B6 대 B7 {VK[pv['B6_vs_B7']]}(10% 차 {dci(D['primary_comparisons']['B6_vs_B7']['det_0.10'])}). B7 = B1 과 순위 동일(근거 수 2차 키가 동점을 풀지 못함)."),
    ("11 같은 경고 수 최다 발견", f"M0(10% {pct(P['M0']['budgets']['0.10']['detection_rate'])}, 20% {pct(P['M0']['budgets']['0.20']['detection_rate'])}). 다만 최상위도 10% 경고로 양성의 약 1/5."),
    ("12 MedMap 파생 특징 가치", f"없음 — M1−M0 {dci(D['secondary_comparisons']['M1_vs_M0']['auroc'])}(AUROC), M3−M2 {VK[pv['M3_vs_M2']]}. 층별(G0·G1)도 차이 미확인."),
    ("13 만성질환군 성능 감소?", f"M2·M3 는 G1 에서 10% 공통 컷 발견 {pct(G1r['M2']['det_0.10_common_cut'])}·{pct(G1r['M3']['det_0.10_common_cut'])}, AUROC {f(G1r['M2']['auroc'])}·{f(G1r['M3']['auroc'])}로 G0({f(sg['G0']['M2']['auroc'])}·{f(sg['G0']['M3']['auroc'])})보다 낮음. M0·B6 는 뚜렷한 감소 없음. 양성 {G1r['pos']}명 — 결론 보류."),
    ("14 복수 만성질환", "표본 부족(양성 < 10) — 판단 불가."),
    ("15 중요 정보", "검사 결과(제거 시 AUROC 하락)와 결측 표시(제거 시 하락), 주호소(누적 C 에서 상승). 활력은 이 설정에서 기여 미확인(제거 시 오히려 상승)."),
    ("16 놓친 PE 특성", f"핵심 검사 미시행·미저장, PE 구별 근거(엔진 단서·위험) 미관측, 비특이 주호소만(G0 실패 {F8['n']}명 중 {f(F8.get('obs:only_nonspecific_cc'))})."),
    ("17 모두 놓친 사례 공통 부족", f"NT-proBNP 미채취 {f(F3.get('obs:NTPROBNP:NOT_CHARTED_BY_T'))}/{F3['n']}, 구별 근거 미관측 {f(F3.get('est:knowledge_gap_unobservable'))}/{F3['n']}, 검사 채취 후 미저장 {f(F3.get('obs:any_key_lab_charted_not_stored'))}/{F3['n']}."),
    ("18 검사 도착 후 개선?", f"도착~60분 같은 환자 집합: M0 AUROC 변화 {dci(tm0)}, 발견율 차이 미확인. 첫 CT 주문 이후 시점(T_REPORT)에서 크게 오르나 검사 전 성능 아님."),
    ("19 기존 질환 정보 효과", "제거·상호작용 모두 차이 미확인 — 개선·악화 근거 없음."),
    ("20 다음 알고리즘 문제", "도착 직후 정보로는 구별 근거가 거의 없다 — '어떤 검사를 먼저 내면 구별 근거가 생기는가'(관측 시점 기준 정보 선택). 그래프 구조 개선은 우선순위 아님."),
    ("21 정보 선택 연구 근거", "부분 — 검사 결과·결측이 성능에 기여하고 실패 사례 다수가 미시행·미저장. 단, 시점 이후 정보 누수 없이 '선택 효과'를 측정할 설계가 필요(검사 시행 자체가 의사 의심을 반영)."),
    ("22 입증 가능/불가 주장", "가능: 현재 CDSS·MedMap 통합·FLAT·M_ADI 는 이 코호트 검사 전 시점에서 무작위 수준 순위(AUROC CI 가 0.5 포함), MedMap 파생 특징은 ML 에 추가 가치 없음, 단순 LR 이 CDSS 보다 10% 예산 발견이 많음. 불가: 만성질환이 진단을 가린다, 의사 오진, 외부 일반화, 복수 만성질환 효과, 확률의 임상 사용."),
]
w("| 질문 | 답 |\n|---|---|")
for q, a in rows:
    w(f"| {q} | {a} |")
w("\n## 12. 연구 방향 판정(프롬프트 §20)")
w("| CASE | 해당 | 근거 |\n|---|---|---|")
w("| A MedMap=CDSS 이면서 ML 보다 우수 | 아니오 | ML(M0) 이 우수 |")
w("| B ML 이 MedMap 보다 우수 | 예(LR 한정) | M0 대 B1 개선 확인, LightGBM 은 차이 미확인 |")
w("| C MedMap 특징 추가로 개선 | 아니오 | M1·M3 개선 없음 |")
w("| D MedMap 특징 개선 없음 | 예 | 그래프·지식 구조의 진단 성능 기여 제한 — 결과 유지 |")
w(f"| E 모든 모델 성능 낮음 | 예 | 최고 AUROC {max(P[m]['auroc'] for m in NAMES):.3f} — 입력 정보 부족·참조 기준·선정 편향 우선 분석 |")
w("| F 전체 높고 만성질환군 낮음 | 판단 보류 | 전체도 낮음, G1 소표본 |")
w("| G 검사 추가로 크게 개선 | 부분 | 첫 CT 주문 이후 크게 개선(검사 전 아님), 60분 안은 소폭 |")
w("| H M_ADI 가 근거 우선순위보다 우수하지 않음 | 예 | 차이 미확인 → 핵심 신규 알고리즘 후보로 채택하지 않음 |")
w("| I 참조 기준·환자 수 부족 | 부분 | 만성질환 단일 질환·복수군 양성 < 25 |\n")
w("## 13. 한계")
w("- DEV 내부 교차검증(재학습 불확실성 미포함 bootstrap). 하이퍼파라미터 고정(탐색 없음) — LightGBM 이 LR 보다 낮은 것은 설정 영향일 수 있음.")
w("- CTPA 시행 환자만(검사 받지 않은 ED 환자로 일반화 불가). 라벨 무관 첫 방문 선택으로 이후 방문의 PE 는 평가 밖.")
w("- 주호소는 ED 분류 자유 텍스트 키워드, 만성질환은 이전 청구 코드. 의사 초기 가설·검사 전 확률 기록 없음 → 의사 판단 편향은 평가하지 않음.")
w("- 공개 가림 때문에 일부 칸(T_60 검사 가용성, 혼동표 일부, 소수 층)은 보고 불가.")
w("- B3 가 B2 보다 경고가 많은 원인(만성 모듈 PE 위험 규칙의 FLAT 합류)은 코드상 추정 — 확인 필요.")
OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
print(f"REPORT_WRITTEN {OUT.name} lines={len(L)}")
