"""의료진 인용 근거 ↔ 환자 기록 사실 대조(v0.2). 의학적 타당성 판단과 분리.

상태: MATCH · MISMATCH · UNCONFIRMED_AT_TIME · RECORD_CONFLICT · CONCEPT_LINK_FAILED · NOT_COMPARABLE
v0.2 변경
- 시점: timepolicy 공통 함수(판단 시점에 확인 가능했다는 근거가 있는 관측만 사실 대조에 사용, 시점 불명은 따로)
- 같은 관측·상충: instances 공통 함수(검체·명시 시각 기준, 정정·최종 결과 해소 출처 보존)
- 환자 본인 관측만 대조(가족 관측은 '환자 상태 미확인' 사유로만 표시)
- 개념 연결 수준: SAME(같은 개념) · SYNONYM(기존 동의 묶음) · AMBIGUOUS_CANDIDATE(추출기 의미 후보 중 같은 개념) · HIER(상·하위) · UNCERTAIN_LINK · FAILED
  → MATCH 는 SAME·SYNONYM·AMBIGUOUS_CANDIDATE 만. 상·하위·불확실 연결만 있으면 NOT_COMPARABLE.
- 검사: 단위가 없거나 다르면(BASE-04 검증 변환이 없으면) NOT_COMPARABLE · '음성'과 '정상'을 같은 상태로 보지 않음
"""
from __future__ import annotations

import re

from . import instances as INS
from . import kbx
from . import timepolicy as TP
from .judgment import link_text
from .record import lab_group_of, norm_unit

QUAL_WORDS = {"elevated": "HIGH", "high": "HIGH", "increased": "HIGH", "raised": "HIGH", "positive": "POS", "detected": "POS",
              "low": "LOW", "decreased": "LOW", "reduced": "LOW", "negative": "NEG", "normal": "NORMAL", "undetectable": "NEG"}
STATE_CLASS = {"ABNORMAL_HIGH": "HIGH", "ABNORMAL_LOW": "LOW", "ABNORMAL": "ABN", "NORMAL": "NORMAL", "QPOS": "POS", "QDET": "POS", "QABNORMAL": "ABN",
               "QNEG": "NEG", "QNOTDET": "NEG", "QNORMAL": "NORMAL", "POS": "POS", "NEG": "NEG", "HIGH": "HIGH", "LOW": "LOW"}
MATCH_LEVELS = ("SAME", "SYNONYM", "AMBIGUOUS_CANDIDATE")


def _reason_concepts(r):
    if r.get("cid"):
        return [r["cid"]], "GIVEN_CID", []
    t = f" {(r.get('text') or '')} "
    for w in QUAL_WORDS:   # 결과 표현(negative·elevated 등)은 개념 연결 범위 판정에서 뺌
        t = re.sub(rf"(?i)\b{w}\b", " ", t)
    cid, st, cands = link_text(" ".join(t.split()), kinds=("finding", "lab", "test", "disease"))
    if cid:
        return [cid], st, cands
    if st == "AMBIGUOUS":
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
    t = f" {(r.get('text') or '').lower()} "
    for w, s in QUAL_WORDS.items():
        if f" {w} " in t:
            return s
    return None


def link_level(o, cids, ambiguous):
    """관측 개념 ↔ 인용 개념 연결 수준."""
    if not o.get("cid"):
        return None
    for c in cids:
        if o["cid"] == c:
            return "AMBIGUOUS_CANDIDATE" if ambiguous else "SAME"
    for c in cids:
        if o["cid"] in kbx.same(c) or kbx.same(o["cid"]) & kbx.same(c):
            return "SYNONYM"
    for c in cids:
        if o["cid"] in kbx.hier(c):
            return "HIER"
    for c in cids:
        if o["cid"] in kbx.uncertain_links(c):
            return "UNCERTAIN_LINK"
    return None


def _obs_level(o, r, cids, ambiguous):
    if o.get("obs_type") in ("lab", "test") and r.get("lab_group") and o.get("lab_group") == r["lab_group"]:
        return "SAME"
    if r.get("b09_test") and o.get("b09_test") == r["b09_test"]:   # 같은 제품·기준 검사 코드
        return "SAME"
    return link_level(o, cids, ambiguous)


