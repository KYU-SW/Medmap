"""의료진 인용 근거 ↔ 환자 기록 사실 대조(의학적 타당성 판단과 분리).

상태: MATCH(일치) · MISMATCH(불일치) · UNCONFIRMED_AT_TIME(당시 미확인) · RECORD_CONFLICT(환자 기록 간 상충) · CONCEPT_LINK_FAILED(개념 연결 실패) · NOT_COMPARABLE(비교 불가)
원칙: 판단 시점 이후에 확인된 정보는 당시 판단의 오류 근거로 쓰지 않음(later_info 로만 표시) · 기록 없음/검사 대기 ≠ 음성 ·
      다른 시점의 다른 값은 상충이 아님(같은 관측 시각끼리만 상충) · 불일치여도 질환을 배제하지 않음.
"""
from __future__ import annotations

from . import kbx
from .judgment import link_text, ts
import re

from .record import lab_group_of, norm_unit

QUAL_WORDS = {"elevated": "ABNORMAL_HIGH", "high": "ABNORMAL_HIGH", "increased": "ABNORMAL_HIGH", "raised": "ABNORMAL_HIGH", "positive": "POS",
              "low": "ABNORMAL_LOW", "decreased": "ABNORMAL_LOW", "reduced": "ABNORMAL_LOW", "negative": "NEG", "normal": "NORMAL"}
STATE_CLASS = {"ABNORMAL_HIGH": "HIGH", "ABNORMAL_LOW": "LOW", "ABNORMAL": "ABN", "NORMAL": "NORMAL", "QPOS": "POS", "QDET": "POS", "QABNORMAL": "ABN",
               "QNEG": "NEG", "QNOTDET": "NEG", "QNORMAL": "NORMAL", "POS": "POS", "NEG": "NEG", "HIGH": "HIGH", "LOW": "LOW"}


def _reason_concepts(r):
    if r.get("cid"):
        return [r["cid"]], "GIVEN_CID", []
    cid, st, cands = link_text(r.get("text") or "", kinds=("finding", "lab", "test", "disease"))
    if cid:
        return [cid], st, cands
    if st == "AMBIGUOUS":   # 다의 표현: 추출기 의미 후보 전부로 대조(어느 의미로 맞았는지 why 에 기록) — 임의로 하나를 고르지 않음
        sc = [c for x in cands for c in (x.get("sense_candidates") or [x["cid"]])]
        if sc:
            return list(dict.fromkeys(sc)), f"AMBIGUOUS_CANDIDATES({len(sc)})", cands
    return [], st, cands


def _reason_lab_group(r):
    if r.get("lab_group"):
        return r["lab_group"]
    t = (r.get("text") or "").lower()
    for w in QUAL_WORDS:
        t = re.sub(rf"\b{w}\b", " ", t)
    return lab_group_of(t) if t.strip() else None


def _reason_qual(r):
    if r.get("result_state"):
        return STATE_CLASS.get(r["result_state"], r["result_state"])
    t = (r.get("text") or "").lower()
    for w, s in QUAL_WORDS.items():
        if f"{w} " in f"{t} " or t.startswith(w):
            return STATE_CLASS.get(s, s)
    return None


def _matches(o, cids):
    if not o.get("cid") or o.get("excluded"):
        return None
    for c in cids:
        if o["cid"] in kbx.same(c) or kbx.same(o["cid"]) & kbx.same(c):
            return "EXACT"
    for c in cids:
        if o["cid"] in kbx.uncertain_links(c):
            return "UNCERTAIN_LINK"
    return None


def _lab_match(o, r, cids):
    if o.get("obs_type") not in ("lab", "test"):
        return None
    lg = r.get("lab_group")
    if lg and o.get("lab_group") == lg:
        return "LAB_GROUP"
    return _matches(o, cids)


