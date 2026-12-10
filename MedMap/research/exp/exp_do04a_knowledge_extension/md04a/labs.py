"""검사 해석 계층(04A 독립 확장 — md04 엔진이 지원하지 않던 조건 연산: 수치 임계·검사실 기준·지속 기간·k-of-n).

입력: 환자 기록의 원 검사 사건(md04 Event, kind LAB/VITAL, provenance 에 loinc·ref_source·basis·ref_basis). 출력: 해석 literal 사건(kind LAB,
provenance interpretation_of=원 사건) — 판단 엔진 입력(L4). 원 사건은 그대로 둔다(L1 불변, 해석 결과는 별도 사건으로 덧붙임).
상태 보존: PENDING·NOT_PERFORMED·NOT_RECORDED 원 사건 → 해석 literal 도 같은 상태(미확인 — 음성 아님). 단위 없음·단위 불일치·방법 누락·
기준 단위 체계 불일치 → UNINTERPRETABLE(사유 provenance). 판단 시점 이후 가용 결과는 PatientRecord 가 이미 제외.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .loader import KNOW
from md04.patient import Event, PatientRecord  # noqa: E402


def spec() -> dict:
    return yaml.safe_load((KNOW / "lab_concepts.yaml").read_text(encoding="utf-8"))


def _prov(e) -> dict:
    return dict(e.provenance or ())


def _concept_of(e, sp) -> str | None:
    p = _prov(e)
    if p.get("lab_concept") in sp["concepts"]:
        return p["lab_concept"]
    lo = p.get("loinc")
    for name, c in sp["concepts"].items():
        if lo and (lo in (c.get("loinc") or []) or lo in (c.get("loinc_by_basis") or {}).values()):
            return name
    return None


def _cmp(v, op, x) -> bool:
    if op == ">=":
        return v >= x
    if op == "<":
        return v < x
    if op == "range":
        return x[0] <= v < x[1]
    if op == "range_incl":
        return x[0] <= v <= x[1]
    raise ValueError(op)


@dataclass
class LabAudit:
    concept: str
    raw_present: bool = False          # L0
    contract_ok: bool = False          # L1(LabResultV3 필드로 옮길 수 있는가: 값·단위·상태·시각)
    standard_linked: bool = False      # L2(LOINC·UCUM)
    in_record: bool = False            # L3
    engine_input: bool = False         # L4(해석 literal 생성)
    rule_used: bool = False            # L5(실행 가능 규칙이 그 literal 을 씀) — 호출자가 채움
    literals: list = field(default_factory=list)
    issues: list = field(default_factory=list)


def interpret(record: PatientRecord, sp: dict | None = None) -> tuple[PatientRecord, dict]:
    sp = sp or spec()
    usable = [e for e in record.usable() if e.kind in ("LAB", "VITAL")]
    by = {}
    for e in usable:
        c = _concept_of(e, sp)
        if c:
            by.setdefault(c, []).append(e)
    out, audit = [], {}
    pid = record.patient_id

    def emit(lit, status, src_e, why=""):
        out.append(Event(f"INT:{lit}:{src_e.event_id}", pid, lit, status, kind="LAB", observed_at=src_e.observed_at,
                         available_at=src_e.available_at, source_doc=src_e.source_doc,
                         provenance=(("interpretation_of", src_e.event_id), ("why", why))))

    for name, evs in sorted(by.items()):
        c = sp["concepts"][name]
        a = audit.setdefault(name, LabAudit(name))
        a.raw_present = a.in_record = True
        evs = sorted(evs, key=lambda x: (x.observed_at or record.as_of, x.event_id))
        final = [e for e in evs if e.status == "PRESENT" and isinstance(e.value, (int, float))]
        nonres = [e for e in evs if e.status in ("PENDING", "NOT_PERFORMED", "NOT_RECORDED")]
        a.contract_ok = all(e.status != "PRESENT" or (e.value is not None) for e in evs)
        units = {e.unit for e in final}
        exp_u = c.get("ucum")
        a.standard_linked = bool(c.get("loinc") or c.get("loinc_by_basis")) and (exp_u is None or units <= {exp_u})
        for it in c.get("interpretations", []):
            kind = it["kind"]
            lits = [l[0] for l in it.get("literals", [])] if kind == "THRESHOLD" else (
                [it["literal"]] if kind == "PERSISTENCE" else [it.get("positive_literal"), it.get("negative_literal")] if kind == "LAB_REF" else [])
            lits = [x for x in lits if x]
            if kind == "PRESERVE" or not lits:
                continue
            latest = final[-1] if final else None
            if latest is None or (nonres and nonres[-1].observed_at and latest.observed_at and nonres[-1].observed_at > latest.observed_at):
                src = nonres[-1] if nonres else None
                if src:
                    for l in lits:
                        emit(l, src.status, src, "NO_FINAL_RESULT")
                    a.engine_input = True
                    a.literals += lits
                continue
            if exp_u and latest.unit is None:
                for l in lits:
                    emit(l, "UNINTERPRETABLE", latest, "UNIT_UNKNOWN")
                a.issues.append("UNIT_UNKNOWN")
                a.engine_input = True
                continue
            if exp_u and latest.unit != exp_u:
                for l in lits:
                    emit(l, "UNINTERPRETABLE", latest, f"UNIT_MISMATCH:{latest.unit}")
                a.issues.append("UNIT_MISMATCH")
                a.engine_input = True
                continue
            a.engine_input = True
            a.literals += lits
            if kind == "THRESHOLD":
                for lit, op, x in it["literals"]:
                    ok = _cmp(latest.value, op, x)
                    if ok:
                        emit(lit, "PRESENT", latest)
                    elif it.get("false_is_unknown"):
                        emit(lit, "UNCERTAIN", latest, "CRITERION_ALTERNATIVE_UNKNOWN")
                    else:
                        emit(lit, "ABSENT", latest)
            elif kind == "PERSISTENCE":
                op, x = it["test"]
                meet = [_cmp(e.value, op, x) for e in final]
                if not meet[-1]:
                    emit(it["literal"], "ABSENT", latest, "LATEST_NOT_MEETING")
                    continue
                # 최신에서 거꾸로, 기준을 계속 충족한 연속 구간의 시작 시점
                i = len(final) - 1
                while i - 1 >= 0 and meet[i - 1]:
                    i -= 1
                span = (final[-1].observed_at - final[i].observed_at).days if final[-1].observed_at and final[i].observed_at else 0
                emit(it["literal"], "PRESENT" if span >= it["min_days"] else "UNCERTAIN", latest,
                     f"SPAN_DAYS:{span}" + ("" if span >= it["min_days"] else ":INSUFFICIENT_DURATION"))
            elif kind == "LAB_REF":
                p = _prov(latest)
                if latest.ref_high is None or not p.get("ref_source"):
                    for l in lits:
                        emit(l, "UNINTERPRETABLE", latest, "REFERENCE_UNKNOWN")
                    a.issues.append("REFERENCE_UNKNOWN")
                    continue
                if it.get("require_method") and not latest.method:
                    for l in lits:
                        emit(l, "UNINTERPRETABLE", latest, "METHOD_UNKNOWN")
                    a.issues.append("METHOD_UNKNOWN")
                    continue
                if it.get("require_basis_match"):
                    b, rb = p.get("basis"), p.get("ref_basis")
                    if not b or not rb or b != rb:
                        for l in lits:
                            emit(l, "UNINTERPRETABLE", latest, f"BASIS_MISMATCH:{b}/{rb}")
                        a.issues.append("BASIS_MISMATCH")
                        continue
                above = latest.value > latest.ref_high
                emit(it["positive_literal"], "PRESENT" if above else "ABSENT", latest)
                emit(it["negative_literal"], "ABSENT" if above else "PRESENT", latest)
    # k-of-n(해석 literal 위에서)
    tmp = PatientRecord(pid, record.as_of, tuple(record.events) + tuple(out))
    for comp in sp.get("composites", []):
        vals = [tmp.fact(x).value for x in comp["items"]]
        nT, nU = vals.count("TRUE"), sum(v in ("UNKNOWN", "CONFLICT") for v in vals)
        anchor = Event("COMPOSITE", pid, comp["literal"], "PRESENT", available_at=record.as_of)
        if nT >= comp["k"]:
            st = "PRESENT"
        elif nT + nU < comp["k"]:
            st = "ABSENT"
        else:
            st = "UNCERTAIN"
        if any(v != "UNKNOWN" or tmp.fact(x).reason != "NOT_IN_RECORD" for v, x in zip(vals, comp["items"])):
            out.append(Event(f"INT:{comp['literal']}", pid, comp["literal"], st, kind="LAB", available_at=anchor.available_at,
                             provenance=(("composite", ",".join(comp["items"])), ("counts", f"T={nT},U={nU}"))))
    return PatientRecord(pid, record.as_of, tuple(record.events) + tuple(out)), audit


def mark_rule_use(audit: dict, modules: list) -> dict:
    used = set()
    for m in modules:
        for r in m.rules:
            if r.status == "ACTIVE" and r.kind != "CONTEXT":
                used |= {x.lstrip("-") for x in r.premises + r.conditions + r.exceptions}
    comp_lits = {c["literal"]: c["items"] for c in spec().get("composites", [])}
    for a in audit.values():
        lits = set(a.literals)
        a.rule_used = bool(lits & used) or any(cl in used and set(items) & lits for cl, items in comp_lits.items())
    return audit
