"""BASE-14 보고서·발표 그래프 생성 — 모든 숫자는 outputs/*.json 에서 읽는다(손 입력 없음).
출력: REPORT_BASE14.md · figures/*.png (정적 그림 — 각 그림에 평가 자료 종류 표기)."""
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
for f in ("/mnt/c/Windows/Fonts/malgun.ttf", "/mnt/c/Windows/Fonts/malgunbd.ttf"):
    if Path(f).exists():
        font_manager.fontManager.addfont(f)
plt.rcParams.update({"font.family": "Malgun Gothic", "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#999999", "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666",
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8, "axes.axisbelow": True, "font.size": 10})
# 기준 팔레트(dataviz palette.md 슬롯 순서 고정): 1 파랑 = MedMap 계열, 2 주황 = 외부 논문 CDSS, 회색 = 단순 기준선
C_MM, C_EXT, C_BASE, C_MM2 = "#257de0", "#f47230", "#9c9c9c", "#00b894"
TXT2 = "#666666"


def J(p):
    return json.loads((O / p).read_text(encoding="utf-8"))


def color_of(name):
    if name.startswith(("BASD", "Wells", "Geneva")):
        return C_EXT
    if name.startswith(("M14", "G(", "C", "MedMap")) and not name.startswith("C−"):
        return C_MM
    if name.startswith("MODEL"):
        return C_MM2
    return C_BASE


def bars(ax, labels, vals, colors, fmt="{:.2f}"):
    x = range(len(labels))
    b = ax.bar(x, vals, color=colors, width=0.62, edgecolor="white", linewidth=2)
    for xi, v in zip(x, vals):
        ax.text(xi, v + 0.015, fmt.format(v), ha="center", va="bottom", fontsize=8.5, color="#191919")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8.5)
    return b


def fig_basic():
    names = [("BASD(외부, 대화형 질문)", "BASD\n(외부 논문)"), ("MODEL_k10(자체, BASD 질문 증거 = 같은 정보)", "MedMap 자체 모델\n(같은 정보)"),
             ("MedMap R1(같은 정보)", "MedMap 규칙\n(같은 정보)"), ("M14b BASD+MedMap지지 재순위·상위5만(같은 정보)", "BASD+MedMap\n재순위(M14b)")]
    s7, sn = J("e1/S7/score.json"), J("e1/SN/score.json")
    if any(k.startswith("M14c") for k in sn["results"]):
        k = [k for k in sn["results"] if k.startswith("M14c")][0]
        names.append((k, f"BASD+MedMap\n재순위(M14c, τ={sn['M14c_tau']})"))
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True)
    for ax, sc, title in ((axs[0], s7, "7개 공통 질환 중심 표본(S7, 3,000명)"), (axs[1], sn, "49개 질환 자연 분포(SN, 3,000명)")):
        vals = [sc["results"][k]["all_rows"]["top1"] for k, _ in names]
        bars(ax, [l for _, l in names], vals, [color_of(k) for k, _ in names])
        ax.set_title(title, fontsize=11, loc="left")
        ax.set_ylim(0, 1.1)
    axs[0].set_ylabel("상위 1개 적중률")
    fig.suptitle("기본 CDSS — 감별진단 상위 1개 적중률 (DDXPlus 합성 · 내부 개발 평가 · BASE-11/12D 미사용 새 표본)", fontsize=12, x=0.01, ha="left")
    fig.text(0.01, 0.005, "BASD = 공식 구현·우리 학습(논문 분할과 다름). '같은 정보' = BASD 가 질문해 얻은 증거만 입력.", fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    fig.savefig(FIG / "fig1_basic_cdss_top1.png", dpi=180)
    plt.close(fig)


def fig_combo():
    e2 = J("e2/score_e2.json")
    keys = [("BASD", "BASD(외부)"), ("MODEL_INQ(같은 정보: BASD 질문 증거만)", "MedMap 자체 모델\n(같은 정보)"),
            ("SUB(단순 규칙: 설명 증거 제거 후 모델)", "단순 규칙\n(설명 증상 제거)"), ("G(MedMap: 모델 + 설명 밖 근거 검토)", "MedMap G\n(설명 밖 근거)")]
    rates = [k for k in e2["matched"] if k in ("neg_alert_rate=0.1", "neg_alert_rate=0.2")]
    fig, axs = plt.subplots(1, len(rates), figsize=(11, 4.4), sharey=True)
    for ax, rk in zip(axs, rates):
        vals = [e2["matched"][rk][k]["EVAL"]["detect"] for k, _ in keys]
        bars(ax, [l for _, l in keys], vals, [color_of(k) if not k.startswith("SUB") else C_BASE for k, _ in keys])
        ax.set_title(f"같은 경고량: 음성 사례 경고율 {float(rk.split('=')[1]):.0%}", fontsize=11, loc="left")
        ax.set_ylim(0, 1.1)
    axs[0].set_ylabel("새 질환 탐지율")
    fig.suptitle("복합질환 — 기존 질환(COPD·심부전·CKD·당뇨) 환자의 새 질환 탐지 (DDXPlus 합성 v2 · 내부 개발 평가)", fontsize=12, x=0.01, ha="left")
    fig.text(0.01, 0.005, "임계값은 개발 세트에서 정하고 평가 세트에 그대로 적용. BASD 는 단일 질환 시뮬레이터 입력 검사를 우회해 실행.", fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.93))
    fig.savefig(FIG / "fig2_combo_matched_alert.png", dpi=180)
    plt.close(fig)


