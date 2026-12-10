"""metrics/RV_F0_{summary,extra,repro}.json → metrics/RV_F0_TABLES.md (손으로 쓴 숫자 없음)."""
import json, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]; N = sys.argv[1]
S = json.loads((A / "metrics" / f"{N}_summary.json").read_text()); X = json.loads((A / "metrics" / f"{N}_extra.json").read_text())
R = json.loads((A / "metrics" / f"{N}_repro.json").read_text())
ST = ["SUPPORTED", "NEEDS_CHECK", "INSUFFICIENT", "OPPOSE", "NO_DOCTOR_JUDGMENT"]; P = S["per_state"]
L = [f"# {N} 집계표 (DiagBench 공개 DEV 535, 최종 수정판 F0, 개발 자료)", "",
     f"재현성: 사례 {R['n_new']}/{R['n_old']} · 차이 사례 {R['n_cases_any_diff']} · 항목별 {json.dumps({k: len(v) for k, v in R['diff'].items()})}", "",
     "## 표 1. 상태별 A~F 분류 (A 지식 없음 · B 지식 있음·임상 지지 0 · C 일반/간접만 · D 직접 · E 진단 기준 충족 · F 반대 근거, ic 기준 0.5 / 민감도 0.3·0.7)", "",
     "| 상태 | n | A | B | C | D | E | F(반대≥1) | C/D @0.3 | C/D @0.7 |", "|---|---|---|---|---|---|---|---|---|---|"]
for s in ST[:4]:
    p = P[s]; c = p["cls"]
    L.append(f"| {s} | {p['n']} | {c.get('A',0)} | {c.get('B',0)} | {c.get('C',0)} | {c.get('D',0)} | {c.get('E',0)} | {p['F_oppose_ge1']} | {p['cls_thr03'].get('C',0)}/{p['cls_thr03'].get('D',0)} | {p['cls_thr07'].get('C',0)}/{p['cls_thr07'].get('D',0)} |")
L += ["", "## 표 2. 상태별 환자 근거 분포", "",
      "| 항목 | " + " | ".join(ST) + " |", "|---|" + "---|" * len(ST)]
keys = [("임상 독립 지지 0", "clin_indep_0"), ("임상 독립 지지 1", "clin_indep_1"), ("임상 독립 지지 ≥2", "clin_indep_ge2"),
        ("언급 제외 시 지지 0", "zero_without_mention(clin0&crit0&b05 0)"), ("질환 언급만", "only_mention"), ("언급 있음", "has_mention"),
        ("일반 소견뿐", "only_generic"), ("계층 확장뿐", "only_hier"), ("직접 소견 지지", "has_direct"), ("검사 유래 지지", "has_lab_derived_or_lab_numeric"),
        ("진단 기준 충족", "has_crit"), ("미확인 핵심 소견(빈도≥80%) ≥1", "strong_unasked_ge1"), ("질문 ≥1", "questions_ge1"),
        ("근거 재확인", "confirm"), ("신규 경고", "alert_new"), ("의사 판단=최종 진단 성분", "doctor_matches_final")]
for lab, k in keys:
    L.append(f"| {lab} | " + " | ".join(str(P[s][k]) if s in P else "-" for s in ST) + " |")
L.append("| 지식 관계 질환-소견 수 중앙[IQR] | " + " | ".join(P[s]["median_iqr"]["n_prof"] for s in ST) + " |")
L.append("| 기록 소견 수 중앙[IQR] | " + " | ".join(P[s]["median_iqr"]["n_present_findings"] for s in ST) + " |")
L += ["", "## 표 3. 설명 부족 소견(일반어 제외) — 특이도 1.0 = 연결 질환 0(비임상 표현 포함)", "",
      "| 항목 | " + " | ".join(ST[:4]) + " |", "|---|" + "---|" * 4]
for lab, k in [("특이도 1.0 소견 ≥1", "unexpl_ic1_ge1"), ("특이도 0.5~1 소견 ≥1", "unexpl_ic05_1_ge1"), ("특이도 0.5~1 소견 ≥2", "unexpl_ic05_1_ge2"),
               ("0.5~1 소견 ≥1 & 설명하는 대안 없음", "unexpl_ic05_1_ge1_no_alt_explaining"), ("h 가 상위 대안 3개 모두보다 아래", "h_below_all_top3"),
               ("h 가 순위 60 밖", "h_not_in_ranked60"), ("같은 질환 언급 2회 이상 지지로 셈", "mention_dup_same_concept"),
               ("하위·동의 개념 언급을 지지로 셈", "mention_of_other_concept(child/equiv)"), ("다른 질환 개념이 소견 지지로 셈", "clin_support_disease_kind")]:
    L.append(f"| {lab} | " + " | ".join(str(X[s][k]) for s in ST[:4]) + " |")
L += ["", f"SUPPORTED 경로: 설명 부족 소견을 설명하는 상위 3 대안 없음 {X['SUPPORTED_path']['no_alt_explains_any_unexplained']} · 설명 대안 있으나 h 가 더 위 {X['SUPPORTED_path']['alt_explains_but_h_ranked_above']}", "",
      "## 표 4. 최종 진단 일치(의사 판단 집합에 정답 성분 포함) — '판단 오류' 아님", "", "| 구분 | 일치 | 불일치 |", "|---|---|---|"]
for s, v in S["by_state_x_match"].items():
    L.append(f"| {s} | {v['match']} | {v['nomatch']} |")
for c, v in S["by_cls_x_match"].items():
    L.append(f"| 분류 {c} | {v['match']} | {v['nomatch']} |")
L += ["", f"INSUFFICIENT 의사 판단 개념 종류: {S['insufficient_h_kind']}"]
(A / "metrics" / f"{N}_TABLES.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
