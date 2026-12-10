"""demo/eval/results/decisive_eval.json → docs/DECISIVE_CHECKS.md (숫자는 전부 결과 파일에서 계산 — 손으로 적지 않음)."""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
d = json.loads((ROOT / "demo/eval/results/decisive_eval.json").read_text(encoding="utf-8"))


def pct(a, b):
    return f"{(1 - a / b) * 100:.0f}%" if b else "-"


def table(mode):
    b = d[mode]
    rows = [("미확인 전부 확인", b["ask_all"]["mean"]), ("질환별 최소 결정 집합 합치기(최악 기준)", b["independent_union"]["mean"]),
            ("욕심쟁이(최악 기준)", b["greedy"]["mean"]), ("제안 ① 정적 최소 결정 집합(최악 기준, 정확)", b["static_min"]["mean"]),
            ("정해진 순서(지식 파일 순서) + 확정 시 멈춤", b["fixed_order_expected"]["mean"]),
            ("**제안 ② 적응형 순서(평균 최소, 정확)**", b["adaptive_expected"]["mean"])]
    out = ["| 방법 | 판정 확정까지 확인 수(평균) |", "|---|---|"] + [f"| {k} | {v:.2f} |" for k, v in rows]
    a = b["adaptive_vs_fixed_order"]
    out.append("")
    out.append(f"- 상태 {b['n_states']}개 · 제안 ②가 정해진 순서보다 적음 {a['states_better']} / 같음 {a['states_equal']} / 많음 **{a['states_worse']}** "
               f"· 평균 감소 {a['mean_reduction'] * 100:.0f}% (전부 확인 대비 {b['adaptive_vs_ask_all_mean_reduction'] * 100:.0f}%)")
    out.append(f"- 결정성 보장 독립 검증(진리표를 쓰지 않는 기준 구현): {b['guarantee_verified']} · 계산 시간 중앙값 {b['ms_median']} ms")
    out.append(f"- 정적 최소(최악 기준)가 '전부 확인'과 같은 상태: {b['static_eq_ask_all']}/{b['n_states']} · 질환별 합치기보다 작은 상태: {b['static_lt_independent']}")
    return out


per = defaultdict(list)
for r in d["rows"]:
    if r.get("decidable") and not r.get("skipped"):
        per[(r["disease"], r["mode"])].append(r)
lines = ["| 질환 | 대상 | 상태 수 | 정해진 순서 | 제안 ② | 감소 |", "|---|---|---|---|---|---|"]
for (dz, mode), rs in sorted(per.items()):
    f = sum(r["fixed_order_expected"] for r in rs) / len(rs)
    a = sum(r["adaptive_expected"] for r in rs) / len(rs)
    lines.append(f"| {dz} | {'단독' if mode == 'single' else '판단+감별'} | {len(rs)} | {f:.2f} | {a:.2f} | {pct(a, f)} |")

