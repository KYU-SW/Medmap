"""환자 관측 구조화. 입력 = 구조화 관측(dict) 또는 기록 문장(기존 extractor_b19 로 추출). 출력 = 관측 dict 목록.

관측 dict 필드:
  oid · cid · name · obs_type(symptom_finding/disease/lab/test/drug/other) · polarity(PRESENT/ABSENT/UNCERTAIN, 검사는 None)
  value · unit · ref[lo,hi] · test_status(RESULTED/PENDING/NOT_DONE/None) · result_state(NORMAL/ABNORMAL_HIGH/ABNORMAL_LOW/ABNORMAL/QPOS/QNEG/…/UNKNOWN)
  observed_at · available_at · subject(PATIENT/FAMILY/OTHER) · temporality(CURRENT/PAST) · dx_status(질환 언급: SUSPECTED/CONFIRMED/RULED_OUT/WITHDRAWN)
  lab_group · origin(RECORD_TEXT/STRUCTURED/HYPOTHETICAL) · source{record_id, span, text} · excluded(None 또는 제외 사유)
"""
from __future__ import annotations

import re

from . import ENG  # noqa: F401
from . import kbx
import extractor_b19 as X
import labs_b19 as LB

TYPE_MAP = {"finding": "symptom_finding", "disease": "disease", "lab": "lab", "test": "test", "drug": "drug"}
NEG_CONCEPT_RX = re.compile(r"^(no|not|negative for|absence of|absent|without|free of|nil)\b", re.I)
HIST_HEAD_RX = re.compile(r"^\s*(past medical history|medical history|past history|pmh|history)\s*:", re.I)   # 같은 줄 앞 제목이 병력 항목이면 과거력
VALUE_AFTER_RX = re.compile(r"\s*([-+<>≤≥~]?\s*\d|yes\b|no\b|none\b|present\b|absent\b|positive\b|negative\b|normal\b|abnormal\b|elevated\b|low\b|high\b|denies\b|denied\b)", re.I)
PENDING_RX = re.compile(r"^[^.;]{0,30}?\b(pending|to follow|awaiting|awaited|ordered|sent out|in process)\b", re.I)


def _unit(u):
    if u is None:
        return None
    u = str(u).strip().rstrip(".").strip()
    return u or None


def norm_unit(u):
    u = _unit(u)
    return u.lower().replace("μ", "u").replace("µ", "u").replace(" ", "") if u else None


def lab_state(value, unit, ref=None, flag=None, status=None, qual=None):
    if status in ("PENDING", "NOT_DONE"):
        return status
    if qual:
        return qual
    v = value if isinstance(value, (int, float)) else None
    lo, hi = (ref or (None, None)) if ref else (None, None)
    return LB.interpret(v, unit, lo, hi, flag, None)


def from_structured(o, i):
    """구조화 관측 → 관측 dict(입력 필드를 그대로 보존, 빠진 기본값만 채움)."""
    d = dict(o)
    d.setdefault("oid", f"S{i:03d}")
    d.setdefault("origin", "STRUCTURED")
    d.setdefault("subject", "PATIENT")
    d.setdefault("temporality", "CURRENT")
    d.setdefault("excluded", None)
    d.setdefault("source", {"record_id": d.get("record_id"), "span": None, "text": d.get("text")})
    if d.get("cid") and not d.get("name"):
        d["name"] = kbx.name(d["cid"])
    if d.get("obs_type") in ("lab", "test"):
        d.setdefault("polarity", None)
        d["unit"] = _unit(d.get("unit"))
        if not d.get("result_state"):
            d["result_state"] = lab_state(d.get("value"), d.get("unit"), d.get("ref"), d.get("flag"), d.get("test_status"))
        if d.get("test_status") is None:
            d["test_status"] = "RESULTED" if d.get("result_state") not in ("PENDING", "NOT_DONE") else d["result_state"]
    else:
        d.setdefault("polarity", "PRESENT")
    if d.get("lab_group") is None and d.get("obs_type") in ("lab", "test") and d.get("name"):
        d["lab_group"] = lab_group_of(d["name"])
    d.setdefault("available_at", d.get("observed_at"))
    return d


def lab_group_of(test_name):
    lex = LB.text_lexicon()
    k = " ".join(X.TOKRX.findall(str(test_name).lower()))
    hit = lex.get(k)
    return hit[0][0] if hit else None


