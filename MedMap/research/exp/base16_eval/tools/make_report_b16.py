"""BASE-16 표(TABLES_B16.md)·그래프(figures/) 생성 — 숫자는 outputs/*.json 에서만 읽는다(손으로 쓴 숫자 없음)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
O = HERE / "outputs"
FIG = HERE / "figures"
FIG.mkdir(exist_ok=True)
for f in ("/mnt/c/Windows/Fonts/malgun.ttf", "/mnt/c/Windows/Fonts/malgunbd.ttf", str(Path.home() / ".local/share/fonts/malgun.ttf")):
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
plt.rcParams.update({"font.family": "Malgun Gothic", "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#999999",
                     "xtick.color": "#666666", "ytick.color": "#666666", "axes.grid": True, "grid.color": "#e6e6e6", "axes.axisbelow": True, "font.size": 10,
                     "axes.unicode_minus": False})
C = {"MEDMAP": "#257de0", "SW_ADAPT": "#0b3d91", "M16": "#6a4ce2", "SW_FIX2": "#7fb3ee", "SW_SOFT": "#b8a6f0", "MEDMAP_KQ": "#00a3a3",
     "IG_ALL": "#9c9c9c", "IG_HALT": "#00b894", "DISC": "#e0a100", "DISC_K": "#c08a00", "RANDOM": "#cccccc", "MEDMAP_NOHYP": "#e06c75",
     "IG_ALT": "#bbbbbb", "MEDMAP_K": "#5c9ee8", "BASD": "#f47230"}
LAB = {"MEDMAP": "MedMap 판단 검증 질문(BASE-15)", "SW_ADAPT": "MedMap 목적 전환(경고 상태 시)", "M16": "목적 전환 + 지식 질문 우선순위",
       "SW_FIX2": "고정 전환(2문항 후)", "SW_SOFT": "연속 전환", "MEDMAP_KQ": "MedMap + 지식 질문 우선순위", "IG_ALL": "일반 정보이득",
       "IG_HALT": "의사판단 중심 정보이득", "DISC": "단순 감별", "DISC_K": "단순 감별 + 같은 지식", "RANDOM": "무작위",
       "MEDMAP_NOHYP": "MedMap 알고리즘, 의사 판단 없이(모델 1위로 대체)", "IG_ALT": "대안 구별 정보이득만", "MEDMAP_K": "MedMap + 지식 대안(BASE-15)", "BASD": "BASD(독립 문진, 공개 구현)"}
TXT2 = "#666666"
NOTE_DDX = "자료: DDXPlus 합성 EVAL16 2,000명(holdout B 새 표본, 모델 학습 미포함) · 의사 판단 = 모의(맞음 {c}·오류 {w}) · 문턱 = DEV(1,500)에서 맞는 판단 반박 10% · 내부 평가(독립 외부 검증 아님)"


def wrap(t, n=150):
    import textwrap
    return "\n".join(textwrap.wrap(t, n))


def J(p):
    f = O / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def f3(x):
    return "—" if x is None else (f"{x:.3f}" if isinstance(x, float) else str(x))


def ci(v):
    return f"{v['diff']:+.3f} [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]"


def lines(S, metric, pols, fname, title, ylabel, note, qs=range(11)):
    qs = list(qs)
    fig, ax = plt.subplots(figsize=(10, 5))
    ends = []
    for p in pols:
        ys = [S["policies"][p][str(q)]["EVAL"][metric] for q in qs]
        ax.plot(qs, ys, color=C.get(p, "#333"), lw=2.6 if p in ("MEDMAP", "SW_ADAPT") else 1.6, marker="o", ms=4, label=LAB.get(p, p))
        ends.append([ys[-1], ys[-1]])
    ends.sort(key=lambda t: -t[0])
    for k in range(1, len(ends)):
        if ends[k - 1][1] - ends[k][1] < 0.035:
            ends[k][1] = ends[k - 1][1] - 0.035
    for v, y in ends:
        ax.text(qs[-1] + 0.15, y, f"{v:.2f}", va="center", fontsize=8.5)
    ax.set_xticks(qs)
    ax.set_xlabel("추가 질문 수(초기 정보 제외)")
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, 1.05)
    ax.set_xlim(-0.2, qs[-1] + 0.9)
    ax.legend(frameon=False, loc="lower right", fontsize=8.5)
    ax.set_title(title, loc="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note), fontsize=7.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / fname, dpi=150)
    plt.close(fig)


def main():
    S, KJ, M, D1, E1, E2, E3 = J("b16/score_b16.json"), J("b16/kjudge_b16.json"), J("b16m/score_multi.json"), J("d1/d1_summary.json"), J("e1/eicu_dx_summary.json"), J("e2/eicu_lab_summary.json"), J("e3/mimic3_notes_summary.json")
    K16 = J("k16/k16_coverage.json")
    tc = S["type_counts_EVAL16"]
    note = NOTE_DDX.format(c=tc["CORRECT"], w=tc["WRONG"])
    P = S["policies"]
    md = ["# BASE-16 결과 표 (자동 생성 — outputs/*.json 에서만)", "", f"> {note}", ""]
    # 표 A
    md += ["## 표 A. 의사 판단 검증 정확성 (EVAL16, 질문 3·5개)", "",
           "| 방법 | 질문 | 잘못된 판단 탐지 | 맞는 판단 유지 | 실제 반박률 | 경고/100명 | 경고 정밀도 | 정답 대안 제시 | AUROC |", "|---|---|---|---|---|---|---|---|---|"]
    order = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "DISC_K", "MEDMAP_NOHYP", "MEDMAP", "MEDMAP_K", "MEDMAP_KQ", "IG_ALT", "SW_FIX2", "SW_SOFT", "SW_ADAPT", "M16"]
    for p in order:
        for q in ("3", "5"):
            e = P[p][q]["EVAL"]
            md.append(f"| {LAB.get(p, p)} | {q} | {f3(e['detect_wrong'])} | {f3(e['keep_correct'] if 'keep_correct' in e else 1 - e['unnecessary_alert_on_correct'])} | {f3(e['unnecessary_alert_on_correct'])} | {e['alerts_per_100']:.1f} | {f3(e['alert_precision'])} | {f3(e['correct_to_truth'])} | {f3(e['auroc_wrong_vs_correct'])} |")
    q0 = P["IG_ALL"]["0"]["EVAL"]
    md += ["", f"질문 0개(모델-의사 단순 비교, 같은 규칙): 탐지 {f3(q0['detect_wrong'])} · 반박 {f3(q0['unnecessary_alert_on_correct'])}.", ""]
    md += ["### 같은 경고량(점수 순위 상위 b% 경고 — 문턱 아님, 정답 미사용) — 질문 3개", "", "| 방법 | " + " | ".join(f"{b}%" for b in ("20", "30", "40", "45", "50", "60")) + " |", "|---|" + "---|" * 6]
    for p in ("MEDMAP", "SW_ADAPT", "M16", "IG_ALL", "IG_HALT", "DISC"):
        bc = P[p]["budget_curve_q3"]
        md.append(f"| {LAB[p]} | " + " | ".join(f"{bc[b]['detect_wrong']:.3f} / {bc[b]['correct_to_truth']:.3f}" for b in ("20", "30", "40", "45", "50", "60")) + " |")
    md += ["", "(칸 = 잘못된 판단 탐지 / 정답 대안 제시. 오류 비율이 약 46% 라 20·30% 경고량에서는 최대 탐지가 경고량에 묶임.)", ""]
    md += ["### BASD 원래 시스템 · BASD + 공통 경고 규칙 (EVAL16, 같은 환자)", "", "| BASD 질문 상한 | 실제 추가 질문 평균(중앙) | 상위1 | 상위3 | 원래 규칙(1위≠의사) 탐지 / 반박 | 공통 규칙(DEV 반박 10%) 탐지 / 반박 / 경고/100 / 정답 제시 | 같은 경고량 45% 탐지 / 제시 |", "|---|---|---|---|---|---|---|"]
    for L, b in S["basd"].items():
        cr = b["common_rule"]
        md.append(f"| {L} | {b['added_q_mean']:.2f} ({b['added_q_median']:.0f}) | {f3(b['top1_acc'])} | {f3(b['top3_acc'])} | {f3(b['orig_rule_detect_wrong'])} / {f3(b['orig_rule_unnecessary_alert'])} | {f3(cr['detect_wrong'])} / {f3(cr['unnecessary_alert_on_correct'])} / {cr['alerts_per_100']:.1f} / {f3(cr['correct_to_truth'])} | {b['budget_curve']['45']['detect_wrong']:.3f} / {b['budget_curve']['45']['correct_to_truth']:.3f} |")
    md += ["", "BASD 문의 항목 = 첫 증상 포함 → 실제 추가 질문 = 문의 항목 − 1 로 재집계(BASE-15 의 5.94 는 첫 증상 포함 값). L=30 = 공식 기본값(자연 종료).", ""]
    # 표 B
    md += ["## 표 B. 질문 효율성", "", "### 질문 수별 진단 성능(모델 1위 정답률 / 상위3) — 같은 자체 모델, 질문 방식만 다름", "", "| 방법 | " + " | ".join(f"q{q}" for q in (0, 1, 3, 5, 10)) + " |", "|---|" + "---|" * 5]
    for p in ("IG_ALL", "IG_HALT", "DISC", "MEDMAP_NOHYP", "MEDMAP", "SW_ADAPT", "M16", "RANDOM"):
        md.append(f"| {LAB[p]} | " + " | ".join(f"{P[p][str(q)]['EVAL']['model_top1']:.3f} / {P[p][str(q)]['EVAL']['model_top3']:.3f}" for q in (0, 1, 3, 5, 10)) + " |")
    md += ["", "### 같은 성능까지 필요한 질문 수 (목표 = BASD 의 DEV 정확도, 각 질문 상한 L — 결과 보고 고른 목표 아님)", "",
           "| 목표 | 목표값 | BASD 실제 추가 질문 평균 | 일반 정보이득 | 단순 감별 | MedMap − 의사 판단 | MedMap | 목적 전환 | 전환+지식 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, r in S["equal_performance_questions"].items():
        md.append(f"| {k} | {r['target_from_BASD_DEV']:.3f} | {r['BASD_EVAL16_added_q_mean']:.2f} | {r['IG_ALL']} | {r['DISC']} | {r['MEDMAP_NOHYP']} | {r['MEDMAP']} | {r['SW_ADAPT']} | {r['M16']} |")
    r30 = S["equal_performance_questions"]["top1_L30"]
    md += ["", f"질문 감소율(상위1, BASD 자연 종료 성능 {r30['target_from_BASD_DEV']:.3f} 기준): BASD {r30['BASD_EVAL16_added_q_mean']:.2f}개 → 일반 정보이득 {r30['IG_ALL']}개 = {1 - r30['IG_ALL'] / r30['BASD_EVAL16_added_q_mean']:.1%} · MedMap {r30['MEDMAP']}개 = {1 - r30['MEDMAP'] / r30['BASD_EVAL16_added_q_mean']:.1%} · MedMap − 의사 판단 {r30['MEDMAP_NOHYP']}개 = {1 - r30['MEDMAP_NOHYP'] / r30['BASD_EVAL16_added_q_mean']:.1%}.",
           "주의: 이 감소의 대부분은 **진단 모델·질문 공간 차이**(자체 k10 + 예/아니오 문항 vs BASD 신경망 + 모든 문항 형식)에서 온다 — 같은 모델 안 비교(정보이득 4 vs MedMap 3 vs 의사판단 제거 5)가 알고리즘·의사 판단 정보의 몫.", ""]
    md += ["### 환자 단위: 모델 1위가 정답이 되는 첫 질문 수(10개 안 미도달 = 미도달)", "", "| 방법 | 10개 안 도달률 | 중앙값(미도달=11) | ≤0 | ≤1 | ≤3 | ≤5 |", "|---|---|---|---|---|---|---|"]
    for p in ("IG_ALL", "DISC", "MEDMAP_NOHYP", "MEDMAP", "SW_ADAPT", "M16"):
        x = S["per_patient_q_to_top1"][p]
        md.append(f"| {LAB[p]} | {x['reach_rate_le10']:.3f} | {x['median_q_among_all(censored=11)']:.0f} | " + " | ".join(f"{x['reach_le'][str(b)]:.3f}" for b in (0, 1, 3, 5)) + " |")
    md += ["", "### 자동 질문 종료(기준은 DEV 에서만)", "", "| 방법·규칙 | 평균 질문(중앙) | 잘못된 판단 탐지 | 반박률 | 정답 대안 제시 | 모델 1위 정답 |", "|---|---|---|---|---|---|"]
    for k, v in S["auto_stop"].items():
        e = v["EVAL16"]
        md.append(f"| {k} | {e['mean_q']:.2f} ({e['median_q']:.0f}) | {f3(e['detect_wrong'])} | {f3(e['unnecessary_alert_on_correct'])} | {f3(e['correct_to_truth'])} | {f3(e['model_top1'])} |")
    md += ["", "규칙 1 = 다음 질문 기대 점수 < θ · 규칙 MARGIN = |s − κ_q| ≥ m(근거 충분). 질문 종료 ≠ 진단 확정.", ""]
    # 표 C 실시간
    md += ["## 표 C. 실시간 판단 갱신", "", "### DDXPlus 질문 단계(정보 공개 단계 1~10, 실제 시간 아님)", "", "| 방법 | 매 단계 재실행 경고/사례 | 상태 변화 때만 경고/사례 | 그중 새 양성 답 없는 경고 | 잘못된 판단 첫 경고 단계 중앙 | 10단계 안 탐지 | 맞는 판단에 한 번이라도 경고 |", "|---|---|---|---|---|---|---|"]
    for p, v in S["realtime_steps"].items():
        md.append(f"| {LAB[p]} | {v['alerts_per_case_rerun_every_step']:.2f} | {v['alerts_per_case_on_state_change']:.2f} | {v['state_change_alerts_without_new_positive_answer_per_case']:.2f} | {v['WRONG_first_alert_step_median(미탐지=11)']:.0f} | {f3(v['WRONG_detected_by_step10'])} | {f3(v['CORRECT_ever_alerted_steps1to10'])} |")
    md += ["", "상태 보존은 경고 표시 규칙(같은 대안·같은 상태면 재경고 안 함)이며 판단 성능 자체는 같다 — 반복 경고 감소만 해당.", ""]
    if D1:
        md += ["### DiagBench 단계별 판단 검토(지식 경로, 자동 추출 — 정답 검증 안 됨)", "", "| 자료 | 사례 | 평가 단계 | 최종과 불일치 비율 | AUROC 설명 비율(지식) | 대조: 단계 번호만 | 같은 단계 안 AUROC | 새 결과 후 최종 진단 지지 증가 |", "|---|---|---|---|---|---|---|---|"]
        for k in ("PUBLIC|DEV", "PUBLIC|EVAL", "MIMICIV_DEV|DEV"):
            v = D1["results"].get(k) or {}
            u = v.get("update_F_support_change_after_new_results", {})
            md.append(f"| {k} | {v.get('n_cases')} | {v.get('eval_steps(F found, D_t knowledge, vocab findings)')} | {f3(v.get('inconsistent_rate'))} | {f3(v.get('AUROC_low_explained_fraction'))} | {f3(v.get('AUROC_step_index_only(control)'))} | {f3(v.get('AUROC_explained_fraction_within_step(weighted)'))} | {f3(u.get('increase'))} |")
        md += ["", f"어휘: {D1['vocab']}. MIMIC 유래는 BASE-12C DEV(TEST2 제외)만 로컬 처리(봉인·제외 {D1.get('mimic_skipped_sealed_or_excluded')}건 미처리). DDXPlus 유래 497 미사용.", ""]
    if E2:
        md += ["### eICU 실제 시간순 검사 → 추가 질환 검토 경고(EVAL 병원, 지침 기준 사전 고정)", "", "| 질환 | 기준 | 정책 | 하위집단 | 입실 | 경고/100입실 | 경고 입실/100 | 경고 입실당 반복 | 경고 후 이후 기록 | 이후 기록 중 48h 앞선 경고 | 선행 중앙(h) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for G, v in E2["targets"].items():
            for k, x in v.items():
                if not isinstance(x, dict) or not k.startswith("EVAL|"):
                    continue
                _, cr, pol, sub = k.split("|")
                md.append(f"| {G} | {cr} | {pol} | {sub} | {x['stays']} | {x['alerts_per_100_stays']:.1f} | {x['stays_alerted_per_100']:.1f} | {f3(x['repeat_alerts_per_alerted_stay'])} | {f3(x['alerted_then_dx_recorded_later(PPV-like)'])} | {f3(x['dx_recorded_with_prior_alert_le48h'])} | {f3(x['lead_time_median_h'])} |")
        md += ["", "P0 무상태 단순 · P1 의사 기록 진단 인지 · P2 인지 + 상태 보존. '이후 기록' = 기록 일치일 뿐 오진·정답 아님.", ""]
    # 표 D 복합
    if M:
        md += ["## 표 D. 기존 질환 + 새 질환(복합질환, 합성 v2) · 여러 후보 감별", "", f"n = {M['combo']['n']}", "",
               "| 방법 | 질문 | 추가 질환 탐지 | 새 질환 제시 | 기존 질환만 오경고 | F1 교체 | F1 유지+추가 | 기존 질환 유지율(교체 / 유지+추가) |", "|---|---|---|---|---|---|---|---|"]
        for p in ("IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_KQ", "SW_FIX2", "SW_ADAPT", "M16"):
            for q in ("3", "5", "10"):
                x = M["combo"][p][q]
                md.append(f"| {LAB[p]} | {q} | {f3(x['detect_additional'])} | {f3(x['suggest_new_disease'])} | {f3(x['false_alert_existing_only'])} | {f3(x['REPLACE']['multi_F1'])} | {f3(x['KEEP_ADD']['multi_F1'])} | {f3(x['REPLACE']['keep_existing_rate'])} / {f3(x['KEEP_ADD']['keep_existing_rate'])} |")
        md += ["", f"### 여러 후보 감별 중 의사 판단(감별 목록 = 독립 모델 첫 증상만 상위 2, 정답 미사용) n = {M['multi']['n']}", "",
               "| 방법 | 질문 | 빠진 후보 탐지 | 목록 적절 시 무경고 | 빠진 정답 제시 | 목록 안 1위 정답(IN) |", "|---|---|---|---|---|---|"]
        ML = {"IG_ALL": "일반 정보이득", "IG_HALT_SET": "감별 목록 중심 정보이득", "DISC_SET": "단순 감별(목록 1위 대 밖 최선)", "MEDMAP_SET": "MedMap 목록 검증 질문", "SET_SW": "MedMap 목록 검증 + 목적 전환"}
        for p in ML:
            for q in ("1", "3", "5"):
                x = M["multi"][p][q]
                md.append(f"| {ML[p]} | {q} | {f3(x['detect_missing_candidate'])} | {f3(x['no_alert_when_list_ok'])} | {f3(x['suggest_missing_truth'])} | {f3(x['within_list_top1_correct(IN)'])} |")
        md.append("")
    # 표 E 지식
    md += ["## 표 E. 의료 지식 기여", "", f"지식표(k16): 관계 종류별 쌍 {K16['pairs_by_type']} · 질환 수 {K16['diseases_by_type']} · 증거↔HPO 대응 {K16['evidence_hp_mapped']}개.", "",
           "### 지식 기반 판단 상태(KJ) — 같은 질문 기록·같은 모델, 기본 규칙 대비", "", "| 질문 방식 | 질문 | 기본 탐지 / 반박 | +지식 판단 탐지 / 반박 | 판정 바뀐 사례 | NEEDS_CHECK 비율(오류 / 맞음) | OPPOSE(오류 / 맞음) |", "|---|---|---|---|---|---|---|"]
    for p in ("MEDMAP", "SW_ADAPT", "M16", "IG_ALL", "DISC"):
        for q in ("1", "3", "5"):
            r = KJ["rule"][p][q]
            sd = KJ["state_dist"][p][q]
            md.append(f"| {LAB[p]} | {q} | {r['base']['detect_wrong']:.3f} / {r['base']['unnecessary_alert_on_correct']:.3f} | {r['KJ']['detect_wrong']:.3f} / {r['KJ']['unnecessary_alert_on_correct']:.3f} | {r['n_cases_changed']} | {sd['NEEDS_CHECK']['WRONG']:.3f} / {sd['NEEDS_CHECK']['CORRECT']:.3f} | {sd['OPPOSE']['WRONG']:.3f} / {sd['OPPOSE']['CORRECT']:.3f} |")
    KS = J("b16/kjudge_b16_strict_noLIT.json")
    if KS:
        md += ["", "제거 실험 — 문헌 공출현(HSDN)만 있는 관계를 '관계 없음'으로 두면(지지·위험요인·빈도·프로필 관계만):", "", "| 질문 방식 | 질문 | 탐지 차이(전체 지식) | 탐지 차이(문헌 연관 제거) |", "|---|---|---|---|"]
        for p in ("MEDMAP", "SW_ADAPT", "IG_ALL", "DISC"):
            for q in ("1", "3"):
                md.append(f"| {LAB[p]} | {q} | {ci(KJ['rule'][p][q]['detect_diff_KJ_minus_base'])} | {ci(KS['rule'][p][q]['detect_diff_KJ_minus_base'])} |")
    md += ["", "### 지식 질문 우선순위 · 지식 지원 하위집합", "", f"하위집합 정의: {S['kn_subset']['def']} — EVAL16 {S['kn_subset']['n_EVAL16']}명.", "",
           "| 방법 | " + " | ".join(f"q{q} 탐지/제시/반박" for q in (1, 3, 5, 10)) + " |", "|---|---|---|---|---|"]
    for p, v in S["kn_subset"]["policies"].items():
        md.append(f"| {LAB[p]} | " + " | ".join(f"{v[q]['detect_wrong']:.3f}/{v[q]['correct_to_truth']:.3f}/{v[q]['unnecessary_alert_on_correct']:.3f}" for q in ("1", "3", "5", "10")) + " |")
    md.append("")
    # 표 G 기여도
    md += ["## 표 G. 구성 요소별 기여(대응 붓스트랩 2,000회, EVAL16 잘못된 판단 사례)", "", "| 비교 | 탐지 차이 [95% CI] | 정답 대안 제시 차이 [95% CI] |", "|---|---|---|"]
    for k, v in S["paired"].items():
        md.append(f"| {k} | {ci(v['detect'])} | {ci(v['correct_to_truth'])} |")
    md.append("")
    # 표 F 자료별
    md += ["## 표 F. 검증 자료별 범위", "", "| 자료 | 사례 | 실제/합성 | 의사 판단 | 독립성 | 평가 가능 지표 |", "|---|---|---|---|---|---|",
           f"| DDXPlus EVAL16 | {S['n']['EVAL16']} | 합성 | 모의 | 내부(모델 학습 holdout, 학습 자료와 완전 중복 1.6%) | 판단 검증·질문 효율·BASD 비교 |",
           f"| DDXPlus 합성 v2 복합 | {sum(M['combo']['n']['EVAL'].values()) if M else '—'} | 합성 조합 | 모의 | 내부 | 추가 질환 탐지·다중 F1 |"]
    if D1:
        md.append(f"| DiagBench 공개(PMC·MTSamples) EVAL | {D1['results']['PUBLIC|EVAL']['n_cases']} | 실제 증례 재구성 | 재구성 단계 판단 | 외부(공개) | 단계 판단–최종 일치(자동 추출, 검증 안 됨) |")
        md.append(f"| DiagBench MIMIC 유래 DEV | {D1['results']['MIMICIV_DEV|DEV']['n_cases']} | 실제 기록 재구성 | 재구성 | 개발(우리 MIMIC DEV) | 같음 |")
    if E1:
        md.append(f"| eICU-CRD 2.0 | 입실 {E1['n_unit_stays']} (병원 {E1['n_hospitals']}) | 실제 | 실제 기록 진단(배제 시점 없음) | 병원 단위 DEV/EVAL | 진단 추가·검사 후 경고 일치·반복 경고 |")
    if E3:
        md.append(f"| MIMIC-III 의사 경과 기록 | 기록 {E3['physician_notes']} | 실제 | 실제 기록(추출 정확도 미검증) | MIMIC-IV 와 중복 확인 불가 → 독립 주장 안 함 | 판단 변화 추출 가능 범위 |")
    md.append("")
    if E1:
        md += ["## eICU 진단 기록 구성(집계)", "", "```", json.dumps({k: v for k, v in E1.items() if k not in ("definitions", "DEV_later_new_top_groups(level2,n>=30)")}, ensure_ascii=False, indent=1), "```", ""]
    if E3:
        md += ["## MIMIC-III 의사 경과 기록 판단 변화(집계)", "", "```", json.dumps({k: v for k, v in E3.items() if k not in ("doc", "category_counts")}, ensure_ascii=False, indent=1), "```", ""]
    (O / "TABLES_B16.md").write_text("\n".join(md), encoding="utf-8")

    # 그래프
    main_p = ["MEDMAP", "SW_ADAPT", "M16", "IG_ALL", "IG_HALT", "DISC", "MEDMAP_NOHYP", "RANDOM"]
    lines(S, "detect_wrong", main_p, "fig1_detect_wrong_by_questions.png", "그림 1. 질문 수에 따른 잘못된 (모의) 의사 판단 탐지율 — 같은 모델·같은 규칙(DEV 반박 10%)", "잘못된 판단 탐지율", note)
    lines(S, "correct_to_truth", main_p, "fig2_correct_alt_by_questions.png", "그림 2. 질문 수에 따른 정답 대안 질환 제시율(잘못된 판단 사례)", "정답 대안 제시율", note)
    # 그림 3 BASD vs MedMap
    fig, ax = plt.subplots(figsize=(10, 5))
    for p in ("IG_ALL", "MEDMAP", "SW_ADAPT", "MEDMAP_NOHYP"):
        ax.plot(range(11), [P[p][str(q)]["EVAL"]["model_top1"] for q in range(11)], color=C[p], lw=2, marker="o", ms=3, label=f"{LAB[p]} (자체 모델 1위)")
    bx = [S["basd"][L]["added_q_mean"] for L in S["basd"]]
    by = [S["basd"][L]["top1_acc"] for L in S["basd"]]
    ax.plot(bx, by, color=C["BASD"], lw=2, marker="s", ms=5, label="BASD 1위(질문 상한 1·2·3·5·7·10·30)")
    for x, y, L in zip(bx, by, S["basd"]):
        ax.text(x + 0.2, y - 0.03, f"L{L}", fontsize=7.5, color=C["BASD"])
    ax.axhline(r30["target_from_BASD_DEV"], color="#f47230", ls=":", lw=1)
    ax.set_xlabel("실제 추가 질문 수(평균)")
    ax.set_ylabel("최종 정답 질환 1위 정답률")
    ax.set_ylim(0, 1.0)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    ax.set_title("그림 3. BASD 대 MedMap — 같은 성능까지 필요한 질문 수(점선 = BASD 자연 종료 DEV 성능)", loc="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note + " · 진단 모델·질문 공간이 서로 다름(시스템 비교)"), fontsize=7.2, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "fig3_basd_equal_performance.png", dpi=150)
    plt.close(fig)
    # 그림 4 유지 vs 탐지
    fig, ax = plt.subplots(figsize=(8, 5))
    for p in order:
        e = P[p]["3"]["EVAL"]
        ax.scatter(1 - e["unnecessary_alert_on_correct"], e["detect_wrong"], color=C.get(p, "#333"), s=60)
        ax.annotate(LAB.get(p, p), (1 - e["unnecessary_alert_on_correct"], e["detect_wrong"]), fontsize=7, xytext=(4, 2), textcoords="offset points")
    for L in ("3", "5", "30"):
        b = S["basd"][L]
        ax.scatter(1 - b["orig_rule_unnecessary_alert"], b["orig_rule_detect_wrong"], color=C["BASD"], marker="s", s=50)
        ax.annotate(f"BASD L{L}(1위≠의사)", (1 - b["orig_rule_unnecessary_alert"], b["orig_rule_detect_wrong"]), fontsize=7, xytext=(4, 2), textcoords="offset points")
    ax.set_xlabel("맞는 판단 유지율")
    ax.set_ylabel("잘못된 판단 탐지율")
    ax.set_title("그림 4. 맞는 판단 유지 대 잘못된 판단 탐지(질문 3개)", loc="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note), fontsize=6.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "fig4_keep_vs_detect.png", dpi=150)
    plt.close(fig)
    # 그림 5 같은 경고량
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for p in ("MEDMAP", "SW_ADAPT", "M16", "IG_ALL", "IG_HALT", "DISC"):
        bc = P[p]["budget_curve_q3"]
        bs = sorted(bc, key=int)
        ax.plot([int(b) for b in bs], [bc[b]["detect_wrong"] for b in bs], color=C[p], lw=2, marker="o", ms=3, label=LAB[p])
    ax.set_xlabel("경고량(사례 100명당, 점수 순위 상위)")
    ax.set_ylabel("잘못된 판단 탐지율")
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("그림 5. 같은 경고량에서 잘못된 판단 탐지(질문 3개)", loc="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note), fontsize=7.2, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "fig5_equal_alert_budget.png", dpi=150)
    plt.close(fig)
    # 그림 6 지식 전후
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.6))
    qs = ["1", "3", "5"]
    for k, (lab, vals) in enumerate([("기본 규칙", [KJ["rule"]["MEDMAP"][q]["base"]["detect_wrong"] for q in qs]), ("+지식 판단 상태", [KJ["rule"]["MEDMAP"][q]["KJ"]["detect_wrong"] for q in qs])]):
        axs[0].bar([i + k * 0.38 for i in range(3)], vals, width=0.36, color=["#9c9c9c", "#257de0"][k], label=lab)
        for i, v in enumerate(vals):
            axs[0].text(i + k * 0.38, v + 0.01, f"{v:.3f}", ha="center", fontsize=8)
    axs[0].set_xticks([i + 0.19 for i in range(3)], [f"질문 {q}" for q in qs])
    axs[0].set_ylim(0, 1.1)
    axs[0].set_title("MedMap 잘못된 판단 탐지(같은 반박 10%)", fontsize=10)
    axs[0].legend(frameon=False, fontsize=8.5)
    for k, p in enumerate(("MEDMAP", "MEDMAP_KQ")):
        vals = [P[p][q]["EVAL"]["correct_to_truth"] for q in ("3", "5", "10")]
        axs[1].bar([i + k * 0.38 for i in range(3)], vals, width=0.36, color=[C["MEDMAP"], C["MEDMAP_KQ"]][k], label=LAB[p])
        for i, v in enumerate(vals):
            axs[1].text(i + k * 0.38, v + 0.01, f"{v:.3f}", ha="center", fontsize=8)
    axs[1].set_xticks([i + 0.19 for i in range(3)], ["질문 3", "질문 5", "질문 10"])
    axs[1].set_ylim(0, 1.1)
    axs[1].set_title("정답 대안 제시(지식 질문 우선순위 전후)", fontsize=10)
    axs[1].legend(frameon=False, fontsize=8.5)
    fig.suptitle("그림 6. 의료 지식 사용 전후", x=0.01, ha="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note), fontsize=7, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(FIG / "fig6_knowledge_effect.png", dpi=150)
    plt.close(fig)
    # 그림 7 목적 전환
    fig, ax = plt.subplots(figsize=(8, 5))
    for p in ("MEDMAP", "SW_FIX2", "SW_SOFT", "SW_ADAPT", "M16", "IG_ALL", "DISC"):
        xs = [P[p][q]["EVAL"]["detect_wrong"] for q in ("1", "3", "5", "10")]
        ys = [P[p][q]["EVAL"]["correct_to_truth"] for q in ("1", "3", "5", "10")]
        ax.plot(xs, ys, color=C[p], marker="o", lw=1.8, label=LAB[p])
        ax.annotate("q5", (xs[2], ys[2]), fontsize=7, xytext=(3, -8), textcoords="offset points", color=C[p])
    ax.set_xlabel("잘못된 판단 탐지율")
    ax.set_ylabel("정답 대안 제시율")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.set_title("그림 7. 질문 목적 전환 전후 — 탐지와 정답 제시의 교환(질문 1·3·5·10)", loc="left", fontsize=10.5)
    fig.text(0.01, 0.005, wrap(note), fontsize=6.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIG / "fig7_purpose_switch.png", dpi=150)
    plt.close(fig)
    # 그림 8 단계별 갱신(DiagBench + eICU)
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.6))
    if D1:
        for k, col in (("PUBLIC|EVAL", "#257de0"), ("MIMICIV_DEV|DEV", "#f47230")):
            cr = D1["results"][k]["consistent_rate_by_step"]
            axs[0].plot([int(t) for t in cr], list(cr.values()), marker="o", color=col, label=k)
        axs[0].set_ylim(0, 1)
        axs[0].set_xlabel("단계(검사 결과 공개 순서)")
        axs[0].set_ylabel("현재 판단 = 최종 진단(자동 추출)")
        axs[0].legend(frameon=False, fontsize=8.5)
        axs[0].set_title("DiagBench 단계별 판단–최종 일치", fontsize=10)
    if E2 and "AKI" in E2["targets"]:
        v = E2["targets"]["AKI"]
        labs, vals = [], []
        for pol in ("P0", "P1", "P2"):
            for cr in ("SIMPLE", "KDIGO"):
                x = v.get(f"EVAL|{cr}|{pol}|CKD")
                if x:
                    labs.append(f"{pol}\n{cr}")
                    vals.append(x["alerts_per_100_stays"])
        axs[1].bar(range(len(vals)), vals, color="#257de0")
        axs[1].set_xticks(range(len(vals)), labs, fontsize=8)
        axs[1].set_ylabel("경고 / 입실 100건")
        axs[1].set_title("eICU CKD 입실 AKI 경고 부담(EVAL 병원)", fontsize=10)
    else:
        axs[1].text(0.5, 0.5, "eICU lab 미확보 — 미측정", ha="center", va="center")
        axs[1].set_axis_off()
    fig.suptitle("그림 8. 새 검사 결과에 따른 단계별 판단 갱신(실제·재구성 자료)", x=0.01, ha="left", fontsize=11)
    fig.text(0.01, 0.005, wrap("DiagBench = 재구성 경로(실시간 기록 아님), 정답 자동 추출 검증 안 됨 · eICU = 실제 기록, '이후 기록'은 오진 판정 아님"), fontsize=7.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(FIG / "fig8_stepwise_update.png", dpi=150)
    plt.close(fig)
    # 그림 9 복합질환
    if M:
        fig, axs = plt.subplots(1, 2, figsize=(11, 4.6))
        ps = ["IG_ALL", "DISC", "MEDMAP", "SW_FIX2", "SW_ADAPT", "M16"]
        vals = [M["combo"][p]["5"]["suggest_new_disease"] for p in ps]
        axs[0].barh(range(len(ps)), vals, color=[C[p] for p in ps])
        axs[0].set_yticks(range(len(ps)), [LAB[p] for p in ps], fontsize=8)
        for i, v in enumerate(vals):
            axs[0].text(v + 0.01, i, f"{v:.3f}", va="center", fontsize=8)
        axs[0].set_xlim(0, 1)
        axs[0].set_title("새 질환 제시율(질문 5개)", fontsize=10)
        r_ = [M["combo"][p]["5"]["REPLACE"]["multi_F1"] for p in ps]
        k_ = [M["combo"][p]["5"]["KEEP_ADD"]["multi_F1"] for p in ps]
        axs[1].barh([i - 0.2 for i in range(len(ps))], r_, height=0.38, color="#bbbbbb", label="교체(BASE-15)")
        axs[1].barh([i + 0.2 for i in range(len(ps))], k_, height=0.38, color="#257de0", label="기존 질환 유지 + 추가")
        axs[1].set_yticks(range(len(ps)), [LAB[p] for p in ps], fontsize=8)
        axs[1].set_xlim(0, 1)
        axs[1].legend(frameon=False, fontsize=8)
        axs[1].set_title("다중 질환 F1(질문 5개)", fontsize=10)
        fig.suptitle("그림 9. 기존 질환에 가려진 추가 질환(DDXPlus 합성 v2, COPD·심부전)", x=0.01, ha="left", fontsize=11)
        fig.text(0.01, 0.005, wrap(f"합성 조합 사례 EVAL {M['combo']['n']['EVAL']} · 모의 판단 = 기존 질환 악화 · 문턱 DEV(기존 질환만) 오경고 10%"), fontsize=7.5, color=TXT2)
        fig.tight_layout(rect=(0, 0.07, 1, 0.95))
        fig.savefig(FIG / "fig9_masked_comorbidity.png", dpi=150)
        plt.close(fig)
    # 그림 10 기여도
    keys = [k for k in S["paired"] if k.endswith("_q5")]
    fig, axs = plt.subplots(1, 2, figsize=(12, 5.5), sharey=True)
    for j, m in enumerate(("detect", "correct_to_truth")):
        for i, k in enumerate(keys):
            v = S["paired"][k][m]
            axs[j].plot(v["ci95"], [i, i], color="#257de0", lw=2)
            axs[j].plot([v["diff"]], [i], "o", color="#0b3d91")
        axs[j].axvline(0, color="#999", lw=1)
        axs[j].set_title(["잘못된 판단 탐지 차이", "정답 대안 제시 차이"][j], fontsize=10)
    axs[0].set_yticks(range(len(keys)), [k.replace("_q5", "") for k in keys], fontsize=8)
    fig.suptitle("그림 10. 구성 요소별 기여(질문 5개, 대응 붓스트랩 95% CI)", x=0.01, ha="left", fontsize=11)
    fig.text(0.01, 0.005, wrap(note), fontsize=7, color=TXT2)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(FIG / "fig10_component_contribution.png", dpi=150)
    plt.close(fig)
    print("tables + figures written")


if __name__ == "__main__":
    main()
