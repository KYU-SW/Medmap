"""BASE-06 추가 확인 정보 선택(보고 층 — 판단은 기존 엔진 K_B06 + BASE-05/06 검토 결과).

흐름: 검토 결과(미확인 기준·병기 미확인·약화·모순·감별·미설명·안전성 보류) → 필요(need) → 정보 항목(knowledge/info_items_b06.yaml)
 → 항목별 정보 상태(유효·오래됨·대기·불완전·해석 불가·미시행·미확인) → 제외(유효 결과 재사용·결과 대기·전제 조건 없음·3개월 뒤 계획)
 → 조건부 판단 변화(가능한 결과 범주마다 기존 엔진 재실행 — 가정 입력, 확률 없음) → 우선순위 등급(명시 규칙) → 핵심 1~3개 + 안전성 전부.
확률·비용·가중치를 만들지 않는다. '판단이 바뀔 수 있음'과 '기대 정보이득'은 다르다(기대 정보이득은 결과 확률이 없어 계산하지 않음)."""
from __future__ import annotations

from collections import OrderedDict
from datetime import timedelta

import b06paths  # noqa: F401
import cases_b05 as C
import dx_review_b05 as DR
import review_b06 as RV
import runner_b06 as RN

OK = ("RESULTED", "QUALITATIVE")
TEST_KINDS = ("URINE_TEST", "BLOOD_TEST", "REPEAT_TEST", "IMAGING")
REUSE_KINDS = ("EXISTING_RESULT_REVIEW", "RECORD_REVIEW", "MEDICATION_RECORD")     # 기존 정보 재사용(지시 §3 '기존 결과 우선 활용') — 이 밖은 같은 묶음
TIER_LABEL = {"S": "안전성(개수 제한 없음)", 1: "진단 기준 해결(판단 변화 가능)", 2: "병기·감별·지침상 필요한 감시", 3: "원인·합병증 평가", 4: "판단 변화 없음·평가 불가(목록에만)"}


def _p(e):
    return dict(e.provenance or ())


# ── 정보 상태 ──
def info_state(item_id: str, it: dict, v: dict, r) -> dict:
    deps = v["_deps"]
    au = r["extra_report"]
    lits = au.literals if au else {}
    evs = [e for e in deps.events.values() if e.concept in it.get("concepts", []) and deps.node_kind.get(e.event_id) == "ORIGINAL"]
    pend = [e for e in evs if e.status == "PENDING" or _p(e).get("b04_status") == "PENDING"]
    good = [e for e in evs if e.status == "PRESENT" and (_p(e).get("b04_status") in OK or _p(e).get("b04_status") is None)]
    bad = [e for e in evs if e not in good and e not in pend and e.status not in ("NOT_PERFORMED",)]
    notp = [e for e in evs if e.status == "NOT_PERFORMED"]
    ids = lambda xs: sorted(e.event_id for e in xs)   # noqa: E731
    if not it.get("concepts"):
        rec = {x: r["_record"].fact(x).value for x in it.get("resolves", [])}
        known = [x for x, val in rec.items() if val in ("TRUE", "FALSE")]
        return {"state": "VALID_RESULT" if known else "UNKNOWN", "events": [], "detail": rec}
    if item_id == "PAST_SCR":
        why = str((lits.get("aki_scr_ge_1_5x_baseline_7d") or ("", ""))[1])
        if "BASELINE_OLDER" in why:
            return {"state": "STALE", "events": ids(good), "detail": "기저치가 지표 측정 7일보다 오래됨(AKI 정의 창 밖)"}
        if not good or "NO_MEASURED_BASELINE" in why or "SINGLE_SCR" in why:
            return {"state": "UNKNOWN", "events": ids(good), "detail": (why or "크레아티닌 없음") + " — 과거 기록 존재 여부 미확인"}
        return {"state": "VALID_RESULT", "events": ids(good), "detail": why}
    if item_id == "PAST_EGFR":
        ts = sorted(e.observed_at for e in good if e.observed_at)
        if ts and (ts[-1] - ts[0]).days >= 90:
            return {"state": "VALID_RESULT", "events": ids(good), "detail": f"측정 간격 {(ts[-1] - ts[0]).days}일(≥90일 기록 있음)"}
        return {"state": "UNKNOWN", "events": ids(good), "detail": "3개월 이전 eGFR·크레아티닌 기록 없음 — 과거 기록 확인 필요"}
    if item_id == "URINE_OUTPUT" and good:
        issues = [x[0] for x in (au.issues if au else [])]
        st6 = lits.get("aki_uo_lt_0_5_6h", ("",))[0]
        if "WEIGHT_MISSING_UO_NOT_INTERPRETABLE" in issues:
            return {"state": "INCOMPLETE", "events": ids(good), "detail": "체중 없음 — mL/kg/h 해석 불가"}
        if st6 not in ("PRESENT", "ABSENT"):
            return {"state": "INCOMPLETE", "events": ids(good), "detail": str(lits.get("aki_uo_lt_0_5_6h", ("", ""))[1])}
    if pend and (not good or max((e.observed_at for e in pend if e.observed_at), default=None) and
                 max(e.observed_at for e in pend if e.observed_at) >= max(e.observed_at for e in good if e.observed_at)):
        return {"state": "PENDING", "events": ids(pend), "detail": "시행됐으나 결과 미도착(가장 최근 채취가 대기 중)"}
    if good:
        return {"state": "VALID_RESULT", "events": ids(good), "detail": f"{len(good)}건"}
    if bad:
        return {"state": "UNINTERPRETABLE", "events": ids(bad), "detail": ",".join(sorted({str(_p(e).get('b04_status') or e.status) for e in bad}))}
    if notp:
        return {"state": "NOT_PERFORMED", "events": ids(notp), "detail": "시행 안 함(기록)"}
    return {"state": "UNKNOWN", "events": [], "detail": "기록 없음(시행 여부 미확인)"}


