"""82회차 통합 판단 검증 핵심 표 — 결과 JSON 에서만 생성 → docs/KEY_TABLES_JV.md"""
import json
from pathlib import Path

H = Path(__file__).resolve().parents[1]
IB = H.parent / "ideal_bench_20261207"
J = lambda p: json.loads(Path(p).read_text())
md = ["# 82회차 통합 판단 검증 — 핵심 표(결과 파일에서 자동 생성)", ""]

c = J(H / "outputs/ctrl_eval.json")
mods = ["STATE", "CITED", "REASON", "ALT", "COMORB", "ALT_NOISE", "QUESTION", "Q_EMPTY", "RECORD", "TEST", "T_EMPTY", "T_LIMITS", "URGENT", "UPDATE"]
vs = list(c["module_pass"])
md += [f"## 1. 통제 사례(합성 구조화 입력, 정답 = 생성 규칙·지침 YAML, 실행 전 고정) — 사례 {c['n_cases']}(전제 오류 표시 사례는 집계 제외)", "",
       "| 모듈 | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
for m in mods:
    md.append(f"| {m} | " + " | ".join((f"{c['module_pass'][v][m]['pass']}/{c['module_pass'][v][m]['n']}" if m in c["module_pass"][v] else "미지원") for v in vs) + " |")
md += ["", f"전체 과정(JV, 사례의 정답 필드 전부 통과): {c['full_process_JV']['pass']}/{c['full_process_JV']['n']}", ""]
r1 = H / "outputs/ctrl_eval_round1.json"
if r1.exists():
    c1 = J(r1)
    md += [f"1차 실행(수정 전) JV: 상태 {c1['module_pass']['JV']['STATE']['pass']}/{c1['module_pass']['JV']['STATE']['n']} · 부족 원인 {c1['module_pass']['JV']['REASON']['pass']}/{c1['module_pass']['JV']['REASON']['n']} · 전체 {c1['full_process_JV']['pass']}/{c1['full_process_JV']['n']}", ""]

rc = J(H / "outputs/real_ctrl.json")
md += ["## 2. 실제 환자 기록 기반 통제 평가(MIMIC-IV DEV2, 모의 의심 판단, 정답 = 변형 규칙)", "",
       "| 코호트:방법 | BASE | WRONGCITE | PENDING | NOTIME | FUTURECITE |", "|---|---|---|---|---|---|"]
for k, d in rc["pass"].items():
    md.append(f"| {k} | " + " | ".join(f"{d[v]['pass']}/{d[v]['n']}" if v in d else "-" for v in ("BASE", "WRONGCITE", "PENDING", "NOTIME", "FUTURECITE")) + " |")
md += ["", f"인용 대조 상태(JV): {json.dumps(rc['cited_status_JV'], ensure_ascii=False)}", f"실제 후속 결과 반영: {json.dumps(rc['update'], ensure_ascii=False)}",
       f"확정 단계 상태 분포·내부 일관성: {json.dumps(rc['confirmed_stage'], ensure_ascii=False)}", ""]
r1 = H / "outputs/real_ctrl_round1.json"
if r1.exists():
    q = J(r1)["pass"]
    md += ["1차(수정 전) JV PENDING·FUTURECITE: " + ", ".join(f"{k} {d['PENDING']['pass']}/{d['PENDING']['n']}·{d.get('FUTURECITE', {}).get('pass')}/{d.get('FUTURECITE', {}).get('n')}" for k, d in q.items() if k.endswith("JV")), ""]

b = J(H / "outputs/exp_b_ddx.json")
md += ["## 3. 의학적 근거 타당성(EXP-B, DDXPlus 질환×증거, 정답 = 생성기 질환 정의)", "", "| 방식 | 전체 정밀도 | 재현율 | F1 | 지식 있는 질환 F1 |", "|---|---|---|---|---|"]
for k in ("BA_ANY", "BA_CUR", "BB_LR>=2", "COMB(BA_CUR|LR>=2)"):
    sub = b["KB_covered_subset"].get(k)
    md.append(f"| {k} | {b[k]['precision']} | {b[k]['recall']} | {b[k]['f1']} | {sub['f1'] if sub else '-'} |")
md += ["", f"우도비 AUROC {b['BB_LR_auc']} — 같은 생성기 자료에서 계산(순환). 쌍 {b['n_pairs']} · 정답 양성 {b['gold_positive']}", ""]

f = J(H / "outputs/test_followup.json")
md += ["## 4. 3-7 후속 재검사 연결 반례(v0.3 규칙 vs 수정)", "", "| 반례 | v0.3 연결 | 수정 연결 | 정답 |", "|---|---|---|---|"]
md += [f"| {x['case']} | {x['v03_linked']} | {x['v2_linked']} | {x['want_linked']} |" for x in f]

m = J(IB / "outputs/mcmed/score_v2.json")
md += ["", "## 5. MC-MED 재실행(3-1·3-2·3-3 수정) — EVAL_R AUROC 질문 3개(정답 NEW)", "", "| 방법 | A 실제 시점 후향 | B 관측 숨김 통제 | A 결과 확보율 |", "|---|---|---|---|"]
for p in m["score"]["A"]["kind"]:
    a, bb = m["score"]["A"]["kind"][p]["3"], m["score"]["B"]["kind"][p]["3"]
    md.append(f"| {p} | {a['auc']:.3f} | {bb['auc']:.3f} | {a['answered_rate']:.3f} |")
v1 = J(IB / "outputs/mcmed/score.json")["metrics_EVAL_R"]
md += ["", "v1(수정 전) 같은 지표(B 형): " + ", ".join(f"{p} {v1[p]['3']['auc']:.3f}" for p in ("RANDOM", "IG_ALL", "IG_HALT", "MEDMAP_R", "HBIN", "LEARN_GBM", "ORACLE1") if p in v1)]
ns = IB / "outputs/learn/train_report_nosim.json"
if ns.exists():
    t = J(ns)
    md += ["", "## 6. 가상 응답 특징 제거 학습(VAL_L 상위1 정답 방향 이동 / 상위5% 적중)", "",
           f"LEARN_RANK_NOSIM {t['LEARN_RANK_NOSIM']['mean_y_top1']:.3f} / {t['LEARN_RANK_NOSIM']['hit_top5pct']:.3f} · LEARN_GBM_NOSIM {t['LEARN_GBM_NOSIM']['mean_y_top1']:.3f} / {t['LEARN_GBM_NOSIM']['hit_top5pct']:.3f} (학습 {t['train_sec']}초)"]
    full = J(IB / "outputs/learn/train_report.json")["val"]
    md.append(f"비교(가상 응답 특징 포함): LEARN_RANK {full['LEARN_RANK']['mean_y_top1']:.3f} / {full['LEARN_RANK']['hit_top5pct']:.3f} · LEARN_GBM {full['LEARN_GBM']['mean_y_top1']:.3f} / {full['LEARN_GBM']['hit_top5pct']:.3f}")
sd = IB / "outputs/score_ddx_DEV_I_nosim.json"
if sd.exists():
    t = J(sd)["metrics"]
    md += ["", "DEV_I 벤치(탐지 q1 / q3 / AUROC q1): " + " · ".join(f"{p} {t[p]['1']['det']:.3f} / {t[p]['3']['det']:.3f} / {t[p]['1']['auc']:.3f}" for p in t)]
se = IB / "outputs/score_ddx_EVAL_I_nosim.json"
if se.exists():
    t = J(se)["metrics"]
    md += ["EVAL_I(이미 열람한 자료 — 회귀 평가, 새 평가 아님): " + " · ".join(f"{p} {t[p]['1']['det']:.3f} / {t[p]['3']['det']:.3f} / {t[p]['1']['auc']:.3f}" for p in t)]
(H / "docs" / "KEY_TABLES_JV.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
ho = H / "outputs/real_ctrl_heldout_off150.json"
if ho.exists():
    r = J(ho)
    md2 = ["", "## 7. 보류 평가(코드 해시 고정 후 새 환자 150×2, offset 150)", "", "| 코호트:방법 | BASE | WRONGCITE | PENDING | NOTIME | FUTURECITE |", "|---|---|---|---|---|---|"]
    for k, d in r["pass"].items():
        md2.append(f"| {k} | " + " | ".join(f"{d[v]['pass']}/{d[v]['n']}" if v in d else "-" for v in ("BASE", "WRONGCITE", "PENDING", "NOTIME", "FUTURECITE")) + " |")
    cf = H / "outputs/check_futurecite.json"
    if cf.exists():
        md2.append(f"FUTURECITE 원인 집계: {json.dumps(J(cf), ensure_ascii=False)} (MATCH 3건 = 인용 미래 값이 당시 최신 값과 1% 이내 → vcore 허용 오차상 '당시 값과 일치'가 맞음, 변형 규칙의 정답 구성 결함)")
    md2.append(f"실제 후속 결과 반영: {json.dumps(r['update'], ensure_ascii=False)}")
    md2.append(f"확정 단계: {json.dumps(r['confirmed_stage'], ensure_ascii=False)}")
    p = H / "docs" / "KEY_TABLES_JV.md"
    p.write_text(p.read_text() + "\n".join(md2) + "\n")
    print("\n".join(md2))