def _lab_compare(r, rep):
    """검사 값 대조. 반환 (상태, 이유)."""
    if r.get("value") is not None:
        if rep.get("value") is None:
            return "NOT_COMPARABLE", "기록에 수치 없음"
        u1, u2 = norm_unit(r.get("unit")), norm_unit(rep.get("unit"))
        if not u1 or not u2:
            return "NOT_COMPARABLE", f"단위 확인 필요(인용 {r.get('unit')} / 기록 {rep.get('unit')})"
        a, b = float(r["value"]), float(rep["value"])
        if u1 != u2:
            sa = INS._std_lab({"name": rep.get("name"), "b09_test": rep.get("b09_test") or r.get("b09_test"), "value": a, "unit": r.get("unit"), "obs_type": "lab"})
            sb = INS._std_lab(rep)
            if not (sa and sb and sa[1] == sb[1]):
                return "NOT_COMPARABLE", f"단위 다름({r.get('unit')} vs {rep.get('unit')}) — 공통 검사 카탈로그에 검증된 변환 없음"
            a, b, note = sa[0], sb[0], f" (BASE-04 변환 {sa[1]})"
        else:
            note = ""
        ok = abs(a - b) <= max(abs(b) * 0.01, 1e-9)
        return ("MATCH" if ok else "MISMATCH"), f"인용 {r['value']} {r.get('unit')} ↔ 기록 {rep['value']} {rep.get('unit')}{note}"
    rq = _reason_qual(r)
    lc = STATE_CLASS.get(rep.get("result_state"), rep.get("result_state"))
    if rq is None:
        return "NOT_COMPARABLE", "인용 근거에 비교할 값·결과 표현 없음"
    if lc in (None, "UNKNOWN"):
        return "NOT_COMPARABLE", "기록 결과의 정상·이상 판정 불가(기준 범위·정성 결과 없음)"
    if rq == lc or (rq == "ABN" and lc in ("HIGH", "LOW")) or (rq == "POS" and lc == "ABN"):
        return "MATCH", f"인용 {rq} ↔ 기록 {rep.get('result_state')}"
    if {rq, lc} == {"NEG", "NORMAL"}:
        return "NOT_COMPARABLE", "'음성'과 '정상'은 검사마다 의미가 달라 같은 상태로 보지 않음(검사별 의미 확인 필요)"
    return "MISMATCH", f"인용 {rq} ↔ 기록 {rep.get('result_state')}"


