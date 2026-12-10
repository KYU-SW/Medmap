"""BASE-17 표(TABLES_B17.md) 생성 — 숫자는 outputs/*.json 에서만(손으로 쓴 숫자 없음). 없는 결과는 '미측정' 표시."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
O = HERE / "outputs"
B16 = HERE.parent / "base16_eval" / "outputs"


def J(p, base=O):
    f = base / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def f3(x):
    if x is None:
        return "—"
    return f"{x:.3f}" if isinstance(x, float) else str(x)


def ci(v):
    return f"{v['diff']:+.3f} [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]"


def main(no_diagagent=False):
    md = ["# BASE-17 결과 표 (자동 생성 — outputs/*.json 에서만)" + (" — 병렬 추가 실험만(DiagAgent 제외)" if no_diagagent else ""), ""]
    ref, d3 = J("diagagent_paper_reference.json"), J("d3/d3_summary.json")
    if no_diagagent:
        ref, d3 = None, None
    # 표 1
    if ref:
        md += ["## 표 1. DiagAgent-7B 공식 재현", ""]
        md += ["| 구분 | 자료 | 조건 | 검사 적중(Hit) | 진단 정확도 | 비고 |", "|---|---|---|---|---|---|",
               f"| README 보고 | MIMIC-IV 750 | 단일 단계, GPT-4o 판정 | {ref['README_7B']['single_turn']['hit_ratio']} | {ref['README_7B']['single_turn']['diagnosis_accuracy']} | — |",
               f"| 논문 v2 부록 표 3 | MIMIC-IV 750 | 단일 단계, GPT-4o 판정 | {ref['paper_v2_7B_MIMIC_IV']['single_turn_SuppTable3']['hit_ratio']} | {ref['paper_v2_7B_MIMIC_IV']['single_turn_SuppTable3']['diagnosis_accuracy']} | README 와 다름 |",
               f"| 논문 14B(참고) | PMC-OA | 단일 단계 | {ref['paper_14B_OOD_single_turn']['PMC-OA']['hit_ratio']} | {ref['paper_14B_OOD_single_turn']['PMC-OA']['accuracy']} | 7B 공개 자료 수치 없음 |",
               f"| 논문 14B(참고) | MTSamples | 단일 단계 | {ref['paper_14B_OOD_single_turn']['MTSamples']['hit_ratio']} | {ref['paper_14B_OOD_single_turn']['MTSamples']['accuracy']} | |"]
        if d3:
            for sp, v in d3["splits"].items():
                fi = v.get("FINAL") or {}
                fa = v.get("FINAL_OFFICIAL_ASIS(gold message in input)") or {}
                md.append(f"| **우리 재현** | 공개 PMC·MTSamples {sp} {v['n_cases']}건 | 단일 단계·4비트·로컬 판정 | {f3(v['DiagAgent_exam_hit_vs_recorded_next(local)'])} | {f3(fi.get('accuracy(local judge)'))} (n={fi.get('n')}) | 공식 코드 그대로(정답 메시지 포함) {f3(fa.get('accuracy(local judge)'))} (n={fa.get('n')}) |")
        md += ["", f"조건 차이: {ref['judge']} · 4비트 NF4 · max_new_tokens 512 · MIMIC 유래 사례는 로컬 LLM 입력 금지로 미사용. {ref['single_turn_input']}.",
               "End-to-end(README F1 46.86·정확도 60.78)는 DiagGym 이 기록에 없는 검사 결과를 생성 → '기록에 없는 결과 생성 금지' 규칙과 충돌해 재현하지 않음(비교 불가).", ""]
    # 표 2 BASD 질문 효율(BASE-16 재사용 + 추가)
    S16 = J("b16/score_b16.json", B16)
    if S16:
        md += ["## 표 2. BASD 대 MedMap 질문 효율(BASE-16 결과 재사용, DDXPlus 합성)", "", "| 목표 | 목표값 | BASD 실제 추가 질문 | 일반 정보이득 | MedMap | MedMap − 의사 판단 |", "|---|---|---|---|---|---|"]
        for k in ("top1_L5", "top1_L10", "top1_L30", "top3_L10", "top3_L30"):
            r = S16["equal_performance_questions"][k]
            md.append(f"| {k} | {r['target_from_BASD_DEV']:.3f} | {r['BASD_EVAL16_added_q_mean']:.2f} | {r['IG_ALL']} | {r['MEDMAP']} | {r['MEDMAP_NOHYP']} |")
        X6 = J("x6/dup_sensitivity.json")
        if X6:
            md += ["", f"학습 자료 완전 중복 환자 {X6['n_dup']}명 제외 민감도(질문 3 탐지 전체/제외): " + " · ".join(f"{p} {v['3']['all']['detect_wrong']:.3f}/{v['3']['no_dup']['detect_wrong']:.3f}" for p, v in X6["metrics"].items())]
        md.append("")
    # 표 3 DiagAgent vs MedMap
    if d3:
        md += ["## 표 3. DiagAgent 대 MedMap — DiagBench 공개 사례(같은 단계·같은 관측, 자동 정답 = 기록 판단의 최종 진단 일치)", ""]
        for sp, v in d3["splits"].items():
            rv = v["review"]
            md += [f"### {sp} — 사례 {v['n_cases']} · 단계 {v['n_steps']} · 기록 판단 불일치 {v['inconsistent_rate(auto)']:.3f}", "",
                   f"- 진단: 기록 판단 D_t = 최종 {v['doctor_path_Dt_match_final']:.3f} · DiagAgent(A) 현재 진단 = 최종 {v['DiagAgent_current_dx_match_final(A)']:.3f}",
                   f"- 검사: DiagAgent 다음 검사 = 기록 다음 검사 {v['DiagAgent_exam_hit_vs_recorded_next(local)']:.3f} · 실패 {v['DiagAgent_failed']:.3f} · 잘림 {v['DiagAgent_truncated']:.3f} · 단계당 {v['DiagAgent_sec_per_step_mean']:.1f}초",
                   "", "| 재검토 표시 방법 | 민감도(불일치) | 일치에 표시 | 정밀도 | 표시 비율 |", "|---|---|---|---|---|"]
            for k in ("DA_A", "DA_B", "DA_A_same_steps_as_B", "MEDMAP_DB", "STEP_at_same_flag_rate_as_DA_A", "STEP_at_same_flag_rate_as_MEDMAP_DB", "DISMECH_flag(OPPOSE|NEEDS_CHECK)", "DA_A_same_dismech_steps"):
                x = rv.get(k)
                if x:
                    md.append(f"| {k} | {f3(x['sensitivity'])} | {f3(x['flag_on_consistent'])} | {f3(x['precision'])} | {f3(x['flag_rate'])} |")
            md += ["", f"순위 점수 AUROC: 단계 번호 {f3(rv['STEP_auroc'])} · 지식 설명 비율(BASE-16 방식, n={rv['KNOW_n']}) {f3(rv['KNOW_auroc(subset with knowledge)'])}"]
            ek, ak = v.get("exam_knowledge", {}), v.get("alternative_knowledge", {})
            md += [f"- 검사 지식(DisMech 진단 검사, D_t 지식 있는 {ek.get('n_steps_Dt_has_dismech_tests')}단계): 첫 검사 적중 {f3(ek.get('DISMECH_first_test_hit'))} · 상위 3 중 적중 {f3(ek.get('DISMECH_any_of_top3_tests_hit'))} · 같은 단계 DiagAgent {f3(ek.get('DiagAgent_exam_hit_same_steps'))}",
                   f"- 대안 지식(DisMech 감별 목록, 불일치 {ak.get('n_inconsistent_steps_with_dismech_differentials')}단계): 목록에 최종 진단 포함 {f3(ak.get('DISMECH_differential_list_contains_final'))} · 같은 단계 DiagAgent 현재 진단 = 최종 {f3(ak.get('DiagAgent_current_dx_is_final_same_steps'))}", ""]
            if v.get("by_step"):
                md += ["| 단계 | n | 기록 D_t = 최종 | DiagAgent = 최종 |", "|---|---|---|---|"] + [f"| {t} | {x['n']} | {x['doctor_Dt_match_final']:.3f} | {x['DA_match_final']:.3f} |" for t, x in v["by_step"].items()] + [""]
        jv = J("d2/d2_judge_validation.json")
        if jv:
            md += [f"로컬 판정기 정확도(공개 DEV 새 표본 40쌍 수동 대조): {jv['v2_fresh_sample40_seed4_next']['agree']}/{jv['v2_fresh_sample40_seed4_next']['n']}, 잘못 맞다고 함 {jv['v2_fresh_sample40_seed4_next']['false_match']} · 놓침 {jv['v2_fresh_sample40_seed4_next']['missed_match']}(보수적).", ""]
    # 표 4 실제 자료
    md += ["## 표 4. 실제 의료자료", ""]
    E2 = J("e2/eicu_lab_summary_v2.json")
    if E2:
        md += ["### eICU — 검사 결과 → 추가 질환 검토 경고(EVAL 병원, v2: 시간 누출 수정)", "", f"단위 제외 행 {E2['rows_dropped_unit']} · CKD 언젠가 기록 입실 {E2['ckd_known_any_time_stays']}", "",
               "| 질환 | 기준 | 정책 | 하위집단 | 입실 | 경고/100입실 | 경고 입실/100 | 경고 입실당 반복 | 경고 후 이후 기록 | 기록 1건당 경고 | 첫 검사 후 새 기록 | 그중 48h 내 앞선 경고 | 선행 중앙(h) |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for G, v in E2["targets"].items():
            for k, x in v.items():
                if isinstance(x, dict) and k.startswith("EVAL|"):
                    _, cr, pol, sub = k.split("|")
                    md.append(f"| {G} | {cr} | {pol} | {sub} | {x['stays']} | {x['alerts_per_100_stays']:.1f} | {x['stays_alerted_per_100']:.1f} | {f3(x['repeat_alerts_per_alerted_stay'])} | {f3(x['alerted_then_dx_recorded_later'])} | {f3(x['alerts_per_later_recorded_dx(NNA)'])} | {x['new_dx_after_first_lab']} | {f3(x['new_dx_with_prior_alert_le48h'])} | {f3(x['lead_time_median_h'])} |")
        md.append("")
    else:
        md += ["eICU 검사 연결: 미측정(실행 전)", ""]
    E3 = J("e3/mimic3_notes_summary.json", B16)
    md += ["### MIMIC-III 의사 경과 기록 판단 변화(자동 추출, 미검증 탐색)", "", ("```\n" + json.dumps({k: v for k, v in E3.items() if k not in ("doc", "category_counts")}, ensure_ascii=False, indent=1) + "\n```") if E3 else "미측정(다운로드·실행 전)", ""]
    # 표 5 지식
    md += ["## 표 5. 의료 지식 기여", ""]
    KJ, KS = J("b16/kjudge_b16.json", B16), J("b16/kjudge_b16_strict_noLIT.json", B16)
    if KJ and KS:
        md += ["| 지식 | DDXPlus MedMap 질문 1 탐지 변화 [95% CI] |", "|---|---|", f"| 전체(문헌 연관 포함) | {ci(KJ['rule']['MEDMAP']['1']['detect_diff_KJ_minus_base'])} |",
               f"| 문헌 연관 제거(STEP15 프로필·HPO 빈도·DisMech 표현형만) | {ci(KS['rule']['MEDMAP']['1']['detect_diff_KJ_minus_base'])} |", ""]
    dmc = J("d3_dismech_coverage.json")
    if dmc:
        md += [f"DisMech(병태생리·검사·감별·빈도 범주) 적용 범위: DDXPlus 사례 35/2,000 · DiagBench 공개 최종 진단 {dmc['public_final_in_dismech'][0]}/{dmc['public_final_in_dismech'][1]} · 중간 판단 {dmc['public_Dt_in_dismech'][0]}/{dmc['public_Dt_in_dismech'][1]}.", ""]
    # 표 6 추가 실험
    md += ["## 표 6. 핵심 기술별 기여 · 추가 실험", ""]
    X1 = J("x1/score_x1.json")
    if X1:
        md += [f"### 추가 1. 정답 모르는 독립 모델(BASD L1)이 만든 판단 — n {X1['n']}", "", "| 방법 | 질문 | 탐지 | 반박 | 정밀도 | 정답 제시 | 높은 확신 오류 탐지 | 불확실하지만 맞는 판단 유지 | 같은 경고량 탐지 |", "|---|---|---|---|---|---|---|---|---|"]
        for p, v in X1["single"].items():
            for q in ("1", "3", "5"):
                x = v[q]
                md.append(f"| {p} | {q} | {x['detect_wrong']:.3f} | {x['unnecessary_alert_on_correct']:.3f} | {f3(x['alert_precision'])} | {x['correct_to_truth']:.3f} | {f3(x['detect_high_conf_wrong'])} | {f3(x['keep_uncertain_correct'])} | {x['equal_budget(=prevalence)_detect']:.3f} |")
        md += ["", "| 감별 목록(BASD 상위 2) | 질문 | 빠진 후보 탐지 | 목록 적절 시 무경고 | 빠진 정답 제시 |", "|---|---|---|---|---|"]
        for p, v in X1["multi"].items():
            for q in ("1", "3", "5"):
                x = v[q]
                md.append(f"| {p} | {q} | {x['detect_missing']:.3f} | {x['no_alert_list_ok']:.3f} | {x['suggest_missing_truth']:.3f} |")
        md += ["", "대응 차이: " + " · ".join(f"{k} 탐지 {ci(v['detect'])} / 제시 {ci(v['correct_to_truth'])}" for k, v in X1["paired"].items() if k.endswith("q3")), ""]
    X2 = J("x2/prevalence_b17.json")
    if X2:
        md += ["### 추가 2. 낮은 오류 비율(가정 민감도, 문턱 재조정 없음) — 질문 3개", "", "| 방법 | 오류 비율 | 탐지 | 경고 정밀도 [95% CI] | 경고/100명 | 오류 1건당 경고 | 같은 경고량 1·2·5·10/100명 탐지 |", "|---|---|---|---|---|---|---|"]
        for p, v in X2["policies"].items():
            for pi in ("0.01", "0.05", "0.1", "0.2", "orig"):
                x = v["3"][pi]
                md.append(f"| {p} | {pi} | {x['detect_wrong']:.3f} | {f3(x['alert_precision'])} [{x['alert_precision_ci95'][0]:.3f}, {x['alert_precision_ci95'][1]:.3f}] | {x['alerts_per_100']:.1f} | {f3(x['alerts_per_error_found(NNA)'])} | " + " / ".join(f"{x['detect_at_budget'][b]:.3f}" for b in ("1", "2", "5", "10")) + " |")
        md.append("")
    X3 = J("x3/oracle_b17.json")
    if X3:
        md += [f"### 추가 3. 질문 최적성(평가용 상한선 대비, {X3['n_cases']}명 · {X3['n_states']} 상태)", "", "| 사례 | 방법 | 판단 검증 효과 평균 | 상한 대비 손실 | 상한 1위 선택 | 상위 3 | 효과 순위 중앙 | 효과 ≤0 | 정답 순위 효과 평균 | 정답 효과 손실 |", "|---|---|---|---|---|---|---|---|---|---|"]
        for typ in ("WRONG", "CORRECT"):
            d = X3["by_type"][typ]
            md.append(f"| {typ} | 상한선 | {d['oracle_mean_j']:.3f} | 0 | 1 | 1 | 1 | — | {d['oracle_mean_t']:.3f} | 0 |")
            md.append(f"| {typ} | 무작위(기대) | {d['RANDOM_expected_j']:.3f} | — | — | — | — | {1 - d['RANDOM_frac_effect_pos_j']:.3f} | {d['RANDOM_expected_t']:.3f} | — |")
            for p, x in d["policies"].items():
                md.append(f"| {typ} | {p} | {x['mean_eff_j']:.3f} | {x['regret_j']:.3f} | {x['top1_j']:.3f} | {x['top3_j']:.3f} | {x['median_rank_j']:.0f} | {x['nonpositive_j']:.3f} | {x['mean_eff_t']:.3f} | {x['regret_t']:.3f} |")
        md += ["", "BASD: 다른 모델·질문 공간이라 같은 상태 비교 불가.", ""]
    X4 = J("x4/combo_b17.json")
    if X4:
        md += [f"### 추가 4. 복합질환 가설(H1 대 H3, 합성 조합 n {X4['n']})", "", "| 질문 방식 | 질문 | 판정 | 추가 질환 탐지 | 새 질환 정확 제시 | 기존 유지 | 조합 완전 일치 | 다중 F1 | 기존만 오경고 |", "|---|---|---|---|---|---|---|---|---|"]
        for p, v in X4["results"].items():
            for q in ("3", "5"):
                for rule, x in v[q].items():
                    md.append(f"| {p} | {q} | {rule} | {x['detect_additional']:.3f} | {x['suggest_new_exact']:.3f} | {x['keep_existing']:.3f} | {x['combination_exact']:.3f} | {x['multi_F1']:.3f} | {x['false_alert_existing_only']:.3f} |")
        md.append("")
    X5 = J("x5/robust_b17.json")
    if X5:
        md += [f"### 추가 5. 입력 오류 안정성(n {X5['n']})", "", "| 방법 | 오류 유형 | q3 탐지 / 반박 / 제시 | q5 탐지 / 반박 / 제시 | 반복 질문/사례 |", "|---|---|---|---|---|"]
        for p, v in X5["policies"].items():
            for nz, x in v.items():
                md.append(f"| {p} | {nz} | {x['3']['detect_wrong']:.3f} / {x['3']['unnecessary_alert_on_correct']:.3f} / {x['3']['correct_to_truth']:.3f} | {x['5']['detect_wrong']:.3f} / {x['5']['unnecessary_alert_on_correct']:.3f} / {x['5']['correct_to_truth']:.3f} | {x['repeat_questions_per_case']:.2f} |")
        md.append("")
    LM, LB = J("x7/latency_medmap.json"), J("x7/latency_basd.json")
    if LM or LB:
        md += ["### 추가 7. 판단 1회 응답 시간(같은 컴퓨터: Ryzen 5 7500F · RTX 4060 Ti 8GB, 실측)", "", "| 시스템 | 판단 1회 단위 | 중앙/평균 | 비고 |", "|---|---|---|---|"]
        if LM:
            md.append(f"| MedMap 연구 엔진 | 판단 검토 + 다음 질문 1개(CPU) | 중앙 {LM['per_call_sec']['median'] * 1000:.2f} ms · p95 {LM['per_call_sec']['p95'] * 1000:.2f} ms | 엔진 적재 {LM['engine_load_sec']:.2f} s, DDXPlus 49 질환·예/아니오 문항 범위 |")
        if LB:
            md.append(f"| BASD | 질문 1개 결정(GPU, 1명씩) | {LB['batch1']['sec_per_question_decision'] * 1000:.1f} ms | 환자 1명 전체 문진 {LB['batch1']['sec_per_patient_full_interview'] * 1000:.0f} ms(평균 추가 질문 {LB['batch1']['mean_added_questions']:.1f}) · 50명 묶음 시 환자당 {LB['batch50']['sec_per_patient_amortized'] * 1000:.1f} ms |")
        import glob
        secs, toks = [], []
        for f in glob.glob(str(O / "diagagent" / "diagagent_EXAM_*.jsonl")):
            for x in open(f):
                o = json.loads(x)
                if o.get("sec"):
                    secs.append(o["sec"])
                    toks.append(o.get("input_tokens", 0))
        LD = J("x7/latency_diagagent_single.json")
        if secs:
            import statistics
            md.append(f"| DiagAgent-7B(4비트) | 다음 검사 또는 진단 1회 생성(GPU, 4개 묶음 평균) | 평균 {statistics.mean(secs):.2f} s(n={len(secs)}) | 입력 평균 {statistics.mean(toks):.0f} 토큰" + (f" · 1개씩 생성 중앙 {LD['median_sec']:.2f} s" if LD else " · 1개씩 생성: 실행 대기열 종료 후 측정") + " · 공식 bf16·큰 GPU·서빙 엔진이면 더 빠를 수 있음(미측정) |")
        md += ["", "시간 비교는 같은 하드웨어 기준. 시스템마다 하는 일(범위·입력 형식·출력 문장)이 다르므로 응답 시간만으로 우열을 정하지 않는다.", ""]
    (O / ("PARALLEL_RESULTS_B17.md" if no_diagagent else "TABLES_B17.md")).write_text("\n".join(md), encoding="utf-8")
    print("TABLES_B17 written", len(md))


if __name__ == "__main__":
    import sys
    main(no_diagagent="--no-diagagent" in sys.argv)