# ── 필요 → 후보 ──
def _need(cands, item, wd, purpose, why, rule=None, repeat_required=False, guideline_required=False):
    c = cands.setdefault(item, {"item": item, "needs": [], "repeat_required": False, "guideline_required": False})
    c["needs"].append({"wd": wd, "purpose": purpose, "why": why, "rule": rule})
    c["repeat_required"] = c["repeat_required"] or repeat_required
    c["guideline_required"] = c["guideline_required"] or guideline_required or repeat_required


def _fired(r, rid):
    m, k = rid.split(":", 1)
    ev = (r["_result"].rule_evals or {}).get((m, k))
    return bool(ev and ev.firing == "FIRED")


def _true(r, lit):
    return r["_record"].fact(lit).value == "TRUE"


def candidates(v, r) -> OrderedDict:
    cands = OrderedDict()
    au = r["extra_report"]
    lits = au.literals if au else {}
    issues = [x[0] for x in (au.issues if au else [])]
    for b in v.get("reviews", []):
        wd, con = b["hypothesis_id"], b["concept"]
        crit = {x["literal"]: x for x in b.get("criteria_defined", [])}
        exist = b["existence"]["status"]
        if con == "MM:AKI":
            c7 = crit.get("aki_scr_ge_1_5x_baseline_7d", {})
            if c7.get("status") not in ("PRESENT", "ABSENT"):
                _need(cands, "PAST_SCR", wd, "DIAGNOSIS", f"7일 기저치 기준 미확인({c7.get('why')})", "aki_b03:A02")
            c48 = crit.get("aki_scr_rise_ge_0_3_48h", {})
            if c48.get("status") not in ("PRESENT", "ABSENT"):
                _need(cands, "REPEAT_SCR", wd, "DIAGNOSIS", f"48시간 기준 미확인({c48.get('why')})", "aki_b03:A01", repeat_required=True)
            cuo = crit.get("aki_uo_lt_0_5_6h", {})
            if cuo.get("status") not in ("PRESENT", "ABSENT"):
                _need(cands, "URINE_OUTPUT", wd, "DIAGNOSIS", f"소변량 기준 미확인({cuo.get('why')})", "aki_b03:A03")
            sev = (b.get("subtype_severity") or {}).get("severity") or {}
            for x in sev.get("may_be_higher_due_to_unknown", []):
                if "소변량" in x or "무뇨" in x:
                    _need(cands, "URINE_OUTPUT", wd, "STAGING", f"더 높은 병기 가능 — {x}", "aki_b03:A12/A16/A17")
                elif "신대체요법" in x:
                    _need(cands, "DIALYSIS_HISTORY", wd, "STAGING", f"더 높은 병기 가능 — {x}", "aki_b03:A15")
            if exist == "CRITERIA_MET":
                _need(cands, "REPEAT_SCR", wd, "STAGING", "AKI 충족 — 크레아티닌·소변량으로 병기 감시(Rec 2.3.2)", "aki_b03:A24", repeat_required=True)
                _need(cands, "URINE_OUTPUT", wd, "STAGING", "AKI 충족 — 병기 감시(Rec 2.3.2)", "aki_b03:A24", repeat_required=True)
                for it in ("VOLUME_STATUS", "MEDICATION_HISTORY", "OBSTRUCTION_HISTORY"):
                    _need(cands, it, wd, "CAUSE", "AKI 충족 — 원인 평가(Rec 2.1.3, 문진·신체검사·기록 먼저)", "aki_b03:A20")
                for it in ("URINALYSIS_SEDIMENT", "KIDNEY_ULTRASOUND"):
                    _need(cands, it, wd, "CAUSE", "AKI 원인 특정 검사(의심 표지 있을 때만)", "aki_b03:A22/A23")
                _need(cands, "ELECTROLYTES_ACIDBASE", wd, "SAFETY", "AKI 충족 — 용질 불균형(칼륨·산증) 확인(KDIGO 2012 §5.1)", "KDIGO-AKI-2012 §5.1", guideline_required=True)
        if con == "MM:CKD":
            if exist not in ("CHRONICITY_CRITERIA_MET",):
                _need(cands, "PAST_EGFR", wd, "DIAGNOSIS", f"만성성 미확인({exist})", "ckd04a:K01")
                # BASE-07A E2: CKD 만성성(≥3개월)은 PAST_EGFR 항목(≥90일 기록)으로만 — PAST_SCR 은 AKI 7일 기저치 항목이라 쓰지 않음(이전: 혼용)
            if _fired(r, "ckd04a:C31"):
                _need(cands, "REPEAT_EGFR_ACR_3MO", wd, "DIAGNOSIS", "신장 표지 이상 만성성 미입증 — 3개월 이후 반복(C31)", "ckd04a:C31", repeat_required=True)
            ua = lits.get("uacr_result_available", ("ABSENT",))[0]
            if ua != "PRESENT":
                _need(cands, "UACR", wd, "STAGING" if exist == "CHRONICITY_CRITERIA_MET" else "DIAGNOSIS",
                      "UACR 없음 — CKD 평가는 요 알부민과 GFR 둘 다(PP 1.1.1.1, A 범주·손상 표지)", "ckd04a:C32/CKD-K09", guideline_required=True)
            elif crit.get("acr_ge_30_mg_g_persistent_ge_3mo", {}).get("status") != "PRESENT" and any(lits.get(f"acr_cat_{a}", ("",))[0] == "PRESENT" for a in ("A2", "A3")):
                _need(cands, "UACR", wd, "DIAGNOSIS", "단일·단기 ACR 이상 — 확인 반복(PP 1.3.1.2·1.1.3.1)", "ckd04a:C31", repeat_required=True)
            if (b.get("subtype_severity") or {}).get("staging_withheld"):
                _need(cands, "REPEAT_SCR", wd, "STAGING", "크레아티닌 비정상 상태 — G 범주 보류(KDIGO 2024 pdf 61), 안정 확인 반복", "ckd04a:C10-C15", repeat_required=True)
            if "EGFR_SAME_TIME_CATEGORY_CONFLICT" in issues or "EGFR_CATEGORY_REPORTED_VS_CALCULATED_DIFFER" in issues:
                _need(cands, "LAB_REPORT_REVIEW", wd, "INTERPRETATION", "보고 eGFR 과 계산 eGFR 범주 충돌 — 보고 식·검체 확인", None)
            if exist == "CHRONICITY_CRITERIA_MET":
                _need(cands, "ELECTROLYTES_ACIDBASE", wd, "SAFETY", "CKD — 칼륨·중탄산(PP 3.10·3.11)", "KDIGO-CKD-2024 PP 3.10·3.11", guideline_required=True)
        for d in b["differential"]["candidates"]:
            if d["candidate"] == "MM:AKI":
                _need(cands, "REPEAT_SCR", wd, "DIFFERENTIAL", "감별 AKI: 48시간·7일 변화 확인", d.get("why"), repeat_required=True)
                _need(cands, "URINE_OUTPUT", wd, "DIFFERENTIAL", "감별 AKI: 소변량 기준", d.get("why"))
            elif d["candidate"] == "MM:CKD":
                _need(cands, "PAST_EGFR", wd, "DIFFERENTIAL", "감별 CKD: 과거 eGFR(≥3개월)", d.get("why"))
            elif d.get("origin") == "UNEXPLAINED_FINDING":
                _need(cands, f"DIFFERENTIAL_WORKUP:{d['candidate']}", wd, "DIFFERENTIAL", f"미설명 소견 {d['supporting_findings']} → {d['candidate']} 등록 관계", ",".join(d.get("rules", [])))
        for f in b["findings"]:
            if f["category"] == "G":
                _need(cands, "LAB_REPORT_REVIEW", wd, "INTERPRETATION", f"{f['event_id']} 해석 불가({f['contract_status']}) — 원 보고 단위·방법 확인", "labresult_b04")
    if "do:ORDER_TEST:quantify_acr_or_pcr" in r["final_actions"] and lits.get("uacr_result_available", ("ABSENT",))[0] != "PRESENT":
        wd0 = v["reviews"][0]["hypothesis_id"] if v.get("reviews") else "-"
        _need(cands, "UACR", wd0, "DIAGNOSIS", "요 딥스틱 단백 양성 — 정량(ACR·PCR) 확인(PP 1.3.1.2, L01)", "ckd04a:L01", guideline_required=True)
    if "URINE_OUTPUT" in cands and any(x[0] == "WEIGHT_MISSING_UO_NOT_INTERPRETABLE" for x in (au.issues if au else [])):
        _need(cands, "BODY_WEIGHT", cands["URINE_OUTPUT"]["needs"][0]["wd"], "DIAGNOSIS", "소변량 기록은 있으나 체중 없음 — mL/kg/h 해석 전제(소변량 기준을 가능하게 함)", "aki_b03:A03")
    for h in v.get("safety", {}).get("held_for_context", []):
        _need(cands, h["missing_item"], "SAFETY", "SAFETY", h["why"], h["rule"])
    for it in v.get("safety", {}).get("items", []):
        if it["rule"] == "renal_safety_b03:SF02":
            _need(cands, "SCR_BEFORE_CONTRAST", "SAFETY", "SAFETY", "조영 예정 + 크레아티닌 없음(SF02)", it["rule"])
    return cands


