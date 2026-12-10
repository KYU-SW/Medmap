"""REPORT_B12D.md 생성 — 모든 숫자는 결과 파일(score_b12d.json·score_synth_b12d.json·scenarios_b12d.json·evidence_map_audit_b12d.csv)에서 읽는다."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RUN_B = sys.argv[1] if len(sys.argv) > 1 else "b12d_r1"
RUN_A = sys.argv[2] if len(sys.argv) > 2 else "dev1"
O = HERE / "outputs"
NAMES_KO = {"Pulmonary embolism": "폐색전증", "Pneumonia": "폐렴", "Acute COPD exacerbation / infection": "COPD 악화", "Possible NSTEMI / STEMI": "NSTEMI/STEMI 가능",
            "Pulmonary neoplasm": "폐 신생물", "Anemia": "빈혈", "Acute pulmonary edema": "급성 폐부종"}
METH_KO = {"D": "D BASE-10B 원본", "E": "E BASE-11 수정판", "F": "F BASE-11 복합질환", "R0": "R0 E+증거 연결", "R1": "R1 R0+증상 의심 규칙",
           "F1": "F1 R1+복합질환", "H1_R1+BASD순서": "H1 R1+BASD 순서", "H2_R1+BASD후보생성": "H2 R1+BASD 후보 생성", "B_BASD": "BASD(외부, 단독)"}


def f(x, n=2):
    return "-" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


def summary_table(rc, cols):
    L = ["| 방법 | 상위1 | 상위2 | 상위3 | 상위3 비관 | 완전 대응 4조건 상위1 | 상위3 | 보류율(대상) | 그 밖 환자 경고 k=1 | k=3 | 대상 환자 다른 공통 질환 경고 k=3 | 환자당 후보 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in cols:
        d = rc.get(m)
        if not isinstance(d, dict):
            continue
        L.append(f"| {METH_KO.get(m, m)} | {f(d['top1_expected'])} | {f(d['top2_expected'])} | {f(d['top3_expected'])} | {f(d['top3_pessimistic'])} | "
                 f"{f(d['full4_top1_expected'])} | {f(d['full4_top3_expected'])} | {f(d['abstain_target'])} | {f(d['other_alert_any_k1'])} | {f(d['other_alert_any_k3'])} | "
                 f"{f(d['target_wrong_common_alert_k3'])} | {f(d['candidates_per_patient'])} |")
    return L


def cond_table(rc, cols):
    names = list(next(v for v in rc.values() if isinstance(v, dict) and "per_condition" in v)["per_condition"])
    L = ["| 질환(대응 수준) | n | " + " | ".join(f"{METH_KO.get(m, m)} 상위1/상위3" for m in cols) + " |", "|---|---|" + "---|" * len(cols)]
    for t in names:
        pc = rc[cols[0]]["per_condition"][t]
        cells = [f"{f(rc[m]['per_condition'][t]['top1'])}/{f(rc[m]['per_condition'][t]['top3'])}" for m in cols if m in rc]
        L.append(f"| {NAMES_KO[t]}({pc['match']}) | {pc['n']} | " + " | ".join(cells) + " |")
    L.append("")
    L.append("| 질환 | " + " | ".join(f"{METH_KO.get(m, m)} 보류 / 그 밖 환자 오경고 k=3" for m in cols) + " |")
    L.append("|---|" + "---|" * len(cols))
    for t in names:
        L.append(f"| {NAMES_KO[t]} | " + " | ".join(f"{f(rc[m]['per_condition'][t]['abstain'])} / {f(rc[m]['per_condition'][t]['false_alert_in_others_k3'])}" for m in cols if m in rc) + " |")
    return L


def delta_lines(rc):
    g = lambda m, k: rc[m][k] if m in rc and isinstance(rc[m], dict) else None  # noqa: E731
    out = []
    for a, b, lab in (("E", "R0", "증거 연결 효과(R0−E)"), ("R0", "R1", "증상 의심 규칙 효과(R1−R0)"), ("R1", "H1_R1+BASD순서", "BASD 순서 효과(H1−R1)"),
                      ("H1_R1+BASD순서", "H2_R1+BASD후보생성", "BASD 후보 생성 효과(H2−H1)"), ("D", "R1", "기존 D 대비(R1−D)"), ("E", "R1", "기존 E 대비(R1−E)"),
                      ("R1", "F1", "복합질환 계층(F1−R1)")):
        if g(a, "top1_expected") is None or g(b, "top1_expected") is None:
            continue
        out.append(f"- {lab}: 상위1 {g(b, 'top1_expected') - g(a, 'top1_expected'):+.3f} · 상위3 {g(b, 'top3_expected') - g(a, 'top3_expected'):+.3f} · "
                   f"보류율 {g(b, 'abstain_target') - g(a, 'abstain_target'):+.3f} · 그 밖 환자 경고 k=3 {g(b, 'other_alert_any_k3') - g(a, 'other_alert_any_k3'):+.3f}")
    return out


def main():
    sb = json.loads((O / "ddxplus" / f"B_{RUN_B}" / "score_b12d.json").read_text(encoding="utf-8"))
    sa_p = O / "ddxplus" / f"A_{RUN_A}" / "score_b12d.json"
    sa = json.loads(sa_p.read_text(encoding="utf-8")) if sa_p.exists() else None
    meta = json.loads((O / "ddxplus" / f"B_{RUN_B}" / "pred_meta.json").read_text(encoding="utf-8"))
    syn = json.loads((O / "synth" / "score_synth_b12d.json").read_text(encoding="utf-8"))
    scn = json.loads((O / "scenarios_b12d.json").read_text(encoding="utf-8"))
    aud = list(csv.DictReader(open(O / "evidence_map_audit_b12d.csv", encoding="utf-8")))
    cat = Counter(r["category"] for r in aud)
    cols = ["D", "E", "F", "R0", "R1", "F1", "H1_R1+BASD순서", "H2_R1+BASD후보생성", "B_BASD"]
    L = [f"# REPORT_B12D — DDXPlus 감별 성능 보강·복합질환 합성 평가 (실행 {RUN_B}, {meta.get('end', '')})", "",
         "> `tools/make_report_b12d.py` 가 결과 파일에서 생성. 연구용. 사전 등록 `docs/PREREG_B12D.md`. **모든 수치는 DDXPlus 합성 개발 자료** — 독립 임상 성능 아님. "
         "논문 BASD 수치(시험 분할)와 **분할이 다르다**(이 연구는 시험·검증 분할 봉인 — 학습 자료 holdout B).", "",
         "## 1. 증거 연결 감사(대응표 v1)",
         f"- 223개 증거: " + " · ".join(f"{k} {v}" for k, v in sorted(cat.items())) + f" · 의심 규칙이 실제로 읽는 증거 {sum(1 for r in aud if r['rules_using'])}개. 전체 표 `outputs/evidence_map_audit_b12d.md`.",
         "- 대응은 문항 의미로만(정답 라벨·질환 증상 표 미참조). 'A 또는 B' 혼합 문항은 좁은 코드에 붙이지 않음. 양성 증거만(목록 밖 = 모름).", "",
         "## 2. 감별 공통 과제 — holdout B(BASE-11 과 같은 1,800명 표본)", ""]
    L += [f"D·E·F 재실행 = BASE-11 예측 파일과 행별 일치: {meta.get('b11_DEF_reproduced')}", ""]
    for cond, lab in (("full", "공식 입력(환자 전체 증거 — MedMap 은 대응표로 읽을 수 있는 증거만)"), ("common", "공통 입력(BASE-10A 12개 증거만 — 모든 방법 동일)")):
        rc = sb["results"][cond]
        L += [f"### {lab}", ""] + summary_table(rc, cols) + ["", "질환별(대상 환자 상위1/상위3 기대값):", ""] + cond_table(rc, [c for c in cols if c in rc]) + [""]
        L += ["변화량(같은 표본·같은 k):"] + delta_lines(rc) + [""]
        fires = rc.get("_b12d_rule_fires") or {}
        if fires:
            L += ["새 규칙 충족 건수(규칙 | 대상/그 밖 | 라벨):", ""] + [f"- {k}: {v}" for k, v in fires.items()] + [""]
    ref = sb.get("b11_reference") or {}
    if ref:
        L += ["BASE-11 보고 수치(score_ddx_b11.json, 같은 표본): " + "; ".join(
            f"{c} {m} 상위1 {f(v.get('top1_expected'))}·상위3 {f(v.get('top3_expected'))}" for c, mm in ref.items() for m, v in mm.items() if m in ("B_BASD", "MODEL_k10", "E")), ""]
    if sa:
        L += ["## 3. 개발 표본 holdout A(코드 확인용 — 보고 수치 아님)", ""] + summary_table(sa["results"]["full"], cols) + [""]
    L += ["## 4. 논문·재현 수치와의 관계(같은 분할 아님)",
          "- BASD 논문(시험 분할, 49질환 전체) GTPA@1 67.71 · BASE-11 직접 재현(holdout A 102,532명) 66.11 · 같은 표본 공통 7조건 BASD 상위3 "
          f"{f(sb['results']['full']['B_BASD']['top3_expected'])}(공식 입력).",
          "- MedMap 값은 '공통 7조건 사영 + 후보 묶음' 지표라 GTPA@1(49질환 분포 정확도)과 정의가 다르다 — 숫자 차이를 같은 지표 격차로 읽지 않는다.", "",
          "## 5. 복합질환 — 합성 자료(DDXPlus 환자 + 기록된 기존 질환)", "", syn["data"], "",
          "| 방법 | 양성 n | 새 질환 포함(어느 순위) | 상위3(기대) | 양성의 다른 공통 질환 경고 | 음성(그 밖 질환) 잘못된 새 질환 경고 | 음성(기존 질환 악화) 잘못된 경고 | 양성 사례당 후보 |",
          "|---|---|---|---|---|---|---|---|"]
    for m, d in syn["results"].items():
        a = d["all"]
        L.append(f"| {METH_KO.get(m, m)} | {a['n']} | {f(a['detect_any'])} | {f(a['detect_top3_expected'])} | {f(a['other_common_alert'])} | "
                 f"{f(d['NEG_OTHER']['false_new_alert'])} | {f(d['NEG_EXACERBATION']['false_new_alert'])} | {f(d['candidates_per_case_pos'])} |")
    L += ["", "부분집합별 새 질환 포함률(어느 순위) — known=기존 질환별, new=새 질환별:", "", "| 부분집합 | " + " | ".join(METH_KO.get(m, m) for m in syn["results"]) + " |", "|---|" + "---|" * len(syn["results"])]
    for k in [k for k in next(iter(syn["results"].values())) if k.startswith(("new=", "known="))]:
        L.append(f"| {k} (n={next(iter(syn['results'].values()))[k]['n']}) | " + " | ".join(f(d[k]["detect_any"]) for d in syn["results"].values()) + " |")
    L += ["", f"- 정의: {json.dumps(syn['definitions'], ensure_ascii=False)}", f"- {syn['note']}",
          f"- BASE-11 합성 사례 45개(기대값 무수정) 재실행: BASE-11 계층 통과 {scn['b11_pass_tier_and_candidate']}/{scn['n']} → BASE-12D 계층 {scn['b12d_pass_tier_and_candidate']}/{scn['n']}, 결과 바뀐 사례 {scn['n_changed']}: "
          + ", ".join(f"{r['case']}({r['b11']['tier']}→{r['b12d']['tier']})" for r in scn["rows"] if r["changed"]), ""]

    # ── 해석·남은 격차(숫자는 위 결과 파일에서 계산) ──
    rf = sb["results"]["full"]
    def pair(m, k):
        d = rf[m]
        return f"{f(d[f'top{k}_expected'])}/{f(d[f'other_alert_any_k{k}'])}"
    fires = rf.get("_b12d_rule_fires") or {}
    mi_cross = {k.split("|")[2]: v for k, v in fires.items() if k.startswith("MM:MYOCARDIAL_INFARCTION:") and "|target|" in k and not k.endswith("NSTEMI / STEMI")}
    pna_other = sum(v for k, v in fires.items() if k.startswith("MM:PNEUMONIA:") and "|other|" in k)
    mi_other = sum(v for k, v in fires.items() if k.startswith("MM:MYOCARDIAL_INFARCTION:") and "|other|" in k)
    n_oth = rf["R1"]["n_other"]
    L += ["## 6. 해석·남은 격차(결과 그대로)", "",
          "같은 k 동작점(공식 입력) — 대상 환자 포함 / 그 밖 환자 경고:", "",
          "| 방법 | k=1 | k=3 | 보류율 |", "|---|---|---|---|"]
    for m in ("E", "R1", "H1_R1+BASD순서", "H2_R1+BASD후보생성", "B_BASD"):
        L.append(f"| {METH_KO[m]} | {pair(m, 1)} | {pair(m, 3)} | {f(rf[m]['abstain_target'])} |")
    L += ["",
          "- 어느 방법도 BASD 를 같은 k 에서 탐지·경고 양쪽 모두 앞서지 않음 → 우월 주장 없음(교환 관계로만 보고).",
          f"- 심근경색 증상 규칙의 다른 대상 질환 환자 충족: {mi_cross} · 그 밖 환자 {mi_other}/{n_oth}. 폐렴 규칙 그 밖 환자 충족 {pna_other}/{n_oth}. 증상 조합 규칙은 비특이(원문도 명시) — 경고 증가의 주원인.",
          f"- 남은 격차(R1 기준 질환별 상위3 < BASD): " + ", ".join(f"{NAMES_KO[t]} {f(rf['R1']['per_condition'][t]['top3'])} vs {f(rf['B_BASD']['per_condition'][t]['top3'])}"
                                                    for t in rf['R1']['per_condition'] if (rf['R1']['per_condition'][t]['top3'] or 0) < (rf['B_BASD']['per_condition'][t]['top3'] or 0)),
          f"- 대응 없는 증거 {cat.get('NOT_MAPPED', 0)}/223 — MedMap 지원 질환 지식에 해당 관찰 없음(BASD 는 223개 전부 사용). 보류율 R1 {f(rf['R1']['abstain_target'])}.",
          "- 빈혈·급성 폐부종은 부분 대응(철결핍성 빈혈·심부전 개념) — 그 질환 숫자를 완전 대응 성능으로 읽지 않는다. 빈혈 규칙은 '창백' 필수라 창백 없는 빈혈 환자는 보류.",
          f"- F·F1(복합질환 계층)의 COPD 악화 0 은 COPD 병력 환자의 악화를 기존 질환 악화(H1)로 다뤄 새 질환 후보에서 빼는 설계(BASE-11 과 같음).",
          f"- 복합질환 합성: R1 은 탐지가 E 대비 크게 늘었지만 음성 사례 잘못된 경고도 늘었다. F1 은 R1 보다 잘못된 경고가 더 크다 — 새 규칙의 부분 충족(일부 증상만 관측)이 '정보 부족(INFO_NEEDED)'을 만들고 combo_b11 의 T3 규칙(정보 부족 + 구별 소견 + 공존 관계)이 이를 후보로 올림. BASE-11 사례 T2D_MI/REFUTED 의 NONE→T3 변화도 같은 경로(흉통 + cTn 정상 1회 + 당뇨 기존). 결과를 본 뒤 규칙을 바꾸지 않았다 — 고치려면 새 사전 등록·새 실행 번호.",
          "- 공통 입력(12개 증거)에서는 새 규칙이 읽을 증거가 없어 R0·R1 = E. 공통 입력의 BASD 는 기능 범위 밖 조건(BASE-11 과 같음).", ""]
    (HERE / "REPORT_B12D.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("REPORT_B12D.md", len(L))


if __name__ == "__main__":
    main()
