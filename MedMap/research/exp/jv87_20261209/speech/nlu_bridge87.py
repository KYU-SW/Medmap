"""87회차: 기존 한국어 증상 이해 모듈(symptom-ontology STEP29.3 R2 NLU + STEP30 어댑터) 연결.
규칙 파서(parse87)가 못 잡은 증상 표현을 보충한다(겹치는 위치는 규칙 쪽 유지). STEP30 의 범주 → 극성:
A·B(증상 지지·신규 후보) → PRESENT · C(부정) → ABSENT · D(과거·해소) → PRESENT+PAST · F(불확실) → UNCERTAIN · E(다른 사람)·G(비증상)·H(미상) → 버림(사유 기록).
STEP30 자체 판정: 합성 문장 평가·사람 검증 0 — 보충 입력으로만 쓰고 출처를 'STEP30_NLU' 로 표시한다."""
from __future__ import annotations

import sys
from pathlib import Path

S30 = Path.home() / "medmap-worktrees/symptom-ontology/exp/step30_doctor_nlu_integration/scripts"
_A = None

# STEP30 canonical → (parse87 코드, 영어 이름). pain·swelling 은 부위 단서로 나눔.
CANON = {"dyspnea": ("MM:CC_DYSPNEA", "dyspnea"), "cough": ("MM:CC_COUGH", "cough"), "fever": ("FIND:FEVER", "fever"), "hemoptysis": ("MM:CC_HEMOPTYSIS", "hemoptysis"),
         "palpitations": ("FIND:PALPITATION", "palpitations"), "loc": ("MM:CC_SYNCOPE", "syncope"), "fatigue": ("FIND:FATIGUE", "fatigue"), "chills": ("FIND:CHILLS", "chills"),
         "nausea": ("FIND:NAUSEA", "nausea"), "vomiting": ("FIND:VOMITING", "vomiting"), "dizziness": ("FIND:DIZZINESS", "dizziness"), "diarrhea": ("FIND:DIARRHEA", "diarrhea"),
         "confusion": ("FIND:CONFUSION", "confusion"), "decreased_appetite": ("FIND:ANOREXIA", "anorexia"), "heartburn": ("FIND:HEARTBURN", "heartburn"),
         "hematemesis": ("FIND:HEMATEMESIS", "hematemesis"), "limb_weakness": ("FIND:LIMB_WEAKNESS", "weakness of limb"), "sore_throat": ("FIND:SORE_THROAT", "sore throat")}
EXTRA_CIDS = {}


def _load():
    global _A
    if _A is None:
        if str(S30) not in sys.path:
            sys.path.append(str(S30))
        import doctor_integration_adapter as A
        _A = A
    return _A


def _code_for(it):
    c = it.get("canonical_id")
    span = it.get("raw_span") or ""
    if c == "pain" or c == "pain+anatomical_site":
        if any(w in span for w in ("가슴", "흉", "명치")):
            return "MM:CC_CHEST_PAIN", "chest pain"
        return "FIND:PAIN", "pain"
    if c == "swelling":
        if any(w in span for w in ("다리", "발", "종아리", "발목", "하지")):
            return "FIND:LEG_SWELLING", "leg swelling"
        return "FIND:EDEMA", "edema"
    return CANON.get(c, (None, None))


def supplement(text_norm: str, taken_spans: list[tuple[int, int]], cid_of, taken_meta=()) -> tuple[list[dict], list[dict]]:
    """반환: (추가 언급 목록[parse87 mention 형식], 버린 항목 사유)."""
    A = _load()
    pkt = A.analyze(text_norm)
    add, dropped = [], []
    for it in pkt.get("items") or []:
        s, e = it.get("span_start"), it.get("span_end")
        if s is None or e is None:
            continue
        if any(not (e <= a or s >= b) for a, b in taken_spans):
            continue
        cat = it.get("category")
        code, en = _code_for(it)
        if code == "FIND:PAIN" and any(ts[2] == "MM:CC_CHEST_PAIN" and ts[3] == it.get("sentence_index", 0) for ts in taken_meta):
            dropped.append({"span": [s, e], "category": cat, "canonical_id": it.get("canonical_id"), "reason": "SAME_SENTENCE_CHEST_PAIN_ALREADY"})
            continue
        if cat in ("E", "G", "H") or code is None:
            dropped.append({"span": [s, e], "category": cat, "canonical_id": it.get("canonical_id"), "reason": "OTHER_PERSON/NON_SYMPTOM/UNKNOWN/UNMAPPED"})
            continue
        pol = {"A": "PRESENT", "B": "PRESENT", "C": "ABSENT", "D": "PRESENT", "F": "UNCERTAIN"}[cat]
        m = {"sent": it.get("sentence_index", 0), "clause": -1, "span": (s, e), "text": it.get("raw_span"), "kind": "finding", "code": code, "en": en,
             "polarity": pol, "cue": f"STEP30:{cat}", "source": "STEP30_NLU", "causal": False, "topic": False}
        if cat == "D":
            m["temporality"] = "PAST"
        add.append(m)
    return add, dropped