# ── 조건부 판단 변화(가정 입력) ──
def _latest_scr(r):
    pts = (r["extra_report"].series or {}).get("scr_points", []) if r.get("extra_report") else []
    return pts[-1] if pts else None


def scenarios(item: str, v, r, T):
    """가능한 결과 범주(지침 경계값 기준). 반환 [(이름, 가정 입력 목록)] 또는 (None, 평가 불가 사유)."""
    from datetime import datetime
    last = _latest_scr(r)
    off = (C.T0 - T).total_seconds() / 3600            # 사례 빌더 시각은 T0 기준 — 가정 입력은 판단 시점 T 기준으로 놓는다
    weight_known = any(e.concept == "RAW:BODY_WEIGHT" and e.status == "PRESENT" for e in v["_deps"].events.values())
    if item == "PAST_SCR":
        if not last:
            return None, "현재 크레아티닌 없음 — 비교 기준 없음"
        val, t = last[1], datetime.fromisoformat(last[0])
        h = (C.T0 - t).total_seconds() / 3600 + 72
        return [(f"7일 안 기저치 비 {k}", [C.scr(f"HYP_base_{k}", round(val / f, 3), h=h)]) for k, f in (("<1.5", 1.2), ("1.5–2.0", 1.6), ("2.0–3.0", 2.5), ("≥3.0", 3.2))], None
    if item == "REPEAT_SCR":
        if not last:
            return None, "이전 크레아티닌 없음 — 첫 측정은 비교 기준 시작점(판단 변화 평가 불가)"
        val = last[1]
        return [(k, [C.scr(f"HYP_rep_{i}", round(x, 3), h=off + 0.5, avail_at=T)]) for i, (k, x) in enumerate((("변화 없음", val), ("+0.3 mg/dL", val + 0.3), ("2배", val * 2)))], None
    if item == "URINE_OUTPUT":
        if any(e.concept == "RAW:URINE_OUTPUT" for e in v["_deps"].events.values()):
            return None, "기존 소변량 기록과 겹침 — 가정 구간을 만들지 않음(부분 기록은 기록 확인 먼저)"
        wts = [e for e in v["_deps"].events.values() if e.concept == "RAW:BODY_WEIGHT" and e.status == "PRESENT" and isinstance(e.value, (int, float))]
        # BASE-07A E1: 실제 체중이 있으면 그 체중으로 부피를 정한다(이전: 항상 70 kg — 실제 체중과 다르면 범주가 어긋남). 없을 때만 범주 정의용 가정 체중 70 kg
        W = float(max(wts, key=lambda e: (e.observed_at, e.event_id)).value) if wts else 70.0
        wt = [] if weight_known else [C.wt("HYP_wt", W, d=off / 24 + 1)]
        note = "" if weight_known else "(체중도 미상 — 소변량+체중 함께 필요, 범주는 mL/kg/h 비율로만 정의)"
        def blk(tag, hours, rate):
            return C.uo_block(f"HYP_uo_{tag}_", hours + off, hours, rate * W)
        return [(f"≥0.5 mL/kg/h 8h{note}", blk("n", 8, 0.8) + wt), (f"<0.5 mL/kg/h 8h{note}", blk("a", 8, 0.4) + wt), (f"<0.5 mL/kg/h 13h{note}", blk("b", 13, 0.4) + wt),
                (f"<0.3 mL/kg/h 25h{note}", blk("c", 25, 0.2) + wt), (f"무뇨 13h{note}", blk("d", 13, 0.0) + wt)], None
    if item == "BODY_WEIGHT":
        uo = [e for e in v["_deps"].events.values() if e.concept == "RAW:URINE_OUTPUT" and e.status == "PRESENT" and isinstance(e.value, (int, float))]
        if not uo:
            return None, "소변량 기록 없음 — 체중 단독은 판단을 바꾸지 않음(URINE_OUTPUT 과 함께 평가)"
        mlh = sum(e.value for e in uo) / len(uo)            # 기록 구간(1시간 단위 가정 아님 — 평균 부피/구간)
        out, dropped = [], []
        lo, hi = 20, 350                                       # 카탈로그 BODY_WEIGHT review 경계(B04-OPDEF) 밖 체중은 의학적으로 비현실 → 시나리오 제외
        for k, rate in (("≥0.5 mL/kg/h 가 되는 체중", 0.8), ("<0.5 mL/kg/h 가 되는 체중", 0.4), ("<0.3 mL/kg/h 가 되는 체중", 0.2)):
            W = round(mlh / rate, 1) if rate else None
            (out if W and lo <= W <= hi else dropped).append((f"{k}({W} kg)", [C.wt(f"HYP_w_{rate}", W, d=off / 24 + 0.5)]) if W and lo <= W <= hi else f"{k}: {W} kg(범위 밖)")
        if not out:
            return None, f"가능한 체중 범위({lo}–{hi} kg)에서 범주 변화 시나리오 없음: {dropped}"
        return out, None
    if item == "UACR":
        return [(f"{k} mg/g", [C.lab(f"HYP_uacr_{i}", "UACR", x, "mg/g", h=off + 0.5, avail_at=T)]) for i, (k, x) in enumerate((("<30", 15), ("30–300", 100), (">300", 400)))], None
    if item == "PAST_EGFR":
        if not last:
            return None, "현재 크레아티닌 없음"
        val, t = last[1], datetime.fromisoformat(last[0])
        h = (C.T0 - t).total_seconds() / 3600 + 24 * 120
        return [("120일 전 eGFR <60(같은 크레아티닌)", [C.scr("HYP_old_same", val, h=h)]), ("120일 전 eGFR ≥60(크레아티닌 0.7)", [C.scr("HYP_old_low", 0.7, h=h)])], None
    if item == "DIALYSIS_HISTORY":
        return [("신대체요법 시작 기록 있음", [C.flag("HYP_krt", "KRT_INITIATED", off + 1)]), ("시작 기록 없음", [C.flag("HYP_krt0", "KRT_INITIATED", off + 1, status="ABSENT")])], None
    if item == "MEDICATION_HISTORY":
        return [("메트포르민 복용", [C.flag("HYP_met", "ON_METFORMIN", off + 1)]), ("신독성 약물 노출", [C.flag("HYP_ntx", "NEPHROTOXIC_DRUG_EXPOSURE", off + 1)]),
                ("둘 다 없음(기록)", [C.flag("HYP_met0", "ON_METFORMIN", off + 1, status="ABSENT"), C.flag("HYP_ntx0", "NEPHROTOXIC_DRUG_EXPOSURE", off + 1, status="ABSENT")])], None
    if item == "VOLUME_STATUS":
        return [("저관류 의심", [C.flag("HYP_hypo", "CAUSE_SUSPECTED_KIDNEY_HYPOPERFUSION", off + 1)]), ("의심 없음", [C.flag("HYP_hypo0", "CAUSE_SUSPECTED_KIDNEY_HYPOPERFUSION", off + 1, status="ABSENT")])], None
    if item == "OBSTRUCTION_HISTORY":
        return [("폐쇄 의심", [C.flag("HYP_obs", "CAUSE_SUSPECTED_URINARY_OBSTRUCTION", off + 1)]), ("의심 없음", [C.flag("HYP_obs0", "CAUSE_SUSPECTED_URINARY_OBSTRUCTION", off + 1, status="ABSENT")])], None
    if item == "ELECTROLYTES_ACIDBASE":
        return [("칼륨 > 참고 상한", [C.lab("HYP_k", "K", 6.0, "mEq/L", h=off + 0.5, ref=(3.5, 5.1), avail_at=T)]), ("칼륨 정상", [C.lab("HYP_k0", "K", 4.2, "mEq/L", h=off + 0.5, ref=(3.5, 5.1), avail_at=T)])], None
    if item == "REPEAT_EGFR_ACR_3MO":
        return None, "3개월 이후에만 얻을 수 있음 — 현재 시점 판단 변화 평가 대상 아님(계획 항목)"
    if item in ("KIDNEY_ULTRASOUND", "URINALYSIS_SEDIMENT"):
        return None, "결과를 소비하는 실행 규칙 없음(원인 판정 규칙 미구현) — 지식 부족으로 가치 평가 불가"
    if item.startswith("DIFFERENTIAL_WORKUP:"):
        return None, "해당 질환 진단 기준 검토 표 미구현 — 지식 부족으로 가치 평가 불가"
    if item in ("LAB_REPORT_REVIEW", "PENDING_RESULT", "SCR_BEFORE_CONTRAST"):
        return None, "기존 결과·보고 확인 또는 안전성 확인 — 결과 범주 시나리오 없음(확인 자체가 목적)"
    return None, "시나리오 미정의"