def from_text(text, record_id, observed_at=None, available_at=None, start=0):
    """기록 문장 → 관측 dict 목록. 추출 = extractor_b19.extract(무수정). 제외 규칙(제목·부정형 개념·비임상 후보·다의)은 지우지 않고 excluded 에 사유 기록."""
    out = []
    evs = X.extract(text, "p", record_id, available_at)
    for j, e in enumerate(evs):
        s0, s1 = e.span
        after = text[s1:s1 + 40]
        line_start = text.rfind("\n", 0, s0) + 1
        o = {"oid": f"{record_id}:{start + j:03d}", "cid": e.concept_id, "name": kbx.name(e.concept_id) or e.concept_name,
             "obs_type": TYPE_MAP.get(e.concept_type, "other"), "polarity": None, "value": e.numeric_value, "unit": _unit(e.measurement_unit), "ref": None,
             "test_status": None, "result_state": None, "observed_at": observed_at, "available_at": available_at or observed_at,
             "subject": "PATIENT" if e.experiencer == "PATIENT" and e.assertion_status != "NOT_PATIENT" else "FAMILY",
             "temporality": "PAST" if (e.temporality == "PAST" or e.assertion_status == "HISTORICAL" or HIST_HEAD_RX.search(text[line_start:s0])) else "CURRENT",
             "dx_status": e.diagnosis_status, "lab_group": e.lab_group, "origin": "RECORD_TEXT",
             "source": {"record_id": record_id, "span": [s0, s1], "text": e.original_text}, "excluded": None,
             "extractor": {"assertion": e.assertion_status, "sense": e.sense_status}}
        if o["obs_type"] in ("lab", "test"):
            qual = None
            qs = LB.qual_state(after, LB.lab_single_words())
            if PENDING_RX.search(after) or qs == "PENDING_TEXT":
                o["test_status"], o["result_state"] = "PENDING", "PENDING"
            else:
                qual = (qs if qs not in (None, "QUNREADABLE") else None) or LB.qualitative(after)
                if e.assertion_status == "ABSENT" and not qual:   # 'Troponin was negative' 류: 추출기 ABSENT = 결과 음성(미시행 아님) — 정성 결과로만 기록
                    qual = "QNEG"
                st = (e.lab_state or "").split(":")[0] if e.lab_state else None
                o["result_state"] = qual or (st if st and st != "UNKNOWN" else lab_state(o["value"], o["unit"]))
                o["test_status"] = "RESULTED" if (o["value"] is not None or qual) else None
                if o["test_status"] is None:
                    o["result_state"] = "UNKNOWN"
        else:
            o["polarity"] = {"PRESENT": "PRESENT", "HISTORICAL": "PRESENT", "ABSENT": "ABSENT", "UNCERTAIN": "UNCERTAIN", "CONDITIONAL": "UNCERTAIN",
                             "NOT_PATIENT": "PRESENT"}.get(e.assertion_status, "UNCERTAIN")
        # 제외 사유(삭제 아님)
        if e.sense_status == "AMBIGUOUS" and kbx.same_meaning(list(e.sense_candidates or ())):
            o["extractor"]["sense"] = "AMBIGUOUS_SAME_MEANING(후보가 어휘 체계만 다른 같은 의미 — 첫 후보 사용)"
        elif e.sense_status == "AMBIGUOUS":
            o["excluded"] = "AMBIGUOUS_SENSE(개념 연결 실패 — 다의 표현)"
        elif (o["obs_type"] not in ("lab", "test") and after.lstrip(" ").startswith(":") and not text[line_start:s0].strip()
              and not VALUE_AFTER_RX.match(after.lstrip(" ")[1:])):   # 제목 = 줄 첫머리 'X:' 이고 뒤가 값·판정이 아님(검사 결과 'Hemoglobin: 10.0 g/dL' 제외 금지)
            o["excluded"] = "HEADING(기록 제목·항목명)"
        elif NEG_CONCEPT_RX.search(o["name"] or ""):
            o["excluded"] = "NEGATED_CONCEPT(부정형 개념 — 음성 관측으로 자동 변환하지 않음)"
        if o["obs_type"] == "symptom_finding" and not o["excluded"] and kbx.tuis(o["cid"]) and kbx.tuis(o["cid"]) <= kbx.NONCLIN_TUIS and kbx.n_disease_links(o["cid"]) == 0:
            o["nonclinical_candidate"] = True   # 제외하지 않고 표시만(의미 유형만으로는 'Mass of left adrenal gland' 같은 실제 소견과 구별 불가 — 회귀 점검에서 확인)
        out.append(o)
    return out


def build(case):
    """case → (관측 목록). case['observations'](구조화) + case['records'](문장: {record_id, text, observed_at, available_at})."""
    obs = [from_structured(o, i) for i, o in enumerate(case.get("observations") or [])]
    for r in case.get("records") or []:
        obs += from_text(r["text"], r["record_id"], r.get("observed_at"), r.get("available_at"))
    for o in case.get("hypothetical") or []:   # 가상 응답(다음 단계 재평가용) — 원 기록을 바꾸지 않고 덧붙임
        h = from_structured(o, len(obs))
        h["origin"] = "HYPOTHETICAL"
        obs.append(h)
    return obs