doc = ["# 결정성 보장 최소 확인 · 평균 최소 적응형 확인 순서(88회차 신규 알고리즘)", "",
       "> 코드: [`demo/medmap_demo/vcore/decisive.py`](../demo/medmap_demo/vcore/decisive.py) · 평가: [`demo/eval/eval_decisive.py`](../demo/eval/eval_decisive.py) · "
       "결과: [`demo/eval/results/decisive_eval.json`](../demo/eval/results/decisive_eval.json) · 시험: [`demo/tests/test_decisive.py`](../demo/tests/test_decisive.py)", "",
       "## 무엇을 푸는가", "",
       "의사가 판단(예: 폐색전증 의심)을 세웠을 때 기존 출력은 '충족하려면 무엇이 참이어야 하나'(충족 경로)만 말합니다. 실제로 필요한 것은",
       "**결과가 양성이든 음성이든 진단 기준 판정을 확정시키는 확인**과, 그 확인을 **어떤 순서로 하면 가장 적게 확인하고 끝나는가**입니다.", "",
       "## 방법(확률·비용을 만들지 않음 — 출처 있는 지식 묶음의 3값 논리식만)", "",
       "1. **확인 항목**: 조건이 읽는 관측 코드가 같으면 같은 항목(예: CTPA 결과 하나가 여러 조건을 함께 밝힘).",
       "2. **결정성**: 항목 집합 S 의 모든 일관된 결과 조합에서, 남은 미확인 조건이 무엇이든 판정이 하나로 정해지면 S 는 결정적. 같은 수치 값에 걸린 조건끼리의 모순은 진리표 일관 행(C)으로 반영.",
       "3. **제안 ① 정적 최소 결정 집합**: 크기 0 부터 늘리는 정확 탐색(여러 질환 동시).",
       "4. **제안 ② 평균 최소 적응형 순서**: 답을 보고 다음 확인을 고르는 순서 중, 판정 확정까지 확인 수 평균이 최소인 것을 메모이제이션 동적 계획으로 정확히 계산. "
       "평균 = 각 질환의 일관된 결과 조합을 **똑같이 센** 평균(임상 확률이 아니라 조합 수 세기). 항목별 부담(검사 비용 등)은 병원이 넣는 입력(`cost`) — 코드는 값을 만들지 않음.", "",
       "## 평가 설계", "",
       f"- 입력: {d['input']}",
       "- 상태: 질환마다 '아무것도 모름' + '확인 항목 하나의 결과를 앎'(항목 × 일관된 결과) 전부 나열.",
       "- 대상: 단독(그 질환) · 판단+감별(지식 묶음 differential 에 적힌 감별 질환 중 지식 묶음이 있는 것).",
       f"- 전체 {d['n_rows']}행 중 결정 불가(다른 질환 판정에 기대는 기준) {d['n_undecidable']} · 항목 12개 초과로 정확 계산 생략 {d['n_skipped']} — 둘 다 결과 파일에 기록.", "",
       "## 결과 — 질환 단독", ""] + table("single") + ["", "## 결과 — 판단 + 감별 질환 합동", ""] + table("joint") + ["", "## 질환별", ""] + lines + [
       "", "## 발견과 한계(있는 그대로)", "",
       "- **최악 기준으로는 줄일 수 없었다**: 진단 기준은 여러 경로의 OR 이라 '불충족' 확정에는 모든 경로를 깨야 해, 아무것도 모를 때 정적 최소 결정 집합은 '전부 확인'과 같다. 그래서 평균 기준(제안 ②)으로 바꿨다.",
       "- **질환 간 공유 이득은 없었다**: 현재 10질환 지식 묶음은 질환끼리 확인 항목을 거의 공유하지 않아, 합동 정적 최소 = 질환별 최소 합치기(차이 0건). 합동 평균 감소는 '먼저 확정되는 질환부터 끝내는 순서' 효과다.",
       "- **평균은 임상 확률이 아니다**: 결과 조합을 똑같이 센 평균이라 유병률·검사 부담을 반영하지 않는다. 예: 폐색전증에서 첫 확인으로 V/Q 스캔을 고른다(그 하나로 충족이 확정되는 경로가 있어서) — 임상에서는 임상 확률 평가를 먼저 한다. 병원이 부담(`cost`)을 넣으면 그 기준으로 다시 계산한다.",
       "- 항목이 많으면(합동 12개 초과) 정확 계산이 느려 생략했다. 질환 단독 계산 시간 중앙값은 결과 표에 있다(웹 화면은 항목 8개 이하일 때만 적응형을 계산).",
       "- 합성·공개 지식 묶음에서의 계산 결과다. 실제 진료에서 확인 수가 줄어드는지는 검증하지 않았다."]
out = ROOT / "docs/DECISIVE_CHECKS.md"
out.write_text("\n".join(doc) + "\n", encoding="utf-8")
print(out, len(doc), "줄")
if "--print" in sys.argv:
    print("\n".join(doc))
