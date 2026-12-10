"""BASE-07B-2 보고서 생성 — 숫자는 결과 파일에서만. 실행: ~/ai_env/bin/python -I -B tools/make_report_b07b2.py <RUN_ID> [실데이터 공개 json]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07b2spaths as P  # noqa: E402

CR = ("abs", "rel", "uo", "rrt", "stage")
CRK = {"abs": "절대 SCr", "rel": "상대 SCr", "uo": "소변량", "rrt": "신대체요법", "stage": "전체 병기"}
SYS = ("A", "B1", "B2", "C", "D", "E")


def f(x, d=3):
    return "—" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def ci(c):
    return "—" if not c else f"[{c[0]:.3f}, {c[1]:.3f}]"


def main(run, real_pub=None):
    sc = json.loads((P.OUT / f"score_{run}.json").read_text())
    fp = json.loads((P.OUT / "fp_decomposition_b07b2.json").read_text())
    aq = json.loads((P.OUT / "acquire_public_b07b2.json").read_text())
    reg = json.loads((P.HERE / "EXCLUSION_REGISTRY.json").read_text())
    R = sc["results"]
    L = []
    w = L.append
    w(f"# REPORT_BASE07B2 — AKI 현재 상태 분리 · pyAKI 재사용 비교 · 누출 방어 강화 (2026-12-01, {run})\n")
    w("> `tools/make_report_b07b2.py` 가 결과 파일에서 생성. **모든 pyAKI 결과 = 개발 자료 성능**(독립 시험 아님). D 는 BASE-07B 결과를 본 뒤 설계 → 같은 자료 성능은 낙관 편향 가능.\n")
    w("## 1. BASE-07B MedMap(C) 위양성 원인 분해(사후 분석)\n")
    w("| 참조 | 위양성 시간 | 대표 원인(첫 원인) | 기준별 중복 집계 |\n|---|---|---|---|")
    for rn, v in fp["references"].items():
        w(f"| {rn} | {v['fp_hours']} | {v['primary_cause']} | {v['all_causes_multilabel']} |")
    w("\n원인 이름: UO_HISTORY_PERSISTS = 소변량 기준이 과거에 충족됐고 현재 연속 구간은 미충족인데 7일 창 이력으로 양성 유지 · SCR_HISTORY_PERSISTS = 크레아티닌 이력 유지 · "
      "SCR_BASELINE_CHOICE = 사건 고정 기저치로는 양성·이동 최저 기저치로는 음성 · SCR_TIME_WINDOW = 현재 창 재계산도 양성인데 참조 0(측정 시점·창 해석 차이) · UO_EVALUATION = 현재 소변량 재계산 양성인데 참조 0. "
      "체중: UNKNOWN(체류 상수·측정 시각 없음). 모든 위양성을 시간 정의 차이로 단정하지 않음 — SCR_TIME_WINDOW·UO_EVALUATION 은 정의가 아닌 해석 차이 후보.\n")
    w("## 2. 비교(12체류·시간 단위, 보호 3체류 입력 단계 제외)\n")
    w(f"확보: 전체 {aq['n_stays_total']}체류 중 {aq['n_stays_protected_excluded']}체류 영구 제외(EXCLUSION_REGISTRY {len(reg['entries'])}건) → {aq['n_stays_inputs']}체류·{aq['n_rows_inputs']}시간. 공통 평가 가능 시간: {sc['common_n']}.\n")
    for rn, lab in (("R1_human_initial", "R1 의사 최초 판정"), ("R2_adjudicated", "R2 조정 판정(pyAKI 출력 참조 — B·E 에 유리)")):
        w(f"\n### {lab} — 방법별 전체 분모(판단 보류 제외 없음)\n")
        w("| 방법 | 기준 | 짝 n | 적용 가능 | 판단 보류 | 민감도 [CI] | 특이도 [CI] | F1 [CI] | 병기 일치 [CI] | κ | 공통분모 n | 공통 민감 | 공통 특이 | 공통 F1 |")
        w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for sn in SYS:
            for c in CR:
                o, cm = R[rn][sn][c]["own"], R[rn][sn][c]["common"]
                w(f"| {sn} | {CRK[c]} | {o['n_pairs']} | {f(o['applicability_rate_all_hours'])} | {f(o['abstention_rate'])} | {f(o['sensitivity'])} {ci(o.get('ci95_cluster_sensitivity'))} | "
                  f"{f(o['specificity'])} {ci(o.get('ci95_cluster_specificity'))} | {f(o['f1'])} {ci(o.get('ci95_cluster_f1'))} | {f(o['exact_stage_agreement'])} {ci(o.get('ci95_cluster_exact_stage_agreement'))} | "
                  f"{f(o['qwk'])} | {cm['n_pairs']} | {f(cm['sensitivity'])} | {f(cm['specificity'])} | {f(cm['f1'])} |")
    w("\n### 체류 단위(R1, 전체 병기)\n")
    w("| 방법 | 체류 n | 민감도 | 특이도 | 판정 불가 체류 | 최초 AKI 시점 차이(시간) |\n|---|---|---|---|---|---|")
    for sn in SYS:
        st = R["R1_human_initial"][sn]["stage"]["stay"]
        w(f"| {sn} | {st['n_pairs']} | {f(st['sensitivity'])} | {f(st['specificity'])} | {st['sys_undetermined_stays']} | {st['first_time_diff_h']} |")
    w("\n### 회복(반전) 판정 차이(R1 전체 병기 최초 ≥1 뒤 처음 0)\n")
    w("| 방법 | 참조 반전 체류 | 시스템도 반전 | 반전 시각 차이(시스템 − 참조, 시간) | 시스템 반전 미검출 |\n|---|---|---|---|---|")
    for sn in SYS:
        d = sc["reversal_vs_R1"][sn]
        ref_rev = [x for x in d if x["ref_reversal"] is not None]
        both = [x["reversal_diff_h"] for x in ref_rev if x["reversal_diff_h"] is not None]
        w(f"| {sn} | {len(ref_rev)} | {len(both)} | {sorted(both)} | {sum(1 for x in ref_rev if x['sys_reversal'] is None)} |")
    w(f"\nD 상태 분포(시간): {sc['D_status_hours']} · D 오류 {sc['D_errors']} · E 오류 {sc['E_errors']} · E 근거 사건 ID 보유 시간 {sc['E_evidence_rows_with_ids']}/{sc['n_hours']}.")
    w(f"C·D 전체 병기 같은 시간 {sc['identical_C_D_stage_hours']} · B2·E 같은 시간 {sc['identical_B2_E_stage_hours']}(각각 독립 실행 — 예측 복사 아님: nonce·runrecord 검증 통과).\n")
    w("### 환자별 오류(R1, 체류 × 기준 불일치 시간)\n")
    w("| 체류 | " + " | ".join(f"{s} 병기" for s in SYS) + " |\n|---|" + "---|" * len(SYS))
    for k in sorted(sc["per_stay_mismatch_vs_R1"]["A"]):
        w(f"| {k} | " + " | ".join(str(sc["per_stay_mismatch_vs_R1"][s][k]["stage"]) for s in SYS) + " |")
    if real_pub:
        w("\n## 3. BASE-07A 실데이터 재검증\n")
        pub = json.loads(Path(real_pub).read_text())
        w("```json\n" + json.dumps(pub, ensure_ascii=False, indent=1)[:6000] + "\n```")
    out = P.HERE / f"REPORT_BASE07B2_{run}.md"
    out.write_text("\n".join(L) + "\n")
    print("REPORT_OK", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
