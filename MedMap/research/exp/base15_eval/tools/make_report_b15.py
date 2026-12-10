"""BASE-15 표·그래프 생성 — 숫자는 outputs/*.json 에서만 읽는다."""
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
plt.rcParams.update({"font.family": "Malgun Gothic", "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#999999",
                     "xtick.color": "#666666", "ytick.color": "#666666", "axes.grid": True, "grid.color": "#e6e6e6", "axes.axisbelow": True, "font.size": 10})
C = {"MEDMAP": "#257de0", "IG_ALL": "#9c9c9c", "IG_HALT": "#00b894", "DISC": "#6a4ce2", "RANDOM": "#cccccc", "MEDMAP_K": "#257de0", "BASD": "#f47230"}
LAB = {"MEDMAP": "MedMap 가설 검증 질문(Q5)", "IG_ALL": "전체 정보이득(Q2)", "IG_HALT": "의사판단 중심 정보이득(Q3)", "DISC": "단순 감별 질문(Q4)", "RANDOM": "무작위(Q0)"}
TXT2 = "#666666"


def J(p):
    return json.loads((O / p).read_text(encoding="utf-8"))


def f3(x):
    return "—" if x is None else f"{x:.3f}"


def ci(v):
    return f"{v['diff']:+.3f} [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]"


def fig_lines(score, key_metric, title, fname, policies, ylabel, note):
    qs = [0, 1, 3, 5]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ends = []
    for pol in policies:
        ys = [score["policies"][pol][str(q)]["EVAL"][key_metric] for q in qs]
        ax.plot(qs, ys, color=C[pol], linewidth=2.4 if pol == "MEDMAP" else 1.8, marker="o", markersize=6, label=LAB[pol])
        ends.append([ys[-1], ys[-1], pol])
    ends.sort(key=lambda t: -t[0])                       # 끝 숫자 겹침 방지: 최소 간격 0.045 로 아래로 밀기
    for k in range(1, len(ends)):
        if ends[k - 1][1] - ends[k][1] < 0.045:
            ends[k][1] = ends[k - 1][1] - 0.045
    for v, ypos, pol in ends:
        ax.text(qs[-1] + 0.12, ypos, f"{v:.2f}", va="center", fontsize=9, color="#191919")
    ax.set_xticks(qs)
    ax.set_xlabel("추가 질문 수(예/아니오)")
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, 1.05)
    ax.set_xlim(-0.2, 5.6)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_title(title, fontsize=11, loc="left")
    fig.text(0.01, 0.01, note, fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIG / fname, dpi=180)
    plt.close(fig)


def fig_system(f1):
    labels, keep, det = [], [], []
    labels.append("의사 단독")
    keep.append(1.0)
    det.append(0.0)
    for q in (1, 3, 5):
        b = f1["system"].get(f"BASD_L{q}")
        if b:
            labels.append(f"BASD\n(질문 {q}개 상한)")
            keep.append(1 - b["unnecessary_alert_on_correct"])
            det.append(b["detect_wrong"])
    for q in (1, 3, 5):
        m = f1["policies"]["MEDMAP"][str(q)]["EVAL"]
        labels.append(f"MedMap\n(질문 {q}개)")
        keep.append(m["keep_correct"])
        det.append(m["detect_wrong"])
    fig, ax = plt.subplots(figsize=(12, 4.6))
    x = range(len(labels))
    w = 0.38
    ax.bar([i - w / 2 for i in x], keep, width=w, color="#00b894", edgecolor="white", linewidth=2, label="맞는 판단 유지율")
    ax.bar([i + w / 2 for i in x], det, width=w, color="#257de0", edgecolor="white", linewidth=2, label="잘못된 판단 발견율")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylim(0, 1.25)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.legend(frameon=False, loc="upper center", ncol=2)
    ax.set_title("시스템 수준 비교 — 의사 판단을 받는 MedMap vs 독립 문진 BASD (DDXPlus 합성 · 모의 의사 판단 · 내부 개발 평가)", fontsize=11, loc="left")
    fig.text(0.01, 0.01, "BASD 는 의사 판단을 받지 않음 — 'BASD 1위 ≠ 의사 판단'을 재검토 경고로 간주(시스템 비교 규칙). MedMap 경고 문턱은 개발 세트에서 맞는 판단 반박 10% 로 고정.", fontsize=8.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIG / "fig3_system_basd_vs_medmap.png", dpi=180)
    plt.close(fig)