def fig_time():
    e3 = J("e3/score_e3_v2.json")
    keys = [("A", "A 첫 정보만"), ("B", "B 새 정보\n반영 재실행"), ("C", "C MedMap\n시간 구조"), ("B+", "B+ 의사 가설\n(가정)"),
            ("C+", "C+ 의사 가설\n(가정)"), ("Wells(부분)", "Wells\n(부분 구현)"), ("Geneva(부분)", "Geneva\n(부분 구현)")]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    vals = [e3["methods"][k]["auroc"] for k, _ in keys]
    bars(ax, [l for _, l in keys], vals, [color_of(k) if k not in ("A", "B", "B+") else C_BASE for k, _ in keys], fmt="{:.3f}")
    ax.set_ylim(0.4, 0.7)
    ax.axhline(0.5, color="#999999", linewidth=1, linestyle=(0, (2, 3)))
    ax.set_ylabel("AUROC (폐색전증 판독 양성)")
    ax.set_title(f"시간 기반 판단 — 흉부 CT 혈관조영 직전 폐색전증 판단 (MIMIC-IV DEV2 · 내부 개발 평가 · 사건 {e3['methods']['C']['n']:,} · 양성 {e3['methods']['C']['pos']})",
                 fontsize=11, loc="left")
    fig.text(0.01, 0.01, "환자 단위 5겹 교차검증. 정답 = 판독 결론 자동 추출(사람 검증 없음). 의사 가설 = 판독문 속 의뢰 사유(주문 시각에 있었다는 가정).", fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "fig3_time_pe_auroc.png", dpi=180)
    plt.close(fig)


def fig_subgroup():
    e3 = J("e3/score_e3_v2.json")
    groups = [("없음", "기존 질환 없음"), ("copd", "COPD"), ("hf", "심부전"), ("ckd", "CKD"), ("cancer", "암")]
    meths = [("B", "B 재실행", C_BASE), ("C", "C MedMap", C_MM), ("Wells(부분)", "Wells(부분)", C_EXT)]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    w = 0.26
    for i, (m, lab, col) in enumerate(meths):
        xs = [g + (i - 1) * w for g in range(len(groups))]
        vs = [e3["subgroups"][g][m]["sens"] for g, _ in groups]
        ax.bar(xs, vs, width=w, color=col, edgecolor="white", linewidth=2, label=lab)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([f"{lab}\n(사건 {e3['subgroups'][g]['B']['n']}, 양성 {e3['subgroups'][g]['B']['pos']})" for g, lab in groups], fontsize=9)
    ax.set_ylabel("민감도 (경고량 20% 고정)")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("실제 환자 소집단 — 기존 질환 유무별 폐색전증 판단 민감도 (MIMIC-IV DEV2 · 내부 개발 평가)", fontsize=11, loc="left")
    fig.text(0.01, 0.01, "소집단은 이전 입원 진단 코드 기준. 소집단 양성 수가 적어 신뢰구간이 넓음.", fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "fig4_real_subgroups.png", dpi=180)
    plt.close(fig)


