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
FAMILY_RX = re.compile(r"\b(family history|family hx|fhx|mother|father|brother|sister|sibling|siblings|aunt|uncle|grandmother|grandfather|cousin|son|daughter|parents?)\b", re.I)
PATIENT_CUE_RX = re.compile(r"\b(patient|pt|he|she|his own|her own|the subject)\b|\band\s+(?:he|she|patient)\b|,\s*(?:he|she)\b", re.I)
FAMILY_POST_RX = re.compile(r"^\s*(?:in|of|by)\s+(?:his|her|their|the patient's|a)\s+(?:mother|father|brother|sister|sibling|aunt|uncle|grandmother|grandfather|cousin|son|daughter|parents?)\b", re.I)
PENDING_RX = re.compile(r"^[^.;]{0,30}?\b(pending|to follow|awaiting|awaited|ordered|sent out|in process)\b", re.I)


def _unit(u):
    if u is None:
        return None
    u = str(u).strip().rstrip(".").strip()
    return u or None


def norm_unit(u):
    u = _unit(u)
    return u.lower().replace("μ", "u").replace("µ", "u").replace(" ", "") if u else None


# ---- 85회차: 검사 상태 공통 자료형(지시 4-4·규칙 K·L) ----
# 기존 test_status(RESULTED/PENDING/NOT_DONE/None)는 하위 호환으로 유지하고, 의미가 구분된 정식 상태를 test_state 에 둔다.
TEST_STATES = ("NOT_ORDERED", "ORDERED", "AWAITING_PROCEDURE", "PERFORMED", "RESULT_PENDING", "RESULTED", "CORRECTED", "CANCELLED", "NOT_PERFORMED", "UNKNOWN")
TS_RESULT_KNOWN = frozenset({"RESULTED", "CORRECTED"})            # 결과 확보(정정 포함)
TS_RESULT_AWAITED = frozenset({"PERFORMED", "RESULT_PENDING"})    # 시행됨 — 결과 대기(새 검사 아님, 결과 확인)
TS_ORDER_UNVERIFIED = frozenset({"ORDERED", "AWAITING_PROCEDURE"})  # 주문·시행 대기 — 실제 시행 여부 미확인(결과 대기로 취급 금지)
TS_NO_TEST = frozenset({"NOT_ORDERED", "CANCELLED", "NOT_PERFORMED"})  # 시행 안 됨 — 결과 없음(음성 아님)
_LEGACY = {"RESULTED": "RESULTED", "NOT_DONE": "NOT_PERFORMED"}


def canonical_test_state(o):
    """관측 dict → 정식 검사 상태. 입력 test_state 가 있으면 그대로(검증), 없으면 기존 test_status 에서 보수적으로 변환.
    기존 'PENDING' 은 구조화 입력에서 채취(관측) 시각이 있으면 RESULT_PENDING(시행됨·결과 대기), 아니면 ORDERED(시행 여부 미확인) — 기록 문장의 'pending' 도 ORDERED."""
    ts = o.get("test_state")
    if ts:
        if ts not in TEST_STATES:
            raise ValueError(f"알 수 없는 검사 상태: {ts}")
        return ts
    st = o.get("test_status")
    if st == "PENDING":
        return "RESULT_PENDING" if (o.get("origin", "STRUCTURED") == "STRUCTURED" and o.get("observed_at")) else "ORDERED"
    if st in TEST_STATES:
        return st
    if st in _LEGACY:
        return _LEGACY[st]
    if st is None:
        return "RESULTED" if (o.get("value") is not None or o.get("result_state") not in (None, "UNKNOWN", "PENDING", "NOT_DONE")) else "UNKNOWN"
    return "UNKNOWN"


