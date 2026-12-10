"""BASE-04 검사 해석 확장(범용 + 검사별 분리). renal_interp(BASE-03, 결함 수정본)와 같은 자리(post_interpret)·같은 출력 형식(해석 literal 사건).

공통(모든 검사, 카탈로그 기반): 검사실 참고범위 해석(<개념>_above_lab_ref / _below_lab_ref — 참고범위는 사건에 실린 검사실 값만, 없으면 UNINTERPRETABLE),
  반복 이상 양상(일시·반복 — 감사 정보), 정성 결과 범주(카탈로그 척도).
검사별(출처 있는 것만): AKI 소급 기저치(KDIGO 2012 Case F), 딥스틱 단백·혈액 양성(PP 1.3.1.2 — 경계 B04-OPDEF), ACR 혈뇨 해석 제한(Table 16),
  중탄산 <18 mmol/l(PP 3.10.1, 화학 검사만), 성인 여부(age_ge_18).
판단 시점 이후 결과·정정된 이전 값은 R2 가 이미 거른 rv.usable() 만 쓰므로 소급 기준값도 '가용해진 뒤'에만 쓰인다.
"""
from __future__ import annotations

from collections import Counter
from datetime import timedelta

import b04paths  # noqa: F401
import lab_trend_b04 as TR
import labresult_b04 as LR

INTERP_VERSION = "lab_interp_b04@0.1.0"


def _p(e) -> dict:
    return dict(e.provenance or ())


