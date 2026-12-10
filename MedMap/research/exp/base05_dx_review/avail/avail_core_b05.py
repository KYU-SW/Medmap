"""BASE-05 신기능 자료 가용성 집계 v3 — v2(base04_lab_interp/avail/avail_core_b04.py, RUN_B04AVAIL_01·02 동결 파일)는 수정하지 않고 새 함수로 결함 수정.
실데이터 실행은 이번에 하지 않는다(합성 시험만). 실행하려면 새 사전 등록(지표 정의 v3) + 기존 프로젝트 기록 경로가 필요하다.

v2 결함(GPT 검토, repro/repro_base04_defects.py D1~D5 로 재현):
  D1 첫 지표 크레아티닌(ED 24h 안 idx[0])만 비교 → RETRO 틀에서 입원 중 나중에 생긴 AKI 비교 가능성을 놓침       → 틀 안 모든 측정 각각을 이전 값과 비교
  D2 CKD G 범주 평가 가능 = '1년 안 이전 값 존재'만 확인 → 급격한 변화(비정상 상태) 중에도 평가 가능으로 셈    → renal_interp.steady_state 재사용(ABSENT 일 때만)
  D3 단계 A~D 를 판단 틀과 무관한 전체 기록으로 셈 → 판단 시점 가용성과 혼동                                    → 틀 안 A~D + 전체 기록 ALLREC_A~D 따로
  D4 전해질 F = 4종 중 하나 이상                                                                                 → F_ANY 와 F_ALL4 따로
  D5 보고 eGFR '기록 있음'(단위 없음·'>60' 포함)과 '해석 가능'을 같은 이름으로 셈                                 → RECORD_IN_FRAME / NUMERIC_INTERPRETABLE / LOWER_BOUND_ONLY / UNIT_MISSING 분리
퇴실(틀 끝) 이후 결과는 어떤 틀에도 넣지 않는다(BASE05_PLAN 4번 'RETRO 끝 = max(종료, 도착+24h)' 안은 퇴실 뒤 결과를 포함할 수 있어 채택하지 않음).
검사 결과 정상·이상은 세지 않는다 — 단 D2 안정 상태 확인은 크레아티닌 값 비교가 필요(가용성 판단용, 결과 공개 안 함).
"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
B04A = HERE.parents[1] / "base04_lab_interp" / "avail"
B03 = HERE.parents[1] / "base03_renal_knowledge"
for p in (str(B04A), str(B03)):
    if p not in sys.path:
        sys.path.insert(0, p)
import avail_core_b04 as V2  # noqa: E402
import renal_interp as RI  # noqa: E402

OK_STATUS = V2.OK_STATUS
lab_view = V2.lab_view
GROUPS = V2.GROUPS


def _in_frame(v, end):
    return V2._in_frame(v, end)


def _steady(scr, T):
    """크레아티닌 안정 상태 확인(renal_interp.steady_state 재사용). scr: 틀 안 RESULTED 크레아티닌 lab_view 목록."""
    p = RI.params()
    pts = [RI.Pt(v["t"], v["value_std"], v["value_std"], (str(i),), v["s"]) for i, v in enumerate(scr) if v.get("value_std") is not None]
    if not pts:
        return "UNCERTAIN", "NO_SCR"
    crit = RI.scr_criteria(pts, T, p, [], RI.Audit())
    st, why, _ = RI.steady_state(pts, T, p, crit)
    return st, why


def subject_stages_v3(arrival, frame_end_retro, labs: list, demo: dict, adm_codes: list) -> dict:
    v2 = V2.subject_stages(arrival, frame_end_retro, labs, demo, adm_codes)      # 비교용(같은 행 v2)
    out = {"v2_same_rows": v2}
    T24 = arrival + timedelta(hours=24)
    demo_ok = demo.get("age") is not None and not demo.get("capped") and (demo.get("age") or 0) >= 18 and demo.get("sex") in ("F", "M")
    for frame, end in (("ED24", T24), ("RETRO", frame_end_retro or T24)):
        res = {}
        for g, cs in GROUPS.items():
            xs = [v for v in labs if v["concept"] in cs]
            fx = [v for v in xs if _in_frame(v, end)]
            st = {"ALLREC_A": bool(xs), "ALLREC_B": any(v["B"] for v in xs), "ALLREC_C": any(v["B"] and v["C"] for v in xs),
                  "ALLREC_D": any(v["B"] and v["C"] and v["D"] for v in xs),
                  "A": bool(fx), "B": any(v["B"] for v in fx), "C": any(v["B"] and v["C"] for v in fx), "D": any(v["B"] and v["C"] and v["D"] for v in fx)}
            st["E"] = st["B"]
            st["F"] = any(v["status"] in OK_STATUS and v["C"] and v["D"] for v in fx)
            st["POST_FRAME_RECORDS_EXCLUDED"] = any(v["t"] is not None and (v["t"] > end or (v["s"] is not None and v["s"] > end)) for v in xs)
            if g == "ELECTROLYTES":
                okc = {v["concept"] for v in fx if v["status"] in OK_STATUS and v["C"] and v["D"]}
                st["F_ANY"] = bool(okc)
                st["F_ALL4"] = set(cs) <= okc
                st.pop("F")
            res[g] = st
        scr = sorted([v for v in labs if v["concept"] == "CREATININE" and v["status"] == "RESULTED" and v["D"] and _in_frame(v, end)], key=lambda v: v["t"])
        idx = [v for v in scr if arrival <= v["t"] <= end]          # D1: ED24 = 도착~+24h, RETRO = 도착~틀 끝의 모든 측정이 지표(v2: ED 24h 첫 측정 하나)
        a48 = any(timedelta(0) < b["t"] - a["t"] <= timedelta(hours=48) for b in idx for a in scr)
        a7 = any(timedelta(0) < b["t"] - a["t"] <= timedelta(days=7) for b in idx for a in scr)
        aold = (not a7) and any(timedelta(days=7) < b["t"] - a["t"] <= timedelta(days=365) for b in idx for a in scr)
        no_prior = bool(idx) and not any(a["t"] < idx[-1]["t"] for a in scr)
        longterm = any(b["t"] - a["t"] >= timedelta(days=90) for b in idx for a in scr)
        steady_st, steady_why = _steady(scr, end) if idx else ("UNCERTAIN", "NO_INDEX_SCR")
        egfr_all = [v for v in labs if v["concept"] == "EGFR"]
        egfr_f = [v for v in egfr_all if _in_frame(v, end)]
        egfr_num = [v for v in egfr_f if v["status"] == "RESULTED" and v["D"]]
        egfr_lb = [v for v in egfr_f if v["status"] == "ABOVE_DETECTION" and v.get("unit_std")]
        egfr_calc = bool(idx) and demo_ok
        g_ok = (bool(egfr_num) or egfr_calc) and steady_st == "ABSENT"
        ua = sorted([v for v in labs if v["concept"] == "UACR" and v["status"] == "RESULTED" and _in_frame(v, end)], key=lambda v: v["t"])
        res["SCR"]["G"] = a48 or a7
        res["SCR"]["H"] = a7
        res["AKI_DETAIL"] = {"48H_CRITERION": a48, "7D_BASELINE_CRITERION": a7, "OLDER_BASELINE_PRESUMPTION_NEEDED": aold, "NO_PRIOR_SCR": no_prior,
                             "ANY_INDEX_SCR": bool(idx), "N_INDEX_SCR_GE_2": len(idx) >= 2, "UO_CRITERION": False, "SCR_STAGING": a7, "FULL_STAGING_SCR_AND_UO": False}
        res["EGFR_REPORTED_DETAIL"] = {"RECORD_IN_FRAME": bool(egfr_f), "NUMERIC_INTERPRETABLE": bool(egfr_num), "LOWER_BOUND_ONLY": bool(egfr_lb) and not egfr_num,
                                       "UNIT_MISSING": any(v["status"] == "UNIT_UNKNOWN" for v in egfr_f)}
        res["CKD_DETAIL"] = {"EGFR_REPORTED_INTERPRETABLE": bool(egfr_num), "EGFR_CALCULABLE": egfr_calc, "LONGTERM_COMPARISON": longterm,
                             "SCR_STEADY_STATE_CONFIRMED": steady_st == "ABSENT", "SCR_NOT_STEADY_OR_UNCONFIRMED": steady_st != "ABSENT",
                             "CHRONICITY_DATA": (longterm and (bool(egfr_num) or demo_ok)) or (len(ua) >= 2 and ua[-1]["t"] - ua[0]["t"] >= timedelta(days=90)),
                             "G_CATEGORY": g_ok, "A_CATEGORY": bool(ua), "G_AND_A": g_ok and bool(ua)}
        out[frame] = res
        out.setdefault("debug", {})[frame] = {"steady_state_why": steady_why}
    out["extra"] = dict(v2["extra"])
    return out


def aggregate_v3(per_subject: list) -> dict:
    from collections import Counter
    c = Counter()
    for s in per_subject:
        for frame in ("ED24", "RETRO"):
            for g, st in s[frame].items():
                for k, v in st.items():
                    c[f"{frame}:{g}:{k}:{'YES' if v else 'NO'}"] += 1
        for k, v in s["extra"].items():
            c[f"EXTRA:{k}:{'YES' if v else 'NO'}"] += 1
    c["COHORT:subjects:ALL:N"] = len(per_subject)
    return dict(c)