def judgment_view(v) -> dict:
    out = {}
    for b in v.get("reviews", []):
        sev = b.get("subtype_severity", {}) or {}
        out[b["concept"]] = {"existence": b["existence"]["status"], "criteria_met": sorted(b["criteria_met"]),
                             "aki_stage": (sev.get("severity") or {}).get("stage_at_least") if b["concept"] == "MM:AKI" else None,
                             "gfr": sev.get("gfr_category"), "acr": sev.get("albuminuria_category"), "staging_withheld": bool(sev.get("staging_withheld")),
                             "contradictions": [d["rule"] for d in b["contradicting"]], "differential": sorted(d["candidate"] for d in b["differential"]["candidates"]),
                             "unexplained": sorted(x["event_id"] for x in b["unexplained"] if not x["event_id"].startswith("HYP_")),
                             "risk_context": sorted(v.get("_risk", {}).get(b["concept"], []))}
    out["_safety"] = sorted({i["action"] for i in v.get("safety", {}).get("items", [])} | {h["rule"] + ":HELD" for h in v.get("safety", {}).get("held_for_context", [])})
    out["_cause_actions"] = sorted(a for a in v.get("_final_actions", []) if "CONSIDER:kidney" in a or "urine_sediment" in a or "evaluate_ci" in a)
    return out


