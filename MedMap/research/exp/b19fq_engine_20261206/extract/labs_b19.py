"""BASE-19 S2-b — 검사 결과 공통 처리: 자료별 검사 항목 → 공통 검사 개념 그룹, 자유문 '검사명 + 수치' 탐지, 결과 해석 (2026-12-04).

공통 검사 개념 그룹(lgid): build_labs.py 의 lab_concept 를 '자료 원래 이름에서 나온 같은 짧은 이름(약어 포함)'을 공유하면 같은 그룹으로 묶음
  (예: eICU 'ALT (SGPT)' 와 MIMIC 'Alanine Aminotransferase (ALT)'). 소변·복수·흉수·뇌척수액 등 체액이 다른 항목은 묶지 않는다.
해석(우선순위):
  1) BASE-04 검사 계약(labresult_b04.normalize)이 아는 검사(28종 + BASE-09 추가)면 그 결과 상태·단위 변환을 그대로 사용
  2) 자료가 준 이상 표지(MIMIC flag='abnormal', MC-MED Component_abnormal, 범위 밖) 또는 자료가 준 기준 범위
  3) 기준 범위가 없으면 해석하지 않음(INTERPRETATION_UNKNOWN) — 정상으로 두지 않는다.
결과 상태(ADD-1 1-1): NOT_ORDERED / PENDING / NORMAL / ABNORMAL_LOW / ABNORMAL_HIGH / ABNORMAL / UNKNOWN.
"""
from __future__ import annotations

import re
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
EXP = Path(__file__).resolve().parents[2]
TOK = re.compile(r"[a-z0-9]+")
FLUID_OTHER = re.compile(r"\b(?:urine|ur|ascites|ascitic|pleural|csf|cerebrospinal|joint|synovial|body fluid|stool|fecal|peritoneal|bal|sputum|other)\b", re.I)
NUM = re.compile(r"^\s*(?:of|was|is|were|=|:|at|level|levels)?\s*(<|>|<=|>=)?\s*(-?\d+(?:\.\d+)?)\s*(%|[a-zA-Zµμ/^0-9.]+(?:/[a-zA-Z0-9.^]+)?)?")
QUAL = re.compile(r"^[^.;,]{0,25}?\b(elevated|high|increased|raised|low|decreased|reduced|normal|wnl|within normal limits|positive|negative|undetectable)\b", re.I)


@lru_cache(maxsize=1)
def _con():
    return sqlite3.connect(f"file:{KB}?mode=ro", uri=True, check_same_thread=False)


@lru_cache(maxsize=1)
def groups():
    """lid → lgid. 자료 원래 이름에서 온 용어(*_NAME)를 공유하는 혈액(기본) 항목끼리 합집합."""
    con = _con()
    name = dict(con.execute("SELECT lid, name FROM lab_concept"))
    fluid = {}
    for lid, fl, nm in con.execute("SELECT lid, fluid, name FROM lab_name"):
        other = bool(FLUID_OTHER.search(f"{fl} {nm}")) and "blood" not in (fl or "").lower()
        fluid[lid] = fluid.get(lid, False) or other
    par = {}

    def f(x):
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    by_term = {}
    for n, lid, src in con.execute("SELECT norm, lid, src FROM lab_term WHERE src LIKE '%_NAME'"):
        if fluid.get(lid):
            continue
        by_term.setdefault(n, set()).add(lid)
    for n, lids in by_term.items():
        if len(n) <= 2:
            continue
        lids = sorted(lids)
        for x in lids[1:]:
            a, b = f(lids[0]), f(x)
            if a != b:  # 뿌리는 UMLS CUI 쪽(표시 이름 안정)
                if a.startswith("C") and not b.startswith("C"):
                    par[b] = a
                else:
                    par[a] = b
    return {lid: f(lid) for lid in name}, fluid, name


@lru_cache(maxsize=1)
def text_lexicon():
    """정규화 검사명 → [(lgid, is_other_fluid)] (혈액 우선 정렬)."""
    g, fluid, _ = groups()
    out = {}
    for n, lid in _con().execute("SELECT norm, lid FROM lab_term"):
        if not n or n.isdigit() or len(n) < 2:
            continue
        out.setdefault(n, set()).add((g.get(lid, lid), bool(fluid.get(lid))))
    return {k: sorted(v, key=lambda t: (t[1], t[0])) for k, v in out.items()}


def lgid_of(dataset: str, code) -> str | None:
    r = _con().execute("SELECT lid FROM lab_name WHERE dataset=? AND code=?", (dataset, str(code))).fetchone()
    if not r:
        return None
    return groups()[0].get(r[0], r[0])


def lab_name(lgid: str) -> str:
    return groups()[2].get(lgid, lgid)


def interpret(value, unit, ref_lo=None, ref_hi=None, flag=None, status=None):
    """구조화·자유문 공통 결과 상태. 기준 범위가 없으면 UNKNOWN(정상 아님)."""
    if status == "PENDING":
        return "PENDING"
    if value is None and not flag:
        return "UNKNOWN"
    if flag:
        f = str(flag).strip().lower()
        if f in ("abnormal", "a", "h", "high", "hh", "y", "yes", "true", "1") and value is not None and ref_lo is not None and value < ref_lo:
            return "ABNORMAL_LOW"
        if f in ("h", "high", "hh"):
            return "ABNORMAL_HIGH"
        if f in ("l", "low", "ll"):
            return "ABNORMAL_LOW"
        if f in ("abnormal", "a", "y", "yes", "true", "1"):
            if value is not None and ref_hi is not None and value > ref_hi:
                return "ABNORMAL_HIGH"
            return "ABNORMAL"
    if value is not None and ref_lo is not None and ref_hi is not None:
        if value < ref_lo:
            return "ABNORMAL_LOW"
        if value > ref_hi:
            return "ABNORMAL_HIGH"
        return "NORMAL"
    return "UNKNOWN"