def check_one(r, obs, j_at):
    cids, lst, cands = _reason_concepts(r)
    res = {"rid": r["rid"], "raw": r.get("raw"), "reason_concepts": [{"cid": c, "name": kbx.name(c)} for c in cids], "link_status": lst,
           "matched_observations": [], "later_info": [], "status": None, "why": ""}
    r = dict(r)
    r["lab_group"] = _reason_lab_group(r)
    res["reason_lab_group"] = r["lab_group"]
    if not cids and not r.get("lab_group"):
        res["status"], res["why"] = "CONCEPT_LINK_FAILED", f"인용 근거를 의료 개념에 연결하지 못함({lst})"
        return res
    jt = ts(j_at)
    hits = []
    for o in obs:
        m = _lab_match(o, r, cids) or _matches(o, cids)
        if not m:
            continue
        at = ts(o.get("available_at") or o.get("observed_at"))
        entry = {"oid": o["oid"], "match": m, "subject": o.get("subject"), "polarity": o.get("polarity"), "value": o.get("value"), "unit": o.get("unit"),
                 "result_state": o.get("result_state"), "test_status": o.get("test_status"), "observed_at": o.get("observed_at"),
                 "available_at": o.get("available_at"), "origin": o.get("origin"), "record_id": (o.get("source") or {}).get("record_id")}
        if jt and at and at > jt:
            res["later_info"].append(entry)   # 판단 이후 정보 — 오류 근거로 쓰지 않음
        else:
            entry["time_unknown"] = not (jt and at)
            hits.append(entry)
    if r.get("observed_at"):   # 의료진이 특정 시점 관측을 인용 → 그 시점 관측끼리만 대조
        same_t = [h for h in hits if str(h["observed_at"]) == str(r["observed_at"])]
        res["cited_time"] = r["observed_at"]
        hits = same_t
    res["matched_observations"] = hits
    pat = [h for h in hits if h["subject"] == "PATIENT"]
    if not pat:
        if any(h["subject"] != "PATIENT" for h in hits):
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "환자 본인 관측 없음(가족·타인 관측만) — 환자 상태 미확인"
        elif res["later_info"]:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "판단 시점에는 기록 없음 — 판단 이후 확인된 정보는 당시 오류 근거로 쓰지 않음"
        else:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "판단 시점까지 해당 관측 기록 없음(기록 없음은 음성이 아님)"
        return res
    pending = [h for h in pat if h["test_status"] in ("PENDING", "NOT_DONE")]
    done = [h for h in pat if h not in pending]
    if not done:
        res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "검사 대기·미시행 — 결과 없음(음성 아님)"
        return res
    # 같은 관측 시각끼리만 상충 판정
    by_t = {}
    for h in done:   # 같은 관측 시각끼리만(시각이 명시된 관측만)
        if h["observed_at"]:
            by_t.setdefault(h["observed_at"], []).append(h)
    rq = _reason_qual(r)

    def val(h):
        if h["polarity"] is not None:
            return ("POL", h["polarity"])
        return ("STATE", STATE_CLASS.get(h["result_state"], h["result_state"]), h["value"], norm_unit(h["unit"]))
    for t_, hs in by_t.items():
        vs = {val(h)[:2] for h in hs}
        if len(vs) > 1:
            res["status"], res["why"] = "RECORD_CONFLICT", f"같은 관측 시각({t_})의 기록끼리 서로 다름: {sorted(map(str, vs))}"
            return res
    order = sorted(done, key=lambda h: (str(h["observed_at"] or ""), h["oid"]))
    last = order[-1]
    changed = len({val(h)[:2] for h in order}) > 1
    if changed and any(not h["observed_at"] for h in order):
        res["status"], res["why"] = "NOT_COMPARABLE", "기록마다 값이 다르나 관측 시각 없음 — 어느 것이 판단 당시 상태인지 확인 불가"
        return res
    note = " · 시점별 값 변화 있음(상충 아님, 판단 시점 기준 최신 관측 사용)" if changed else ""
    if last["polarity"] is not None:   # 증상·소견·질환
        want = r.get("polarity", "PRESENT")
        if last["polarity"] == "UNCERTAIN":
            res["status"], res["why"] = "NOT_COMPARABLE", "기록이 불확실 표현" + note
        elif last["polarity"] == want:
            res["status"], res["why"] = "MATCH", f"기록 {last['oid']} {last['polarity']} (연결 {last['match']})" + note
        else:
            res["status"], res["why"] = "MISMATCH", f"인용 {want} ↔ 기록 {last['oid']} {last['polarity']}" + note
        return res
    # 검사
    if r.get("value") is not None and last.get("value") is not None:
        u1, u2 = norm_unit(r.get("unit")), norm_unit(last.get("unit"))
        if u1 and u2 and u1 != u2:
            res["status"], res["why"] = "NOT_COMPARABLE", f"단위 다름({r.get('unit')} vs {last.get('unit')}) — 단위 변환 미지원" + note
            return res
        try:
            a, b = float(r["value"]), float(last["value"])
        except (TypeError, ValueError):
            res["status"], res["why"] = "NOT_COMPARABLE", "수치 형식 비교 불가" + note
            return res
        ok = abs(a - b) <= max(abs(b) * 0.01, 1e-9)
        res["status"] = "MATCH" if ok else "MISMATCH"
        res["why"] = f"인용 {a:g} {r.get('unit') or ''} ↔ 기록 {b:g} {last.get('unit') or ''}" + note
        return res
    lc = STATE_CLASS.get(last.get("result_state"), last.get("result_state"))
    if rq is None:
        res["status"], res["why"] = "NOT_COMPARABLE", "인용 근거에 비교할 값·결과 표현 없음(검사 시행만 확인)" + note
    elif lc in (None, "UNKNOWN"):
        res["status"], res["why"] = "NOT_COMPARABLE", "기록 결과의 정상·이상 판정 불가(기준 범위·정성 결과 없음)" + note
    elif rq == lc or (rq == "ABN" and lc in ("HIGH", "LOW", "POS")) or (rq == "POS" and lc in ("HIGH", "ABN")) or (rq == "NEG" and lc == "NORMAL") or (rq == "NORMAL" and lc == "NEG"):
        res["status"], res["why"] = "MATCH", f"인용 {rq} ↔ 기록 {last['oid']} {last.get('result_state')}" + note
    else:
        res["status"], res["why"] = "MISMATCH", f"인용 {rq} ↔ 기록 {last['oid']} {last.get('result_state')}" + note
    return res


def check(judgment, obs):
    return [check_one(r, obs, judgment.get("at")) for r in judgment.get("reasons", [])]