def jview(v, r):
    risk = {c: d.get("risk_context", []) for c, d in r["assessment"]["diseases"].items()}
    return judgment_view(dict(v, _final_actions=list(r["final_actions"]), _risk=risk))


def _diff(a, b):
    ch = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            if isinstance(a.get(k), dict) and isinstance(b.get(k), dict):
                ch += [f"{k}.{f}: {a[k].get(f)} → {b[k].get(f)}" for f in sorted(set(a[k]) | set(b[k])) if a[k].get(f) != b[k].get(f)]
            else:
                ch.append(f"{k}: {a.get(k)} → {b.get(k)}")
    return ch


def conditional_value(case, T, item, v, r):
    sc, why = scenarios(item, v, r, T)
    if sc is None:
        return {"status": "NOT_EVALUABLE", "reason": why, "scenarios": []}
    base = jview(v, r)
    rows = []
    for name, extra in sc:
        v2, r2 = RN.run_case(case, T, extra_items=extra)
        jv = jview(v2, r2)
        rows.append({"scenario": name, "changes": _diff(base, jv)})
    any_change = any(x["changes"] for x in rows)
    return {"status": "CHANGES_JUDGMENT" if any_change else "NO_CHANGE_ANY_SCENARIO", "scenarios": rows,
            "note": "가능한 결과 범주별 판단 변화(가정 입력 — 실제 결과 아님). 결과 확률을 모르므로 기대 정보이득은 계산하지 않음"}


