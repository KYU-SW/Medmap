"""원천 정보 가용성 ↔ 추출·추론 활용 상태 분류(항목 × 판단 시점). 순서대로 첫 해당 상태:
SOURCE_UNCHECKED(원천 테이블을 확인하지 않음) → SOURCE_ABSENT(확인한 허용 테이블에 원천 위치·행 없음) → TIME_UNCERTAIN(원천 행이 모두 시각 없음) →
NOT_APPLICABLE(원천 행이 모두 판단 시점 이후) → EXTRACTION_MISSING(판단 시점 이전 원천 행이 있으나 추출기가 가져오지 않음) →
MAPPING_MISSING(추출했으나 표준 개념·검사 개념으로 연결 안 됨/잘못 합쳐짐) → METADATA_MISSING(해석에 필요한 단위·방법·기준·체계 부족) →
RULE_MISSING(해석 가능하나 그 개념을 쓰는 실행 가능 규칙 없음) → AVAILABLE.
L0 원천(판단 시점 이전) / L1 추출 / L2 표준 개념 / L3 환자 기록 사건 / L4 사실 TRUE·FALSE / L5a 실행 가능 규칙 / L5b 적용 조건 충족 / L5c 성립(근거 연결)."""
from __future__ import annotations

from .spec import ITEMS

METADATA_REASONS = ("UNIT", "METHOD", "REFERENCE", "BASIS", "EQUAL_TO_CUTOFF", "REFERENCE_KIND_NOT_EXCLUSION_CUTOFF", "LAB_FLAG_IS_NOT_CLINICAL_CUTOFF")
ENGINE = {   # 항목 → 엔진에서 보는 개념(literal) 후보
    "COPD_DX": ["dx:MM:COPD"], "PHYSICIAN_COPD_EXAC_HYPOTHESIS": ["hyp:MM:COPD_EXACERBATION"], "CC_DYSPNEA": ["MM:CC_DYSPNEA"],
    "CC_CHEST_PAIN": ["MM:CC_CHEST_PAIN"], "PLEURITIC_CHEST_PAIN": ["MM:PLEURITIC_CHEST_PAIN"], "CC_HEMOPTYSIS": ["MM:CC_HEMOPTYSIS"],
    "CC_LEG_PAIN_OR_SWELLING": ["MM:CC_LEG_PAIN_OR_SWELLING"], "HX_VTE": ["MM:HX_VTE"], "HX_MALIGNANCY": ["MM:HX_MALIGNANCY"],
    "HX_SURGERY_IMMOBILIZATION": ["MM:HX_RECENT_SURGERY_OR_FRACTURE"], "HR": ["MM:HR"], "RR": ["MM:RR"], "SPO2": ["MM:SPO2"], "SBP": ["MM:SBP"], "DBP": ["RAW:DBP"],
    "DDIMER": ["MM:DDIMER_RESULT_NEGATIVE", "MM:DDIMER_RESULT_POSITIVE"], "PRETEST_PROBABILITY": ["MM:PRETEST_NON_HIGH_DOCUMENTED"],
    "BNP": ["MM:BNP_RESULT_ELEVATED", "LAB:BNP_ABOVE_LAB_REFERENCE", "LAB:BNP_WITHIN_LAB_REFERENCE"],
    "NTPROBNP": ["LAB:NTPROBNP_ABOVE_LAB_REFERENCE", "LAB:NTPROBNP_WITHIN_LAB_REFERENCE"],
    "TROPONIN": ["LAB:TROPONIN_ABOVE_ASSAY_REFERENCE", "LAB:TROPONIN_WITHIN_ASSAY_REFERENCE"], "CRP": ["rome_crp_ge_10"], "SAO2": ["rome_sao2_lt_92"],
    "TEMP": ["MM:TEMP"], "CREATININE": ["RAW:CREATININE"], "EGFR": ["egfr_persistent_lt_60_ge_3mo", "egfr_lt_30", "egfr_ge_30", "egfr_lt_45"],
}


def _derived_reasons(rec, lits):
    out = []
    for e in rec.events:
        if e.concept in lits:
            why = dict(e.provenance or ()).get("why") or ""
            out.append((e.status, why))
    return out


