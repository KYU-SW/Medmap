"""BASE-11 성능표 생성(결과 파일 → outputs/tables_b11.md). 숫자는 결과 파일에서만."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
NM = {"A": "A 자체 단순 지침 기준", "C": "C BASE-10A", "D": "D BASE-10B(원본)", "E": "E BASE-10B+공통 결함 수정", "F": "F 복합질환 MedMap",
      "F-scope": "F − 설명 범위·공유 분석", "F-contra": "F − 경과 모순", "F-temporal": "F − 시간 변화", "F-refute": "F − 반박 근거", "F-relation": "F − 공존·위험 관계"}


def f(x, d=2):
    return "-" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def ci(c):
    return "" if not c else f" [{c[0]:.2f}, {c[1]:.2f}]"


def main(run, ddx_run):
    L = [f"# BASE-11 성능표(결과 파일에서 생성 — RUN {run})", ""]
    sc = json.loads((HERE / "outputs" / "mimic" / run / "score_b11.json").read_text(encoding="utf-8"))
    L += [f"- 자료: {sc['data_status']} · 참조: {sc['reference']} · 동결 해시 {sc['freeze'][:16]}", ""]
    for tn, title in (("T24", "판단 시점 = 입원 24시간(주)"), ("TD", "판단 시점 = 퇴원(보조 — 조기 발견 주장 안 함)")):
        r = sc["results"][tn]
        x0 = r["F"]
        L += [f"## 과제 1 — 기존 질환 보유 환자의 새 질환 후보 탐지 · {title}", "",
              f"대상 입원 {x0['n_admissions']}(전체 {r['applicability']['admissions_total']} 중 기존 프로필 질환 보유) · 환자 {x0['n_patients']} · 새 질환(입원·질환 쌍) {x0['n_new_disease_pairs']}", "",
              "| 방법 | 새 질환 포함률[CI] | 누락률 | 상위1 기대 | 상위3 기대 | 참조 음성 경고율[CI] | 후보 정밀도 | 입원당 후보 | 같은 k=1 탐지 | 같은 k=2 탐지 | 입원당 구별 정보 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for m in NM:
            x = r[m]
            L.append(f"| {NM[m]} | {f(x['new_disease_inclusion'])}{ci(x['ci95_inclusion'])} | {f(x['miss_rate'])} | {f(x['top1']['expected'])} | {f(x['top3']['expected'])} | "
                     f"{f(x['ref_negative_alert_rate'], 3)}{ci(x['ci95_alert'])} | {f(x['candidate_precision'])} | {f(x['candidates_per_admission'])} | "
                     f"{f(x['same_k_detection']['k1'])} | {f(x['same_k_detection']['k2'])} | {f(x['info_items_per_admission'])} |")
        # 동작점 비교
        pts = {m: (r[m]["new_disease_inclusion"], r[m]["ref_negative_alert_rate"], r[m]["candidates_per_admission"]) for m in ("A", "C", "D", "E", "F")}
        L += ["", "동작점(이산 — 곡선 없음): " + " · ".join(f"{m}(탐지 {f(v[0])}, 경고 {f(v[1], 3)}, 후보 {f(v[2])})" for m, v in pts.items()), ""]
        fe = (pts["F"][0] - pts["E"][0], pts["F"][1] - pts["E"][1])
        de = (pts["E"][0] - pts["D"][0], pts["E"][1] - pts["D"][1])
        L += [f"- 공통 결함 수정 효과(D→E): 탐지 {de[0]:+.3f} · 경고 {de[1]:+.3f}", f"- 복합질환 효과(E→F): 탐지 {fe[0]:+.3f} · 경고 {fe[1]:+.3f}",
              f"- 비슷한 경고율 비교: E 경고 {f(pts['E'][1], 3)} ↔ F 경고 {f(pts['F'][1], 3)}(같지 않음 — 정확히 같은 동작점 없음) · 같은 후보 개수 k=1: E {f(r['E']['same_k_detection']['k1'])} · F {f(r['F']['same_k_detection']['k1'])} · D {f(r['D']['same_k_detection']['k1'])}", ""]
        L += ["제거 실험(F 대비 변화 — 탐지·경고·후보):", ""]
        for a in ("scope", "contra", "temporal", "refute", "relation"):
            x = r[f"F-{a}"]
            L.append(f"- {NM['F-' + a]}: 탐지 {x['new_disease_inclusion'] - x0['new_disease_inclusion']:+.3f} · 경고 {x['ref_negative_alert_rate'] - x0['ref_negative_alert_rate']:+.3f} · 후보 {x['candidates_per_admission'] - x0['candidates_per_admission']:+.2f}")
        L.append("")
    s = json.loads((HERE / "outputs" / "scenarios_b11.json").read_text(encoding="utf-8"))
    L += [f"## 복합질환 검증 사례(합성 — 기대값 실행 전 손 계산): {s['n_pass']}/{s['n']} 통과", "",
          "| 사례 | 기대 | F 결과 | 새 질환이 후보인가(F·E·D) | F 후보 | 구별 정보(판단 변화) |", "|---|---|---|---|---|---|"]
    for x in s["rows"]:
        L.append(f"| {x['case']} | {'/'.join(x['expected'])} | {x['observed_tier']}{'' if x['ok'] else ' ✗'} | {'O' if x['observed_tier'] in ('T1', 'T2', 'T3') else 'X'}·{'O' if x['new_in_E'] else 'X'}·{'O' if x['new_in_D'] else 'X'} | "
                 f"{', '.join(c.replace('MM:', '') for c in x['F_candidates']) or '-'} | {x['n_info']}({x['info_changes']}) |")
    if ddx_run and (HERE / "outputs" / "ddxplus" / ddx_run / "score_ddx_b11.json").exists():
        d = json.loads((HERE / "outputs" / "ddxplus" / ddx_run / "score_ddx_b11.json").read_text(encoding="utf-8"))
        L += ["", "## 과제 2 — 감별진단 공통 과제(DDXPlus holdout B, 합성 개발 자료)", "", d["note"], ""]
        for cond, title in (("full", "공식 입력(환자 전체 증거)"), ("common", "공통 입력(MedMap 대응 증거만 — 모든 방법 동일)")):
            L += [f"### {title}", "", "| 방법 | 대상 n | 그 밖 n | 상위1 | 상위2 | 상위3 | 상위3 비관 | 그 밖 환자 경고 k=1 | k=3 | 대상 환자 다른 공통 질환 경고 k=3 | 보류율(대상) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
            for m, x in d["results"][cond].items():
                if isinstance(x, str):
                    L.append(f"| {m} | {x} |")
                    continue
                L.append(f"| {m} | {x['n_target']} | {x['n_other']} | {f(x['top1_expected'])} | {f(x['top2_expected'])} | {f(x['top3_expected'])} | {f(x['top3_pessimistic'])} | "
                         f"{f(x['other_alert_any_k1'])} | {f(x['other_alert_any_k3'])} | {f(x['target_wrong_common_alert_k3'])} | {f(x['abstain_target'])} |")
            L.append("")
    (HERE / "outputs" / "tables_b11.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:60]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--ddx-run", default=None)
    a = ap.parse_args()
    main(a.run, a.ddx_run)