def fig_question():
    e4 = J("e4/score_e4.json")
    qs = [0, 1, 3, 5]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for name, lab, col in (("IG", "정보이득(MedMap)", C_MM), ("FIXED", "고정 순서", C_BASE), ("RANDOM_s1", "무작위", "#cccccc")):
        ys = [e4["selectors"][name][f"q{q}_top1"] for q in qs]
        ax.plot(qs, ys, color=col, linewidth=2, marker="o", markersize=6, label=lab)
        ax.text(qs[-1] + 0.12, ys[-1], f"{lab} {ys[-1]:.2f}", va="center", fontsize=9, color="#191919")
    ax.set_xticks(qs)
    ax.set_xlabel("추가 질문 수(예/아니오)")
    ax.set_ylabel("상위 1개 적중률")
    ax.set_ylim(0, 1)
    ax.set_xlim(-0.2, 6.6)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title(f"다음 질문 선택 — 같은 질문 수에서 진단 성능 (DDXPlus 합성 · 내부 개발 평가 · {e4['n']:,}명)", fontsize=11, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "fig5_question_selection.png", dpi=180)
    plt.close(fig)


def f3(x):
    return "—" if x is None else f"{x:.3f}"


def ci(d):
    return f"{d['diff']:+.3f} [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}]"


