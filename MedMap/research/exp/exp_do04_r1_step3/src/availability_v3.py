"""원천 정보 가용성 분류 v3(FINAL PHASE A-E). v2(availability.py) 보존.

v2 결함: 원천 행이 없으면 검색 범위와 무관하게 SOURCE_ABSENT(호출자가 tables_checked=True 를 고정 전달). 구조화 위치가 없는 항목·검색을 구현하지 않은 항목도 ABSENT.
v3 규칙(주 상태 = 처음 실패한 단계, 추가 사유는 secondary 에 모두 보존):
  SOURCE_UNCHECKED   검색 미구현(SEARCH_NOT_IMPLEMENTED) / 정의된 테이블 일부를 읽지 않음(TABLE_NOT_LOADED) / 판단 시점에 쓸 수 있는 원천 중 미검색이 남음(PARTIAL_SCOPE)
  SOURCE_ABSENT      정의된 검색 범위(scope)를 모두 읽었고 원천 행 없음 — scope 를 증거로 함께 반환
  TIME_UNCERTAIN     원천 행이 모두 시각 없음
  NOT_APPLICABLE     원천 행이 모두 판단 시점 이후 / 문맥상 현재 환자 사실이 아님(과거·가족·조건부·의심·평가 요청)
  EXTRACTION_MISSING 판단 시점 이전 원천 행이 있으나 추출 안 됨
  MAPPING_MISSING    추출했으나 표준·검사 개념 연결 없음
  METADATA_MISSING   단위·방법·기준·체계·검체·검사 종류 부족
  RULE_MISSING       해석 가능하나 그 개념을 쓰는 실행 가능 규칙 없음(또는 사양이 보존 전용)
  AVAILABLE          사실값(TRUE/FALSE)이 판단에 쓰일 수 있음
"""
from __future__ import annotations

from .availability import ENGINE, METADATA_REASONS
from .spec import ITEMS

CTX_NOT_CURRENT = ("HISTORICAL", "NOT_PATIENT", "CONDITIONAL", "UNCERTAIN", "NOT_EVALUATED")


def _raw(rec, item):
    if item == "TROPONIN":
        return [e for e in rec.events if e.concept.startswith("RAW:TROPONIN")]
    return [e for e in rec.events if e.concept == f"RAW:{item}"]


