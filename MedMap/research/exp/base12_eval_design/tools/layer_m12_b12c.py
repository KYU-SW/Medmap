"""M12 — BASE-12C AKI 후보 개선 계층(동결 BASE-10B 위에 덧붙임, BASE-10B 코드·지식 무수정, 새 추론 엔진 없음).

규칙(DEV-A 2,000입원 오류 분석 후 고정, 2026-12-03):
 R1 추정 기저치(KDIGO 2012 Rec 2.1.1 "Increase in SCr to ≥1.5 times baseline, which is known or presumed to have occurred within the prior 7 days"):
    엔진 신장 경로가 이미 계산한 '7일보다 오래된 기저치 대비 비율'(renal_interp: 판단 창 안 값 ÷ 그 이전 최저값, 730일 안)이 ≥1.5 이면
    AKI 후보(의심 — '추정 기저치 기준, 상승 시점 미확인'). 확정 판정(M10A)은 바꾸지 않음.
 R2 적용 제외(운영 정의 — 지침 원문 인용 없음, 확인 필요): 이전 입원 진단에 말기 신부전·투석 의존 코드
    (N18.6·Z99.2·Z49·585.6·V45.11·V56.x)가 있으면 SCr 기반 AKI 후보를 내지 않는다 — 투석 일정에 따른 SCr 변동이 신기능 변화를 반영하지 않음.
    이 경우 후보 대신 '투석 의존 — SCr 기반 AKI 판정 적용 제외' 표시.
 최종 AKI 후보 = (M10B 후보 ∪ R1) − R2.
확률·가중치 없음. 질병 이름 분기는 AKI 한 개념의 적용 범위 규칙이며 지식 출처는 위 인용."""
from __future__ import annotations

import re

RATIO = 1.5
SOURCE_R1 = {"id": "KDIGO-AKI-2012", "location": "Recommendation 2.1.1",
             "quote": "Increase in SCr to X1.5 times baseline, which is known or presumed to have occurred within the prior 7 days"}


def older_ratio(r) -> float | None:
    a = (r["assessment"].get("diseases") or {}).get("MM:AKI") or {}
    c = (a.get("criteria_applied") or {}).get("aki_scr_ge_1_5x_baseline_7d") or {}
    why = str(c.get("why") or "")
    m = re.search(r"OLDER_BASELINE_RATIO=([0-9.]+)", why) or re.search(r"BASELINE_OLDER_THAN_7D:RATIO=([0-9.]+)", why)
    return float(m.group(1)) if m else None


def evaluate(r, case, *, prior_esrd_dialysis: bool, m10b_aki_candidate: bool) -> dict:
    ro = older_ratio(r)
    r1 = ro is not None and ro >= RATIO
    if prior_esrd_dialysis:
        return {"aki_candidate": False, "r1_presumed_ratio": ro, "r1": r1, "r2_excluded": True,
                "note": "투석 의존(이전 진단) — SCr 기반 AKI 판정 적용 제외"}
    return {"aki_candidate": bool(m10b_aki_candidate or r1), "r1_presumed_ratio": ro, "r1": r1, "r2_excluded": False,
            "basis": ("M10B" if m10b_aki_candidate else "") + ("+R1" if r1 else ""), "source_r1": SOURCE_R1["id"]}