def tables() -> str:
    L = []
    for st, title in (("S7", "S7 — 7개 공통 질환 중심(3,000명: 7×300 + 그 밖 900)"), ("SN", "SN — 49개 질환 자연 분포(3,000명)")):
        sc = J(f"e1/{st}/score.json")
        L += [f"### 1-{1 if st == 'S7' else 2}. 기본 CDSS {title}", "",
              f"평가 자료: DDXPlus 학습 자료 holdout B(BASD 학습·조기 종료에 쓰지 않은 행), BASE-11·12D 표본 제외 새 표본. 내용 동일 프로필 {sc['dup_train']}명(제외 분석은 JSON). M14c τ = {sc.get('M14c_tau')}.", "",
              "| 방법 | 전체 상위1 | 상위3 | 상위5 | MRR | 질환별 F1 평균(상위1) | 7조건 환자 상위1 | 7조건 상위3 | 그 밖 환자 7조건 경고(k=3) | 지원 질환 비율 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for m, d in sc["results"].items():
            a, t = d["all_rows"], d["target7"] or {}
            L.append(f"| {m} | {f3(a['top1'])} | {f3(a['top3'])} | {f3(a['top5'])} | {f3(a['mrr'])} | {f3(a['macro_f1_top1'])} | {f3(t.get('top1'))} | {f3(t.get('top3'))} | {f3(d['other_alert7_k3'])} | {f3(d['coverage_true_in_support'])} |")
        L += ["", "BASD 대비 대응 차이(7조건 환자, 붓스트랩 2,000, 95% CI):", ""]
        for m, v in sc["paired_vs_BASD_target7"].items():
            L.append(f"- {m}: 상위1 {ci(v['1'] if '1' in v else v[1])} · 상위3 {ci(v['3'] if '3' in v else v[3])}")
        L.append("")
    e2 = J("e2/score_e2.json")
    L += ["### 2. 복합질환 — 같은 경고량 새 질환 탐지(DDXPlus 합성 v2, EVAL)", "",
          f"β(DEV 결정): {e2['beta_selected_on_DEV']}. 규칙형(고정 경고량): " +
          " · ".join(f"{m} 탐지 {f3(d['EVAL']['detect'])} / 음성 경고 {f3(d['EVAL']['neg_alert'])}" for m, d in e2["rule_methods"].items()), "",
          "| 경고량(DEV 음성 경고율) | 방법 | EVAL 탐지율 | EVAL 음성 경고율 | 양성 사례 다른 질환 경고 | COPD 환자 탐지 | 심부전 환자 탐지 | 100명당 경고 |", "|---|---|---|---|---|---|---|---|"]
    for rk, md in e2["matched"].items():
        for m, d in md.items():
            if m.startswith("paired"):
                continue
            e = d["EVAL"]
            L.append(f"| {rk.split('=')[1]} | {m} | {f3(e['detect'])} | {f3(e['neg_alert'])} | {f3(e['pos_other_alert'])} | {f3(e['by_known']['MM:COPD']['detect'])} | {f3(e['by_known']['MM:HEART_FAILURE']['detect'])} | {e['alerts_per_100']:.1f} |")
    L += ["", "대응 차이(G 기준, EVAL 탐지율, 95% CI):", ""]
    for rk, md in e2["matched"].items():
        L.append(f"- {rk}: " + " · ".join(f"{k} {ci(v)}" for k, v in md["paired_EVAL_detect_diff"].items()))
    for ver, title in (("v2", "전체 CTA 사건(활력징후 있으면 사용)"), ("v2ed", "응급실 활력징후가 있는 사건만"), ("v1", "활력징후 없이(1차)")):
        e3 = J("e3/score_e3.json" if ver == "v1" else f"e3/score_e3_{ver}.json")
        L += ["", f"### 3-{ver}. 시간 기반 폐색전증 판단 — {title}", "", "| 방법 | 사건 | 양성 | AUROC | AUPRC | 민감도@경고20% | PPV | 특이도 |", "|---|---|---|---|---|---|---|---|"]
        for m, v in e3["methods"].items():
            L.append(f"| {m} | {v['n']} | {v['pos']} | {f3(v['auroc'])} | {f3(v['auprc'])} | {f3(v['sens'])} | {f3(v['ppv'])} | {f3(v['spec'])} |")
        L += ["", "대응 차이(환자 군집 붓스트랩 1,000, 95% CI):", ""]
        for k, v in e3["paired"].items():
            L.append(f"- {k}: AUROC {ci(v['auroc'])} · 민감도 {ci(v['sens'])}")
        L += ["", "소집단(이전 입원 진단) — AUROC / 민감도@20%:", "", "| 소집단 | 사건 | 양성 | B | C | Wells(부분) |", "|---|---|---|---|---|---|"]
        for g, v in e3["subgroups"].items():
            L.append(f"| {g} | {v['B']['n']} | {v['B']['pos']} | {f3(v['B']['auroc'])} / {f3(v['B']['sens'])} | {f3(v['C']['auroc'])} / {f3(v['C']['sens'])} | {f3(v['Wells(부분)']['auroc'])} / {f3(v['Wells(부분)']['sens'])} |")
    e4 = J("e4/score_e4.json")
    L += ["", f"### 4. 다음 질문 선택(DDXPlus 합성, {e4['n']}명, 같은 진단 모델·예/아니오 문항)", "", "| 선택기 | 0개 | 1개 | 3개 | 5개 | 5개 안 상위1 도달 |", "|---|---|---|---|---|---|"]
    for s, v in e4["selectors"].items():
        L.append(f"| {s} | {f3(v['q0_top1'])} | {f3(v['q1_top1'])} | {f3(v['q3_top1'])} | {f3(v['q5_top1'])} | {f3(v['reached_top1_within5'])} |")
    L += [""] + [f"- {k}: {ci(v)}" for k, v in e4.items() if k.startswith("IG_minus")]
    b = e4["BASD_reference_not_same_question_count"]
    L.append(f"- 참고(같은 질문 수 아님): BASD 대화형 상위1 {f3(b['top1'])} · 상위3 {f3(b['top3'])} · 평균 질문 {b['mean_inquired']:.1f}개")
    return "\n".join(L)


def main():
    (HERE / "outputs" / "TABLES_B14.md").write_text(tables(), encoding="utf-8")
    fig_basic()
    fig_combo()
    fig_time()
    fig_subgroup()
    fig_question()
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