def classify(item, audit, scope, rec, T, kb, result):
    a = audit[item]
    sc = scope[item]
    lits = ENGINE[item]
    src = a["source_rows"]
    sec = []
    lv = dict(L0=False, L1=False, L2=False, L3=False, L4=False, L5a=False, L5b=False, L5c=False)
    users = [r for r in kb.rules if r.status == "ACTIVE" and r.kind != "CONTEXT" and {x.lstrip("-") for x in r.premises + r.conditions} & set(lits)]
    lv["L5a"] = bool(users)
    if not users:
        sec.append("RULE_MISSING:NO_ACTIVE_RULE_USES_CONCEPT")
    usable_unsearched = [x for x in sc["not_searched"] if "사용 불가" not in x[2]]
    if usable_unsearched:
        sec.append("PARTIAL_SCOPE:" + ",".join(f"{d}.{t}" for d, t, _ in usable_unsearched))
    sec += [f"AUDIT:{x}" for x in a.get("issues", [])]

    def done(st, why=""):
        return dict(status=st, why=why, levels=lv, secondary=[s for s in sec if not s.startswith(st)], scope=sc)
    if not sc["search_implemented"]:
        return done("SOURCE_UNCHECKED", "SEARCH_NOT_IMPLEMENTED" + (f"|STRUCTURAL:{sc['structural']}" if sc.get("structural") else ""))
    if not src:
        if not sc["complete"]:
            return done("SOURCE_UNCHECKED", "TABLE_NOT_LOADED:" + ",".join(t["table"] for t in sc["searched"] if not t["loaded"]))
        if usable_unsearched:
            return done("SOURCE_UNCHECKED", "PARTIAL_SCOPE_NO_ROWS_IN_SEARCHED_PART")
        return done("SOURCE_ABSENT", "SCOPE_FULLY_SEARCHED_NO_ROWS")
    if not sc["complete"]:
        sec.append("PARTIAL_SCOPE:TABLE_NOT_LOADED")
    if all(t is None for _, t in src):
        return done("TIME_UNCERTAIN", "SOURCE_ROWS_WITHOUT_TIME")
    if all(t is not None and t > T for _, t in src):
        return done("NOT_APPLICABLE", "AVAILABLE_AFTER_T")
    lv["L0"] = True
    if any(t is None for _, t in src):
        sec.append("TIME_UNCERTAIN:SOME_SOURCE_ROWS_WITHOUT_TIME")
    if not a["extracted"]:
        sp = [x for x in a.get("issues", []) if x.startswith("SPECIMEN_")]
        if sp:
            return done("METADATA_MISSING", sp[0])                 # 원천 값은 있으나 검체 미확인 → 동맥혈 개념으로 추출하지 않음(값은 별도 사건으로 보존)
        return done("EXTRACTION_MISSING", "NO_ROW_EXTRACTED")
    lv["L1"] = True
    ctx = [x.split(":", 1)[1] for x in a.get("issues", []) if x.startswith("CONTEXT:")]
    present = [e for e in rec.events if e.concept in lits]
    raw = _raw(rec, item)
    if ctx and not present:
        lv["L2"] = lv["L3"] = True
        return done("NOT_APPLICABLE", f"CONTEXT:{ctx[0]}(현재 환자 사실 아님 — 보존만)")
    if not present and not raw:
        return done("MAPPING_MISSING", "NO_STANDARD_CONCEPT_IN_GRAPH")
    lv["L2"] = True
    lv["L3"] = True
    if not present and raw:
        if item == "TROPONIN":
            tc = sorted({dict(e.provenance or ()).get("lab_concept") for e in raw})
            if not any(c and c.endswith("_HS") for c in tc):
                return done("METADATA_MISSING", f"TROPONIN_ASSAY_TYPE_OR_HS_UNKNOWN:{','.join(c or '?' for c in tc)}")
        from md04a import labs as LB
        sp = LB.spec()["concepts"].get(item) or {}
        if item != "TROPONIN" and not sp:
            return done("MAPPING_MISSING", "NO_LAB_SPEC_CONCEPT")
        if item != "TROPONIN" and {it.get("kind") for it in sp.get("interpretations", [])} <= {"PRESERVE"}:
            return done("RULE_MISSING", "LAB_SPEC_PRESERVE_ONLY")
    unc = [dict(e.provenance or ()).get("why") or "" for e in rec.events if e.concept in lits and e.status in ("UNINTERPRETABLE", "UNCERTAIN")]
    known = [l for l in lits if rec.fact(l).value in ("TRUE", "FALSE")]
    lv["L4"] = bool(known)
    if not known:
        if any(any(k in w for k in METADATA_REASONS) for w in unc) or (raw and not present):
            return done("METADATA_MISSING", ";".join(sorted(set(unc)))[:160] or "NO_INTERPRETATION_LITERAL")
        if any(w.startswith("TIME") or "UNCERTAIN" in w for w in unc):
            return done("TIME_UNCERTAIN", "EVENT_TIME_UNCERTAIN")
        return done("METADATA_MISSING", "NOT_INTERPRETABLE")
    if not users:
        return done("RULE_MISSING", "NO_ACTIVE_RULE_USES_CONCEPT")
    ev = result.rule_evals or {}
    lv["L5b"] = any(ev.get((r.module_id, r.rule_id)) is not None and ev[(r.module_id, r.rule_id)].activation == "ACTIVE" for r in users)
    lv["L5c"] = any(result.established.get(f"{r.module_id}/{r.rule_id}") for r in users)
    return done("AVAILABLE")


assert set(ENGINE) == set(ITEMS)