def legacy_test_status(state):
    """정식 상태 → 기존 test_status(근거 제외 판정 호환): 결과 없는 모든 상태는 근거에서 빠지도록 PENDING/NOT_DONE."""
    if state in TS_RESULT_KNOWN:
        return "RESULTED"
    if state in TS_RESULT_AWAITED or state in TS_ORDER_UNVERIFIED:
        return "PENDING"
    return "NOT_DONE"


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
        if d.get("test_state") or d.get("test_status") in TEST_STATES:   # 85회차: 정식 상태 입력 → 기존 필드로 하위 호환
            d["test_state"] = canonical_test_state(d)
            d["test_status"] = legacy_test_status(d["test_state"])
        if not d.get("result_state"):
            d["result_state"] = lab_state(d.get("value"), d.get("unit"), d.get("ref"), d.get("flag"), d.get("test_status"))
        if d.get("test_status") is None:
            d["test_status"] = "RESULTED" if d.get("result_state") not in ("PENDING", "NOT_DONE") else d["result_state"]
        d["test_state"] = canonical_test_state(d)
    else:
        d.setdefault("polarity", "PRESENT")
    if d.get("lab_group") is None and d.get("obs_type") in ("lab", "test") and d.get("name"):
        d["lab_group"] = lab_group_of(d["name"])
    # v0.2: 확인 가능 시각은 입력 그대로(없으면 None — 관측 시각으로 대신하지 않음). 자료 계약상 같다고 정해진 경우만 available_at_basis 와 함께 채움
    d.setdefault("available_at", None)
    if d["available_at"] is None and d.get("available_at_basis") and d.get("observed_at"):
        d["available_at"] = d["observed_at"]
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
             "test_status": None, "result_state": None, "observed_at": observed_at, "available_at": available_at,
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
        # v0.2 어댑터: 같은 문장에 가족력·가족 구성원 표현이 있으면 관측 대상 FAMILY(추출기가 'Family history of X in her father' 를 환자 병력으로 내는 결함 보정)
        sent_start = s0 - len(text[:s0]) + max(text.rfind(".", 0, s0), text.rfind("\n", 0, s0), text.rfind(";", 0, s0)) + 1
        before = text[sent_start:s0]
        pre = [m for m in FAMILY_RX.finditer(before)]
        pre_ok = bool(pre) and not PATIENT_CUE_RX.search(before[pre[-1].end():])     # 가족 표현 뒤에 오고, 사이에 환자 지칭 없음
        post_ok = bool(FAMILY_POST_RX.match(text[s1:s1 + 50]))                       # 'X in her father' 처럼 바로 뒤에 가족 구성원
        fh_concept = bool(re.match(r"(?i)^family history\b", o["name"] or ""))   # 'Family history of X' 같은 사전 결합 개념 = 가족력 자체
        if o["subject"] == "PATIENT" and (pre_ok or post_ok or fh_concept):
            o["subject"] = "FAMILY"
            o["extractor"]["subject_adapter"] = "FAMILY_HISTORY_CONCEPT" if fh_concept else ("FAMILY_PRE" if pre_ok else "FAMILY_POST")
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


PENDING_TEST_RX = re.compile(r"\b(CTPA|CTA|CT|MRI|MRA|x-?ray|chest radiograph|ultrasound|echocardiogram|V/Q scan|biopsy|culture|[A-Z][A-Za-z0-9\-]{1,15})\s+(?:is\s+|was\s+|results?\s+)?(pending|awaited|to follow|in process)\b", re.I)


def pending_tests(text, record_id, observed_at=None, available_at=None, covered=()):
    """v0.2 어댑터: 'CT pending' 류 — 추출기가 검사 개념을 내지 않은 대기 표현만 PENDING 검사 관측으로 추가(검사명은 개념 연결 시도, 실패해도 대기 상태는 보존)."""
    from .judgment import link_text
    out = []
    for k, m in enumerate(PENDING_TEST_RX.finditer(text)):
        if any(a <= m.start(1) < b for a, b in covered):
            continue
        nm = m.group(1)
        cid, st, _ = link_text(nm, kinds=("test", "lab"))
        out.append({"oid": f"{record_id}:P{k:02d}", "cid": cid, "name": nm, "obs_type": "test", "polarity": None, "value": None, "unit": None, "ref": None,
                    "test_status": "PENDING", "result_state": "PENDING", "observed_at": observed_at, "available_at": available_at, "subject": "PATIENT",
                    "temporality": "CURRENT", "dx_status": None, "lab_group": lab_group_of(nm), "origin": "RECORD_TEXT",
                    "source": {"record_id": record_id, "span": [m.start(), m.end()], "text": m.group(0)}, "excluded": None,
                    "extractor": {"adapter": "PENDING_TEST_RX", "link": st}})
    return out


def build(case):
    """case → (관측 목록). case['observations'](구조화) + case['records'](문장: {record_id, text, observed_at, available_at})."""
    obs = [from_structured(o, i) for i, o in enumerate(case.get("observations") or [])]
    for r in case.get("records") or []:
        got = from_text(r["text"], r["record_id"], r.get("observed_at"), r.get("available_at"))
        cov = [tuple(o["source"]["span"]) for o in got if o.get("obs_type") in ("lab", "test") and o["source"].get("span")]
        obs += got + pending_tests(r["text"], r["record_id"], r.get("observed_at"), r.get("available_at"), cov)
    for o in case.get("hypothetical") or []:   # 가상 응답(다음 단계 재평가용) — 원 기록을 바꾸지 않고 덧붙임
        h = from_structured(o, len(obs))
        h["origin"] = "HYPOTHETICAL"
        obs.append(h)
    return obs
