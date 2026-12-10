"""BASE-18 표(TABLES_B18.md) 생성 — 숫자는 outputs/*.json 에서만. 없는 결과 = '미측정'."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
O = HERE / "outputs"
B17 = HERE.parent / "base17_eval" / "outputs"


def J(p, base=O):
    f = base / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def f3(x):
    return "—" if x is None else (f"{x:.3f}" if isinstance(x, float) else str(x))


def main():
    md = ["# BASE-18 결과 표 (자동 생성 — outputs/*.json 에서만)", "",
          "> 실제 의료자료(MIMIC-III·eICU) = 후향 기록 일치 평가(오진 판정 아님) · DiagBench = 재구성 경로 · DDXPlus = 합성·모의 판단. 판단 적절성 전문가 정답 없음.", ""]
    # A. MIMIC-III
    m3, m3r1 = J("m3/m3_summary.json"), J("m3/m3_summary_r1.json")
    if m3:
        e = m3["eval1_new_dx_anticipation"]
        md += ["## 표 A. MIMIC-III 실제 의료진 판단 경로(자동 추출, 사람 검증 전)", "",
               f"의사 경과 기록 {m3['n_notes']} · 입원 {m3['n_admissions']} · 환자 {m3['n_subjects']} · 평가·계획 구역 있음 {m3['notes_with_AP']:.3f} · 직전 기록 복사(MinHash≥0.8) {m3['copied_from_previous(MinHash≥0.8)']:.3f} · 분할(입원) {m3['split_admissions']}", "",
               "| 입원 단위 판단 변화(자동 추출) | 입원 수 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in m3["admissions_with"].items()]
        md += ["", "### 이후 새로 확정되는 질환의 선행 제시(같은 후보 수 5, EVAL)", "", f"사건 규칙: {e.get('event_rule', '—')} · 사건 {e['n_events_EVAL(sampled≤30000)']}(표본) · DisMech 로 표현 가능 {e.get('n_events_reachable_in_DisMech')} · 남은 기록 수 중앙 {e['notes_ahead_median']}", "",
               "| 방법 | 지식 종류 | 적중@5 전체 | 적중@5 지식 표현 가능 사건 | 후보 제시 비율 |", "|---|---|---|---|---|"]
        kinds = {"POP": "자료 기반(빈도)", "COOC": "자료 기반(동시 기록)", "DM_DIFF": "DisMech 감별(선별 지식)", "DM_PHENO": "DisMech 표현형 최소 설명", "HSDN": "문헌 연관"}
        for m, k in kinds.items():
            md.append(f"| {m} | {k} | {f3(e['hit@5'][m])} | {f3((e.get('hit@5_reachable_events') or {}).get(m))} | {f3(e['method_gave_candidates'][m])} |")
        if m3r1:
            md += ["", f"r1(한 번 언급도 사건으로) 적중@5: " + " · ".join(f"{m} {v:.4f}" for m, v in m3r1['eval1_new_dx_anticipation']['hit@5'].items())]
        e2 = m3.get("eval2_suspected_outcome")
        if e2:
            md += ["", f"### 의심 → 확정/배제 방향(EVAL n={e2['n']}, 확정 비율 {e2['confirmed_rate']:.3f})", "",
                   f"DisMech 지지 AUROC {e2['AUROC_dismech_support']:.3f} · 지지−반대 {e2['AUROC_dismech_minus_oppose']:.3f} · 대조(기록 안 개념 수) {e2['AUROC_control_n_concepts_in_note']:.3f} · 지지 있음 {e2['frac_with_any_support']:.3f} · 반대 있음 {e2['frac_with_any_oppose']:.3f}"]
        eq = J("m3_equivalence_check.json")
        md += ["", f"스트리밍 추출 동등성: 표본 {eq['n']} 중 {eq['identical_disease_concepts_and_status']} 동일(기존 v2 추출 대비)." if eq else "", ""]
    # B. eICU A~H
    m4 = J("m4/eicu_integrated.json")
    if m4:
        md += ["## 표 B. eICU 실제 환자 정보 통합(EVAL 병원, 결정 시점 = 검사·혈압 결과 이용 시각, 라벨 = 이후 48h 안 새 진단 기록)", "",
               "| 질환 | EVAL 결정 시점 | 양성 비율 | " + " | ".join(f"{k} AUROC / 선행" for k in "ABCDEFGH") + " |", "|---|---|---|" + "---|" * 8]
        for G, v in m4["targets"].items():
            md.append(f"| {G} | {v['n_points']['EVAL']} | {v['pos_rate_EVAL']:.4f} | " + " | ".join(
                f"{f3(v['methods'][k]['auroc'])} / {f3(v['methods'][k]['budget']['10']['new_dx_with_alert_in_prior_48h'])}" for k in "ABCDEFGH" if k in v["methods"]) + " |")
        md += ["", "A 단순 지침 기준 · B 검사만 자체 로지스틱 회귀(DEV 병원 학습) · C +기존 질환 · D +진찰 · E +간헐 혈압 · F 전체 · G F+의사 판단(기록된 진단 장기계) · H G+의료 지식(KDIGO·CKD 상호작용·설명 여부).",
               "선행 = 경고량 입실 100건당 10회일 때 새로 기록된 진단 중 기록 직전 48h 안에 경고가 있던 비율(최초 경고만이 아니라 어느 경고든). vitalPeriodic(심박·산소포화도·호흡수) 미포함 — 사용자 다운로드 후 추가.", ""]
    # C. 그래프 알고리즘
    g1, reach, g2, gt, gtv = J("g/graph_compare.json"), J("g/candidate_reachability.json"), J("g/hybrid_compare.json"), J("g/multidx_truth.json"), J("g/multidx_truth_validation.json")
    if gt:
        md += ["## 표 C. 복합질환 — DiagBench 공개 실제 증례(최종 진단 성분 관계 분류 r2)", "", f"사례 {gt['n']} 중 복합질환 {gt['multi']} · 관계 종류(사례 수) {gt['relation_kinds_cases']}",
               f"분류 규칙 검증(수동, 공개 자료): r1 표본 40 명확 오류 {gtv['r1_sample40_first']['clear_errors']}·애매 {gtv['r1_sample40_first']['ambiguous']} → r2 새 표본 40 명확 오류 {gtv['r2_fresh_sample40_next']['clear_errors']}·애매 {gtv['r2_fresh_sample40_next']['ambiguous']}." if gtv else "", ""]
    if g1:
        md += [f"### G0~G8 (의사 판단이 DisMech 에 있는 사례 DEV {g1['n_doctor_in_dismech']['DEV']} / EVAL {g1['n_doctor_in_dismech']['EVAL']}, EVAL 복합 {g1['n_multi_EVAL']})", "",
               "| 알고리즘 | DEV 매개변수 | 추가 질환 정확 제시 | 추가 비율(복합) | 단일에 잘못 추가 | 조합 완전 일치 | 다중 F1 |", "|---|---|---|---|---|---|---|"]
        for k, v in g1["algorithms"].items():
            if "EVAL" not in v:
                md.append(f"| {k} | — | {v.get('note', '')} | | | | |")
                continue
            e = v["EVAL"]
            md.append(f"| {k} | {v.get('param_DEV', '—')} | {f3(e['additional_exact(multi)'])} | {f3(e.get('added_any(multi)'))} | {f3(e['false_add_single'])} | {f3(e['combination_exact(multi)'])} | {f3(e['multi_F1'])} |")
    if reach:
        md += ["", f"후보 도달 상한(평가용): 복합 {reach['multi_cases']} 중 빠진 질환이 DisMech 로 표현 가능 {reach['missing_component_representable_in_DisMech']} · 지식 후보 상위 20 안 {reach['missing_component_in_top20_knowledge_candidates']} · 어떤 후보든 {reach['missing_component_in_any_knowledge_candidate']} — {reach['note']}", ""]
    if g2:
        for sp, v in g2["splits"].items():
            md += [f"### 후보 생성(DiagAgent 같은 단계 출력) + 지식 검증 — {sp} 사례 {v['n_cases']} · 복합 {v['n_multi']} · DiagAgent 가 의사 판단과 다른 성분을 낸 비율 {v['frac_DiagAgent_new_component']:.3f} · 그 성분이 지식에 있는 비율 {f3(v['frac_new_component_in_knowledge'])}", "",
                   "| 방법 | 추가 질환 정확 제시 | 추가 비율 | 단일에 잘못 추가 | 의사 판단 유지 | 조합 완전 일치 | 다중 F1 |", "|---|---|---|---|---|---|---|"]
            for k, e in v["methods"].items():
                md.append(f"| {k} | {f3(e['additional_exact(multi)'])} | {f3(e['added_any(multi)'])} | {f3(e['false_add_single'])} | {f3(e['keep_doctor_when_correct(multi)'])} | {f3(e['combination_exact(multi)'])} | {f3(e['multi_F1'])} |")
            md.append("")
    # D. 질문 최적성 경로 편향
    md += ["## 표 D. 질문 최적성 — 경로 편향·동점 보완(DDXPlus 합성, 잘못된 판단 사례)", "", "| 공통 상태 경로 | 방법 | 판단 검증 효과 순위 중앙(평균 순위) | 상위 3 | 효과 ≤0 | 정답 순위 효과 평균 | 정답 효과 순위 중앙(평균 순위) | 정답 효과 동점 수 평균 |", "|---|---|---|---|---|---|---|---|"]
    for p in ("IG_ALL", "MEDMAP"):
        x = J(f"x3b/oracle_{p}.json")
        if x:
            for k, v in x["by_type"]["WRONG"]["policies"].items():
                md.append(f"| {p} | {k} | {v['median_midrank_j']:.1f} | {v['top3_j']:.3f} | {v['nonpositive_j']:.3f} | {v['mean_eff_t']:.3f} | {v['median_midrank_t']:.1f} | {v['mean_ties_t']:.1f} |")
    md.append("")
    # E. 확인 질문
    x8 = J("x8/confirm_b18.json")
    if x8:
        md += ["## 표 E. 입력 오류 대응 — 강한 경고 전 핵심 근거 확인 질문(DDXPlus 합성, 문턱 = BASE-16 DEV 그대로)", "",
               "| 방법 | 오류 유형 | 질문 3 탐지 / 반박: 확인 없음 → 1개 → 2개 | 확인 질문/사례(2개) | 오류 1% 정밀도(없음 → 2개) |", "|---|---|---|---|---|"]
        for k, d in x8["results"].items():
            pol, nz = k.split("|")
            md.append(f"| {pol} | {nz} | {d['q3_none']['detect_wrong']:.3f}/{d['q3_none']['unnecessary_alert_on_correct']:.3f} → {d['q3_c1']['detect_wrong']:.3f}/{d['q3_c1']['unnecessary_alert_on_correct']:.3f} → {d['q3_c2']['detect_wrong']:.3f}/{d['q3_c2']['unnecessary_alert_on_correct']:.3f} | {d['q3_c2']['confirm_questions_per_case']:.2f} | {f3(d['q3_none']['precision_at_prevalence']['0.01'])} → {f3(d['q3_c2']['precision_at_prevalence']['0.01'])} |")
        md.append("")
    # F. DiagAgent 공정성 확인
    gtk, jv = J("diagagent_gold_token_check.json", B17), J("d2/d2_judge_validation.json", B17)
    md += ["## 표 F. DiagAgent 비교 공정성 확인", ""]
    if gtk:
        md.append(f"- 공식 코드 그대로(FINAL_OFFICIAL_ASIS) 입력에 정답 최종 진단 포함: {gtk['OFFICIAL_ASIS_prompt_contains_gold_final_dx']}/{gtk['n']}(정답 메시지 뒤에 지시문을 붙이는 구조) · 우리 FINAL(정답 메시지 제외) 프롬프트에 최종 진단 문자열 포함: {gtk['FINAL(ours)_prompt_contains_gold_final_dx']}/{gtk['n']}(앞 단계 검사 결과·판단이 이미 진단명을 언급).")
    if jv and "v3_strict_fresh_sample45_seed4_200to245" in jv:
        v = jv["v3_strict_fresh_sample45_seed4_200to245"]
        md.append(f"- 로컬 채점기 v3(엄격): 새 공개 표본 {v['n']} 중 {v['agree']} 일치 · 잘못 일치 {v['false_match']} · 놓침 {v['missed_match']}. {v['note']}")
    md.append("")
    (O / "TABLES_B18.md").write_text("\n".join(md), encoding="utf-8")
    print("TABLES_B18 written", len(md))


if __name__ == "__main__":
    main()