def tables():
    f1, f2 = J("f1/score_f1.json"), J("f2/score_f2.json")
    L = ["## 표 A. 의사 판단 검토 — 모의 판단(맞음/그럴듯한 오류), 같은 경고 규칙(DEV 맞는 판단 반박 10%)", "",
         f"EVAL {f1['n_EVAL']}명(맞음 {f1['type_counts_EVAL']['CORRECT']} · 오류 {f1['type_counts_EVAL']['WRONG']}).", "",
         "| 질문 방식 | 질문 수 | 잘못된 판단 발견 | 맞는 판단 반박(실제) | 올바른 질환 제시 | 100명당 경고 |", "|---|---|---|---|---|---|"]
    for pol, d in f1["policies"].items():
        for q in ("0", "1", "3", "5"):
            e = d[q]["EVAL"]
            L.append(f"| {pol} | {q} | {f3(e['detect_wrong'])} | {f3(e['unnecessary_alert_on_correct'])} | {f3(e['correct_to_truth'])} | {e['alerts_per_100']:.1f} |")
    L += ["", "MEDMAP − 비교(잘못된 판단 발견, 대응 붓스트랩 2,000):", ""] + [f"- {k}: {ci(v)}" for k, v in f1["paired_MEDMAP_minus"].items()]
    L += ["", "## 표 B. 시스템 수준 — 의사 단독·BASD(의사 판단 없음)·단순 비교·MedMap", "", "| 방법 | 지표 |", "|---|---|"]
    for k, v in f1["system"].items():
        L.append(f"| {k} | " + " · ".join(f"{a} {f3(b) if isinstance(b, float) else b}" for a, b in v.items()) + " |")
    L += ["", "## 표 C. 기존 질환에 가려진 새 질환(합성 v2, 의사 판단 = 기존 질환 악화)", "", "| 질문 방식 | 질문 수 | 새 질환 누락 탐지 | 새 질환 제시 | 적절한 판단 유지 |", "|---|---|---|---|---|"]
    for pol, d in f2["policies"].items():
        for q in ("0", "1", "3", "5"):
            e = d[q]["EVAL"]
            L.append(f"| {pol} | {q} | {f3(e['detect_missed_new'])} | {f3(e['suggest_new_disease'])} | {f3(e['keep_appropriate'])} |")
    L += [""] + [f"- MEDMAP − {k}: {ci(v)}" for k, v in f2["paired_MEDMAP_minus"].items()]
    k0 = J("k0/coverage.json")
    ku = {s: json.loads((O / f"f1/kuse_{s}.json").read_text()) for s in ("DEV", "EVAL") if (O / f"f1/kuse_{s}.json").exists()}
    L += ["", "## 표 D. 의료 지식 실제 연결·사용", "",
          f"- 질환 49 중 HSDN 연결 {k0['diseases_with_hsdn']}(기존 EXACT_CUI 12 → UMLS MeSH 경유 추가) · DisMech {k0['diseases_with_dismech']} · 증상-질환 관계 있는 질환 {k0['diseases_with_any_link']} · 관계 {k0['links_total']}(HSDN {k0['links_by_source']['HSDN_LIT_COOC']} · DisMech {k0['links_by_source']['DISMECH_PHENOTYPE']}) · HPO 연결 증거 {k0['evidences_mapped_to_HPO']}",
          f"- 질문 선택 중 지식이 대안 목록을 바꾼 횟수: " + " · ".join(f"{s} {v['K_cases_target_changed']}/{v['K_calls']}" for s, v in ku.items())]
    for nm in ("v2", "v2ed"):
        p = O / "f5" / f"score_f5_{nm}.json"
        if p.exists():
            e3 = json.loads(p.read_text())
            L += ["", f"## 표 E-{nm}. MIMIC PE(정답 강화 규칙 · 겹 안 결측 대치)", "", "| 방법 | 사건 | 양성 | AUROC | 민감도@20% |", "|---|---|---|---|---|"]
            for m, v in e3["methods"].items():
                L.append(f"| {m} | {v['n']} | {v['pos']} | {f3(v['auroc'])} | {f3(v['sens'])} |")
            L += [f"- {k}: AUROC {ci(v['auroc'])}" for k, v in e3["paired"].items()]
    rl = J("f5/relabel_summary.json")
    L += ["", f"- 정답 재추출 전환: {rl['transitions_v1_to_v2']}"]
    db = J("f0_diagbench_audit.json")
    L += ["", "## 표 F. DiagBench(HF Henrychur/DiagBench, MIT) 구조", "", "| 출처 | 사례 | 단계 수 중앙 | 검사 목록 중앙 | 비고 |", "|---|---|---|---|---|"]
    for k, v in db.items():
        L.append(f"| {k} | {v['n_cases']} | {v['timeline_steps']['median']} | {v['exams']['median']} | {('우리 분할 겹침 ' + str(v['overlap_with_our_splits'])) if 'overlap_with_our_splits' in v else '문장 자료'} |")
    return "\n".join(L)


def main():
    f1, f2 = J("f1/score_f1.json"), J("f2/score_f2.json")
    (O / "TABLES_B15.md").write_text(tables(), encoding="utf-8")
    fig_lines(f1, "detect_wrong", "의사 판단 검토 — 잘못된 모의 판단 발견율 (같은 경고 규칙: 맞는 판단 반박 10%) · DDXPlus 합성 · 내부 개발 평가",
              "fig1_wrong_hypothesis_detection.png", ["MEDMAP", "DISC", "IG_HALT", "IG_ALL", "RANDOM"], "잘못된 판단 발견율",
              f"EVAL {f1['n_EVAL']}명(모의 판단 맞음/오류 반반). 모든 방식 같은 진단 모델·같은 판단 규칙, 질문 선택만 다름.")
    fig_lines(f1, "correct_to_truth", "경고와 함께 올바른 질환까지 제시한 비율 (같은 조건)", "fig2_correct_to_truth.png",
              ["MEDMAP", "DISC", "IG_HALT", "IG_ALL", "RANDOM"], "올바른 질환 제시율", "MedMap 질문은 의사 판단 검증에 집중 → 정답 질환 찾기는 정보이득보다 낮음.")
    fig_system(f1)
    fig_lines(f2, "detect_missed_new", "기존 질환에 가려진 새 질환 — 의사 판단 '기존 질환 악화'일 때 누락 탐지 (DDXPlus 합성 v2)",
              "fig4_masked_new_disease.png", ["MEDMAP", "DISC", "IG_HALT", "IG_ALL", "RANDOM"], "새 질환 누락 탐지율",
              "기존 질환 COPD·심부전 + 새 질환(평소 증상 포함). 경고 문턱: 개발 세트 적절한 판단 반박 10%.")
    print("ok", sorted(p.name for p in FIG.glob("*.png")))


if __name__ == "__main__":
    main()
