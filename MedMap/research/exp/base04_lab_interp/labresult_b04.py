"""BASE-04 공통 검사 결과 계약 + 값·단위·방법·검체 검증(범용 — 검사별 내용은 knowledge/lab_catalog_b04.yaml).

기존 계약 재사용: 통합 근거 = R1EvidenceV2(BASE-02 ucontract), 엔진 사건 = md04 Event(RAW:<개념>), 해석 = P2(R2 시간 정책)·04A labs·renal_interp.
이 모듈은 둘 사이의 '검사 결과' 층만 채운다: R1EvidenceV2 에 없는 필드(표준명·표준 단위·표준 값·검체·정성 범주·검출 한계·파생 근거·적용 제한·상태 세분)를
LabResult 로 표현하고, 엔진 사건으로 내보낼 때 provenance 키로 싣는다(R1·Event 형식 변경 없음). 원본 값·단위는 항상 보존한다.

결과 상태(primary, 하나) — 해석 계층이 쓰는 기본 상태:
  RESULTED 정상 확인된 수치 / QUALITATIVE 정성·반정량 범주 / BELOW_DETECTION · ABOVE_DETECTION 검출(보고) 한계 밖 / PENDING 결과 대기 /
  NO_VALUE 검사값 없음 / UNIT_UNKNOWN 단위 없음 / UNIT_INCOMPATIBLE 허용 목록 밖·변환 근거 없는 단위 / METHOD_UNKNOWN 필수 방법 불명 /
  INVALID_INPUT 확실히 잘못된 값(0 이하 농도·NaN·무한대·숫자 아님·불가능 범위) / CORRECTED 정정으로 대체된 이전 값(기록 계층이 판단) /
  UNINTERPRETABLE 그 밖 해석 불가(검사 코드·이름 불일치, 검체 불일치 등)
부가 표시(flags, 여러 개): REFERENCE_UNKNOWN · REFERENCE_INVALID · EXTREME_VALUE_REVIEW(삭제·보정 안 함) · CODE_NAME_MISMATCH · SPECIMEN_MISMATCH · DERIVED
검사값 없음·대기·해석 불가는 음성·정상이 아니다(엔진 사건 상태도 PRESENT 가 아님).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "knowledge" / "lab_catalog_b04.yaml"
CONTRACT_VERSION = "b04-labresult-0.1.0"
STATUSES = ("RESULTED", "QUALITATIVE", "BELOW_DETECTION", "ABOVE_DETECTION", "PENDING", "NO_VALUE", "UNIT_UNKNOWN", "UNIT_INCOMPATIBLE",
            "METHOD_UNKNOWN", "INVALID_INPUT", "CORRECTED", "UNINTERPRETABLE")
USABLE = ("RESULTED",)                       # 수치 해석에 쓰는 상태(정성은 정성 해석기만)
EVENT_STATUS = {"RESULTED": "PRESENT", "QUALITATIVE": "PRESENT", "PENDING": "PENDING", "NO_VALUE": "NOT_RECORDED"}


@dataclass(frozen=True)
class LabResult:
    event_id: str
    patient_key: str
    concept_id: str | None
    raw_name: str | None = None
    std_name: str | None = None
    code: str | None = None
    code_system: str | None = None
    value_raw: object = None
    value: float | None = None              # 원 단위 수치
    unit_raw: str | None = None
    value_std: float | None = None          # 표준 단위 수치
    unit_std: str | None = None
    value_qual: str | None = None           # 정성 범주(검사별 척도)
    detection_bound: str | None = None      # '<0.3' · '>60' 원형
    method: str | None = None
    specimen: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_source: str | None = None
    observed_at: datetime | None = None     # 관측(검사 의미상 시각 — 검체 검사는 채취 시각)
    collected_at: datetime | None = None
    available_at: datetime | None = None    # 결과 저장·가용
    documented_at: datetime | None = None
    source: str | None = None
    status: str = "UNINTERPRETABLE"
    flags: tuple = ()
    why: tuple = ()
    corrections: tuple = ()                 # (대상 id 또는 대체한 id, 시각) — 기록 계층(merge·R2)이 적용
    derived: bool = False
    parents: tuple = ()
    applicability: tuple = ()               # 카탈로그 limits
    conversion: str | None = None           # 적용한 변환 근거(source id)
    specimen_key: str | None = None
    catalog_version: str | None = None

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"status {self.status}")


_OVERRIDE: list = []                     # 시험·확장 검증용 임시 카탈로그(쌓기) — 기본 캐시를 지우지 않는다


def catalog() -> dict:
    return _OVERRIDE[-1] if _OVERRIDE else _base_catalog()


def load_catalog(path) -> dict:
    return _resolve(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def _base_catalog() -> dict:
    return load_catalog(CATALOG)


def _resolve(d: dict) -> dict:
    for c in d["concepts"].values():
        units = c.get("units") or {}
        for u, spec in list(units.items()):
            seen = 0
            while isinstance(spec, dict) and "same_as" in spec:
                tgt = spec["same_as"]
                spec = {**units[tgt], "alias_of": tgt} if tgt in units else {"convertible": False, "reason": f"same_as {tgt} 없음"}
                seen += 1
                if seen > 5:
                    raise ValueError("same_as 순환")
            units[u] = spec
    return d


def _rule_hits(expr: str, v: float) -> bool:
    expr = re.sub(r"\(.*?\)", "", expr or "")
    for part in expr.split(" or "):
        m = re.match(r"\s*value\s*(<=|>=|<|>)\s*(-?[0-9.]+)\s*$", part)
        if not m:
            continue
        op, x = m.group(1), float(m.group(2))
        if (op == "<" and v < x) or (op == "<=" and v <= x) or (op == ">" and v > x) or (op == ">=" and v >= x):
            return True
    return False


def parse_value(raw):
    """→ (number | None, detection_bound | None, qualitative_text | None, problem | None)."""
    if raw is None:
        return None, None, None, "NO_VALUE"
    if isinstance(raw, bool):
        return None, None, None, "INVALID:bool"
    if isinstance(raw, (int, float)):
        x = float(raw)
        if not math.isfinite(x):
            return None, None, None, f"INVALID:{raw}"
        return x, None, None, None
    s = str(raw).strip()
    if s == "" or s.lower() in ("___", "none", "null"):
        return None, None, None, "NO_VALUE"
    if s.lower() in ("nan", "inf", "-inf", "infinity", "+inf"):
        return None, None, None, f"INVALID:{s}"
    m = re.fullmatch(r"(<=|>=|<|>|≤|≥)\s*([0-9]*\.?[0-9]+)", s)
    if m:
        return None, s, None, None
    try:
        x = float(s.replace(",", ""))
        if not math.isfinite(x):
            return None, None, None, f"INVALID:{s}"
        return x, None, None, None
    except ValueError:
        return None, None, s, None


def concept_of(code=None, name=None, itemid=None):
    """(개념, 근거, 불일치 여부). 코드·이름이 서로 다른 개념을 가리키면 불일치 — 어느 쪽도 고르지 않는다."""
    cat = catalog()
    by_code = by_name = by_item = None
    if itemid is not None and str(itemid) in cat.get("mimic_itemids", {}):
        by_item = cat["mimic_itemids"][str(itemid)]["concept"]
    if code:
        c = str(code).split(":")[-1]
        by_code = next((k for k, v in cat["concepts"].items() if c in (v.get("loinc") or {})), None)
    if name:
        n = str(name).strip().lower()
        hits = [k for k, v in cat["concepts"].items() if n in [x.lower() for x in v.get("names", [])]]
        by_name = hits[0] if len(hits) == 1 else None
    found = {x for x in (by_item, by_code) if x}
    if len(found) > 1:
        return None, f"CODE_ITEMID_MISMATCH:{sorted(found)}", True
    primary = next(iter(found), None)
    if primary and by_name and by_name != primary:
        return None, f"CODE_NAME_MISMATCH:{primary}/{by_name}", True
    return primary or by_name, ("itemid" if by_item else "loinc" if by_code else "name" if by_name else "none"), False


def _qual(spec: dict, text: str):
    t = text.strip().lower()
    for cat_name, words in (spec.get("scale") or {}).items():
        if t in [str(w).lower() for w in words]:
            return cat_name
    return None


def normalize(raw: dict) -> LabResult:
    """raw: {event_id, patient_key, code?, name?, itemid?, value, unit?, method?, specimen?, ref_low?, ref_high?, ref_source?, observed_at?, collected_at?,
    available_at?, documented_at?, source?, state?(PENDING·NOT_PERFORMED·NOT_RECORDED), derived?, parents?, specimen_key?, basis?}"""
    cat = catalog()
    cid, basis, mismatch = concept_of(raw.get("code"), raw.get("name"), raw.get("itemid"))
    if raw.get("concept_id") and not cid:
        cid = raw["concept_id"]
    base = dict(event_id=raw["event_id"], patient_key=raw["patient_key"], concept_id=cid, raw_name=raw.get("name"), code=raw.get("code"),
                code_system="LOINC" if raw.get("code") and "LOINC" in str(raw.get("code")).upper() else ("MIMIC_ITEMID" if raw.get("itemid") else None),
                value_raw=raw.get("value"), unit_raw=raw.get("unit"), method=raw.get("method"), specimen=raw.get("specimen"),
                observed_at=raw.get("observed_at") or raw.get("collected_at"), collected_at=raw.get("collected_at"), available_at=raw.get("available_at"),
                documented_at=raw.get("documented_at"), source=raw.get("source"), derived=bool(raw.get("derived")), parents=tuple(raw.get("parents") or ()),
                specimen_key=raw.get("specimen_key"), catalog_version=cat["version"], corrections=tuple(raw.get("corrections") or ()))
    flags, why = [], [f"CONCEPT_BY:{basis}"]
    if mismatch:
        return LabResult(**base, status="UNINTERPRETABLE", flags=("CODE_NAME_MISMATCH",), why=tuple(why + [basis]))
    if cid is None or cid not in cat["concepts"]:
        return LabResult(**base, status="UNINTERPRETABLE", why=tuple(why + ["CONCEPT_NOT_IN_CATALOG"]))
    spec = cat["concepts"][cid]
    base.update(std_name=cid, applicability=tuple(spec.get("limits", [])))
    if base["derived"]:
        flags.append("DERIVED")
    st0 = (raw.get("state") or "").upper()
    if st0 in ("PENDING", "RESULT_PENDING"):
        return LabResult(**base, status="PENDING", flags=tuple(flags), why=tuple(why))
    if st0 in ("NOT_PERFORMED", "NOT_RECORDED"):
        return LabResult(**base, status="NO_VALUE", flags=tuple(flags), why=tuple(why + [st0]))
    sp = raw.get("specimen")
    if sp and spec.get("specimen") and sp not in spec["specimen"]:
        return LabResult(**base, status="UNINTERPRETABLE", flags=tuple(flags + ["SPECIMEN_MISMATCH"]), why=tuple(why + [f"SPECIMEN:{sp}"]))
    # 참고범위
    rl, rh = raw.get("ref_low"), raw.get("ref_high")
    try:
        rl = None if rl in (None, "") else float(rl)
        rh = None if rh in (None, "") else float(rh)
        if (rl is not None and not math.isfinite(rl)) or (rh is not None and not math.isfinite(rh)) or (rl is not None and rh is not None and rl > rh):
            flags.append("REFERENCE_INVALID")
            rl = rh = None
    except (TypeError, ValueError):
        flags.append("REFERENCE_INVALID")
        rl = rh = None
    if rl is None and rh is None:
        flags.append("REFERENCE_UNKNOWN")
    base.update(ref_low=rl, ref_high=rh, ref_source=raw.get("ref_source") if (rl is not None or rh is not None) else None)
    num, bound, qtext, prob = parse_value(raw.get("value"))
    if prob == "NO_VALUE":
        return LabResult(**base, status="NO_VALUE", flags=tuple(flags), why=tuple(why))
    if prob:
        return LabResult(**base, status="INVALID_INPUT", flags=tuple(flags), why=tuple(why + [prob]))
    kind = spec.get("kind", "QUANTITATIVE")
    if kind in ("QUALITATIVE",):
        q = _qual(spec, qtext if qtext is not None else (bound or (str(raw.get("value")) if num is not None else "")))
        if q is None:
            return LabResult(**base, status="UNINTERPRETABLE", flags=tuple(flags), why=tuple(why + [f"QUALITATIVE_UNKNOWN_TERM:{raw.get('value')}"]))
        return LabResult(**base, status="QUALITATIVE", value_qual=q, flags=tuple(flags), why=tuple(why))
    if kind == "TEXT":
        return LabResult(**base, status="QUALITATIVE", value_qual=str(raw.get("value")), flags=tuple(flags), why=tuple(why + ["TEXT_PRESERVED_NOT_INTERPRETED"]))
    if kind == "SEMIQUANTITATIVE_RANGE" and qtext is not None:
        m = re.fullmatch(r"\s*([0-9]+)\s*-\s*([0-9]+)\s*", qtext)
        if m:
            return LabResult(**base, status="QUALITATIVE", value_qual=f"RANGE:{m.group(1)}-{m.group(2)}", flags=tuple(flags), why=tuple(why + ["RANGE_PRESERVED"]))
    if qtext is not None:
        return LabResult(**base, status="INVALID_INPUT", flags=tuple(flags), why=tuple(why + [f"NOT_NUMERIC:{qtext[:20]}"]))
    # 단위
    unit = raw.get("unit")
    units = spec.get("units") or {}
    if unit is None or (str(unit).strip() == "" and "" not in units):
        return LabResult(**base, status="UNIT_UNKNOWN", flags=tuple(flags), why=tuple(why), detection_bound=bound, value=num)
    u = units.get(str(unit).strip())
    if u is None or u.get("convertible") is False or u.get("basis_required"):
        r = (u or {}).get("reason") or ("BASIS_REQUIRED" if (u or {}).get("basis_required") else "NOT_IN_ALLOWED_UNITS")
        return LabResult(**base, status="UNIT_INCOMPATIBLE", flags=tuple(flags), why=tuple(why + [f"UNIT:{unit}:{r}"]), detection_bound=bound, value=num)
    std_unit = u.get("to") or (u.get("alias_of") if spec.get("canonical_unit") is None else spec.get("canonical_unit")) or str(unit).strip()
    if spec.get("canonical_unit") is None:
        std_unit = u.get("to") or u.get("alias_of") or str(unit).strip()
    base.update(conversion=u.get("source"))
    # 방법
    method = raw.get("method")
    if spec.get("method_required") and not method and not base["derived"]:
        return LabResult(**base, status="METHOD_UNKNOWN", flags=tuple(flags), why=tuple(why), value=num, unit_std=std_unit,
                         value_std=None if num is None else num * u["factor"], detection_bound=bound)
    if bound is not None:
        st = "BELOW_DETECTION" if bound.startswith(("<", "≤")) else "ABOVE_DETECTION"
        return LabResult(**base, status=st, detection_bound=bound, unit_std=std_unit, flags=tuple(flags), why=tuple(why))
    vr = spec.get("value_rules") or {}
    if _rule_hits(vr.get("invalid", ""), num):
        return LabResult(**base, status="INVALID_INPUT", value=num, flags=tuple(flags), why=tuple(why + [f"INVALID_RANGE:{vr.get('invalid')}"]))
    vstd = num * float(u["factor"])
    rv = vr.get("review") or {}
    if isinstance(rv, dict) and ((rv.get("low") is not None and vstd < rv["low"]) or (rv.get("high") is not None and vstd > rv["high"])):
        flags.append("EXTREME_VALUE_REVIEW")
    if u.get("factor") != 1.0:
        sx = rl * u["factor"] if rl is not None else None
        hx = rh * u["factor"] if rh is not None else None
        base.update(ref_low=sx, ref_high=hx)
    return LabResult(**base, status="RESULTED", value=num, value_std=vstd, unit_std=std_unit, flags=tuple(flags), why=tuple(why))


def to_event(lr: LabResult, original_provenance: tuple = ()):
    """엔진 사건(md04 Event RAW:<개념>). 수치는 표준 단위. 해석 불가 상태는 UNINTERPRETABLE(음성·정상 아님). 원본은 provenance 에 보존."""
    from md04.patient import Event
    est = EVENT_STATUS.get(lr.status, "UNINTERPRETABLE")
    val = lr.value_std if lr.status == "RESULTED" else (lr.value_qual if lr.status == "QUALITATIVE" else None)
    unit = lr.unit_std if lr.status == "RESULTED" else None
    prov = dict(original_provenance or ())
    prov.update({"lab_concept": lr.concept_id, "b04_status": lr.status, "b04_flags": ",".join(lr.flags), "b04_why": ";".join(lr.why),
                 "value_raw": str(lr.value_raw), "unit_raw": str(lr.unit_raw), "unit_std": str(lr.unit_std), "conversion": str(lr.conversion),
                 "specimen": str(lr.specimen), "method": lr.method or prov.get("method"), "detection_bound": str(lr.detection_bound),
                 "contract": CONTRACT_VERSION})
    if lr.derived:
        prov["derived"] = prov.get("derived") or "DERIVED"
        prov["parents"] = prov.get("parents") or ",".join(lr.parents)
    if lr.status != "RESULTED" and est == "UNINTERPRETABLE":
        prov["why"] = lr.status
    return Event(lr.event_id, lr.patient_key, f"RAW:{lr.concept_id}" if lr.concept_id else f"RAW:UNMAPPED", est, kind="LAB", observed_at=lr.observed_at,
                 available_at=lr.available_at, value=val, unit=unit, method=lr.method, ref_low=lr.ref_low, ref_high=lr.ref_high,
                 source_doc=lr.source, source_event_key=lr.specimen_key or lr.event_id,
                 provenance=tuple((k, v) for k, v in prov.items() if v is not None))


def from_event(e) -> dict:
    """기존 md04 Event(어댑터 C·D 출력) → normalize 입력 dict(원 필드 그대로)."""
    p = dict(e.provenance or ())
    concept = p.get("lab_concept") or (e.concept[4:] if e.concept.startswith("RAW:") else None)
    state = {"PENDING": "PENDING", "NOT_PERFORMED": "NOT_PERFORMED", "NOT_RECORDED": "NOT_RECORDED"}.get(e.status)
    val = e.value if e.status == "PRESENT" else (p.get("value_raw") if e.status == "UNINTERPRETABLE" else None)
    return {"event_id": e.event_id, "patient_key": e.patient_id, "concept_id": concept, "code": p.get("test_code") if str(p.get("test_code", "")).upper().startswith("LOINC") else p.get("loinc"),
            "name": p.get("raw_name"), "itemid": p.get("itemid"), "value": val, "unit": e.unit if e.status == "PRESENT" else p.get("unit_raw"),
            "method": e.method or p.get("method"), "specimen": p.get("specimen"), "ref_low": e.ref_low, "ref_high": e.ref_high, "ref_source": p.get("ref_source"),
            "observed_at": e.observed_at, "collected_at": e.observed_at, "available_at": e.available_at, "documented_at": p.get("documented_at"),
            "source": e.source_doc, "state": state, "derived": bool(p.get("derived")), "parents": [x for x in str(p.get("parents", "")).split(",") if x],
            "specimen_key": e.source_event_key}


def normalize_event(e):
    """기존 사건 하나를 계약 경유로 표준화한 사건 + LabResult. RAW:<검사> 가 아니거나 카탈로그 밖이면 원 사건 그대로(None)."""
    if e.kind not in ("LAB", "VITAL") or not e.concept.startswith("RAW:"):
        return e, None
    d = from_event(e)
    if d["concept_id"] not in catalog()["concepts"]:
        return e, None
    lr = normalize(d)
    return to_event(lr, tuple(e.provenance or ())), lr
