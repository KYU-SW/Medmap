"""BASE-04 신기능 자료 가용성 집계 v2 — 순수 함수(합성 시험 가능). BASE-03 avail_core(v1)는 보존(비교용으로 같은 행에 함께 계산).

v1 결함 수정(GPT 재현 5건 + 로더): ① 판단 시점 이후 크레아티닌을 비교 가능으로 셈 ② 가용 시각(storetime) 없는 과거 값을 기저치로 셈 ③ 미래 UACR 을 만성성에 포함
  ④ 값이 빈 전해질을 확보로 셈 ⑤ 크레아티닌 0·NaN 을 유효로 셈 ⑥ 로더가 단위·검체·방법을 읽지 않음.
판정 틀(frame) 둘 — 섞지 않는다:
  ED24   판단 시점 T = 첫 ED 도착 + 24시간. 채취 ≤ T 이고 가용(storetime) ≤ T 인 결과만(CDSS 가 그때 알 수 있었던 정보)
  RETRO  사후 평가: 같은 입원(ED 체류에 연결된 hadm, 없으면 ED 체류) 종료 시각까지 가용해진 결과 전부. 참조 기준 구성 가능성용 — 실시간 판단 가능성이 아님
단계(검사 묶음마다, 환자 수):
  A 기록 있음(행) / B 유효 수치(정성 검사는 알려진 범주) / C 허용 단위(정성은 해당 없음 → B 와 같음) / D 검체·방법 확인(d_labitems fluid, eGFR 은 식 이름)
  E 판단 틀 안에서 가용 / F 해석 가능(B·C·D·E 모두 + 계약 상태 RESULTED·QUALITATIVE) / G 질병 기준 평가 가능 / H 중증도 평가 가능
검사 결과 정상·이상 여부는 세지 않는다(가용성만). 진단 성능·CDSS 정확도 아님.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import timedelta
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import labresult_b04 as LR  # noqa: E402

GROUPS = {"SCR": ("CREATININE",), "EGFR_REPORTED": ("EGFR",), "UACR": ("UACR",), "URINALYSIS": ("URINE_PROTEIN_DIPSTICK", "URINE_BLOOD_DIPSTICK", "URINE_RBC", "URINE_WBC", "URINE_SG"),
          "ELECTROLYTES": ("SODIUM", "POTASSIUM", "CHLORIDE", "BICARBONATE"), "BUN": ("BUN",), "BLOOD_GAS": ("BLOOD_PH", "PCO2")}
KRT_CODES = {("Z992", "10"), ("N186", "10"), ("V4511", "9"), ("5856", "9")}
OK_STATUS = ("RESULTED", "QUALITATIVE")


def item_concept(itemid):
    m = LR.catalog()["mimic_itemids"].get(str(itemid))
    return (m["concept"], m) if m else (None, None)


def lab_view(row):
    """labevents 행(dict: itemid, charttime, storetime, value, valuenum, valueuom, ref_range_lower, ref_range_upper, fluid) → 단계별 판정에 필요한 값."""
    c, m = item_concept(row["itemid"])
    if c is None:
        return None
    raw = row.get("valuenum") if row.get("valuenum") not in (None, "") else row.get("value")
    lr = LR.normalize({"event_id": "x", "patient_key": "x", "itemid": row["itemid"], "value": raw, "unit": row.get("valueuom"), "specimen": row.get("fluid") or m.get("fluid"),
                       "method": m.get("method"), "ref_low": row.get("ref_range_lower"), "ref_high": row.get("ref_range_upper"),
                       "observed_at": row.get("charttime"), "available_at": row.get("storetime")})
    num_ok = lr.status in ("RESULTED", "QUALITATIVE", "UNIT_UNKNOWN", "UNIT_INCOMPATIBLE", "METHOD_UNKNOWN", "BELOW_DETECTION", "ABOVE_DETECTION") and lr.status != "INVALID_INPUT"
    b = lr.status in ("RESULTED", "QUALITATIVE") or (lr.status in ("UNIT_UNKNOWN", "UNIT_INCOMPATIBLE", "METHOD_UNKNOWN") and lr.value is not None)
    unit_ok = lr.status in ("RESULTED", "QUALITATIVE", "METHOD_UNKNOWN") or (lr.status in ("BELOW_DETECTION", "ABOVE_DETECTION") and lr.unit_std is not None)
    d = bool(row.get("fluid") or m.get("fluid")) and (not LR.catalog()["concepts"][c].get("method_required") or bool(m.get("method")))
    return {"concept": c, "t": row.get("charttime"), "s": row.get("storetime"), "status": lr.status, "B": b and num_ok, "C": unit_ok, "D": d,
            "value_std": lr.value_std, "unit_std": lr.unit_std}


def _in_frame(v, end):
    return v["t"] is not None and v["s"] is not None and v["t"] <= end and v["s"] <= end


def subject_stages(arrival, frame_end_retro, labs: list, demo: dict, adm_codes: list) -> dict:
    """labs: lab_view 결과 목록(그 환자). demo: {age, capped, sex}. 반환 {frame: {group: {A..H: bool}}, extra: {...}}."""
    out = {}
    T24 = arrival + timedelta(hours=24)
    for frame, end in (("ED24", T24), ("RETRO", frame_end_retro or T24)):
        res = {}
        for g, cs in GROUPS.items():
            xs = [v for v in labs if v["concept"] in cs]
            st = {"A": bool(xs), "B": any(v["B"] for v in xs), "C": any(v["B"] and v["C"] for v in xs), "D": any(v["B"] and v["C"] and v["D"] for v in xs)}
            ok = [v for v in xs if v["B"] and v["C"] and v["D"] and _in_frame(v, end)]
            st["E"] = any(_in_frame(v, end) for v in xs if v["B"])
            st["F"] = any(v["status"] in OK_STATUS for v in ok)
            res[g] = st
        scr = sorted([v for v in labs if v["concept"] == "CREATININE" and v["status"] == "RESULTED" and v["D"] and _in_frame(v, end)], key=lambda v: v["t"])
        idx = [v for v in scr if arrival <= v["t"] <= T24]
        aki_g = aki_h = ckd_g = ckd_h = False
        if idx:
            t0 = idx[0]["t"]
            others = [v for v in scr if v["t"] != t0]
            win48 = any(abs((v["t"] - t0).total_seconds()) <= 48 * 3600 for v in others)
            base7 = any(timedelta(0) < t0 - v["t"] <= timedelta(days=7) for v in others)
            aki_g = win48 or base7
            aki_h = base7                                                   # 비율 병기(2·3단계)는 7일 측정 기저치 필요
            prior90 = any(t0 - v["t"] >= timedelta(days=90) for v in others)
            egfr_calc = demo.get("age") is not None and not demo.get("capped") and demo.get("age", 0) >= 18 and demo.get("sex") in ("F", "M")
            ckd_g = prior90 and egfr_calc
            steady = any(timedelta(0) < t0 - v["t"] <= timedelta(days=365) for v in others)
            ckd_h = egfr_calc and steady
        res["SCR"]["G"], res["SCR"]["H"] = aki_g, aki_h
        res["CKD_EGFR"] = {"G": ckd_g, "H": ckd_h}
        ua = sorted([v for v in labs if v["concept"] == "UACR" and v["status"] == "RESULTED" and _in_frame(v, end)], key=lambda v: v["t"])
        res["UACR"]["G"] = len(ua) >= 2 and (ua[-1]["t"] - ua[0]["t"]) >= timedelta(days=90)
        res["UACR"]["H"] = bool(ua)                                       # A 범주(단위별 기준)
        # 변경 1(2026-11-30, 결과 열람 전 — 사용자 지시 §5): AKI·CKD 세부 평가 가능성
        egfr_rep = [v for v in labs if v["concept"] == "EGFR" and v["status"] == "RESULTED" and v["D"] and _in_frame(v, end)]
        demo_ok = demo.get("age") is not None and not demo.get("capped") and (demo.get("age") or 0) >= 18 and demo.get("sex") in ("F", "M")
        if idx:
            t0 = idx[0]["t"]
            others = [v for v in scr if v["t"] != t0]
            prior = [v for v in others if v["t"] < t0]
            a48 = any(abs((v["t"] - t0).total_seconds()) <= 48 * 3600 for v in others)
            a7 = any(t0 - v["t"] <= timedelta(days=7) for v in prior)
            aold = bool(prior) and not a7 and any(timedelta(days=7) < t0 - v["t"] <= timedelta(days=365) for v in prior)
            longterm = any(t0 - v["t"] >= timedelta(days=90) for v in prior)
            steady = any(timedelta(0) < t0 - v["t"] <= timedelta(days=365) for v in prior)
        else:
            a48 = a7 = aold = longterm = steady = False
        egfr_any = bool(egfr_rep) or (bool(idx) and demo_ok)
        g_ok = egfr_any and steady
        res["AKI_DETAIL"] = {"48H_CRITERION": a48, "7D_BASELINE_CRITERION": a7, "OLDER_BASELINE_PRESUMPTION_NEEDED": aold, "NO_PRIOR_SCR": bool(idx) and not any(v["t"] < idx[0]["t"] for v in scr),
                             "UO_CRITERION": False, "SCR_STAGING": a7, "FULL_STAGING_SCR_AND_UO": False}
        res["CKD_DETAIL"] = {"EGFR_REPORTED": bool(egfr_rep), "EGFR_CALCULABLE": bool(idx) and demo_ok, "LONGTERM_COMPARISON": longterm,
                             "CHRONICITY_DATA": (longterm and (bool(egfr_rep) or demo_ok)) or res["UACR"]["G"], "G_CATEGORY": g_ok, "A_CATEGORY": bool(ua),
                             "G_AND_A": g_ok and bool(ua)}
        out[frame] = res
    out["extra"] = {"egfr_calculable_demographics": demo.get("age") is not None and not demo.get("capped") and (demo.get("age") or 0) >= 18 and demo.get("sex") in ("F", "M"),
                    "krt_dx_code_before_arrival": any(dt is not None and dt <= arrival and any((c, ver) in KRT_CODES for c, ver in codes) for dt, codes in adm_codes),
                    "uo_weight_source": False}
    return out


def aggregate(per_subject: list) -> dict:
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