QSTATE_TERMS = [  # 79회차 2차 지시 3항: 정성 결과 상태(검사 종류에 따라 뜻이 달라 '양성=이상'으로 바꾸지 않음) — build_lablik_v3 와 같은 어휘
    ("QNOTDET", ("not detected", "none detected", "undetectable", "below detection")),
    ("QNEG", ("negative", "neg", "nonreactive", "non-reactive", "non reactive", "absent", "not present", "none seen", "not seen", "no growth")),
    ("QUNCERTAIN", ("equivocal", "indeterminate", "borderline", "inconclusive", "weakly positive", "weak positive")),
    ("QUNREADABLE", ("unable to determine", "unable to report", "unsatisfactory", "insufficient sample", "hemolyzed", "clotted", "uninterpretable")),
    ("PENDING_TEXT", ("pending", "to follow", "sent out")),
    ("QDET", ("detected",)),
    ("QPOS", ("positive", "pos", "reactive", "present", "1+", "2+", "3+", "4+")),
    ("QNORMAL", ("normal", "wnl", "within normal limits")),
    ("QABNORMAL", ("abnormal",)),
]
_QS_RX = [(st, re.compile(r"^([^.;,]{0,25}?)\b(" + "|".join(re.escape(t) for t in ts) + r")(?![\w+])", re.I)) for st, ts in QSTATE_TERMS]


def qual_state(text_after: str, stop_words=None):
    """검사명 뒤(최대 25자 안, 문장부호 전) 정성 결과 상태(QPOS·QNEG·QDET·QNOTDET·QNORMAL·QABNORMAL·QUNCERTAIN·QUNREADABLE·PENDING_TEXT) 또는 None.
    부정 표현을 먼저 검사(not detected 가 detected 로 잡히지 않게). stop_words: 그 사이에 다른 검사명이 끼면 그 검사의 결과로 보지 않음."""
    for st, rx in _QS_RX:
        m = rx.match(text_after or "")
        if m:
            pre = set(re.findall(r"[a-z0-9]+", m.group(1).lower()))
            if stop_words and pre & stop_words:
                return None
            return st
    return None


@lru_cache(maxsize=1)
def lab_single_words() -> frozenset:
    """자유문 검사 사전의 한 단어 검사명(정성 결과가 다른 검사명을 건너 붙지 않게 하는 경계)."""
    return frozenset(k for k in text_lexicon() if " " not in k and len(k) >= 3)


def qualitative(text_after: str):
    m = QUAL.match(text_after or "")
    if not m:
        return None
    w = m.group(1).lower()
    if w in ("elevated", "high", "increased", "raised"):
        return "ABNORMAL_HIGH"
    if w in ("low", "decreased", "reduced"):
        return "ABNORMAL_LOW"
    if w in ("normal", "wnl", "within normal limits", "negative", "undetectable"):
        return "NORMAL"
    if w == "positive":
        return "ABNORMAL"
    return None


@lru_cache(maxsize=1)
def _b04():
    """BASE-04 검사 계약(수정 없이 import). 실패하면 None(이유 기록)."""
    try:
        sys.path.insert(0, str(EXP / "base04_lab_interp"))
        import labresult_b04 as LR  # noqa: E402
        return LR
    except Exception as e:  # noqa: BLE001
        return repr(e)


def b04_normalize(name: str, value, unit, ref_lo=None, ref_hi=None, eid="t", pk="p"):
    """BASE-04 가 아는 검사면 LabResult(단위 변환·결과 상태)로 정규화. 모르면 None. 예외는 숨기지 않고 'B04_ERROR:<종류>' 로 돌려준다.
    BASE-04 는 검사실 보고 기준범위만 쓴다(LAB_ONLY) — 기준범위가 없으면 이상 여부를 판정하지 않는 것이 정상 동작."""
    LR = _b04()
    if isinstance(LR, str):
        return f"B04_IMPORT_ERROR:{LR[:60]}"
    cid, basis, mismatch = LR.concept_of(name=name)
    if not cid:
        return None
    try:
        return LR.normalize({"event_id": eid, "patient_key": pk, "name": name, "value": value, "unit": unit, "ref_low": ref_lo, "ref_high": ref_hi})
    except Exception as e:  # noqa: BLE001
        return f"B04_ERROR:{type(e).__name__}"


def interpret_b04(lr):
    """BASE-04 결과 → 공통 상태. 표준 단위 값과 (검사실) 기준범위로 판정, 없으면 UNKNOWN."""
    if lr is None or isinstance(lr, str):
        return None
    if lr.status in ("PENDING",):
        return "PENDING"
    if lr.status not in ("RESULTED", "BELOW_DETECTION", "ABOVE_DETECTION"):
        return f"UNKNOWN:{lr.status}"
    v = lr.value if lr.value is not None else lr.value_std
    return interpret(v, lr.unit_raw, lr.ref_low, lr.ref_high)