def interpret(rv, T, demographics=None):
    from md04.patient import Event
    cat = LR.catalog()["concepts"]
    usable = [e for e in rv.usable() if e.kind in ("LAB", "VITAL") and e.concept.startswith("RAW:")]
    by = {}
    for e in usable:
        by.setdefault(e.concept[4:], []).append(e)
    lits, audit = {}, {"patterns": {}, "lab_ref": {}, "status_counts": Counter(), "retro": None, "qualitative": {}}
    for e in usable:
        audit["status_counts"][_p(e).get("b04_status", "NOT_NORMALIZED")] += 1
    # ── 공통: 검사실 참고범위(최신 수치) ──
    for c, evs in sorted(by.items()):
        spec = cat.get(c)
        if not spec or spec.get("kind") not in ("QUANTITATIVE",) or spec.get("canonical_unit") is None and c != "UACR":
            continue
        if c in ("CREATININE", "EGFR", "UACR"):
            continue                                            # 신기능 판정은 질병 기준(renal_interp) — 참고범위 판정과 섞지 않음
        pts = [e for e in evs if e.status == "PRESENT" and isinstance(e.value, (int, float))]
        if not pts:
            continue
        last = max(pts, key=lambda e: (e.observed_at, e.event_id))
        if last.ref_low is None and last.ref_high is None:
            lits[f"{c.lower()}_above_lab_ref"] = ("UNINTERPRETABLE", "REFERENCE_UNKNOWN", (last.event_id,))
            lits[f"{c.lower()}_below_lab_ref"] = ("UNINTERPRETABLE", "REFERENCE_UNKNOWN", (last.event_id,))
        else:
            hi = last.ref_high is not None and last.value > last.ref_high
            lo = last.ref_low is not None and last.value < last.ref_low
            lits[f"{c.lower()}_above_lab_ref"] = ("PRESENT" if hi else ("ABSENT" if last.ref_high is not None else "UNINTERPRETABLE"), f"VALUE={last.value}", (last.event_id,))
            lits[f"{c.lower()}_below_lab_ref"] = ("PRESENT" if lo else ("ABSENT" if last.ref_low is not None else "UNINTERPRETABLE"), f"VALUE={last.value}", (last.event_id,))
        audit["lab_ref"][c] = lits[f"{c.lower()}_above_lab_ref"][:2]
        sp, _pr = TR.series(pts)
        audit["patterns"][c] = TR.abnormal_pattern(sp, lambda p_, e=last: None if (e.ref_high is None and e.ref_low is None) else
                                                   ((e.ref_high is not None and p_.hi > e.ref_high) or (e.ref_low is not None and p_.lo < e.ref_low)))
    # ── 검사별: 중탄산(화학 검사만) ──
    hco3 = [e for e in by.get("BICARBONATE", []) if e.status == "PRESENT" and isinstance(e.value, (int, float))]
    chem = [e for e in hco3 if (e.method or _p(e).get("method")) in (None, "chemistry") and "blood gas" not in str(e.method or _p(e).get("method")).lower()]
    if chem:
        last = max(chem, key=lambda e: (e.observed_at, e.event_id))
        crit = cat["BICARBONATE"]["criteria"]["hco3_lt_18_mmol_l"]
        lits["hco3_lt_18_mmol_l"] = ("PRESENT" if last.value < crit["value"] - TR.EPS else "ABSENT", f"VALUE={last.value}:{crit['location']}", (last.event_id,))
    elif hco3:
        lits["hco3_lt_18_mmol_l"] = ("UNCERTAIN", "ONLY_BLOOD_GAS_TOTAL_CO2(방법 다름)", tuple(e.event_id for e in hco3))
    # ── 검사별: 정성 요검사 ──
    for c, litname in (("URINE_PROTEIN_DIPSTICK", "urine_protein_dipstick_positive"), ("URINE_BLOOD_DIPSTICK", "urine_blood_dipstick_positive")):
        qs = [e for e in by.get(c, []) if e.status == "PRESENT" and isinstance(e.value, str)]
        if not qs:
            continue
        last = max(qs, key=lambda e: (e.observed_at, e.event_id))
        rule = cat[c]["positive_for_rules"]
        st = "PRESENT" if last.value in rule["categories"] else "UNCERTAIN" if last.value in rule["uncertain"] else "ABSENT"
        lits[litname] = (st, f"CATEGORY={last.value}", (last.event_id,))
        audit["qualitative"][c] = [(e.event_id, e.value) for e in qs]
    # ── 검사별: ACR 혈뇨 해석 제한(같은 날 ±24시간) ──
    acr = [e for e in by.get("UACR", []) if e.status == "PRESENT" and isinstance(e.value, (int, float))]
    blood = [e for e in by.get("URINE_BLOOD_DIPSTICK", []) if e.status == "PRESENT" and isinstance(e.value, str)]
    if acr:
        la = max(acr, key=lambda e: (e.observed_at, e.event_id))
        near = [b for b in blood if b.observed_at and abs((b.observed_at - la.observed_at).total_seconds()) <= 24 * 3600]
        pos = [b for b in near if b.value in cat["URINE_BLOOD_DIPSTICK"]["positive_for_rules"]["categories"]]
        unc = [b for b in near if b.value in cat["URINE_BLOOD_DIPSTICK"]["positive_for_rules"]["uncertain"]]
        if pos:
            lits["acr_interpretation_limited_hematuria"] = ("PRESENT", "BLOOD_DIPSTICK_POSITIVE_WITHIN_24H", (la.event_id,) + tuple(b.event_id for b in pos))
        elif unc:
            lits["acr_interpretation_limited_hematuria"] = ("UNCERTAIN", "BLOOD_DIPSTICK_TRACE_WITHIN_24H", (la.event_id,) + tuple(b.event_id for b in unc))
        elif near:
            lits["acr_interpretation_limited_hematuria"] = ("ABSENT", "BLOOD_DIPSTICK_NEGATIVE_WITHIN_24H", (la.event_id,) + tuple(b.event_id for b in near))
    # ── 검사별: AKI 소급 기저치(이후 회복값 — 판단 시점 가용분만) ──
    scr = [e for e in by.get("CREATININE", []) if e.unit == "mg/dL"]
    pts, probs = TR.series(scr, unit="mg/dL")
    if len(pts) >= 2:
        st, r, ids = TR.ratio_to_reference(pts, timedelta(days=7), 1.5, reference="RETROSPECTIVE", index_from=T - timedelta(days=14))
        lits["aki_scr_ge_1_5x_retrospective_baseline"] = ("UNCERTAIN" if st == "INSUFFICIENT" else st, f"RETRO_RATIO={r:.3f}:{st}", ids or tuple(i for p_ in pts for i in p_.ids))
        audit["retro"] = {"status": st, "ratio": round(r, 3), "ids": list(ids)}
    # ── 성인 여부 ──
    if demographics and demographics.get("age") is not None and not demographics.get("capped"):
        lits["age_ge_18"] = ("PRESENT" if demographics["age"] >= 18 else "ABSENT", f"AGE={demographics['age']}", ())
    elif demographics and demographics.get("capped"):
        lits["age_ge_18"] = ("PRESENT", "AGE_DEIDENTIFIED_CAP(≥91)", ())
    av = {e.event_id: (e.available_at or e.observed_at) for e in rv.events}
    out = []
    for name, (st, why, par) in sorted(lits.items()):
        ts = [av.get(i) for i in par if av.get(i) is not None]
        a = min(max(ts), T) if ts else T
        out.append(Event(f"B04:{name}", rv.patient_id, name, st, kind="LAB", observed_at=None, available_at=a,
                         provenance=(("b04_interp", INTERP_VERSION), ("parents", ",".join(par)), ("why", why))))
    audit["literals"] = {k: [v[0], v[1], list(v[2])] for k, v in lits.items()}
    audit["status_counts"] = dict(audit["status_counts"])
    return out, audit
