"""검사 해석 계층 v2(EXP-DO-04A-FIX). 04A md04a/labs.py 는 보존하고, 재현된 결함만 고친 새 버전.

고친 결함(재현: phase_a/REPRO_BEFORE_04A_labs.txt)
  1 검사값·기준값 단위 미비교 → 측정 단위와 기준 단위를 각각 받고, UCUM 정의상 같은 물리량(질량 농도) 단위만 환산. FEU↔DDU 환산 안 함
  2 기준값과 같은 값 → 기준 출처의 비교 연산자(negative_if '<' / '<=')로만 판단, 없으면 해석 불가
  3 NaN·inf·음수·bool → 해석 불가(INVALID_VALUE)
  4 검사실 정상 범위 ≠ 임상 배제 기준 → D-dimer 음성 literal(01B R050 이 쓰는 MM:DDIMER_RESULT_NEGATIVE)은 기준 종류가
    VTE_EXCLUSION_CUTOFF 일 때만. LAB_NORMAL_RANGE 면 별도 literal(LAB:DDIMER_WITHIN_LAB_NORMAL)만 만들고 R050 에는 연결 안 함
  5 eGFR 지속: 과거 측정 전부 단위·값·시각 검사, 기간 안에 무효 측정이 있으면 미확인. 3개월은 달력 월(출처 문구 'at least 3 months')
  6 파생 근거 출처: 사용한 모든 원 사건·문서 id, 관측 시간 범위, 가용 시점 = 부모 가용 시점의 최댓값(판단 시점 아님)
  7 lab_concept 와 LOINC 가 다른 검사를 가리키면 해석 불가(CONCEPT_CODE_CONFLICT)
  8 최신 재검 대기 + 이전 확정: 이전 결과를 현재 값으로 쓰지 않되(UNCERTAIN, NEWER_RESULT_PENDING) 이전 사건 id 는 보존
  9 정정·철회: provenance supersedes=<사건 id> / retracted=true → 대상 사건 제외(기록 남김)
데이터에서 관측된 지속성은 임상적 만성질환 확정과 다르다 — 해석 상태에 OBSERVED_PERSISTENCE 로 표시(급성 변화 가능성 배제 안 함).
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
D04A = ROOT.parent / "exp_do04a_knowledge_extension"
if str(D04A) not in sys.path:
    sys.path.insert(0, str(D04A))
from md04a import labs as LB04A  # noqa: E402  (spec 재사용, 코드 무수정)
from md04.patient import Event, PatientRecord  # noqa: E402

RULE_VERSION = "labs_v2@2026-11-25"
MASS_CONC_TO_NG_PER_ML = {"ng/mL": 1.0, "ug/L": 1.0, "µg/L": 1.0, "mg/L": 1000.0, "ug/mL": 1000.0, "µg/mL": 1000.0, "pg/mL": 0.001,
                          "ng/L": 0.001}                  # UCUM 정의상 환산(같은 물리량) — 임상 기준 아님


def convert(value, unit_from, unit_to):
    """같은 단위면 그대로, 둘 다 질량 농도면 정의상 환산, 그 밖은 None(환산 불가)."""
    if unit_from is None or unit_to is None:
        return None
    if unit_from == unit_to:
        return value
    a, b = MASS_CONC_TO_NG_PER_ML.get(unit_from), MASS_CONC_TO_NG_PER_ML.get(unit_to)
    if a is None or b is None:
        return None
    return value * a / b


def valid_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0


def add_months(d: datetime, n: int) -> datetime:
    y, m = d.year + (d.month - 1 + n) // 12, (d.month - 1 + n) % 12 + 1
    import calendar
    day = min(d.day, calendar.monthrange(y, m)[1])
    return d.replace(year=y, month=m, day=day)


@dataclass
class Derived:
    derived_evidence_id: str
    literal: str
    status: str
    parent_evidence_ids: tuple = ()
    source_event_ids: tuple = ()
    source_document_ids: tuple = ()
    patient_key: str = ""
    derivation_rule_id: str = ""
    derivation_rule_version: str = RULE_VERSION
    ontology_version: str = ""
    observed_time_range: tuple = (None, None)
    available_at: object = None
    dependency_type: str = "SUPPORTS"          # SUPPORTS(현재 판단 근거) / RECHECK_ON_UPDATE(갱신 시 재확인할 잠재 의존)
    interpretation_status: str = ""
    derivation_reason: str = ""
    potential_dependencies: tuple = ()


@dataclass
class Audit:
    concept: str
    raw_present: bool = False
    standard_linked: bool = False
    engine_input: bool = False
    literals: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    source_events: set = field(default_factory=set)


def _prov(e):
    return dict(e.provenance or ())


def _concept(e, sp):
    p = _prov(e)
    by_lc = p.get("lab_concept") if p.get("lab_concept") in sp["concepts"] else None
    by_lo = None
    lo = p.get("loinc")
    if lo:
        for name, c in sp["concepts"].items():
            if lo in (c.get("loinc") or []) or lo in (c.get("loinc_by_basis") or {}).values():
                by_lo = name
    if by_lc and by_lo and by_lc != by_lo:
        return by_lc, "CONCEPT_CODE_CONFLICT"
    return (by_lc or by_lo), ""


def interpret(record: PatientRecord, sp: dict | None = None):
    sp = sp or LB04A.spec()
    pid = record.patient_id
    raw = [e for e in record.usable() if e.kind in ("LAB", "VITAL")]
    superseded = {_prov(e).get("supersedes") for e in raw if _prov(e).get("supersedes")}
    retracted = {e.event_id for e in raw if str(_prov(e).get("retracted", "")).lower() == "true"}
    excluded = superseded | retracted
    raw = [e for e in raw if e.event_id not in excluded]
    out, reg, audit = [], {}, {}

    def emit(lit, status, parents, rule, reason="", interp=""):
        parents = [p for p in parents if p is not None]
        did = f"DER:{lit}:{'+'.join(sorted(p.event_id for p in parents)) or 'none'}"
        obs = [p.observed_at for p in parents if p.observed_at]
        av = [p.available_at for p in parents if p.available_at]
        d = Derived(did, lit, status, tuple(sorted(p.event_id for p in parents)), tuple(sorted(p.event_id for p in parents)),
                    tuple(sorted({p.source_doc for p in parents if p.source_doc})), pid, rule, observed_time_range=(min(obs) if obs else None,
                    max(obs) if obs else None), available_at=max(av) if av else None, interpretation_status=interp or status, derivation_reason=reason)
        reg[did] = d
        out.append(Event(did, pid, lit, status, kind="LAB", observed_at=d.observed_time_range[1], available_at=d.available_at,
                         provenance=(("derived_evidence_id", did), ("parents", ",".join(d.parent_evidence_ids)), ("rule", rule), ("why", reason))))
        return d

    groups = {}
    for e in raw:
        c, issue = _concept(e, sp)
        if c:
            groups.setdefault(c, []).append((e, issue))
    for name, items in sorted(groups.items()):
        c = sp["concepts"][name]
        a = audit.setdefault(name, Audit(name))
        a.raw_present = True
        a.source_events |= {e.event_id for e, _ in items}
        conflicted = [e for e, iss in items if iss]
        evs = sorted([e for e, iss in items if not iss], key=lambda x: (x.observed_at or record.as_of, x.event_id))
        exp_u = c.get("ucum")
        a.standard_linked = bool(c.get("loinc") or c.get("loinc_by_basis"))
        for it in c.get("interpretations", []):
            kind = it["kind"]
            rule = f"{name}:{kind}"
            if kind == "THRESHOLD":
                lits = [l[0] for l in it["literals"]]
            elif kind == "PERSISTENCE":
                lits = [it["literal"]]
            elif kind == "LAB_REF":
                lits = [it.get("positive_literal"), it.get("negative_literal")]
                if name == "DDIMER":
                    lits += ["LAB:DDIMER_ABOVE_LAB_NORMAL", "LAB:DDIMER_WITHIN_LAB_NORMAL"]
            else:
                continue
            lits = [x for x in lits if x]
            a.literals += lits
            if conflicted and not evs:
                for l in lits:
                    emit(l, "UNINTERPRETABLE", conflicted[-1:], rule, "CONCEPT_CODE_CONFLICT")
                a.issues.append("CONCEPT_CODE_CONFLICT")
                a.engine_input = True
                continue
            if not evs:
                continue
            a.engine_input = True
            finals = [e for e in evs if e.status == "PRESENT"]
            pend = [e for e in evs if e.status in ("PENDING", "NOT_PERFORMED", "NOT_RECORDED")]
            last = evs[-1]
            if last.status != "PRESENT":
                prior = finals[-1] if finals else None
                for l in lits:
                    emit(l, "UNCERTAIN" if prior else last.status, [last] + ([prior] if prior else []), rule,
                         ("NEWER_RESULT_PENDING:prior_final=" + prior.event_id) if prior else "NO_FINAL_RESULT")
                if prior:
                    emit(f"LAB:{name}_NEWER_RESULT_PENDING", "PRESENT", [last], rule, "재검 대기")
                continue
            _ = pend

            def bad(e):
                if not valid_number(e.value):
                    return "INVALID_VALUE"
                if exp_u and e.unit is None:
                    return "UNIT_UNKNOWN"
                if exp_u and e.unit != exp_u:
                    return f"UNIT_MISMATCH:{e.unit}"
                if e.observed_at is None:
                    return "TIME_UNKNOWN"
                return ""

            if kind == "THRESHOLD":
                why = bad(last)
                if why:
                    for l in lits:
                        emit(l, "UNINTERPRETABLE", [last], rule, why)
                    a.issues.append(why)
                    continue
                for lit, op, x in it["literals"]:
                    ok = LB04A._cmp(last.value, op, x)
                    st = "PRESENT" if ok else ("UNCERTAIN" if it.get("false_is_unknown") else "ABSENT")
                    emit(lit, st, [last], rule, "" if st != "UNCERTAIN" else "CRITERION_ALTERNATIVE_UNKNOWN")
            elif kind == "PERSISTENCE":
                op, x = it["test"]
                why_last = bad(last)
                if why_last:
                    emit(it["literal"], "UNINTERPRETABLE", [last], rule, why_last)
                    a.issues.append(why_last)
                    continue
                if not LB04A._cmp(last.value, op, x):
                    emit(it["literal"], "ABSENT", [last], rule, "LATEST_NOT_MEETING", "OBSERVED")
                    continue
                run = [last]
                invalid_in_span = []
                for e in reversed(finals[:-1]):
                    w = bad(e)
                    if w:
                        invalid_in_span.append((e, w))
                        continue
                    if LB04A._cmp(e.value, op, x):
                        run.append(e)
                    else:
                        break                                   # 정상 회복 기록 → 연속 구간 끝
                run = list(reversed(run))
                start, end = run[0].observed_at, run[-1].observed_at
                inside_invalid = [(e, w) for e, w in invalid_in_span if e.observed_at is None or start <= e.observed_at <= end]
                months_ok = end >= add_months(start, 3)
                days = (end - start).days
                if inside_invalid:
                    emit(it["literal"], "UNCERTAIN", run + [e for e, _ in inside_invalid], rule,
                         "INVALID_MEASUREMENT_IN_SPAN:" + ",".join(f"{e.event_id}={w}" for e, w in inside_invalid), "OBSERVED_PERSISTENCE_UNVERIFIABLE")
                    a.issues.append("INVALID_MEASUREMENT_IN_SPAN")
                elif months_ok:
                    emit(it["literal"], "PRESENT", run, rule, f"CALENDAR_3M_OK:days={days}", "OBSERVED_PERSISTENCE(임상 확정 아님)")
                else:
                    emit(it["literal"], "UNCERTAIN", run, rule, f"INSUFFICIENT_DURATION:days={days}", "OBSERVED")
            elif kind == "LAB_REF":
                p = _prov(last)
                why = "INVALID_VALUE" if not valid_number(last.value) else ""
                ref_v, ref_u = last.ref_high, p.get("ref_unit")
                if not why and (ref_v is None or not p.get("ref_source")):
                    why = "REFERENCE_UNKNOWN"
                if not why and (last.unit is None):
                    why = "UNIT_UNKNOWN"
                if not why and ref_u is None:
                    why = "REFERENCE_UNIT_UNKNOWN"
                if not why and it.get("require_method") and not last.method:
                    why = "METHOD_UNKNOWN"
                if not why and p.get("ref_method") and last.method and p["ref_method"] != last.method:
                    why = "METHOD_MISMATCH"
                if not why and it.get("require_basis_match") and (not p.get("basis") or p.get("basis") != p.get("ref_basis")):
                    why = f"BASIS_MISMATCH:{p.get('basis')}/{p.get('ref_basis')}"
                v = convert(last.value, last.unit, ref_u) if not why else None
                if not why and v is None:
                    why = f"UNIT_NOT_CONVERTIBLE:{last.unit}->{ref_u}"
                if not why and v == ref_v and p.get("negative_if") not in ("<", "<="):
                    why = "EQUAL_TO_CUTOFF_OPERATOR_UNKNOWN"
                if why:
                    for l in lits:
                        emit(l, "UNINTERPRETABLE", [last], rule, why)
                    a.issues.append(why)
                    continue
                neg = (v < ref_v) if p.get("negative_if", "<") == "<" else (v <= ref_v)
                kind_ref = p.get("ref_kind", "LAB_NORMAL_RANGE")
                if name == "DDIMER":
                    emit("LAB:DDIMER_WITHIN_LAB_NORMAL" if kind_ref == "LAB_NORMAL_RANGE" else "LAB:DDIMER_BELOW_EXCLUSION_CUTOFF",
                         "PRESENT" if neg else "ABSENT", [last], rule, kind_ref)
                    if kind_ref == "VTE_EXCLUSION_CUTOFF":
                        emit(it["negative_literal"], "PRESENT" if neg else "ABSENT", [last], rule, kind_ref)
                        emit(it["positive_literal"], "ABSENT" if neg else "PRESENT", [last], rule, kind_ref)
                    else:
                        for l in (it["negative_literal"], it["positive_literal"]):
                            emit(l, "UNCERTAIN", [last], rule, "REFERENCE_KIND_NOT_EXCLUSION_CUTOFF")
                else:
                    emit(it["positive_literal"], "ABSENT" if neg else "PRESENT", [last], rule, kind_ref)
                    emit(it["negative_literal"], "PRESENT" if neg else "ABSENT", [last], rule, kind_ref)
    tmp = PatientRecord(pid, record.as_of, tuple(record.events) + tuple(out))
    by_lit = {}
    for d in reg.values():
        by_lit.setdefault(d.literal, []).append(d)
    for comp in sp.get("composites", []):
        vals = [tmp.fact(x).value for x in comp["items"]]
        if all(tmp.fact(x).reason == "NOT_IN_RECORD" for x in comp["items"]):
            continue
        nT, nU = vals.count("TRUE"), sum(v in ("UNKNOWN", "CONFLICT") for v in vals)
        st = "PRESENT" if nT >= comp["k"] else ("ABSENT" if nT + nU < comp["k"] else "UNCERTAIN")
        parents_d = [d for x in comp["items"] for d in by_lit.get(x, [])]
        src_ids = sorted({s for d in parents_d for s in d.source_event_ids})
        srcs = [e for e in record.events if e.event_id in src_ids]
        d = emit(comp["literal"], st, srcs, f"COMPOSITE:{comp['literal']}", f"T={nT},U={nU},k={comp['k']}")
        d.parent_evidence_ids = tuple(sorted(x.derived_evidence_id for x in parents_d))
        d.potential_dependencies = tuple(x for x in comp["items"] if tmp.fact(x).value in ("UNKNOWN", "CONFLICT"))
    return PatientRecord(pid, record.as_of, tuple(record.events) + tuple(out)), audit, reg, sorted(excluded)


def dependents(reg: dict, event_id: str) -> list:
    """원 사건 → 그 사건에서 만들어진 파생 근거(직접·복합) — 정정·철회 시 재계산 대상."""
    direct = {d.derived_evidence_id for d in reg.values() if event_id in d.source_event_ids}
    comp = {d.derived_evidence_id for d in reg.values() if set(d.parent_evidence_ids) & direct}
    return sorted(direct | comp)
