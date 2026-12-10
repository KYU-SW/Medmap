"""보고서 핵심 표 — 결과 JSON 에서만 생성(손으로 쓴 숫자 없음) → docs/KEY_TABLES.md"""
import json
from pathlib import Path

H = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((H / p).read_text())
md = ["# 핵심 표(결과 파일에서 자동 생성)", ""]

d = J("outputs/score_ddx_EVAL_I.json")
M, P = d["metrics"], d["paired"]
show = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_NOHYP", "HBIN_LR", "SIM_HBIN", "SIM_MARGIN", "LOOK2", "HBIN2_IG", "SIMH2_IG",
        "LEARN_LIN", "LEARN_TREE", "LEARN_GBM", "LEARN_RANK", "LEARN_MLP", "ORACLE1"]
md += ["## 1. DDXPlus EVAL_I(새 표본 2,000, 합성·모의 판단) — 잘못된 판단 탐지 / AUROC / 정답 대안 제시 (문턱 = DEV_I 반박 10%)", "",
       "| 방법 | 탐지 q1 | q3 | q5 | AUROC q1 | q3 | 대안 제시 q3 | q5 | 실제 반박 q3 | 탐지@경고45% q3 | Δ탐지 q1 vs MEDMAP [95%] | Δ탐지 q3 vs MEDMAP [95%] |",
       "|---|---|---|---|---|---|---|---|---|---|---|---|"]
for p in show:
    if p not in M:
        continue
    m = M[p]
    c = P.get("MEDMAP", {}).get(p)
    f = lambda q: f"{c[str(q)]['d_det']:+.3f} [{c[str(q)]['ci_det'][0]:+.3f}, {c[str(q)]['ci_det'][1]:+.3f}]" if c else "기준"
    md.append(f"| {p} | {m['1']['det']:.3f} | {m['3']['det']:.3f} | {m['5']['det']:.3f} | {m['1']['auc']:.3f} | {m['3']['auc']:.3f} | {m['3']['alt']:.3f} | {m['5']['alt']:.3f} | {m['3']['fa']:.3f} | {m['3']['det@45']:.3f} | {f(1)} | {f(3)} |")

tgt = M["MEDMAP"]["3"]["det"]
md += ["", f"### 1-1. 같은 성능까지 질문 수 — MEDMAP 질문 3개 탐지({tgt:.3f}) 이상에 처음 도달하는 질문 수(측정 지점 0·1·2·3·5, 미도달 = '미도달')", "",
       "| 방법 | 도달 질문 수 |", "|---|---|"]
for p in show:
    if p in M:
        hit = [q for q in ("0", "1", "2", "3", "5") if M[p][q]["det"] >= tgt]
        md.append(f"| {p} | {hit[0] if hit else '미도달(5개까지)'} |")
c = J("outputs/score_cite_EVAL_I.json")
r = J("outputs/score_cite_EVAL_I_R.json")
md += ["", "## 2. 인용 근거 검증(통제 오류 주입) — 기록에 없는 거짓 인용 발견률 / 같은 예산 판단 탐지", "",
       "| 방법 | 그럴듯한 거짓 인용 발견@1 | @3 | 무작위 거짓 인용 발견@1 | WRONG 탐지@1 | @3 |", "|---|---|---|---|---|---|"]
for p, m in c["question_based"].items():
    md.append(f"| {p} | {m['found@1']:.3f} | {m['found@3']:.3f} | {r['question_based'][p]['found@1']:.3f} | {m['wrong_det@1']:.3f} | {m['wrong_det@3']:.3f} |")
md += ["", "결정적(질문 0) 탐지: " + " · ".join(f"{t} 상충 {v['lookup_conflict']:.3f}/누락주장 {v['claimed_missing_found']:.3f}/근거부족 {v['support_insufficient']:.3f} (n={v['n']})" for t, v in c["deterministic"].items())]

mc = J("outputs/mcmed/score.json")
mm = mc["metrics_EVAL_R"]
rp = mc["report"]
md += ["", f"## 3. MC-MED 실제 관측 숨김(EVAL_R {rp['n_EVAL_R']} 방문·환자 {rp['patients_EVAL_R']}, 모의 판단, 실제 검사 결과)", "",
       "| 방법 | 탐지 q1 | q3 | AUROC q0 | q1 | q3 | 탐지@경고30% q3 | Δ탐지 q3 vs MEDMAP_R [95%] | ΔAUROC q3 vs MEDMAP_R [95%] |", "|---|---|---|---|---|---|---|---|---|"]
for p, m in mm.items():
    cc = mc["paired"]["MEDMAP_R"].get(p)
    g = (lambda k: f"{cc['3'][k]:+.3f} [{cc['3']['ci_' + k[2:]][0]:+.3f}, {cc['3']['ci_' + k[2:]][1]:+.3f}]") if cc else (lambda k: "기준")
    md.append(f"| {p} | {m['1']['det']:.3f} | {m['3']['det']:.3f} | {m['0']['auc']:.3f} | {m['1']['auc']:.3f} | {m['3']['auc']:.3f} | {m['3']['det@30']:.3f} | {g('d_det')} | {g('d_auc')} |")

lg = J("outputs/logic_exact.json")
md += ["", "## 4. 기준 논리 — 결정까지 평균 질문 수(완전 탐색 최적 대비)", "", "| 방법 | 조건 단위 | 관측 단위 |", "|---|---|---|"]
for m in lg["synthetic_COND"]["methods"]:
    md.append(f"| {m} | {lg['synthetic_COND']['methods'][m]['mean_q_per_world']:.3f} | {lg['synthetic_OBS']['methods'][m]['mean_q_per_world']:.3f} |")

sv = J("outputs/sim_value.json")["EVAL_I"]
lr = J("outputs/learn/train_report.json")
md += ["", "## 5. 가상 응답 추가 가치(SIM_HBIN vs HBIN_LR, EVAL_I)", "",
       f"첫 질문 일치 {sv['first_q_same']:.3f} · 첫 3질문 일치 {sv['first3_same']:.3f} · 다를 때({sv['n_first_diff']}) 정답 방향 이동 차이 {sv['mean_truthward_ds1_diff_when_differ']:+.3f} [{sv['ci95'][0]:+.3f}, {sv['ci95'][1]:+.3f}]",
       "", "## 6. 학습(VAL_L, 한 단계 정답) — 상위1 질문의 정답 방향 이동 평균 / 상위 5% 적중", "", "| 모델·점수 | 평균 이동 | 상위5% 적중 |", "|---|---|---|"]
for k, v in lr["val"].items():
    md.append(f"| {k} | {v['mean_y_top1']:.3f} | {v['hit_top5pct']:.3f} |")
md += ["", "학습 비용(초): " + ", ".join(f"{k} {v}" for k, v in lr["train_sec"].items()) + f" · 학습 행 {lr['n_train_rows']:,}",
       "기존 점수와 순위 상관(스피어만, 모방 여부): " + "; ".join(f"{k}: " + ", ".join(f"{a} {b:.2f}" for a, b in v.items()) for k, v in lr["imitation_spearman_val"].items())]
(H / "docs" / "KEY_TABLES.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