def classify(item, audit, rec, T, kb, result, mode, tables_checked=True):
    spec = ITEMS[item]
    lits = ENGINE[item]
    src = audit[item]["source_rows"] if audit else []
    lv = dict(L0=False, L1=False, L2=False, L3=False, L4=False, L5a=False, L5b=False, L5c=False)
    users = [r for r in kb.rules if r.status == "ACTIVE" and r.kind != "CONTEXT" and {x.lstrip("-") for x in r.premises + r.conditions} & set(lits)]
    lv["L5a"] = bool(users)

    def done(st, why=""):
        return st, why, lv
    if not tables_checked:
        return done("SOURCE_UNCHECKED")
    if not spec["src"]:
        return done("SOURCE_ABSENT", "NO_STRUCTURED_SOURCE_LOCATION")
    if not src:
        return done("SOURCE_ABSENT", "NO_SOURCE_ROWS")
    if all(t is None for _, t in src):
        return done("TIME_UNCERTAIN", "SOURCE_ROWS_WITHOUT_TIME")
    if all(t is not None and t > T for _, t in src):
        return done("NOT_APPLICABLE", "AVAILABLE_AFTER_T")
    lv["L0"] = True
    if mode == "01a" and item == "NTPROBNP" and audit[item]["extracted"]:           # v2: 판정 순서 수정(1차는 추출 미지원이 먼저 걸림)
        lv["L1"] = True
        return done("MAPPING_MISSING", "01A_MERGES_NTPROBNP_INTO_BNP")
    supported = spec["extract_v2" if mode == "v2" else "extract_01a"]
    if not supported or not audit[item]["extracted"]:
        return done("EXTRACTION_MISSING", "EXTRACTOR_DOES_NOT_READ" if not supported else "NO_ROW_EXTRACTED")
    lv["L1"] = True
    present = [e for e in rec.events if e.concept in lits]
    raw = [e for e in rec.events if e.concept == f"RAW:{item}"]
    if not present and not raw:
        return done("MAPPING_MISSING", "NO_STANDARD_CONCEPT_IN_GRAPH")
    lv["L2"] = True
    lv["L3"] = bool(present) or bool(raw)
    if not present and raw:                                     # v2: 원 사건은 검사 사양(LOINC)에 연결 — 해석 literal 이 없는 사양이면 해석 규칙 부족
        from md04a import labs as LB
        sp = LB.spec()["concepts"].get(item) or {}
        kinds = {it.get("kind") for it in sp.get("interpretations", [])}
        if not sp:
            return done("MAPPING_MISSING", "NO_LAB_SPEC_CONCEPT")
        if kinds <= {"PRESERVE"}:
            return done("RULE_MISSING", "LAB_SPEC_PRESERVE_ONLY(해석 규칙 없음)")
    unc = [w for s, w in _derived_reasons(rec, lits) if s in ("UNINTERPRETABLE", "UNCERTAIN")]
    known = [l for l in lits if rec.fact(l).value in ("TRUE", "FALSE")]
    lv["L4"] = bool(known)
    if not known:
        if any(any(k in w for k in METADATA_REASONS) for w in unc) or (raw and not present):
            return done("METADATA_MISSING", ";".join(sorted(set(unc)))[:120] or "NO_INTERPRETATION_LITERAL")
        if any(w.startswith("TIME") or "UNCERTAIN" in w for w in unc):
            return done("TIME_UNCERTAIN", "EVENT_TIME_UNCERTAIN")
        return done("METADATA_MISSING", "NOT_INTERPRETABLE")
    if not users:
        return done("RULE_MISSING", "NO_ACTIVE_RULE_USES_CONCEPT")
    ev = result.rule_evals or {}
    lv["L5b"] = any(ev.get((r.module_id, r.rule_id)) is not None and ev[(r.module_id, r.rule_id)].activation == "ACTIVE" for r in users)
    lv["L5c"] = any(result.established.get(f"{r.module_id}/{r.rule_id}") for r in users)
    return done("AVAILABLE")
