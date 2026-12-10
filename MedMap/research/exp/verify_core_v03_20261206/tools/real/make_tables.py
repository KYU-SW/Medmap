"""outputs/real/*.json → docs/REAL_EVAL_TABLES.md (손으로 쓴 숫자 없음)."""
import json
from pathlib import Path
A = Path(__file__).resolve().parents[2]
R = A / "outputs/real"
L = ["# 실제 환자 자료 후향 평가 표 (v0.3 — outputs/real 에서 생성)", ""]
names = {"full_T2D": "MIMIC-IV DEV2 · 제2형 당뇨병(모의 가설, 첫 HbA1c 결과 시각)", "full_ID": "MIMIC-IV DEV2 · 철결핍(모의 가설, 첫 페리틴 결과 시각)",
         "full_PE": "MIMIC-IV-Ext-PE · 폐색전증(간접 기준 시점 = CTPA 판독 문서 시각, 이전 개발 노출 자료)"}
M = ["RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"]
for k, title in names.items():
    d = json.loads((R / f"agg_{k}.json").read_text())
    L += [f"## {title}", "",
          f"사례 {d['n_cases']} · 오류 {d['errors']} · 기준 평가 {d['criteria_run']} · 정확성 {d['accuracy']} · 기본 상태 {d['base_state']} · 기본 남은 최소 확인 {d['base_remaining']}",
          f"미확정+후보 있음 {d['n_undetermined_with_candidates']} · 판단 시점 이전 관측 0 인 사례 {d['n_obs_now_zero']} · 이후 실제 정보 종류(사례 수) {d.get('future_keys')} · 모든 방법 후속 결과 공통 사례 {d['n_common_followup']}", "",
          "| 방법 | n | 1순위(빈도 상위) | 1개: 후속 결과 확보 | 1개: 기준 결정 | 예측 decides_any | 실제 첫 확인과 일치 | 3개: 후속 확보 | 3개: 기준 결정 | 3개 후 남은 최소 평균 | 정보 확보까지 시간 중앙(h) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in M:
        v = d["methods"][m]
        top = ", ".join(f"{a}×{b}" for a, b in sorted(v["picked_key"].items(), key=lambda x: -x[1])[:2])
        L.append(f"| {m} | {v['n']} | {top} | {v['followup']} | {v['decided_all_cases']} | {v['pred_decides_any']} | {v['matches_actual_first']} | {v['k3_any_followup']} | {v['k3_decided']} | {v['k3_mean_after_remaining']} | {v['median_hours_to_info']} |")
    e = d.get("eval_half") or {}
    L += ["", f"### 실제 통계 반영(B 방식) — STATS 절반 환자에서 정보 확보율 집계 → EVAL 절반 {e.get('n')} 사례 평가(환자 분리)", "",
          "STATS 절반 확보율(후보: 표본·확보): " + ", ".join(f"{kk}={v['obtained']}/{v['n']}" for kk, v in (d.get("availability_stats_half") or {}).items()), "",
          "| 방법(EVAL 절반) | 1개: 후속 확보 | 1개: 결정 | 3개: 후속 확보 | 3개: 결정 | 실제 첫 확인과 일치 | 1순위(상위) |", "|---|---|---|---|---|---|---|"]
    for m, v in (e.get("methods") or {}).items():
        top = ", ".join(f"{a}×{b}" for a, b in sorted(v["picked_key"].items(), key=lambda x: -x[1])[:2])
        L.append(f"| {m} | {v['followup']} | {v['decided']} | {v['k3_any_followup']} | {v['k3_decided']} | {v['matches_actual_first']} | {top} |")
    L.append("")
inv = json.loads((R / "inventory.json").read_text())
L += ["## 보유 자료 실제 열·채움 건수(inventory.json)", "", "```json", json.dumps(inv, ensure_ascii=False, indent=1), "```", ""]
er = json.loads((R / "er_reason_cited.json").read_text())
L += ["## ER-REASON 임상가 인용 근거 → 사실 대조(시점 미검증 모드)", "", "```json", json.dumps(er, ensure_ascii=False, indent=1), "```"]
(A / "docs/REAL_EVAL_TABLES.md").write_text("\n".join(L) + "\n")
print("ok")
