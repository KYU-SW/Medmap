"""의료진 판단 구조화·개념 연결. 판단 이유는 입력된 것만 쓰고, 없으면 NOT_GIVEN(생성하지 않음)."""
from __future__ import annotations

from datetime import datetime

from . import ENG  # noqa: F401
from . import kbx
import extractor_b19 as X

STAGES = ("SUSPECTED", "WORKING", "CONFIRMED", "RULED_OUT", "WITHDRAWN", "UNSPECIFIED")


def ts(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=None)
    except ValueError:
        return None


def link_text(text, kinds=("disease", "finding")):
    """문장 → 개념 후보(기존 추출기). 반환: (선택 cid 또는 None, 상태, 후보 목록)."""
    evs = [e for e in X.extract(text, "", "j") if e.concept_type in kinds]
    if not evs:
        return None, "NO_CONCEPT", []
    cands = [{"cid": e.concept_id, "name": kbx.name(e.concept_id), "type": e.concept_type, "sense": e.sense_status, "text": e.original_text,
              "assertion": e.assertion_status, "dx_status": e.diagnosis_status, "sense_candidates": list(e.sense_candidates or ())} for e in evs]
    evs.sort(key=lambda e: (e.concept_type != kinds[0], e.sense_status == "AMBIGUOUS", -(e.span[1] - e.span[0])))
    e0 = evs[0]
    cov = len(e0.original_text) / max(1, len(" ".join(str(text).split())))
    if e0.sense_status == "AMBIGUOUS":
        if kbx.same_meaning(list(e0.sense_candidates or ())):
            return e0.concept_id, "LINKED_SAME_MEANING_CANDIDATES", cands
        return None, "AMBIGUOUS", cands
    if cov < 0.6:
        return None, f"PARTIAL_LINK('{e0.original_text}'만 연결 — 문장 {cov:.0%})", cands
    return e0.concept_id, "LINKED", cands


def build(j):
    """입력 판단 dict → 구조화 판단. 필드: disease_text|disease_cid · stage · at · reasons(None=미기재) · raw."""
    out = {"jid": j.get("jid", "J1"), "disease_text": j.get("disease_text"), "stage": j.get("stage") or "UNSPECIFIED", "at": j.get("at"),
           "raw": j.get("raw"), "reasons_status": "GIVEN" if j.get("reasons") else "NOT_GIVEN", "reasons": [], "link": {}}
    if out["stage"] not in STAGES:
        out["stage"] = "UNSPECIFIED"
    if j.get("disease_cid"):
        cid, st, cands = j["disease_cid"], "GIVEN_CID", []
    else:
        cid, st, cands = link_text(j.get("disease_text") or "")
    k = kbx.kind(cid) if cid else None
    if cid and k != "disease":
        st = f"LINKED_TO_{(k or 'UNKNOWN').upper()}(질환 개념 아님)"
    out["disease_cid"] = cid if (cid and k == "disease") else None
    out["link"] = {"status": st, "cid": cid, "name": kbx.name(cid) if cid else None, "kind": k, "candidates": cands}
    for i, r in enumerate(j.get("reasons") or []):
        r = dict(r) if isinstance(r, dict) else {"text": str(r)}
        r.setdefault("rid", f"R{i + 1}")
        r.setdefault("raw", r.get("text"))
        r.setdefault("polarity", "PRESENT")
        out["reasons"].append(r)
    return out
