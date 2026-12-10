"""BASE-07A 최종 보고서 생성 — 공개 집계(outputs/b07a_public_<RUN>.json, 가림 적용)만 읽는다. 봉인 폴더는 읽지 않는다. 출력: REPORT_BASE07A.md."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = sys.argv[1] if len(sys.argv) > 1 else "RUN_B07A_01"
MASK = "<10"


def main():
    pub = json.loads((HERE / "outputs" / f"b07a_public_{RUN}.json").read_text(encoding="utf-8"))
    c, rt, ci = pub["counts"], pub["rates"], pub.get("paired_bootstrap_ci_met_rate_diff_vs_A", {})
    g = lambda k: c.get(k, 0)   # noqa: E731 — 없는 칸 = 0(가린 칸은 '<10' 문자열 그대로)
    W = []
    w = W.append

    def R(k):
        v = rt.get(k)
        if not isinstance(v, dict):
            return "가림" if v == MASK else (v or "미측정")
        if "wilson95" in v:
            return f"{v['rate']:.3f} ({v['num']}/{v['den']}, 95% {v['wilson95'][0]:.3f}–{v['wilson95'][1]:.3f})"
        return f"{v['rate']} (n={v['den']})"
    w("# MedMap BASE-07A — 실제 환자 신기능 기준 적용 평가·기존 알고리즘 직접 비교 최종 보고서\n")
    w(f"작성 2026-11-30. RUN = {RUN}. 단일 에이전트. 숫자는 모두 공개 집계 파일(`outputs/b07a_public_{RUN}.json`, 1~9 가림·보완 가림)에서 생성. 봉인 결과는 에이전트가 열람하지 않음. "
      "**일치 지표는 독립 KDIGO 구현 대비 '규칙 구현 일치도'이며 임상 진단 정확도가 아니다.** 실제 의사 진단·전문가 정답 없음.\n")
    w("## 1. 코호트(Q1·Q2)\n")
    w(f"- 결과 보류·TEST 제외 후 첫 ED 방문: {g('COHORT:first_ed_visit_after_exclusions:ALL:N')} · 성인(분석 코호트): {pub.get('n_cohort')} · MedMap 규칙 표본: {pub.get('n_sample_F')} · 추가 정보 표본: {pub.get('n_sample_H')}")
    w(f"- 도착~T 크레아티닌 있음 {g('STRAT:scr_in_ed24:YES:N')} / 없음 {g('STRAT:scr_in_ed24:NO:N')} · T 전 퇴실 {g('STRAT:departed_before_T:YES:N')} · T 에 결과 대기 크레아티닌 있음 {g('STRAT:pending_scr:YES:N')} · 도착 전 투석 코드 {g('STRAT:krt_before:YES:N')} · 나이 비식별(≥91) {g('STRAT:age_capped:YES:N')}\n")
    w("가용성 v3(환자 수, ED24 = 도착+24h · RETRO = min(입원 종료, +72h)):\n\n| 항목 | 환자 수 |\n|---|---|")
    for k in sorted(x for x in c if x.startswith("V3:")):
        w(f"| {k[3:-4]} | {c[k]} |")
    w("\n검사 기록 있음(A) ≠ 해석 가능(F) ≠ 진단 기준 평가 가능(G) — 위 표의 단계별로 다름.\n")
    w("## 2. 표 2 — 같은 실제 자료에서 재현한 기준선과 MedMap 직접 비교(Q3·Q6·Q7)\n")
    w("### 2-1. AKI 상태 분포(코호트 전체, 공통 입력·T = 도착+24h)\n\n| 알고리즘 | MET | NOT_MET | UNDETERMINED(판단 보류) | 보류율 |\n|---|---|---|---|---|")
    names = ["A_AKI", "B1_EHMANN", "B2_EHMANN", "B3_EHMANN", "C_NHS", "D1_CHEN", "D2_CHEN", "E_MIMIC"]
    S = ("MET", "NOT_MET", "UNDETERMINED")

    def colsum(n, st, row=False):
        tabs = [n] if not row else [x for x in names[1:]]
        for t in tabs:                                   # A 는 행이 모두 공개된 첫 교차표에서(같은 A 판정이라 어느 표든 같은 값)
            ks = [f"XT:{t}:{(a_ if not row else st)}:{(st if not row else a_)}:N" for a_ in S]
            vals = [c.get(k, 0) for k in ks]
            if not any(v == MASK for v in vals):
                return sum(vals)
        return "가림"
    for n in names:
        row = n == "A_AKI"
        dist = [colsum(n, st, row) for st in S]
        ur = next((R(f"{t}:A_undetermined_rate") for t in names[1:] if isinstance(rt.get(f"{t}:A_undetermined_rate"), dict)), "가림") if row else R(f"{n}:undetermined_rate")
        w(f"| {n} | {dist[0]} | {dist[1]} | {dist[2]} | {ur} |")
    w("\n(분포 = 교차표 열 합 — 가린 칸이 섞이면 '가림'. A 는 C_NHS 교차표 행 합.)")
    w("\n### 2-2. 독립 KDIGO(A) 대비 일치(둘 다 판정한 환자) — '규칙 구현 일치도'\n\n| 알고리즘 | 판정 일치율 | KDIGO 일치 민감도 | KDIGO 일치 특이도 | MET 비율 차(알고리즘 − A, 짝지은 붓스트랩 95%) |\n|---|---|---|---|---|")
    for n in names[1:]:
        w(f"| {n} | {R(f'{n}:agreement_determinate')} | {R(f'{n}:kdigo_concordance_sensitivity')} | {R(f'{n}:kdigo_concordance_specificity')} | {ci.get(f'{n}:met_rate_minus_A')} |")
    w("\n교차표(A 상태 × 알고리즘 상태):\n\n| 알고리즘 | A→알고리즘 | 환자 수 |\n|---|---|---|")
    for k in sorted(x for x in c if x.startswith("XT:") and "_CKD" not in x):
        _, n, a, b, _n = k.split(":")
        w(f"| {n} | {a}→{b} | {c[k]} |")
    w("\n원 연구 선정 조건 부분집합(Chen: >20세·지표 SCr >1.3. Ehmann 원 선정 = Ehmann 판정 가능 환자와 같아 교차표 B 로 대신):\n")
    for k in sorted(x for x in c if x.startswith("ORIGSEL:")):
        w(f"- {k}: {c[k]}")
    w("\n### 2-3. MedMap(K_B06) 대 독립 KDIGO — 표본\n")
    w(f"- AKI 3범주 일치: {R('F_vs_A:AKI_3class_agreement')} · 병기 일치(둘 다 MET): {R('F_vs_A:AKI_stage_agreement_both_met')}")
    w(f"- CKD 4범주 일치: {R('F_vs_A:CKD_4class_agreement')} · G 범주 일치(둘 다 MET): {R('F_vs_A:G_agreement_both_met')}\n")
    w("| 교차 | 환자 수 |\n|---|---|")
    for k in sorted(x for x in c if x.startswith("XTF:")):
        w(f"| {k[4:-2]} | {c[k]} |")
    w("\n## 3. 판단 차이 원인(Q4)\n\n| 비교 | 원인 | 환자 수 |\n|---|---|---|")
    for k in sorted(x for x in c if x.startswith("CAUSE:")):
        parts = k.split(":")
        w(f"| {':'.join(parts[1:-2])} | {parts[-2]} | {c[k]} |")
    w("\n원인 정의(사전 등록 순서): 결과 대기 · μmol/L 환산 · 같은 시각 충돌 · 7일보다 오래된 기저치만 · 엔진 예외 · 설명 안 됨(규칙 정의 차이 또는 구현 결함 의심 — 봉인 안에서 사례 점검 필요).\n")
    w("## 4. MedMap 검사 해석·근거 추적·진단 검토 동작(Q5·Q8)\n")
    w(f"- 검토한 환자 {g('GSUM:patients_reviewed:ALL:N')} · 엔진 예외 " + (", ".join(f"{k}={v}" for k, v in c.items() if k.startswith("F:ERROR:")) or "0"))
    w(f"- 가설 누출 합계 {g('GSUM:G_leaks:ALL:N')} · 소견 행 {g('GSUM:G_finding_rows:ALL:N')} · 원본 ID 불일치 {g('GSUM:G_dangling_ids:ALL:N')} · 감별 후보 {g('GSUM:G_candidates:ALL:N')} · 안전성 항목 {g('GSUM:G_safety_items:ALL:N')} · 복용 기록 없는 메트포르민 결론 {g('GSUM:G_safety_metformin_without_record:ALL:N')} · 결과 대기 정보 {g('GSUM:G_pending_info:ALL:N')}")
    w("- 소견 범주 합계: " + ", ".join(f"{k.split(':')[1]}={v}" for k, v in sorted(c.items()) if k.startswith("GCAT:")))
    w("- 해석 경고(환자 수): " + ", ".join(f"{k.split(':')[1]}={v}" for k, v in sorted(c.items()) if k.startswith("ISSUE:")) + "\n")
    w("가설은 연구용(RESEARCH_ASSIGNED: 'AKI'·'CKD' 를 모든 표본에 부여) — 실제 의사 진단 아님. 임상적 적절성은 전문가 검수 전 수치화하지 않음.\n")
    w("## 5. 추가 정보 선택(Q9) — 동작 지표, 최적 검사 선택 능력 아님\n\n| 방식 | 항목 수 합계 | 이미 확보 정보 재요청 | 결과 대기 재권고 |\n|---|---|---|---|")
    for m, lab in (("B", "단순 미확인 목록"), ("C", "지침 등급"), ("D", "조건부 판단 변화")):
        w(f"| {m} {lab} | {g(f'HSUM:{m}:n:N')} | {g(f'HSUM:{m}:rerequest_valid:N')} | {g(f'HSUM:{m}:pending_rerecommend:N')} |")
    w(f"\n- 환자 {g('HSUM:patients:ALL:N')} · AKI 충족 시 반복 크레아티닌 유지: " + ", ".join(f"{k.split(':')[2]}={v}" for k, v in c.items() if k.startswith("HSUM:repeat_kept")) +
      " · T→T2 판정 변화: " + ", ".join(f"{k.split(':')[2]}={v}" for k, v in c.items() if k.startswith("HSUM:retro_judgment")) + f" · 동순위 묶음 {g('HSUM:D_tied_groups:ALL:N')}")
    w("- 후향 순차 공개(후보별 (T, T2] 실제 결과): " + "; ".join(f"{k[7:-2]}={v}" for k, v in sorted(c.items()) if k.startswith("HRETRO:")))
    w("- 핵심 항목 빈도: " + ", ".join(f"{k.split(':')[1]}={v}" for k, v in sorted(c.items()) if k.startswith("HTOP:")) + " · 안전성: " +
      ", ".join(f"{k.split(':')[1]}={v}" for k, v in sorted(c.items()) if k.startswith("HSAF:")) + "\n")
    w("## 6. 탐색 — 청구 진단 코드(N17·584, index 입원) 일치(정답 아님)\n\n| 알고리즘 | 상태 | 코드 있음 | 코드 없음 |\n|---|---|---|---|")
    for n in names + ["F_MEDMAP"]:
        for st in ("MET", "NOT_MET", "UNDETERMINED"):
            a, b = c.get(f"ICD:{n}:{st}:CODE:N"), c.get(f"ICD:{n}:{st}:NOCODE:N")
            if a is not None or b is not None:
                w(f"| {n} | {st} | {a or 0} | {b or 0} |")
    w("\n## 7. CKD(A 기준·Chen)\n")
    for k in sorted(x for x in c if x.startswith(("ALG:A_CKD", "CKDCAT:", "XT:D1_CHEN_CKD", "XT:D2_CHEN_CKD"))):
        w(f"- {k}: {c[k]}")
    txt = "\n".join(W).replace(" <10 ", " 가림 ").replace("| <10 |", "| 가림 |").replace(": <10", ": 가림").replace("=<10", "=가림")
    txt = txt.replace("| <10 |", "| 가림 |")
    (HERE / "REPORT_BASE07A_RESULTS.md").write_text(txt + "\n", encoding="utf-8")
    print("REPORT", len(W))


if __name__ == "__main__":
    main()