# ── 우선순위 ──
def _prereq_ok(it, r, v=None):
    pq = it.get("prerequisite")
    if not pq:
        return True, None
    ok = False
    for k in ("any_true", "or_literal_true"):
        if any(_true(r, x) for x in pq.get(k, [])):
            ok = True
    for k in ("rule_fired", "or_rule_fired", "rule_fired_any"):
        if any(_fired(r, x) for x in pq.get(k, [])):
            ok = True
    for st in pq.get("any_state", []):                  # 엔진이 도출한 상태(규칙 결론)는 기록 사실이 아니라 발화 규칙으로 확인
        if r["_record"].fact(st).value == "TRUE" or (v is not None and v["_deps"].fired_by_concl.get(st)):
            ok = True
    return ok, None if ok else f"전제 조건 없음({pq})"


def select(case, T, v=None, r=None, *, what_if=True):
    if v is None:
        v, r = RN.run_case(case, T)
    kb = RV.items_kb()
    items = kb["items"]
    order = kb["kind_order"]
    cands = candidates(v, r)
    pending = []
    full, excluded, planned = [], [], []
    for iid, c in cands.items():
        it = items.get(iid) or {"label": f"감별 질환 확인({iid.split(':', 1)[-1]})", "kind": "RECORD_REVIEW", "purposes": ["DIFFERENTIAL"], "concepts": [], "resolves": [],
                                "source": {"id": "-", "location": "기존 모듈 규칙(needs.rule)"}, "note": "질환 진단 기준 검토 표 미구현"}
        st = info_state(iid, it, v, r) if iid in items else {"state": "UNKNOWN", "events": [], "detail": "-"}
        ok, pre_why = _prereq_ok(it, r, v)
        row = {"item": iid, "label": it["label"], "kind": it["kind"], "info_state": st, "needs": c["needs"], "repeat_required": c["repeat_required"],
               "guideline_required": c["guideline_required"],
               "purposes": sorted({n["purpose"] for n in c["needs"]}), "resolves": it.get("resolves", []), "requires": it.get("requires", []),
               "source": it.get("source"), "note": it.get("note"), "distinguishes": it.get("distinguishes", [])}
        if not ok:
            excluded.append({**row, "excluded_reason": pre_why})
            continue
        if it.get("timing") == "FUTURE_ONLY":
            planned.append({**row, "excluded_reason": "3개월 이후 계획 — 지금 시행·평가 대상 아님"})
            continue
        if st["state"] == "PENDING":
            pending.append({**row, "action": "결과 도착 확인(재시행 권고 안 함)"})
            excluded.append({**row, "excluded_reason": "결과 대기 중 — 즉시 반복 권고 안 함"})
            continue
        if iid == "URINE_OUTPUT" and st["state"] == "INCOMPLETE" and "체중" in str(st["detail"]) and "BODY_WEIGHT" in cands:
            excluded.append({**row, "excluded_reason": "소변량 기록은 있음 — 체중 확인(BODY_WEIGHT)으로 해석, 소변량 재측정 권고 안 함"})
            continue
        if st["state"] == "VALID_RESULT" and not c["repeat_required"] and "SAFETY" not in row["purposes"]:
            excluded.append({**row, "excluded_reason": "유효한 기존 결과 있음 — 기존 결과 활용"})
            continue
        if st["state"] == "VALID_RESULT" and "SAFETY" in row["purposes"] and not c["repeat_required"] and iid in ("ELECTROLYTES_ACIDBASE",):
            excluded.append({**row, "excluded_reason": "유효한 기존 결과 있음 — 기존 결과 활용(안전성 검토는 결과로)"})
            continue
        row["reuse_existing"] = it["kind"] in ("EXISTING_RESULT_REVIEW", "RECORD_REVIEW", "MEDICATION_RECORD") or st["state"] in ("STALE", "UNINTERPRETABLE", "INCOMPLETE")
        row["new_test_needed"] = it["kind"] in TEST_KINDS and st["state"] not in ("VALID_RESULT",) or (it["kind"] in TEST_KINDS and c["repeat_required"])
        row["conditional_value"] = conditional_value(case, T, iid, v, r) if what_if else {"status": "NOT_RUN"}
        full.append(row)
    for row in full:
        cvs = row["conditional_value"]["status"]
        p = set(row["purposes"])
        ch = " ".join(x for s in row["conditional_value"].get("scenarios", []) for x in s["changes"])
        if "SAFETY" in p and any(n["wd"] == "SAFETY" or n["rule"] for n in row["needs"] if n["purpose"] == "SAFETY"):
            tier = "S"                                # BASE-07A E3: 지침 근거 안전성 확인(전해질 포함)은 판단 변화와 무관하게 안전성 목록(이전: 전해질 제외 → 판단 변화 없으면 4등급)
        elif cvs == "CHANGES_JUDGMENT" and ("existence" in ch or "criteria_met" in ch) and "DIAGNOSIS" in p:
            tier = 1
        elif cvs == "CHANGES_JUDGMENT" and (p & {"STAGING", "DIFFERENTIAL", "DIAGNOSIS"}):
            tier = 2
        elif (row["repeat_required"] or row["guideline_required"]) and (p & {"STAGING", "DIAGNOSIS", "DIFFERENTIAL"}):
            tier = 2                                  # 지침상 필요한 반복(감시) — 판단 변화가 없어도 지침 근거로 유지
        elif p & {"CAUSE", "SAFETY", "INTERPRETATION"} and cvs != "NO_CHANGE_ANY_SCENARIO":
            tier = 3
        elif "INTERPRETATION" in p:
            tier = 3
        else:
            tier = 4
        row["tier"] = tier
        row["tier_label"] = TIER_LABEL[tier]
        row["tier_basis"] = {"conditional_value": cvs, "purposes": sorted(p), "repeat_required": row["repeat_required"], "guideline_required": row["guideline_required"]}
    # BASE-07A E5: 순위 근거는 (등급, 기존 정보 재사용 여부)뿐 — 같은 묶음 안은 '동순위'(항목 id·행동 종류 순서로 자르지 않음)
    reuse = lambda x: 0 if x["kind"] in REUSE_KINDS else 1                     # noqa: E731
    rank = lambda x: ((0 if x["tier"] == "S" else x["tier"]), reuse(x))         # noqa: E731
    full.sort(key=lambda x: (rank(x), x["item"]))                               # 항목 id 는 표시 순서만(순위 아님)
    safety = [x for x in full if x["tier"] == "S"]
    groups = []
    for x in [y for y in full if y["tier"] in (1, 2, 3)]:
        if groups and groups[-1]["rank"] == rank(x):
            groups[-1]["items"].append(x)
        else:
            groups.append({"rank": rank(x), "items": [x]})
    top, top_groups = [], []
    for g in groups:
        if top and len(top) + len(g["items"]) > 3:
            break
        top += g["items"]
        top_groups.append({"tier": g["rank"][0], "reuse_existing": g["rank"][1] == 0, "items": [y["item"] for y in g["items"]], "tied": len(g["items"]) > 1,
                           "note": "동순위 — 근거 있는 세부 순위 없음" if len(g["items"]) > 1 else None})
        if len(top) >= 3:
            break
    for x in full:
        x["also_resolves"] = sorted({f"{n['wd']}:{n['purpose']}" for n in x["needs"]})
        x["same_tier_unranked_by_cost"] = x["kind"] in TEST_KINDS
    contra = [{"wd": b["hypothesis_id"], "rule": d["rule"], "claim": d["claim"], "observed": d["observed"],
               "info_needed": "없음 — 관측으로 결정된 모순(추가 정보로 바뀌지 않음, 의사 재검토 대상)"} for b in v.get("reviews", []) for d in b["contradicting"]]
    return {"as_of": T.isoformat(), "contradictions": contra, "top": [_present(x) for x in top], "top_groups": top_groups, "safety": [_present(x) for x in safety], "pending_results": pending,
            "planned_future": planned, "all_candidates": full, "excluded": excluded,
            "policy": "우선순위 = 명시 규칙(안전성 S → 진단 기준 해결 1 → 병기·감별·지침 감시 2 → 원인·합병증·해석 3 → 판단 변화 없음 4), 같은 등급 안은 기존 정보 재사용 먼저. "
                      "비용·시간·침습성 출처 없음 → 새 검사끼리는 동순위. 검사 자동 주문·투약 결정 없음."}


