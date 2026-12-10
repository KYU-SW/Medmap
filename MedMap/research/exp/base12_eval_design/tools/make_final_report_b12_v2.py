"""BASE-12 최종 보고서 정정판(v2) — 원본 REPORT_BASE12_FINAL.md 는 보존. v1 본문 + 정정 사항(사후 감사 근거) + 사후 감사 전문.
숫자: v1 은 원래 결과 파일, 정정 부분은 outputs/post_audit_b12c.json(사후 기술 분석)."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
v1 = (HERE / "REPORT_BASE12_FINAL.md").read_text(encoding="utf-8")
pa = json.loads((HERE / "outputs/post_audit_b12c.json").read_text(encoding="utf-8"))
audit = (HERE / "docs/BASE12C_POST_AUDIT.md").read_text(encoding="utf-8")
T = pa["TEST"]
m12, m10b, fl = T["M12"], T["M10B"], T["FLAT"]
old = [ln for ln in v1.splitlines() if ln.startswith("사전 등록 성공 조건:")]
assert len(old) == 1, "v1 성공 판정 줄을 찾지 못함"
new_line = (f"사전 등록 성공 조건(정정 v2): ① M12−M10B 차 CI 하한 > 0 — **조건부 충족**(경고 ×{m12['alerts_per_100']/m10b['alerts_per_100']:.2f}, 같은 경고량 맞춤 아님) · "
            f"② FLAT 대비 같은 경고 부담 비교 — **검증 안 됨**(채점 코드 미구현, 경고 ×{m12['alerts_per_100']/fl['alerts_per_100']:.2f}) · ③ 경고 ≤ M10B×1.1 — 충족 "
            "→ **사전 등록 성공 조건 완전 충족 아님** (v1 의 '성공' 판정 철회)")
body = v1.replace(old[0], new_line)
body = body.replace("# MedMap BASE-12 최종 보고서", "# MedMap BASE-12 최종 보고서 — 정정판 v2", 1)
r1, r2, o = T["r1_added"], T["r2_esrd"], pa["dev_overlap"]
fix = [
    "## 정정 사항 요약 (v2, 2026-12-03 사후 감사 `docs/BASE12C_POST_AUDIT.md` 근거 — 기존 결과·코드 무수정, 시험군 재실행 없음)",
    "",
    "| # | v1 표현 | 정정 |",
    "|---|---|---|",
    "| 1 | 성공 조건 3개 모두 충족 → 성공 | ①조건부 충족 · ②검증 안 됨(FLAT 같은 경고 부담 비교 미구현) · ③충족 → 완전 충족 아님 |",
    f"| 2 | M12 개선(두 규칙 결합) | 사후 분해: R1만 {T['R1only']['sens']:.3f}/{T['R1only']['alerts_per_100']:.1f}건 · R2만 {T['R2only']['sens']:.3f}/{T['R2only']['alerts_per_100']:.1f}건 · 결합 {m12['sens']:.3f}/{m12['alerts_per_100']:.1f}건(민감도/100입원당 경고). 탐지 향상 = R1, 경고 억제 = R2 — 같은 경고량 근처 결과는 두 규칙의 상쇄 결합 |",
    f"| 3 | R1 = KDIGO 추정 기저치 | R1 이 더한 후보의 기저(최저값)는 중앙 {r1['baseline_age_days_p25_p50_p75'][1]}일 전, 1년 초과 {r1['pct_baseline_older_than_365d']:.0%}; 7일 이전 최근 값 대비 1.5배 이상은 {r1['pct_ratio_vs_most_recent_older_value_ge_1_5']:.0%} → 'KDIGO 7일 조건 확인' 아님, '과거 최저값 대비 상승·시점 미확인 의심 후보' |",
    f"| 4 | R2 투석 제외로 경고 정리 | 부작용: 시험군 투석 이력 AKI 양성 {r2['esrd_aki_pos']} 중 M10B 가 잡던 {r2['m10b_tp_removed']}건(전체 양성의 {r2['m10b_tp_removed']/m12['pos']:.1%}) 놓침 + R1 양성 {r2['r1_tp_suppressed']}건 억제. 지침 인용 없는 운영 정의 |",
    "| 5 | 기존 CKD·HF 환자의 새 AKI | CKD·HF 이전 진단은 **엔진 입력에 없음**(환자군 선별에만 사용, 엔진 요청 키 실측). '기존 질환-새 질환 관계 추론' 결과 아님 |",
    f"| 6 | DEV-B = 규칙 변경 없는 확인 | 입원 단위 분할 → DEV-A·B 환자 {o['overlap_subjects']}명 중복(DEV-B 입원 {o['devB_admissions_from_overlap']}건). 중복 제외 DEV-B {o['devB_nonoverlap']['M12']['n']}건에서도 차이 {o['devB_nonoverlap_diff']['diff']:+.3f} [{o['devB_nonoverlap_diff']['ci'][0]:+.3f}, {o['devB_nonoverlap_diff']['ci'][1]:+.3f}] — 방향 같음. 시험군은 환자 단위라 해당 없음 |",
    "| 7 | 추가 자료 확보(소변량·omr·미생물 등 9개) | 실제 확보 확인(`dl_mimic_b12c.log` SHA_OK 9 — ZIP v2 에 포함). DATA_AUDIT_MIMIC31.md 는 다운로드 전 작성. **BASE-12C 실험에는 사용하지 않음**(검사 8종만) |",
    f"| 8 | FLAT 오류 처리 | 시험군 {T['flat_errors']['n']}건(양성 {T['flat_errors']['of_which_aki_pos']}) — 결론 영향 없음(민감도 변화 ≤ {1/fl['pos']:.4f}) |",
    "",
    "**주장 가능 범위(v2)**: 같은 병원 후향 자료의 개발 미노출 환자에서, 이전 CKD·HF 보유 입원 중 퇴원 AKI 코드가 붙는 입원을 입원 24시간 시점에 M10B 보다 크게 많이 후보로 올렸다(경고 ×1.08, 정밀도 상승). 주장 불가: 성공 조건 완전 충족·FLAT 같은 경고 부담 우월·KDIGO AKI 진단·기존 질환 관계 추론·투석 환자 안전·일반화.",
    "",
    "---",
    "",
]
out = body.split("\n## 0.", 1)
text = out[0] + "\n" + "\n".join(fix) + "\n## 0." + out[1] + "\n\n---\n\n# 부록 — BASE-12C 사후 감사 전문\n\n" + audit
p = HERE / "REPORT_BASE12_FINAL_v2.md"
if p.exists():
    raise SystemExit("이미 있음(덮어쓰지 않음)")
p.write_text(text, encoding="utf-8")
print("written", p, len(text.splitlines()))
