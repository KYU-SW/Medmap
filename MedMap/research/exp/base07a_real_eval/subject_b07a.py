"""BASE-07A 환자 1명 계산(순수 함수 — 합성 시험 가능). 환자 원 자료 형식 = labevents 행 dict 목록(itemid, charttime, storetime, value, valuenum, valueuom,
ref_range_lower, ref_range_upper, fluid — datetime 은 UTC aware). 실데이터 접근 없음(run_b07a 가 넘겨줌)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import b07apaths  # noqa: F401
import baselines_b07a as BL

UTC = timezone.utc
SCR_ITEMS = ("50912", "52546")
UACR_ITEMS = ("51070",)
UMOL = ("umol/L", "µmol/L", "μmol/L")
MGDL = ("mg/dL", "mg/dl")
MEDMAP_AKI = {"CRITERIA_MET": "MET", "OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN(배제 아님)": "NOT_MET", "CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님)": "NOT_MET",
              "INSUFFICIENT_DATA": "UNDETERMINED"}


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def scr_series(rows):
    """독립 단위 처리: mg/dL 그대로, μmol/L ÷88.4(KDIGO 수치쌍), 그 밖 단위·0 이하 제외. (charttime, storetime, mg/dL, itemid, valuenum 원값)."""
    out = []
    for r in rows:
        if r["itemid"] not in SCR_ITEMS:
            continue
        v = _f(r.get("valuenum"))
        u = (r.get("valueuom") or "").strip()
        mg = v if (v is not None and u in MGDL) else (v / 88.4 if (v is not None and u in UMOL) else None)
        out.append((r["charttime"], r["storetime"], mg if (mg is not None and mg > 0) else None, r["itemid"], v))
    return [x for x in out if x[2] is not None or x[4] is not None]


def uacr_series(rows):
    out = []
    for r in rows:
        if r["itemid"] in UACR_ITEMS and (r.get("valueuom") or "").strip() == "mg/g":
            v = _f(r.get("valuenum"))
            if v is not None and v >= 0:
                out.append((r["charttime"], r["storetime"], v))
    return out


def features(scr, T, arrival):
    s = [x for x in scr if x[2] is not None]
    pend = any(x[0] is not None and x[0] <= T and (x[1] is None or x[1] > T) for x in s)
    av = BL.available(s, T)
    by = {}
    for x in av:
        by.setdefault(x[0], set()).add(round(x[2], 4))
    prior = [x for x in av if x[0] < arrival]
    return {"pending_scr": pend, "same_time_conflict": any(len(v) > 1 for v in by.values()),
            "scr_in_ed24": any(arrival <= x[0] <= T for x in av), "n_scr_ed24": sum(1 for x in av if arrival <= x[0] <= T),
            "prior_le_7d": any(arrival - x[0] <= timedelta(days=7) for x in prior), "prior_le_180d": any(arrival - x[0] <= timedelta(days=180) for x in prior),
            "prior_ge_90d": any(arrival - x[0] >= timedelta(days=90) for x in prior), "umol_present": False}


def baselines(scr, uacr, arrival, ed_out, T, demo):
    s = [x for x in scr if x[2] is not None]
    out = {"A_AKI": BL.simple_kdigo_aki(s, T), "A_CKD": BL.simple_kdigo_ckd(s, uacr, T, demo)}
    out["B_EHMANN"] = BL.ehmann_baselines(s, arrival, ed_out, T)
    out["C_NHS"] = BL.nhs_variant(s, arrival, T)
    out["D1_CHEN"] = BL.chen_partial(s, arrival, T, demo, True)
    out["D2_CHEN"] = BL.chen_partial(s, arrival, T, demo, False)
    out["E_MIMIC"] = BL.mimic_variant(scr, arrival, T)
    return out


# ── MedMap 입력(BASE-06 runner 사례 형식) ──
def case_from_rows(rows, demo, T, catalog, hypotheses=True, wd_time=None):
    """T = 사건 포함 마감(이후 채취 행 제외). wd_time = 연구용 가설 입력 기준 시각(기본 T) — 후향 공개(T2) 사례에서도 가설은 판단 시점 T 에 둔다."""
    from hashlib import sha256
    items = []
    ids = catalog["mimic_itemids"]
    for k, r in enumerate(sorted(rows, key=lambda r: (r["charttime"] or datetime.min.replace(tzinfo=UTC), r["itemid"]))):
        m = ids.get(r["itemid"])
        if not m or r["charttime"] is None or r["storetime"] is None or r["charttime"] > T:
            continue                                      # 채취 시각·저장 시각 없는 행은 사건을 만들지 않음(가용 시각 불명 — 결과 대기 판정에서 따로 셈)
        c = m["concept"]
        loinc = next(iter(catalog["concepts"][c].get("loinc") or {}), None)
        if loinc is None:
            continue
        v = _f(r.get("valuenum"))
        val = v if v is not None else ((r.get("value") or "").strip() or None)
        lo, hi = _f(r.get("ref_range_lower")), _f(r.get("ref_range_upper"))
        items.append({"kind": "LAB", "rid": f"L{k}_{sha256((r['itemid'] + str(r['charttime'])).encode()).hexdigest()[:6]}", "code": f"LOINC:{loinc}",
                      "value": val, "unit": ((r.get("valueuom") or "").strip() or None), "collected_at": r["charttime"], "available_at": max(r["storetime"], r["charttime"]),
                      "ref": (lo, hi) if (lo is not None and hi is not None and lo <= hi) else None, "method": m.get("method"), "specimen_id": None, "corrects": None,
                      "patient": None})
    wd = []
    if hypotheses:
        w0 = (wd_time or T) - timedelta(minutes=1)
        wd = [{"input_id": "R_AKI", "label": "급성 신손상", "entered_at": w0, "action": "SET", "supersedes": None},
              {"input_id": "R_CKD", "label": "만성 신장병", "entered_at": w0, "action": "SET", "supersedes": None}]
    return {"title": "BASE-07A 실데이터(봉인)", "wd": wd, "items": items, "demo": {"age": demo.get("age"), "sex": demo.get("sex"), "capped": demo.get("capped")},
            "hypothesis_origin": "RESEARCH_ASSIGNED(연구용 가설 — 실제 의사 진단 아님)"}


def medmap_eval(case, T, RN):
    """F(질병 규칙 판정)·G(검토 동작) 지표. 예외는 유형만 기록."""
    try:
        v, r = RN.run_case(case, T)
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__}
    if v.get("status") != "OK":
        return {"error": v.get("status")}
    a = r["assessment"]["diseases"]
    aki, ckd = a["MM:AKI"], a["MM:CKD"]
    ck = ckd["assessment"]
    ckd_st = "MET" if ck == "CHRONICITY_CRITERIA_MET" else "ABNORMAL_UNPROVEN" if ck.startswith("ABNORMAL") else "NOT_MET" if ck.startswith("CRITERIA_NOT_MET") else "UNDETERMINED"
    rec_ids = {e.event_id for e in r["_record"].events}
    rows, dangling = 0, 0
    cats, cand, saf = {}, 0, 0
    for b in v["reviews"]:
        for x in b["findings"]:
            rows += 1
            dangling += x["event_id"] not in rec_ids
            cats[x["category"]] = cats.get(x["category"], 0) + 1
        cand += len(b["differential"]["candidates"])
    saf = len(v["safety"]["items"])
    met_held = sum(1 for x in v["safety"]["items"] if "metformin" in x["action"]) if r["_record"].fact("on_metformin").value != "TRUE" else 0
    return {"F_AKI": MEDMAP_AKI.get(aki["assessment"], "UNDETERMINED"), "F_AKI_raw": aki["assessment"], "F_AKI_stage": (aki["severity"] or {}).get("stage_at_least"),
            "F_CKD": ckd_st, "F_G": (ckd["gfr_category"] or [None])[0], "F_A": (ckd["albuminuria_category"] or [None])[0],
            "G_reviews": len(v["reviews"]), "G_leaks": len(v["hypothesis_leaks"]), "G_finding_rows": rows, "G_dangling_ids": dangling, "G_categories": cats,
            "G_candidates": cand, "G_safety_items": saf, "G_safety_metformin_without_record": met_held,
            "G_pending_info": sum(len(b.get("pending_information") or []) for b in v["reviews"]),
            "interp_issues": sorted({x[0] for x in (r["extra_report"].issues or [])}) if r.get("extra_report") else []}


def info_eval(case, T, T2, IS, RN):
    """H: 방식 B·C·D 비교 + 후향 순차 공개(T → T2). 실제 결과만 사용(가정 입력은 조건부 판단 변화 평가 안에서만 — 저장 안 함)."""
    try:
        v, r = RN.run_case(case, T)
        cands = IS.candidates(v, r)
        kb = IS.RV.items_kb()["items"]
        b_states = {k: IS.info_state(k, kb[k], v, r)["state"] for k in cands if k in kb}
        sC = IS.select(case, T, v, r, what_if=False)
        sD = IS.select(case, T, v, r, what_if=True)
        re = IS.reevaluate(case, T, case, T2)
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__}

    def stats(listed, allc):
        st = {x["item"]: (x["info_state"]["state"], x["repeat_required"]) for x in allc}
        return {"n": len(listed), "rerequest_valid": sum(1 for i in listed if st.get(i, ("", True))[0] == "VALID_RESULT" and not st.get(i, ("", True))[1]),
                "pending_rerecommend": sum(1 for i in listed if st.get(i, ("",))[0] == "PENDING")}
    b_list = list(cands)
    B = {"n": len(b_list), "rerequest_valid": sum(1 for k in b_list if b_states.get(k) == "VALID_RESULT" and not cands[k]["repeat_required"]),
         "pending_rerecommend": sum(1 for k in b_list if b_states.get(k) == "PENDING")}
    C = stats([x["item"] for x in sC["top"] + sC["safety"]], sC["all_candidates"])
    D = stats([x["item"] for x in sD["top"] + sD["safety"]], sD["all_candidates"])
    aki_met = any(b["concept"] == "MM:AKI" and b["existence"]["status"] == "CRITERIA_MET" for b in v["reviews"])
    repeat_kept = aki_met and any(x["item"] == "REPEAT_SCR" and x["repeat_required"] for x in sD["all_candidates"])
    performed = {}
    concepts = {"REPEAT_SCR": "RAW:CREATININE", "UACR": "RAW:UACR", "ELECTROLYTES_ACIDBASE": "RAW:POTASSIUM", "PAST_EGFR": None, "PAST_SCR": None}
    later = [it for it in case["items"] if T < it["collected_at"] <= T2]
    shown = {x["item"] for x in sD["top"] + sD["safety"]}
    for x in sD["all_candidates"]:                         # 후보 전체(표시 여부 함께) — 후향 공개는 '실제로 (T, T2] 에 결과가 생겼는가'만
        c = concepts.get(x["item"], "NA")
        if c == "NA" or c is None:
            performed[x["item"]] = "NOT_ASSESSABLE"
        else:
            code = {"RAW:CREATININE": "LOINC:2160-0", "RAW:UACR": "LOINC:9318-7", "RAW:POTASSIUM": "LOINC:2823-3"}[c]
            performed[x["item"]] = "PERFORMED" if any(it["code"] == code for it in later) else "NOT_PERFORMED"
    performed = {k: (v, k in shown) for k, v in performed.items()}
    return {"B": B, "C": C, "D": D, "D_top": [x["item"] for x in sD["top"]], "D_safety": [x["item"] for x in sD["safety"]], "D_tied_groups": sum(1 for g in sD["top_groups"] if g["tied"]),
            "repeat_kept_when_aki_met": repeat_kept if aki_met else None, "retro_performed": performed,
            "retro_judgment_changed": bool(re["judgment_changes"]), "retro_resolved": re["resolved_or_no_longer_needed"], "retro_newly": re["newly_needed"]}


def cause(a, f, feat):
    """F(또는 기준선) 대 A 불일치 원인 — 사전 등록 순서."""
    if feat["pending_scr"]:
        return "RESULT_PENDING_AT_T"
    if feat.get("umol_present"):
        return "UMOL_CONVERSION"
    if feat["same_time_conflict"]:
        return "SAME_TIME_CONFLICT"
    if not feat["prior_le_7d"] and feat["prior_le_180d"]:
        return "OLDER_BASELINE_ONLY"
    if f == "ERROR":
        return "ENGINE_EXCEPTION"
    return "UNEXPLAINED"
