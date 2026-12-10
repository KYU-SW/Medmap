"""87회차: 한국어(영어 혼용) 의사 발화 → 판단 엔진 입력(case).

출력 case = {"judgment": {...}, "judgments": [...], "observations": [...], "parse": {...}}
- judgment: 첫 번째 '의심·작업·확진' 판단(없으면 배제 판단). 엔진(jv.pipeline.verify_full)이 받는 형식.
- observations: 발화에서 나온 관측(증상·소견·범주 결과·검사값·활력). 환자 기록 관측은 merge_record 로 합친다.
- parse: 언급 목록(원문 위치·근거 단서), 판단 못 한 부분(unparsed) — 조용히 버리지 않는다.
판정(정상/비정상)은 하지 않는다. 값·단위·범주만 옮기고 판정은 엔진 기준(출처 있는 지식)이 한다.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone

from . import lexicon87 as L
import json as _json
from pathlib import Path as _Path

import os as _os
_CIDF = _Path(__file__).with_name("cids87.json")
# 공개 모드(MEDMAP_PUBLIC=1)·파일 없음: UMLS 개념 번호 없이 동작(코드로만 전달) — cids87.json 은 UMLS 파생이라 공개 저장소에 넣지 않음
_CIDS = {} if (_os.environ.get("MEDMAP_PUBLIC") == "1" or not _CIDF.exists()) else {k: v.get("cid") for k, v in _json.loads(_CIDF.read_text(encoding="utf-8")).items()}
if _CIDS:
    _CIDS.update(L.CID_OVERRIDE)


def cid_of(code):
    return _CIDS.get(code)

# ---------------- 정규화·분할 ----------------
_FW = str.maketrans("０１２３４５６７８９．，：／％", "0123456789.,:/%")


_KD = {"영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "륙": 6, "칠": 7, "팔": 8, "구": 9}
_KU = {"십": 10, "백": 100, "천": 1000}
_KNUM_TOKEN = re.compile(r"(?<![가-힣])([영공일이삼사오육륙칠팔구십백천만]+(?:\s*점\s*[영공일이삼사오육륙칠팔구]+)?)(?![가-힣])|(?<![가-힣])([영공일이삼사오육륙칠팔구십백천만]+(?:\s*점\s*[영공일이삼사오육륙칠팔구]+)?)(?=\s*(?:도|퍼센트|프로|%|회|번|점|mg|ng|pg|ug|g/|mmhg|mmol|으로|이고|이요|입니다|이에요|정도|나왔|이상|이하|까지)|(?:으로|이고|이요|입니다|이에요|정도|나왔|에\s|에$))")


def _kint(w):
    """한자어 수(만 미만 + 만 단위) → 정수. 형식이 맞지 않으면 None."""
    if not w:
        return None
    total, part, cur = 0, 0, None
    if "만" in w:
        a, b = w.split("만", 1)
        hi = _kint(a) if a else 1
        lo = _kint(b) if b else 0
        return None if hi is None or lo is None else hi * 10000 + lo
    for ch in w:
        if ch in _KD:
            if cur is not None:   # 자릿수 나열(이 오 = 25 처럼 읽는 경우)
                cur = cur * 10 + _KD[ch]
            else:
                cur = _KD[ch]
        elif ch in _KU:
            part += (cur if cur is not None else 1) * _KU[ch]
            cur = None
        else:
            return None
    return total + part + (cur or 0)


_KN = "영공일이삼사오육륙칠팔구십백천만"
_UNIT_AFTER = r"(?=\s*(?:도|퍼센트|프로|%|회|번|mg|ng|pg|ug|g/|mmhg|mmol|bpm|kg|cm|살|세|갑))"


def korean_numbers(t: str) -> str:
    """음성 인식 결과의 한자어 수 읽기 → 숫자. 오변환 방지(87회차 심사 지적 반영):
    - 소수(삼십팔 점 오)는 먼저 변환 · 연속 숫자 범위(이삼일·삼사 일)는 '2~3' 으로 · 그 밖의 낱말은 십·백·천·만이 들어 있거나 바로 뒤에 단위가 올 때만.
    - '일이 많아서'·'사이에'·'이상' 같은 일반 낱말은 바꾸지 않는다."""
    def dec(m):
        whole, frac = m.group(1) or "", m.group(2)
        ia = _kint(whole) if whole else 0
        return m.group(0) if ia is None else f"{ia}." + "".join(str(_KD[c]) for c in frac)
    t = re.sub(rf"(?<![가-힣])([{_KN}]*)\s*점\s*([영공일이삼사오육륙칠팔구]+)(?=[^가-힣]|$|도|퍼센트)", dec, t)
    # 범위(이삼일 → 2~3 일): 연속한 한 자리 수 두 개 + 기간 단위
    seq = "일이삼사오육칠팔구"
    t = re.sub(r"(?<![가-힣])([일이삼사오육칠팔])([이삼사오육칠팔구])\s*(일|시간|주|개월|년|회|번)(?=\s|$|[,.]|전|째|간|동안|부터|뒤|후|정도|쯤)",
               lambda m: f"{_KD[m.group(1)]}~{_KD[m.group(2)]} {m.group(3)}" if seq.index(m.group(2)) == seq.index(m.group(1)) + 1 else m.group(0), t)
    # 수 + 기간 단위(이일 전·삼 일 전·사 시간)
    t = re.sub(r"(?<![가-힣])([영공일이삼사오육륙칠팔구십백]+)\s*(일|시간|주|개월|년|회|번|분|갑)(?=\s*(?:전|째|간|동안|부터|뒤|후|이내|내|정도|쯤|가량|이상|이하|년|\s|$|[,.]))",
               lambda m: (str(_kint(m.group(1))) + " " + m.group(2)) if _kint(m.group(1)) is not None and (len(m.group(1)) > 1 or m.group(2) != "일" or True) else m.group(0), t)

    def rep(m):
        w = m.group(1)
        if not w:
            return m.group(0)
        tail = t[m.end():m.end() + 6]
        has_unit = bool(re.match(_UNIT_AFTER, tail))
        if not (any(c in w for c in "십백천만") or has_unit):
            return m.group(0)
        if len(w) < 2 and not has_unit and not any(c in w for c in "십백천"):
            return m.group(0)
        v = _kint(w)
        return m.group(0) if v is None else str(v)
    t = re.sub(rf"(?<![가-힣])([{_KN}]+)(?=[\s,.]|$|에\s|에$|에(?=\d)|으로|이고|이요|입니다|이에요|정도|나왔|도|퍼센트|프로|%|회|번)", rep, t)
    t = re.sub(r"(\d+)\s*도\s*반", lambda m: f"{m.group(1)}.5도", t)
    return t


def normalize(text: str) -> str:
    t = (text or "").translate(_FW).lower()
    t = t.replace("µ", "u").replace("μ", "u").replace("㎍", "ug").replace("㎎", "mg").replace("㎖", "ml").replace("ℓ", "l")
    t = re.sub(r"[ \t　]+", " ", t)
    t = korean_numbers(t)
    return t


_SENT_SPLIT = re.compile(r"(?<!\d)[.。!?](?!\d)|\n|;|\s다음\s|그리고(?=\s)")
_CLAUSE_SPLIT = re.compile(r",(?!\d)|(?<=[가-힣])고\s|(?<=[가-힣])며\s|(?<=있|없|았|었|였|했)는데\s|지만\s|(?<=[가-힣])이고\s|면서\s|\s및\s")


def _spans(text, rx):
    out, last = [], 0
    for m in rx.finditer(text):
        out.append((last, m.start()))
        last = m.end()
    out.append((last, len(text)))
    return [(a, b) for a, b in out if text[a:b].strip()]


# ---------------- 패턴 컴파일 ----------------
_ASCII_B = re.compile(r"\\b")


def _rx(p):
    """\\b 를 영숫자 경계로만(한글 조사가 붙은 'pe로'·'copd가' 도 맞게)."""
    return re.compile(_ASCII_B.sub(lambda m: r"(?:(?<![a-z0-9])|(?![a-z0-9]))", p))


def _compile(pats):
    return [_rx(p) for p in pats]


DIS = {k: _compile(v["pat"]) for k, v in L.DISEASES.items()}
FIN = {k: _compile(v["pat"]) for k, v in L.FINDINGS.items()}
CAT = [(c, v, _compile(p)) for c, v, p in L.CATEGORIES]
NUM = {k: _compile(v["pat"]) for k, v in L.NUMERIC_OBS.items()}
LAB = {k: _compile(v["pat"]) for k, v in L.LABS.items()}
VIT = {k: _compile(v["pat"]) for k, v in L.VITALS.items()}
STAGE = [(_rx(p), s) for p, s in L.STAGE_CUES]
HIST = re.compile(L.HISTORY_CUES)
NEG = _rx(L.NEG_CUES)
POS = _rx(L.POS_CUES)
CAUSE = re.compile(L.CAUSE_CUES)
OTHER = re.compile(L.OTHER_PERSON)
NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?:\s*(?:/|에|over)\s*(\d+(?:\.\d+)?))?")
UNIT_RX = re.compile(r"\s*(ng/ml\s*(?:feu|ddu)|ug/ml\s*feu|mg/l\s*feu|ng/ml|ng/l|pg/ml|ug/ml|ug/l|mg/dl|mg/l|g/dl|g/l|mmol/mol|mmol/l|meq/l|umol/l|iu/l|u/l|ml/min(?:/1\.73\s*m2)?|mmhg|bpm|회|/min|%|도|℃|°c|k/ul|/ul|x10\^3/ul)?")


def _find_all(rxs, s, base):
    hits = []
    for rx in rxs:
        for m in rx.finditer(s):
            hits.append((base + m.start(), base + m.end(), m.group(0)))
    return hits


def _non_overlap(cands):
    """(start, end, ...) 후보에서 긴 것 우선·겹침 제거."""
    cands = sorted(cands, key=lambda c: (-(c[1] - c[0]), c[0]))
    taken, out = [], []
    for c in cands:
        if any(not (c[1] <= a or c[0] >= b) for a, b in taken):
            continue
        taken.append((c[0], c[1]))
        out.append(c)
    return sorted(out, key=lambda c: c[0])


# ---------------- 극성(있음/없음) ----------------
def _polarity(clause: str, rel_end: int, next_rel_start: int | None):
    """언급 뒤(다음 언급 전까지) 같은 절의 단서로 극성. 단서 없으면 PRESENT(의사가 말한 소견 = 있음)."""
    tail = clause[rel_end: next_rel_start if next_rel_start is not None else len(clause)]
    tail = tail[:40]
    neg, pos = NEG.search(tail), POS.search(tail)
    if neg and (not pos or neg.start() <= pos.start()):
        # 이중 부정('없지 않'·'없진 않'·'없는 건 아니') = 있음(87회차 2차 심사)
        if re.match(r"(?:지|진|지는|는\s*건|는\s*것은?|\s*건|\s*것은?|다고\s*할\s*수는?)?\s*(?:않|아니|안\s*(?:해|함|돼))", tail[neg.end():neg.end() + 10]):
            return "PRESENT", "double_negation"
        return "ABSENT", neg.group(0)
    if re.search(r"\?|인지\s*모르|확인\s*(?:필요|해야|안\s*됨)|모르겠|애매|불확실|글쎄", tail):
        return "UNCERTAIN", "uncertain_cue"
    return "PRESENT", (pos.group(0) if pos else "default_present")


def _topic_marked(clause, rel_end):
    return bool(re.match(r"\s*(?:은|는)\b|\s*(?:은|는)\s", clause[rel_end:rel_end + 3]))


# ---------------- 수치 ----------------
def _value_after(text, end, window=28):
    seg = text[end:end + window]
    m = NUMBER.search(seg)
    if not m:
        return None
    # 이름과 숫자 사이에 다른 단어(다른 검사명 등)가 길게 끼면 버림
    gap = seg[:m.start()]
    if re.search(r"[a-z가-힣]{2,}", re.sub(r"(?:아침|저녁|오전|오후|지금|현재|어제|오늘|아까|측정|재보니|재니|쟀더니|처음|도착|내원|당시|최근|에|는|은|이|가|수치|값|결과|에서|상|도|가량|정도|약|level|of|is|:)", "", gap)):
        return None
    u = UNIT_RX.match(text, end + m.end())
    unit = (u.group(1) or "").strip() if u else ""
    return {"value": float(m.group(1)), "value2": float(m.group(2)) if m.group(2) else None, "unit_raw": unit,
            "span": (end + m.start(), end + m.end() + (len(u.group(0)) if u and u.group(1) else 0))}


def _qual_after(text, end):
    seg = text[end:end + 16]
    if re.match(r"\s*(?:는|가|이|도)?\s*(?:정상|음성|negative|\(-\)|wnl|안\s*올)", seg):
        return "NORMAL_REPORTED"
    if re.match(r"\s*(?:는|가|이|도)?\s*(?:상승|높|올라|양성|positive|\(\+\)|증가|elevated|high)", seg):
        return "ABNORMAL_HIGH_REPORTED"
    if re.match(r"\s*(?:는|가|이|도)?\s*(?:낮|저하|감소|low)", seg):
        return "ABNORMAL_LOW_REPORTED"
    return None


# ---------------- 본 처리 ----------------
def parse(text: str, at: str | None = None, patient_age: float | None = None) -> dict:
    raw = text or ""
    t = normalize(raw)
    at = at or datetime.now(timezone.utc).isoformat()
    mentions, unparsed = [], []
    for si, (sa, sb) in enumerate(_spans(t, _SENT_SPLIT)):
        sent = t[sa:sb]
        for ci, (ca, cb) in enumerate(_spans(sent, _CLAUSE_SPLIT)):
            a, b = sa + ca, sa + cb
            clause = t[a:b]
            cands = []
            for code, val, rxs in CAT:
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "category", code, val, g))
            for code, rxs in NUM.items():
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "numeric_obs", code, None, g))
            for code, rxs in LAB.items():
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "lab", code, None, g))
            for code, rxs in VIT.items():
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "vital", code, None, g))
            for code, rxs in DIS.items():
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "disease", code, None, g))
            for code, rxs in FIN.items():
                for s, e, g in _find_all(rxs, clause, a):
                    cands.append((s, e, "finding", code, None, g))
            # 범주 표현은 검사명(d-dimer·ct)을 포함하므로 같은 위치의 검사 언급보다 우선(길이 우선 규칙으로 처리)
            hits = _non_overlap(cands)
            covered = []
            op_m = OTHER.search(clause)
            op_end = (a + op_m.end()) if op_m else None
            op_stop = None
            if op_m:   # 다른 사람 단서 뒤 ~ '환자는·본인은' 또는 인과 단서(있어서·해서)까지만 다른 사람 범위
                st_m = re.search(r"환자\s*(?:는|가|분은)|본인\s*(?:은|이)|" + L.CAUSE_CUES, clause[op_m.end():])
                op_stop = a + op_m.end() + st_m.start() if st_m else b
            for k, (s, e, kind, code, val, g) in enumerate(hits):
                nxt = hits[k + 1][0] - a if k + 1 < len(hits) else None
                m = {"sent": si, "clause": ci, "span": (s, e), "text": raw[s:e] if len(raw) == len(t) else g, "kind": kind, "code": code}
                if kind == "category":
                    m.update(value=val, polarity="PRESENT")
                elif kind in ("lab", "vital", "numeric_obs"):
                    v = _value_after(t, e)
                    if v:
                        m.update(value=v["value"], value2=v["value2"], unit_raw=v["unit_raw"])
                        e = v["span"][1]
                    else:
                        q = _qual_after(t, e)
                        m.update(value=None, qualitative=q)
                        if q is None:
                            m["status"] = "NAME_ONLY"   # 이름만(값·판정 없음) — 검사 계획 언급일 수 있음
                elif kind == "disease":
                    nd = _next_disease_start(t, e, sb)
                    tail = t[e: min(nd, e + 40)]
                    head = clause[: s - a]
                    st = None
                    for rx, stage in STAGE:
                        mm = rx.search(tail)
                        if mm or (stage == "SUSPECTED" and re.search(r"r\s*/\s*o\s*$|룰\s*아웃\s*$|rule\s*out\s*$", head)):
                            st = stage
                            # 단계 단서 바로 뒤 부정('의심 안 함'·'생각하지 않음'·'진단 아님') → 그 질환은 배제로(87회차 심사 지적: 판단 뒤집힘)
                            if mm and stage in ("SUSPECTED", "WORKING", "CONFIRMED") and re.match(r"\s*(?:하지|은|는|도)?\s*(?:안|않|못\s*하겠|없|아니)", tail[mm.end():mm.end() + 8]):
                                st = "RULED_OUT"
                            break
                    if HIST.search(tail[:20]) or re.search(r"(?:과거|예전|이전|기왕|옛날)(?:에|의)?\s*$", head):
                        m.update(role="HISTORY", polarity="PRESENT")
                    elif st:
                        m.update(role="JUDGMENT", stage=st)
                    else:
                        pol, cue = _polarity(clause, e - a, nxt)
                        # 단계 없는 질환 언급은 명시적 '있음' 단서가 있을 때만 질환 있음 관측(87회차 심사: '배제 못 합니다' → PE 있음 관측 생성 결함)
                        if pol == "PRESENT" and cue == "default_present":
                            m.update(role="MENTION_NO_STAGE", polarity=None, cue=cue)
                        else:
                            m.update(role="COMORBIDITY_OR_MENTION", polarity=pol, cue=cue)
                else:   # finding
                    pol, cue = _polarity(clause, e - a, nxt)
                    m.update(polarity=pol, cue=cue)
                m["causal"] = bool(CAUSE.search(clause))
                if op_end is not None and kind in ("finding", "disease") and op_end <= s < (op_stop or b) and m.get("role") != "JUDGMENT":
                    m["experiencer"] = "OTHER_PERSON"
                m["topic"] = _topic_marked(clause, e - a)
                mentions.append(m)
                covered.append((s - a, e - a))
            # 쉼표 목록의 부정 전파: "호흡곤란, 객혈 없음" → 둘 다 없음(뒤 언급에 은/는 없을 때만)
            rest = clause
            for s0, e0 in sorted(covered, reverse=True):
                rest = rest[:s0] + " " * (e0 - s0) + rest[e0:]
            left = _leftover(rest)
            if len(left) >= 3:
                unparsed.append({"sent": si, "clause": ci, "span": (a, b), "text": raw[a:b] if len(raw) == len(t) else clause})
        _propagate_negation(mentions, si)
        _time_switch(mentions, si, sent, _spans(sent, _CLAUSE_SPLIT), sa)
    nlu_dropped = []
    if os.environ.get("MEDMAP_SPEECH_NLU", "1") == "1":   # 기존 한국어 증상 이해 모듈로 보충(규칙이 못 잡은 증상 표현)
        from . import nlu_bridge87 as NB
        add, nlu_dropped = NB.supplement(t, [m["span"] for m in mentions], cid_of,
                                         [(m["span"][0], m["span"][1], m["code"], m["sent"]) for m in mentions])
        mentions.extend(add)
        mentions.sort(key=lambda m: m["span"][0])
        still = []
        for u in unparsed:   # 보충 언급까지 가린 뒤 다시 남은 내용 확인
            a, b = u["span"]
            rest = t[a:b]
            for m in mentions:
                s0, e0 = max(m["span"][0], a), min(m["span"][1], b)
                if s0 < e0:
                    rest = rest[:s0 - a] + " " * (e0 - s0) + rest[e0 - a:]
            if len(_leftover(rest)) >= 3:
                still.append(u)
        unparsed = still
    # 함의 코드(같은 위치·같은 극성) — 이미 같은 코드가 같은 문장에 있으면 추가 안 함
    have = {(m["code"], m["sent"]) for m in mentions}
    for m in list(mentions):
        for code2, rx in L.IMPLIES.get(m["code"], []):
            if m["kind"] == "finding" and (code2, m["sent"]) not in have and re.search(rx, m["text"] or ""):
                mentions.append(dict(m, code=code2, implied_from=m["code"]))
                have.add((code2, m["sent"]))
    out = _assemble(raw, t, mentions, unparsed, at, patient_age)
    out["parse"]["nlu_dropped"] = nlu_dropped
    return out


def _next_disease_start(t, pos, end):
    best = end
    for rxs in DIS.values():
        for rx in rxs:
            m = rx.search(t, pos, end)
            if m and m.start() < best:
                best = m.start()
    return best


_FILLER = None


def _leftover(rest):
    global _FILLER
    if _FILLER is None:
        _FILLER = [x for x, _ in STAGE] + [NEG, POS, CAUSE, HIST, _rx(r"합니다|하겠습니다|했습니다|입니다|이에요|예요|해요|같아요|있어서|보여서|있고|에서|으로|로|이랑|랑|하고|과|와|및|그리고|환자|분|님|씨|현재|지금|오늘|어제|아까|좀|약간|조금|많이|매우|심하게|양측|양쪽|우측|좌측|오른쪽|왼쪽|계속|다시|추가로|검사|결과|소견|수치|상|치료|하겠|하자|보고|봐야|생각|판단|정도|이상|이하|시작|해서|라서|라|이라|진행|확인|필요|위해|위한|위해서|찍|찍었|해보|해봤|해봅시다|나왔|나옴|나와")]
    r = rest
    for rx in _FILLER:
        r = rx.sub(" ", r)
    r = re.sub(r"[\s,.:/()+\-~]|\d|[은는이가도을를의에요다고음함임]", "", r)
    return r


def _time_switch(mentions, si, sent, clauses, sa):
    """'X 없다고 했는데 지금은 있어요' 처럼 언급 없는 다음 절이 시점 전환 단서(지금은·현재는·근데·하지만)로 시작해 반대 단서를 말하면
    앞 절 마지막 언급의 극성을 현재 시점 기준으로 바꾼다(87회차 심사 지적)."""
    by_clause = {}
    for m in mentions:
        if m["sent"] == si and m["kind"] == "finding":
            by_clause.setdefault(m["clause"], []).append(m)
    for ci, (ca, cb) in enumerate(clauses):
        prev = [k for k in by_clause if k < ci]
        if ci == 0 or ci in by_clause or not prev:
            continue
        c = sent[ca:cb].strip()
        if not re.match(r"(?:지금은|현재는|지금|현재|근데|하지만|그런데|요즘은|오늘은)", c):
            continue
        if any(len(sent[x:y].strip()) > 3 and k not in by_clause for k, (x, y) in enumerate(clauses) if max(prev) < k < ci):
            continue   # 사이에 다른 내용 절이 있으면 적용 안 함('했'·'했는데' 같은 짧은 절만 건너뜀)
        last = by_clause[max(prev)][-1]
        if POS.search(c) and not NEG.search(c) and last.get("polarity") == "ABSENT":
            last.update(polarity="PRESENT", cue="time_switch_present")
        elif NEG.search(c) and last.get("polarity") == "PRESENT":
            last.update(polarity="ABSENT", cue="time_switch_absent")


def _propagate_negation(mentions, si):
    sent_m = [m for m in mentions if m["sent"] == si and m["kind"] == "finding"]
    by_clause = {}
    for m in sent_m:
        by_clause.setdefault(m["clause"], []).append(m)
    for ci in sorted(by_clause, reverse=True):
        ms = by_clause[ci]
        last = ms[-1]
        if last["polarity"] == "ABSENT" and not last.get("topic"):
            prev = by_clause.get(ci - 1, [])
            for p in prev:
                if p.get("cue") == "default_present":
                    p["polarity"], p["cue"] = "ABSENT", "propagated_from_list"


# ---------------- 단위·관측 조립 ----------------
def _unit(code, unit_raw):
    if not unit_raw:
        return None
    u = unit_raw.lower().replace(" ", "")
    for k, v in (L.LABS.get(code, {}).get("units") or {}).items():
        if u == k.replace(" ", ""):
            return v
    return unit_raw


def _obs_base(m, at):
    return {"oid": f"S{m['sent']}C{m['clause']}:{m['span'][0]}", "observed_at": at, "available_at": at,
            "source": {"kind": "DOCTOR_UTTERANCE", "span": list(m["span"]), "text": m["text"]}}


def _assemble(raw, t, mentions, unparsed, at, age):
    obs, judgments, flags = [], [], []
    for m in [x for x in mentions if x.get("experiencer") == "OTHER_PERSON"]:
        flags.append({"code": "OTHER_PERSON_MENTION_EXCLUDED", "text": m["text"]})
    mentions = [x for x in mentions if x.get("experiencer") != "OTHER_PERSON"]
    for m in mentions:
        if m["kind"] == "disease":
            info = L.DISEASES[m["code"]]
            if m.get("role") == "JUDGMENT":
                judgments.append({"disease_code": m["code"], "disease_text": info["en"], "stage": m["stage"], "span": m["span"], "said": m["text"]})
            elif m.get("role") == "HISTORY":
                o = _obs_base(m, at)
                o.update(obs_type="symptom_finding", b09_code=info["hx"], name=info["en"] + " (history)", polarity="PRESENT", temporality="PAST") if info.get("hx") else \
                    o.update(obs_type="disease", name=info["en"], polarity="PRESENT", temporality="PAST", dx_status="CONFIRMED", disease_code=m["code"])
                obs.append(o)
            elif m.get("role") == "MENTION_NO_STAGE":
                flags.append({"code": "DISEASE_MENTION_NO_STAGE", "disease": m["code"], "text": m["text"]})
            else:
                o = _obs_base(m, at)
                o.update(obs_type="disease", name=info["en"], polarity=m["polarity"], disease_code=m["code"])
                if cid_of(m["code"]):
                    o["cid"] = cid_of(m["code"])
                if m["code"] == "MM:COPD" and m["polarity"] == "PRESENT":
                    o.update(obs_type="symptom_finding", b09_code="MM:HX_COPD_DIAGNOSED", temporality="PAST")
                obs.append(o)
        elif m["kind"] == "finding" and m.get("implied_from"):
            o = _obs_base(m, at)
            o["oid"] += ":I"
            o.update(obs_type="symptom_finding", name=L.FINDINGS[m["code"]]["en"], polarity=m["polarity"], implied_from=m["implied_from"])
            if m["code"].startswith("MM:"):
                o["b09_code"] = m["code"]
            else:
                o["finding_code"] = m["code"]
            if cid_of(m["code"]):
                o["cid"] = cid_of(m["code"])
            obs.append(o)
        elif m["kind"] == "finding":
            o = _obs_base(m, at)
            info = L.FINDINGS.get(m["code"]) or {"en": m.get("en") or m["code"]}
            o.update(obs_type="symptom_finding", name=info["en"], polarity=m["polarity"])
            if m.get("source"):
                o["source"]["kind"] = "DOCTOR_UTTERANCE:" + m["source"]
            if m.get("temporality"):
                o["temporality"] = m["temporality"]
            if cid_of(m["code"]):
                o["cid"] = cid_of(m["code"])
            if m["code"].startswith("MM:"):
                o["b09_code"] = m["code"]
            else:
                o["finding_code"] = m["code"]
            obs.append(o)
        elif m["kind"] == "category":
            o = _obs_base(m, at)
            o.update(obs_type="symptom_finding", b09_code=m["code"], name=m["code"], polarity="PRESENT", value=m["value"])
            if cid_of(m["code"]):
                o["cid"] = cid_of(m["code"])
            obs.append(o)
        elif m["kind"] == "numeric_obs":
            if m.get("value") is None:
                flags.append({"code": "NUMERIC_OBS_NO_VALUE", "obs": m["code"]})
                continue
            o = _obs_base(m, at)
            v = m["value"]
            if m["code"].startswith("OBS:SPIRO") and v > 1.5:
                v = v / 100.0
                flags.append({"code": "RATIO_PERCENT_CONVERTED", "obs": m["code"]})
            o.update(obs_type="symptom_finding", b09_code=m["code"], name=m["code"], polarity="PRESENT", value=v)
            obs.append(o)
        elif m["kind"] == "lab":
            o = _obs_base(m, at)
            o.update(obs_type="lab", name=m["text"], b09_test=m["code"], value=m.get("value"), unit=_unit(m["code"], m.get("unit_raw")))
            if m.get("value") is not None and not o["unit"]:
                if L.DEFAULT_UNIT.get(m["code"]):
                    o["unit"], o["unit_status"] = L.DEFAULT_UNIT[m["code"]], "ASSUMED_CATALOG_UNIT"
                    flags.append({"code": "LAB_UNIT_ASSUMED", "test": m["code"], "unit": o["unit"]})
                else:
                    o["unit_status"] = "NOT_SAID"
                    flags.append({"code": "LAB_UNIT_NOT_SAID", "test": m["code"]})
            if m.get("qualitative"):
                o["reported_interpretation"] = m["qualitative"]
            if m.get("status") == "NAME_ONLY":
                o.update(obs_type="test", status="MENTIONED_NO_RESULT")
            obs.append(o)
        elif m["kind"] == "vital":
            if m.get("value") is None:
                flags.append({"code": "VITAL_NO_VALUE", "vital": m["code"], "qualitative": m.get("qualitative")})
                continue
            o = _obs_base(m, at)
            spec = L.VITALS[m["code"]]
            v = m["value"]
            if m["code"] == "BP":
                o.update(obs_type="vital", name="blood pressure", vital="BP", value=v, value2=m.get("value2"), unit="mmHg")
            else:
                lo, hi = spec["range"]
                if not (lo <= v <= hi):
                    flags.append({"code": "VITAL_OUT_OF_RANGE_DROPPED", "vital": m["code"], "value": v})
                    continue
                o.update(obs_type="lab" if m["code"] in ("HR", "RR", "SAO2") else "vital", name=m["code"], b09_test=m["code"] if m["code"] in ("HR", "RR", "SAO2") else None,
                         vital=m["code"], value=v, unit=spec["unit"])
            obs.append(o)
    # 파생 관측: 체온 수치 → 의사가 '열' 이라고 말한 경우만 발열 소견(수치 판정 안 함)
    for m in mentions:
        if m["kind"] == "vital" and m["code"] == "TEMP" and m.get("value") is not None and re.match(r"\s*(?:고)?열", m["text"] or ""):
            o = _obs_base(m, at)
            o.update(oid=o["oid"] + ":F", obs_type="symptom_finding", finding_code="FIND:FEVER", name="fever", polarity="PRESENT")
            if cid_of("FIND:FEVER"):
                o["cid"] = cid_of("FIND:FEVER")
            obs.append(o)
    # 파생 관측(88회차 일반화): knowledge/derived_documentation.yaml 의 규칙을 순서대로 적용 — '<질환> 증상·징후(의사 기록)'.
    # requires_judgment 가 있으면 같은 발화에서 그 질환을 판단(배제 아님)했을 때만. ABSENT 는 파생하지 않음(하나 없다고 전체 없음 아님).
    for rule in L.DERIVED_RULES:
        rj = rule.get("requires_judgment")
        if rj and not any(j["disease_code"] == rj and (rule.get("include_ruled_out") or j["stage"] != "RULED_OUT") for j in judgments):
            continue
        if any(o.get("b09_code") == rule["derive"] for o in obs):
            continue                      # 의사가 직접 말한 값이 우선
        if rule.get("kind") == "score":   # 88회차: 점수형 규칙(항목 참·거짓·모름 → 점수 범위 → 구간이 확정될 때만)
            _ops = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b}
            lo = hi = 0.0
            comps = {}
            for c in rule["components"]:
                v = None
                if c.get("vital"):
                    vit = c["vital"] if isinstance(c["vital"], list) else [c["vital"]]   # 89회차: 여러 이름 허용(SAO2·SPO2)
                    vs = [o for o in obs if o.get("vital") in vit and isinstance(o.get("value"), (int, float))]
                    if vs:
                        v = _ops[c["op"]](vs[-1]["value"], c["value"])
                elif c.get("lab"):   # 89회차: 검사값 항목(단위 변환 mg/dL→mg/L ×10)
                    ls = [o for o in obs if o.get("b09_test") == c["lab"] and isinstance(o.get("value"), (int, float))]
                    if ls:
                        x = ls[-1]["value"] * (10 if (ls[-1].get("unit") or "").lower() == "mg/dl" and c.get("unit") == "mg/L" else 1)
                        v = _ops[c["op"]](x, c["value"])
                else:
                    pol = {o.get("polarity") for o in obs if (o.get("b09_code") or o.get("finding_code")) in c["any_present"]}
                    v = True if "PRESENT" in pol else (False if "ABSENT" in pol else None)
                if v is False and c.get("false_is_unknown"):   # 89회차: '아님'이 다른 경로(예: 평소 대비 감소폭)로 뒤집힐 수 있으면 모름으로
                    v = None
                comps[c["id"]] = v
                lo += c["points"] if v is True else 0.0
                hi += c["points"] if v is not False else 0.0
            band = next((b for b in rule["bands"] if ("above" in b and lo > b["above"]) or ("at_most" in b and hi <= b["at_most"])), None)
            val = band["value"] if band else None
            if val:
                obs.append({"oid": f"DERIVED:{rule['id']}", "obs_type": "symptom_finding", "b09_code": rule["derive"], "name": rule["name"], "polarity": band.get("polarity", "PRESENT"),
                            "value": val, "observed_at": at, "available_at": at, "derived": {"score_range": [lo, hi], "components": comps, "source": rule["source"]}})
            continue
        excl = set(rule.get("exclude") or [])
        src = [o for o in obs if o.get("polarity") == "PRESENT" and (o.get("b09_code") or o.get("finding_code")) in rule["from"]
               and (o.get("b09_code") or o.get("finding_code")) not in excl]
        if not src:
            continue
        der = {"from": [o["oid"] for o in src]}
        if any(v is not None for v in rule["from"].values()):
            der["items"] = [rule["from"][o.get("b09_code") or o.get("finding_code")] for o in src]
        der["source"] = rule["source"]
        obs.append({"oid": f"DERIVED:{rule['id']}", "obs_type": "symptom_finding", "b09_code": rule["derive"], "name": rule["name"],
                    "polarity": "PRESENT", "observed_at": at, "available_at": at, "derived": der})
    # 파생 관측: '급성 심부전' 이라고 판단을 말하면 급성 맥락(의료진 판정 — 지식 묶음 조건 MM:HF_SETTING_ACUTE 정의 그대로), '만성 심부전' 이면 비급성
    for j in judgments:
        if j["disease_code"] == "MM:HEART_FAILURE" and j["stage"] != "RULED_OUT":
            ctx = "MM:HF_SETTING_ACUTE" if re.search(r"급성|acute|\bahf\b|adhf", j["said"] or "") else ("MM:HF_SETTING_NONACUTE" if re.search(r"만성|chronic", j["said"] or "") else None)
            if ctx and not any(o.get("b09_code") == ctx for o in obs):
                obs.append({"oid": f"DERIVED:{ctx}", "obs_type": "symptom_finding", "b09_code": ctx, "name": ctx, "polarity": "PRESENT", "observed_at": at, "available_at": at,
                            "source": {"kind": "DOCTOR_UTTERANCE", "span": list(j["span"]), "text": j["said"]}, "derived": {"from": "judgment_wording"}})
    # 판단: 의심·작업·확진 우선, 없으면 배제
    order = {"CONFIRMED": 0, "WORKING": 1, "SUSPECTED": 2, "RULED_OUT": 3}
    judgments.sort(key=lambda j: (order.get(j["stage"], 9), j["span"][0]))
    reasons = _reasons(mentions, judgments[0] if judgments else None, obs)
    out_j = None
    if judgments:
        j0 = judgments[0]
        out_j = {"jid": "J1", "disease_text": j0["disease_text"], "disease_code": j0["disease_code"], "stage": j0["stage"], "at": at, "raw": raw,
                 **({"disease_cid": cid_of(j0["disease_code"])} if cid_of(j0["disease_code"]) else {}),
                 "reasons": reasons}
    # 배제 판단 = 그 질환 '배제' 관측으로도 남김(다른 판단의 대안 비교에 쓰임)
    for j in judgments[1:]:
        if j["stage"] == "RULED_OUT":
            obs.append({"oid": f"J:{j['span'][0]}", "obs_type": "disease", "name": j["disease_text"], "disease_code": j["disease_code"], "polarity": "PRESENT",
                        "dx_status": "RULED_OUT", "observed_at": at, "available_at": at, "source": {"kind": "DOCTOR_UTTERANCE", "span": list(j["span"]), "text": j["said"]}})
    return {"judgment": out_j, "judgments": judgments, "observations": obs,
            "parse": {"normalized": t, "mentions": mentions, "unparsed": unparsed, "flags": flags, "n_mentions": len(mentions)}}


def _reasons(mentions, j0, obs):
    """판단의 근거 = 판단과 같은 문장(또는 인과 단서 절)에서 판단보다 앞에 말한 관측 + 인과 단서가 있는 절의 관측."""
    if not j0:
        return []
    js, je = j0["span"]
    jsent = next(m["sent"] for m in mentions if m["span"] == j0["span"])
    by_span = {}
    for o in obs:
        if o.get("source") and o["source"].get("span") is not None:
            by_span.setdefault(tuple(o["source"]["span"]), []).append(o)
    out = []
    for m in mentions:
        if m["kind"] == "disease" and m.get("role") == "JUDGMENT":
            continue
        before = m["span"][1] <= js                       # 판단보다 앞에 말한 관측(앞 문장 포함) = 근거로 말한 것
        causal = m.get("causal") and abs(m["sent"] - jsent) <= 1
        if not (before or causal):
            continue
        code_m = m["code"]
        o = next((x for x in by_span.get(tuple(m["span"]), []) if code_m in (x.get("b09_code"), x.get("b09_test"), x.get("finding_code"), x.get("vital"), x.get("disease_code"))),
                 (by_span.get(tuple(m["span"])) or [None])[0])
        if m["kind"] == "vital" and m["code"] == "TEMP":   # '열 38.5' 를 근거로 말함 = 발열 소견(파생 관측)을 근거로
            o = next((x for x in obs if x.get("finding_code") == "FIND:FEVER" and tuple((x.get("source") or {}).get("span") or ()) == tuple(m["span"])), o)
        if not o or o.get("status") == "MENTIONED_NO_RESULT":
            continue
        r = {"text": m["text"], "polarity": o.get("polarity")}
        for k in ("value", "unit", "b09_test", "b09_code", "cid"):
            if o.get(k) is not None:
                r[k] = o[k]
        out.append(r)
    return out


def merge_record(case: dict, record_obs: list[dict]) -> dict:
    """환자 기록 관측(EHR)과 발화 관측을 합친다. 같은 코드·같은 극성·같은 값이면 기록 쪽을 남기고 'also_said_by_doctor' 표시.
    극성이나 값이 다르면 둘 다 남기고 'conflicts_with' 로 서로 표시한다(87회차 심사: 의사 발화 PRESENT 가 기록 ABSENT 에 묻혀 버려지던 결함)."""
    def key(o):
        return o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("cid") or o.get("name")
    rec = {}
    for o in record_obs:
        rec.setdefault(key(o), []).append(o)
    out = list(record_obs)
    for o in case["observations"]:
        same = [r for r in rec.get(key(o), []) if r.get("polarity") == o.get("polarity") and str(r.get("value")) == str(o.get("value"))]
        if same:
            same[0].setdefault("also_said_by_doctor", True)
            continue
        diff = rec.get(key(o), [])
        if diff:
            o = dict(o, conflicts_with=[r.get("oid") for r in diff])
            for r in diff:
                r.setdefault("conflicts_with", []).append(o.get("oid"))
        out.append(o)
    return dict(case, observations=out)