def check_one(r, obs, j_at, tz=None):
    cids, lst, cands = _reason_concepts(r)
    ambiguous = lst.startswith("AMBIGUOUS")
    r = dict(r)
    r["lab_group"] = _reason_lab_group(r)
    res = {"rid": r["rid"], "raw": r.get("raw"), "reason_concepts": [{"cid": c, "name": kbx.name(c)} for c in cids], "link_status": lst,
           "reason_lab_group": r["lab_group"], "matched_observations": [], "weak_links": [], "later_info": [], "time_unknown": [], "time_invalid": [], "status": None, "why": ""}
    if not cids and not r.get("lab_group") and not r.get("b09_test"):
        res["status"], res["why"] = "CONCEPT_LINK_FAILED", f"인용 근거를 의료 개념에 연결하지 못함({lst})"
        return res
    strong, weak = [], []
    for o in TP.annotate(obs, j_at, tz):
        if o.get("excluded") or o.get("origin") == "HYPOTHETICAL" and r.get("ignore_hypothetical"):
            continue
        lv = _obs_level(o, r, cids, ambiguous)
        if not lv:
            continue
        e = {"oid": o["oid"], "link_level": lv, "subject": o.get("subject"), "polarity": o.get("polarity"), "value": o.get("value"), "unit": o.get("unit"),
             "result_state": o.get("result_state"), "test_status": o.get("test_status"), "observed_at": o.get("observed_at"),
             "available_at": o.get("available_at"), "time_status": o["time_status"], "origin": o.get("origin")}
        if o["time_status"] == TP.ORDER_INVALID:   # v0.2(JV): 결과 시각 < 채취 시각 — 자료 정의상 비정상, 사실 대조에 쓰지 않음
            res["time_invalid"].append(e)
            continue
        if o["time_status"] == TP.AFTER:
            res["later_info"].append(e)
            continue
        if o["time_status"] in (TP.UNKNOWN, TP.TZ_INCOMPARABLE):
            res["time_unknown"].append(e)
            continue
        (strong if lv in MATCH_LEVELS else weak).append((o, e))
    res["weak_links"] = [e for _, e in weak]
    res["matched_observations"] = [e for _, e in strong]
    if r.get("observed_at"):   # 특정 시점 관측 인용
        d = TP.parse(r["observed_at"], tz)
        strong = [(o, e) for o, e in strong if TP.parse(o.get("observed_at"), tz) == d]
        res["cited_time"] = r["observed_at"]
    pat = [(o, e) for o, e in strong if o.get("subject") == "PATIENT"]
    if not pat:
        if any(o.get("subject") != "PATIENT" for o, _ in strong):
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "환자 본인 관측 없음(가족·타인 관측만) — 환자 상태 미확인"
        elif weak:
            res["status"], res["why"] = "NOT_COMPARABLE", f"상·하위 또는 불확실한 개념 연결만 있음({sorted({e['link_level'] for _, e in weak})}) — 사실 일치로 판정하지 않음"
        elif res["time_unknown"]:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "관련 기록은 있으나 판단 시점에 확인 가능했는지 불명(확인 가능 시각 없음·시간대 비교 불가)"
        elif res["time_invalid"]:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "관련 기록의 결과 확인 시각이 채취 시각보다 빠름(시각 순서 비정상) — 판단 시점 확인 여부 불명"
        elif res["later_info"]:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "판단 시점에는 기록 없음 — 판단 이후 확인된 정보는 당시 오류 근거로 쓰지 않음"
        else:
            res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "판단 시점까지 해당 관측 기록 없음(기록 없음은 음성이 아님)"
        return res
    pending = [(o, e) for o, e in pat if o.get("test_status") in ("PENDING", "NOT_DONE")]
    done = [o for o, e in pat if (o, e) not in pending]
    if not done:
        res["status"], res["why"] = "UNCONFIRMED_AT_TIME", "검사 대기·미시행 — 결과 없음(음성 아님)"
        return res
    insts = INS.build(done, tz)
    groups = INS.by_target(insts)
    reps = []
    for _k, its in groups.items():
        rep_i, changed, no_time = INS.latest(its, tz)
        reps.append((rep_i, changed, no_time))
    conflict = [x for x in reps if x[0]["status"] == "CONFLICT"]
    if conflict:
        ci = conflict[0][0]
        res["status"], res["why"] = "RECORD_CONFLICT", f"같은 관측({ci['id'][0]}:{ci['id'][1]})에 해소되지 않은 서로 다른 기록 {ci.get('conflict_values')}"
        return res
    rep_i, changed, no_time = sorted(reps, key=lambda x: TP.sort_key(x[0]["rep"], tz))[-1]
    rep = rep_i["rep"]
    if no_time:
        res["status"], res["why"] = "NOT_COMPARABLE", "기록마다 값이 다르나 같은 관측인지 확인할 시각·검체 식별 없음"
        return res
    note = (" · 시점별 변화(상충 아님, 판단 시점 기준 최신 관측 사용)" if changed else "") + \
           (f" · 정정·최종 결과로 해소({rep_i['resolution']['rule']}, {rep_i['resolution']['by']})" if rep_i["status"] == "RESOLVED" else "")
    if rep.get("obs_type") in ("lab", "test"):
        st, why = _lab_compare(r, rep)
        res["status"], res["why"] = st, why + note
        return res
    want = r.get("polarity", "PRESENT")
    if rep.get("polarity") == "UNCERTAIN":
        res["status"], res["why"] = "NOT_COMPARABLE", "기록이 불확실 표현" + note
    elif rep.get("polarity") == want:
        res["status"], res["why"] = "MATCH", f"기록 {rep['oid']} {rep['polarity']}" + note
    else:
        res["status"], res["why"] = "MISMATCH", f"인용 {want} ↔ 기록 {rep['oid']} {rep.get('polarity')}" + note
    return res


def check(judgment, obs, tz=None):
    """v0.3: 판단 시점이 없으면 기록 대조 결과(record_comparison)는 남기되 상태는 TIME_UNVERIFIED(당시 일치·불일치 확정 안 함)."""
    out = []
    no_jt = TP.parse(judgment.get("at"), tz) is None
    for r in judgment.get("reasons", []):
        res = check_one(r, obs, judgment.get("at"), tz)
        if no_jt and res["status"] in ("MATCH", "MISMATCH", "RECORD_CONFLICT", "NOT_COMPARABLE", "UNCONFIRMED_AT_TIME") and res["status"] != "CONCEPT_LINK_FAILED":
            res["record_comparison"] = res["status"]
            res["status"] = "TIME_UNVERIFIED"
            res["why"] = "판단 시점 없음 — 기록 대조 " + res["record_comparison"] + "(당시 확인 여부 미검증): " + res["why"]
        out.append(res)
    return out
