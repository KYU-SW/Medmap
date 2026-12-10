"""BASE-10B 성능표 생성(결과 파일 → outputs/mimic/RUN/tables_b10b.md + baseline_check_b10b.json). 숫자는 모두 결과 파일에서 계산 — 손으로 쓰지 않는다."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
NAMES = {"FLAT": "A 수정 단순 지침 기준", "FLAT0": "(참고) 10A 단순 기준(결함 포함)", "M10A": "B MedMap BASE-10A", "M10B": "C MedMap BASE-10B",
         "M09": "(참고) MedMap BASE-09", "M08": "(참고) MedMap BASE-08"}
LABELS = {"MM:AKI": "AKI", "MM:CKD": "CKD", "MM:T2D": "제2형 당뇨병", "MM:IRON_DEFICIENCY": "철결핍", "MM:IRON_DEFICIENCY_ANEMIA": "철결핍성 빈혈",
          "MM:HEART_FAILURE": "심부전", "MM:MYOCARDIAL_INFARCTION": "급성 심근경색", "MM:PE": "폐색전증", "MM:PNEUMONIA": "폐렴", "MM:COPD": "COPD",
          "MM:COPD_EXACERBATION": "COPD 급성 악화", "MM:LUNG_CANCER": "폐암"}


def f(x, d=2):
    return "-" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def ci(c):
    return "" if not c else f" [{c[0]:.2f}, {c[1]:.2f}]"


def main(run):
    od = HERE / "outputs" / "mimic" / run
    sc = json.loads((od / "score_b10b.json").read_text(encoding="utf-8"))
    L = [f"# BASE-10B 성능표 (RUN {run})", "", f"- 자료 상태: {sc['data_status']}", f"- 참조: {sc['reference']}",
         f"- 동결 대조: 통과(파일 {sc['freeze']['n']}개, 해시 {sc['freeze']['digest'][:16]}) · 방법별 입력 해시 동일 {sc['input_sha256'][:16]}", ""]
    ct = sc["confirm_task"]
    L += ["## 1. 확정 진단 과제 — 종합(검사 기반 5질환, 질환·입원 쌍 미시 평균; 판단 보류 = 음성 전체 분모)", "",
          "| 방법 | 민감도[CI] | 특이도[CI] | 정밀도 | F1[CI] | 판단 보류율 | 적용 가능 비율 | 보류 제외 민감도 | 보류 제외 특이도 | 보류 제외 F1 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for m in [x for x in NAMES if x in ct]:
        p = ct[m]["per_disease"]["pooled_lab_evaluable"]
        a = p["applicable_subset"]
        L.append(f"| {NAMES[m]} | {f(p['sensitivity'])}{ci(p['ci95_sensitivity'])} | {f(p['specificity'])}{ci(p['ci95_specificity'])} | {f(p['precision'])} | "
                 f"{f(p['f1'])}{ci(p['ci95_f1'])} | {f(p['deferral_rate'])} | {f(p['applicable_rate'])} | {f(a['sensitivity'])} | {f(a['specificity'])} | {f(a['f1'])} |")
    L += ["", "12질환 미시 평균: " + " · ".join(f"{NAMES[m]} 민감도 {f(ct[m]['per_disease']['pooled_all_12']['sensitivity'])}·특이도 "
                                              f"{f(ct[m]['per_disease']['pooled_all_12']['specificity'])}·보류 {f(ct[m]['per_disease']['pooled_all_12']['deferral_rate'])}"
                                              for m in ("FLAT", "M10A", "M10B")), ""]
    L += ["## 2. 확정 진단 과제 — 질환별(A·B·C)", "", "| 질환 | 참조 양성 | 방법 | 민감도[CI] | 특이도[CI] | 정밀도 | F1 | 판단 보류율 | 적용 가능 비율 |", "|---|---|---|---|---|---|---|---|---|"]
    for c, lb in LABELS.items():
        for m in ("FLAT", "M10A", "M10B"):
            x = ct[m]["per_disease"][c]
            a = x["all_denominator_deferral_as_negative"]
            L.append(f"| {lb}{' (AKI 개발 노출)' if c == 'MM:AKI' else ''} | {x['reference_positive']} | {NAMES[m]} | {f(a['sensitivity'])}{ci(a['ci95_sensitivity'])} | "
                     f"{f(a['specificity'])}{ci(a['ci95_specificity'])} | {f(a['precision'])} | {f(a['f1'])} | {f(x['deferral_rate'])} | {f(x['applicable_rate'])} |")
    # 결함 E1 전후
    a0, a1 = ct["FLAT0"]["per_disease"]["MM:AKI"]["all_denominator_deferral_as_negative"], ct["FLAT"]["per_disease"]["MM:AKI"]["all_denominator_deferral_as_negative"]
    L += ["", f"결함 E1(과거 AKI 양성) 전후 — 단순 기준 AKI: 수정 전 TP {a0['tp']}·FP {a0['fp']}(민감도 {f(a0['sensitivity'])}·특이도 {f(a0['specificity'])}) → "
              f"수정 후 TP {a1['tp']}·FP {a1['fp']}(민감도 {f(a1['sensitivity'])}·특이도 {f(a1['specificity'])})", ""]
    st = sc["suspicion_task"]
    L += ["## 3. 의심 질환 탐지 과제(코드 기반 탐지 일치도 — 후보: 기준 충족 + 의심 근거 있음[C만])", "",
          "| 방법 | 후보 포함률 12질환[CI] | 후보 포함률 검사 5질환 | 상위1(기대·비관·낙관) | 상위3(기대·비관·낙관) | 중요 질환 누락률 | 잘못된 의심 경고율[CI] | 입원당 후보 수 | 입원당 추가 확인 권고 | 입원당 안전성 행동 | 의심 판단 보류율 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in ("FLAT", "M10A", "M10B"):
        s = st[m]
        L.append(f"| {NAMES[m]} | {f(s['candidate_inclusion_all12'])}{ci(s['ci95_candidate_inclusion_all12'])} | {f(s['candidate_inclusion_lab_evaluable'])} | "
                 f"{f(s['top1']['expected_random_ties'])}·{f(s['top1']['pessimistic'])}·{f(s['top1']['optimistic'])} | "
                 f"{f(s['top3']['expected_random_ties'])}·{f(s['top3']['pessimistic'])}·{f(s['top3']['optimistic'])} | {f(s['critical_miss_rate'])} | "
                 f"{f(s['false_alert_rate_all12'], 3)}{ci(s['ci95_false_alert_rate_all12'])} | {f(s['candidates_per_admission'])} | {f(s['actions_per_admission'])} | "
                 f"{f(s['safety_actions_per_admission'])} | {f(s['deferral_rate_suspicion'])} |")
    L += ["", f"상위 k 분모 = 참조 질환이 1개 이상인 입원 {st['M10B']['top1']['n_admissions_with_reference']}건. 임상적으로 적절한 의심·검사 권고인지(전문가 정답)는 평가 불가.", "",
          "| 질환 | 참조 양성 | A 후보 포함 | B 후보 포함 | C 후보 포함 | C 잘못된 경고율 | C 참조 양성의 의심 상태(근거·정보 부족·약함·평가 불가) |", "|---|---|---|---|---|---|---|"]
    for c, lb in LABELS.items():
        d = {m: st[m]["per_disease"][c] for m in ("FLAT", "M10A", "M10B")}
        sc_ = d["M10B"]["suspicion_state_counts_ref_pos"] or {}
        L.append(f"| {lb} | {d['M10B']['reference_positive']} | {f(d['FLAT']['candidate_inclusion'])} | {f(d['M10A']['candidate_inclusion'])} | {f(d['M10B']['candidate_inclusion'])} | "
                 f"{f(d['M10B']['false_alert_rate'], 3)} | {sc_.get('SUPPORTED', 0)}·{sc_.get('INFO_NEEDED', 0)}·{sc_.get('WEAK', 0)}·{sc_.get('NOT_ASSESSABLE', 0)} |")
    # 확정 판정 동일성(PREREG §6 ①)
    rows = {m: {r["hadm_id"]: r["pred"] for r in map(json.loads, (od / f"pred_{m}.jsonl").read_text(encoding="utf-8").splitlines())} for m in ("M10A", "M10B")}
    diff = [(h, c) for h in rows["M10A"] for c in LABELS if rows["M10A"][h][c] != rows["M10B"][h].get(c)]
    base = {"run": run, "confirm_identical_m10a_m10b": not diff, "n_pairs": len(rows["M10A"]) * len(LABELS), "n_diff": len(diff), "diff_examples": diff[:10]}
    L += ["", f"## 4. 확정 진단 판정 동일성(M10A ↔ M10B): {len(rows['M10A']) * len(LABELS)}쌍 중 다름 {len(diff)}", ""]
    fc = od / "fn_cause_b10b.json"
    if fc.exists():
        fn = json.loads(fc.read_text(encoding="utf-8"))
        adj = od / "manual_adjudication_b10b.json"            # 수동 판정 기록(있으면 MANUAL_REVIEW 를 판정 원인으로 바꿔 표 생성 — 판정 근거는 그 파일)
        if adj.exists():
            from collections import Counter
            A = {(x["hadm_id"], x["disease"]): x["cause"] for x in json.loads(adj.read_text(encoding="utf-8"))["rows"]}
            for r in fn["rows"]:
                if r["primary"] == "MANUAL_REVIEW" and (r["hadm_id"], r["disease"]) in A:
                    r["primary"] = A[(r["hadm_id"], r["disease"])]
            def tab(rs):
                cnt = Counter(r["primary"] for r in rs)
                return {k: {"n": cnt.get(k, 0), "pct": round(cnt.get(k, 0) / len(rs), 3) if rs else None, "label": fn["causes_ko"].get(k, "수동 판정 대기")}
                        for k in list(fn["causes_ko"]) + (["MANUAL_REVIEW"] if cnt.get("MANUAL_REVIEW") else [])}
            fn["by_cause_all"] = tab(fn["rows"])
            fn["by_cause_lab_evaluable"] = tab([r for r in fn["rows"] if r["disease"] in ("MM:AKI", "MM:CKD", "MM:T2D", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA")])
            fn["by_disease"] = {c: {"n": sum(r["disease"] == c for r in fn["rows"]), "causes": dict(Counter(r["primary"] for r in fn["rows"] if r["disease"] == c))} for c in LABELS}
            (od / "fn_cause_adjudicated_b10b.json").write_text(json.dumps({k: fn[k] for k in ("by_cause_all", "by_cause_lab_evaluable", "by_disease")}, ensure_ascii=False, indent=1),
                                                              encoding="utf-8")
        L += [f"## 5. 위음성 원인 분해(M10A, 참조 양성 중 기준 충족 아님 {fn['n_false_negative_pairs']}쌍 · 환자 {fn['n_patients_with_fn']}명)", "",
              "| 원인 | 12질환 수 | 비율 | 검사 기반 5질환 수 | 비율 |", "|---|---|---|---|---|"]
        for k, v in fn["by_cause_all"].items():
            w = fn["by_cause_lab_evaluable"].get(k, {"n": 0, "pct": 0})
            L.append(f"| {v['label']} | {v['n']} | {f(v['pct'])} | {w['n']} | {f(w['pct'])} |")
        L += ["", "| 질환 | 위음성 | 원인(주 원인별 수) |", "|---|---|---|"]
        for c, v in fn["by_disease"].items():
            if v["n"]:
                L.append(f"| {LABELS[c]} | {v['n']} | {', '.join(f'{fn['causes_ko'].get(k, k)} {n}' for k, n in sorted(v['causes'].items(), key=lambda z: -z[1]))} |")
        L += ["", "위음성 쌍의 BASE-10B 의심 상태: " + ", ".join(f"{k} {v}" for k, v in fn["m10b_suspicion_on_fn"].items()), ""]
    dd = od / "ddxplus_compare_b10b.json"
    if dd.exists():
        d = json.loads(dd.read_text(encoding="utf-8"))
        L += ["## 6. DDXPlus holdout(합성 — 개발 자료): D DDXPlus 모델 vs C BASE-10B", "",
              "| 조건 | n | D 상위1 | D 상위3 | D 다른 질환 환자 상위1 오인 | C 확정 기준 충족 | C 확정 다른 환자 충족 | C 의심 후보 포함 | C 상위1(기대·비관) | C 상위3(기대·비관) | C 잘못된 경고(대상 외 전체) | C 의심 상태(근거·부족·약함·불가) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for t, v in d["per_condition"].items():
            s = v["C_susp_state_target"]
            L.append(f"| {t}{' (부분 대응)' if v.get('partial_mapping') else ''} | {v['n_target']} | {f(v['D_ddxplus_recall_top1'])} | {f(v['D_ddxplus_recall_top3'])} | "
                     f"{f(v['D_ddxplus_false_top1_in_others'])} | {f(v['C_confirm_met_rate_target'])} | {f(v['C_confirm_met_rate_nontarget'])} | {f(v['C_susp_candidate_inclusion'])} | "
                     f"{f(v['C_susp_top1_expected'])}·{f(v['C_susp_top1_pessimistic'])} | {f(v['C_susp_top3_expected'])}·{f(v['C_susp_top3_pessimistic'])} | "
                     f"{f(v['C_susp_false_alert_nontarget'])} | {s['SUPPORTED']}·{s['INFO_NEEDED']}·{s['WEAK']}·{s['NOT_ASSESSABLE']} |")
        L += ["", f"환자당 후보 {f(d['candidates_per_patient'])} · 환자당 추가 확인 권고 {f(d['actions_per_patient'])}. D 는 학습 분포와 같은 합성 자료(개발 자료). 과제·입력 범위가 달라 우열 판정하지 않음.", ""]
    s5 = st["M10B"]["candidate_inclusion_lab_evaluable"] - st["M10A"]["candidate_inclusion_lab_evaluable"]
    base["suspicion_effect"] = {"delta_inclusion_lab5": s5, "false_alert_rate": st["M10B"]["false_alert_rate_all12"],
                                "insufficient": s5 < 0.05 or st["M10B"]["false_alert_rate_all12"] > 0.15, "rule": "PREREG_B10B §6"}
    L += [f"## 7. 의심 기능 효과 판단(PREREG §6): 검사 5질환 후보 포함률 변화 {s5:+.3f} · 잘못된 경고율 {st['M10B']['false_alert_rate_all12']:.3f} → "
          f"{'효과 부족' if base['suspicion_effect']['insufficient'] else '기준 충족'}", ""]
    (od / "tables_b10b.md").write_text("\n".join(L), encoding="utf-8")
    (od / "baseline_check_b10b.json").write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L[:40]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
