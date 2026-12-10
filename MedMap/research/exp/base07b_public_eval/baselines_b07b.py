"""BASE-07B 독립 CKD 기준선 A′ — BASE-07A simple_kdigo_ckd(A) 의 정의 결함 수정본(새 파일, A 는 보존). MedMap 코드 import 없음.

A 의 결함: 최신 eGFR ≥60 이고 UACR 이 없을 때 질환 전체를 NOT_MET 로 판정 — KDIGO CKD 2024 정의상 eGFR 정상에서도 손상 표지(알부민뇨 등)로
CKD 가 성립하므로 이는 'GFR 기준 관측 미충족'일 뿐 질환 전체 미충족이 아니다. A′ 는 기준별 상태와 전체를 분리한다(ckd_status_b07b 와 같은 범주 이름,
구현은 독립). 기존 BASE-07A 결과(A 기준 1,124명 불일치)는 그대로 보존하고 다시 쓰지 않는다."""
from __future__ import annotations

import b07bpaths  # noqa: F401
import baselines_b07a as BL

EPS = 1e-9


def simple_kdigo_ckd_v2(scr, uacr, T, demo):
    old = BL.simple_kdigo_ckd(scr, uacr, T, demo)
    es = BL.egfr_series(scr, T, demo)
    ua = sorted([x for x in uacr if x[0] <= T and x[1] is not None and x[1] <= T], key=lambda x: x[0])
    gfr = alb = "INSUFFICIENT"
    if es:
        last = es[-1]
        if last[2] < 60 - EPS:
            i = len(es) - 1
            while i - 1 >= 0 and es[i - 1][2] < 60 - EPS:
                i -= 1
            gfr = "MET" if (last[0] - es[i][0]).days >= 90 else "INSUFFICIENT"
        elif last[1] >= 60 - EPS:
            gfr = "OBSERVED_NOT_MET"
    if ua:
        if ua[-1][2] >= 30 - EPS:
            i = len(ua) - 1
            while i - 1 >= 0 and ua[i - 1][2] >= 30 - EPS:
                i -= 1
            alb = "MET" if (ua[-1][0] - ua[i][0]).days >= 90 else "INSUFFICIENT"
        else:
            alb = "OBSERVED_NOT_MET"
    if "MET" in (gfr, alb):
        ov = "MET"
    elif old["status"] == "ABNORMAL_UNPROVEN":
        ov = "ABNORMAL_UNPROVEN"
    elif gfr == "OBSERVED_NOT_MET" and alb == "OBSERVED_NOT_MET":
        ov = "OBSERVED_NOT_MET_OTHER_MARKERS_NOT_ASSESSED"
    elif "OBSERVED_NOT_MET" in (gfr, alb):
        ov = "OBSERVED_PARTIAL_NOT_MET_OTHERS_UNKNOWN"
    else:
        ov = "UNDETERMINED"
    return {"criteria": {"gfr_lt_60_ge_3mo": gfr, "albuminuria_ge_30_ge_3mo": alb, "other_damage_markers": "NOT_ASSESSED"}, "overall": ov,
            "A_v1_status_preserved": old["status"]}
