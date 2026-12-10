"""검사 해석 계층 v3(04B-FIX) = labs_v2(무수정) + 기준값 유효성 검사 사전 단계.

수정 전 재현(repro_before_*_v2 ref): labs_v2 는 측정값만 valid_number 로 검사하고 기준값은 None 여부만 봄 →
  기준값 NaN·±inf·bool·음수 → 해석이 TRUE/FALSE 로 확정(R01~R05), 문자열 → TypeError(R06),
  비교 연산자 '>' 를 '<=' 로 취급(R11), low>high 모순(R12)·적용 기간 밖 기준(R13) 무시, 미정의 기준 종류가 배제 기준 literal 생성(R14),
  미정의 측정 체계 문자열(XYZ)끼리 같으면 통과(R16).
수정: LAB_REF 해석 대상 사건의 기준 정보를 먼저 검사하고, 문제가 있으면 그 사건의 기준값을 비운 사본으로 labs_v2 를 돌려
  (→ labs_v2 가 모든 literal 을 UNINTERPRETABLE 로 냄) 파생 근거의 사유를 실제 사유로 바꾼다. 원 사건은 기록에 그대로 남긴다.
  값을 채우거나(정상값·통상 단위) 기준 종류를 추정하지 않는다. 음수 허용은 검사 종류별 명시 목록으로만(현재 없음).
D-dimer: FEU/DDU 체계 구분(미정의 문자열 거부), 측정·기준 단위 분리(labs_v2), 정상 범위 ≠ 배제 기준(labs_v2), 연산자·적용 시점 검사(v3),
  검사 전 임상 확률 조건은 01B R050 규칙 조건(MM:PRETEST_NON_HIGH_DOCUMENTED)이 담당(labs 가 채우지 않음).
"""
from __future__ import annotations

import math
from dataclasses import replace

import _paths  # noqa: F401
from phase_a import labs_v2 as L2
from md04a import labs as LB04A

from .record_fix import FixRecord, _parse_dt, as_fix, availability_time

RULE_VERSION = "labs_v3@2026-11-25(labs_v2+reference_validation)"
REF_KINDS = ("LAB_NORMAL_RANGE", "VTE_EXCLUSION_CUTOFF")
DDIMER_BASES = ("FEU", "DDU")
NEG_OPS = ("<", "<=")
NEGATIVE_ALLOWED = set()          # 음수 기준값이 의미 있는 검사(명시 목록) — 현재 사양에는 없음


def _num_ok(v, concept):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    if not math.isfinite(v):
        return False
    return v >= 0 or concept in NEGATIVE_ALLOWED


def _cutoff_ok(v, concept):
    return _num_ok(v, concept) and (v > 0 or concept in NEGATIVE_ALLOWED)      # 상한 기준 0 = 의미 없는 기준(v2)


def reference_issue(e, concept: str, it: dict) -> str:
    """LAB_REF 해석 전 기준 정보 검사. 빈 문자열 = 문제 없음(나머지 검사는 labs_v2 가 그대로 수행)."""
    p = dict(e.provenance or ())
    if e.ref_high is not None and not _cutoff_ok(e.ref_high, concept):
        return f"REFERENCE_INVALID_VALUE:{type(e.ref_high).__name__}={e.ref_high!r}"
    if e.ref_low is not None:
        if not _num_ok(e.ref_low, concept):
            return f"REFERENCE_LOW_INVALID_VALUE:{e.ref_low!r}"
        if e.ref_high is not None and e.ref_low > e.ref_high:
            return "REFERENCE_RANGE_CONTRADICTION"
    op = p.get("negative_if")
    if op is not None and op not in NEG_OPS:
        return f"REFERENCE_OPERATOR_INVALID:{op}"
    rk = p.get("ref_kind")
    if rk is not None and rk not in REF_KINDS:
        return f"REFERENCE_KIND_UNKNOWN:{rk}"
    if concept == "DDIMER":
        for k in ("basis", "ref_basis"):
            if p.get(k) is not None and p.get(k) not in DDIMER_BASES:
                return f"BASIS_UNKNOWN:{k}={p.get(k)}"
    vf, vt = _parse_dt(p.get("ref_valid_from")), _parse_dt(p.get("ref_valid_to"))
    if "INVALID" in (vf, vt):
        return "REFERENCE_VALIDITY_TIME_INVALID"
    if (vf or vt) and e.observed_at is None:
        return "REFERENCE_VALIDITY_UNCHECKABLE"
    if (vf and e.observed_at < vf) or (vt and e.observed_at > vt):
        return "REFERENCE_NOT_APPLICABLE_AT_TIME"
    return ""


def interpret(record, sp: dict | None = None):
    """labs_v2.interpret 와 같은 반환 (기록, audit, reg, excluded) + v3 문제 목록. 반환 기록은 FixRecord(원 사건 + 파생 사건)."""
    sp = sp or LB04A.spec()
    rec = as_fix(record)
    issues = {}
    sanitized = []
    usable = {x.event_id for x in rec.usable()}
    for e in rec.events:
        if e.event_id not in usable:                        # 제외 판정은 FixRecord 가 이미 함(원 기록은 최종 기록에 보존)
            continue
        if e.kind in ("LAB", "VITAL"):
            # 가용 시점 = 작성 시점 포함, 정정·철회 지시는 FixRecord 가 판단 시점 기준으로 처리했으므로 labs_v2 에 넘기지 않음(v2)
            e = replace(e, available_at=availability_time(e),
                        provenance=tuple((k, v) for k, v in e.provenance if k not in ("supersedes", "retracted", "retracted_at", "documented_at")))
            c, _ = L2._concept(e, sp)
            its = [it for it in (sp["concepts"].get(c, {}) or {}).get("interpretations", []) if it.get("kind") == "LAB_REF"] if c else []
            if its:
                why = reference_issue(e, c, its[0])
                if why:
                    issues[e.event_id] = why
                    e = replace(e, ref_high=None)
        sanitized.append(e)
    tmp = FixRecord(rec.patient_id, rec.as_of, tuple(sanitized))
    out_rec, audit, reg, excluded = L2.interpret(tmp, sp)
    derived = []
    for ev in out_rec.events:
        d = reg.get(ev.event_id)
        if d is None:
            continue
        hit = [issues[s] for s in d.source_event_ids if s in issues]
        if hit and d.derivation_reason == "REFERENCE_UNKNOWN":
            d.derivation_reason = hit[0]
            d.derivation_rule_version = RULE_VERSION
            p = dict(ev.provenance)
            p["why"] = hit[0]
            ev = replace(ev, provenance=tuple(p.items()))
            if d.literal and audit.get(c := _concept_of(d.derivation_rule_id)):
                audit[c].issues = [hit[0] if x == "REFERENCE_UNKNOWN" else x for x in audit[c].issues]
        derived.append(ev)
    final = FixRecord(rec.patient_id, rec.as_of, tuple(rec.events) + tuple(derived))
    return final, audit, reg, excluded, issues


def _concept_of(rule_id: str) -> str:
    return rule_id.split(":", 1)[0] if rule_id else ""