def _present(x):
    cv = x["conditional_value"]
    return {"item": x["item"], "label": x["label"], "kind": x["kind"], "tier": x["tier"], "why": [f"[{n['purpose']}] {n['why']}" for n in x["needs"]],
            "criteria_resolvable": x["resolves"], "may_change": sorted({c for s in cv.get("scenarios", []) for c in s["changes"]})[:12],
            "value_status": cv["status"], "value_note": cv.get("reason") or cv.get("note"), "related_differential": x["distinguishes"],
            "safety_importance": "높음(별도 표시)" if x["tier"] == "S" else ("관련" if "SAFETY" in x["purposes"] else "-"),
            "resolvable_by_existing_record": x.get("reuse_existing"), "new_test_needed": x.get("new_test_needed"),
            "info_state": x["info_state"]["state"], "conditions_limits": [y for y in (x.get("note"),) if y] + ([f"필요: {x['requires']}"] if x.get("requires") else []),
            "source": x["source"]}


def reevaluate(case_before, T_before, case_after, T_after):
    """새 정보 입력 전·후 비교. 미래 정보는 각 시점 T 의 엔진 시간 정책이 거른다."""
    v0, r0 = RN.run_case(case_before, T_before)
    v1, r1 = RN.run_case(case_after, T_after)
    s0, s1 = select(case_before, T_before, v0, r0), select(case_after, T_after, v1, r1)
    j0, j1 = jview(v0, r0), jview(v1, r1)
    c0 = {x["item"]: x for x in s0["all_candidates"]}
    c1 = {x["item"]: x for x in s1["all_candidates"]}
    return {"judgment_changes": _diff(j0, j1),
            "resolved_or_no_longer_needed": sorted(set(c0) - set(c1)), "newly_needed": sorted(set(c1) - set(c0)),
            "tier_changes": {k: (c0[k]["tier"], c1[k]["tier"]) for k in set(c0) & set(c1) if c0[k]["tier"] != c1[k]["tier"]},
            "top_before": [x["item"] for x in s0["top"]], "top_after": [x["item"] for x in s1["top"]],
            "safety_before": [x["item"] for x in s0["safety"]], "safety_after": [x["item"] for x in s1["safety"]],
            "excluded_after": {x["item"]: x["excluded_reason"] for x in s1["excluded"]}}
