"""EXP-DO-02A 문맥 기반 규칙 추출기(산출물 4). 결정론적, 학습·LLM·네트워크 없음. 파일 I/O 없음(코드 SHA 계산 제외).

입력  : DocumentMeta(문서 시각·유형·환자 키) + 문서 본문 문자열 + 판단 시점 T
출력  : contract.ClinicalEvidence 목록(정렬·결정론적 ID)
단계
  STEP1 정규화  : 문자 단위 소문자화·공백/대시/따옴표 통일. 길이를 바꾸지 않아 원문 위치(span)가 그대로 유지된다.
                  약어·표기 변형은 텍스트를 바꾸지 않고 사전 정규식(concepts.py)에서 흡수한다.
  STEP1b 구조   : 섹션 머리말(알려진 이름 + 대문자 머리말) → 섹션 구간, 문장 경계(. ; ! ? 줄바꿈 목록) → 문장 구간.
  STEP2 개념 탐지: 사전 정규식 전체를 정규화 텍스트에 적용 → 후보 (개념, 표현, 위치). 겹치면 긴 표현 우선(탐욕적).
  STEP3 문맥    : 언급이 속한 문장의 '절'(but/however/reports … 로 끊은 범위) 안에서 앞·뒤 단서 검사.
                  우선순위: 비환자 > 조건부/교육 > 부정 > 불확실 > 과거 > 현재. 섹션(가족력·과거력·퇴원 지시) 기본값 반영.
  STEP4 속성    : 같은 절에서 좌우·발생 양상·발생 시점/지속·변화 방향·안정/운동·중증도·악화 요인·암 상태·기록 수치.
  STEP5 시간    : time_policy.assess(문서, T, 섹션) → 가용성·이용 가능 시각·사용 상한.
  STEP6 생성    : ClinicalEvidence(개념 ID 미확인 → UNMAPPED:<key>, 사용 수준 = 시간 상한·매핑·결과 개념 제한 중 최솟값).
복잡도: 문서 길이 n, 표현 패턴 P 개 → 정규식 탐지 O(P·n), 겹침 해소 O(m log m)(m=후보 수), 문맥 검사 언급당 O(절 길이).
       메모리 O(n + m). 문서 간 결합(link_repeats)은 O(E log E).
실패 조건(알려진 한계): 철자 오류·사전 밖 표현은 놓침(재현율 손실), 긴 나열의 부정 범위(12토큰 초과) 누락,
       이중 부정·반어, 표 형태 체크리스트('Hemoptysis: N'), 가족 주어 생략, 문장 경계 오류, 약어 'cp'·'pe' 오탐.
       → 사람 검증 전에는 정확도 주장 금지(evaluation.py 가 정답 없는 정확도 보고를 거부).
"""
from __future__ import annotations

import dataclasses
import hashlib
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import _paths  # noqa: F401  (sys.path)
from contract import (CONTRACT_VERSION, AssertionStatus, ClinicalEvidence, MappingStatus, PermittedUse,  # noqa: E402
                      TimeAvailability, ValidationStatus)

import concepts as C  # noqa: E402
import time_policy as TP  # noqa: E402

EXTRACTOR_VERSION = "do02a-rule-extractor-0.1.0"
CHRONIC_KEYS = frozenset({"COPD"})          # '과거력' 표현이어도 만성질환 보유(현재)로 읽는 개념

# ── STEP1 ──
_CHAR_MAP = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ",
             "\t": " ", "\r": " "}


def normalize(text: str) -> str:
    """길이 보존 정규화(원문 위치 유지). 줄바꿈은 문장 경계 판단을 위해 보존."""
    out = []
    for ch in text:
        ch = _CHAR_MAP.get(ch, ch)
        lo = ch.lower()
        out.append(lo if len(lo) == 1 else ch)
    s = "".join(out)
    assert len(s) == len(text)
    return s


# ── STEP1b 섹션·문장 ──
KNOWN_SECTIONS = frozenset(TP.RETROSPECTIVE_SECTIONS | TP.INDICATION_SECTIONS | {
    "FINDINGS", "IMPRESSION", "CONCLUSION", "CONCLUSIONS", "TECHNIQUE", "COMPARISON", "BRIEF HOSPITAL COURSE",
    "HOSPITAL COURSE", "DISCHARGE DIAGNOSIS", "DISCHARGE DIAGNOSES", "DISCHARGE INSTRUCTIONS", "DISCHARGE CONDITION",
    "DISCHARGE MEDICATIONS", "DISCHARGE DISPOSITION", "FOLLOWUP INSTRUCTIONS", "ASSESSMENT", "PLAN", "ASSESSMENT AND PLAN",
    "MEDICAL DECISION MAKING", "ED COURSE", "REVIEW OF SYSTEMS", "ROS", "PAST SURGICAL HISTORY", "PSH", "FHX", "SHX",
    "DISCHARGE PHYSICAL EXAM", "PATIENT EDUCATION", "TRIAGE", "VITALS", "ADDENDUM"})
_SEC_RX = re.compile(r"^[ \t]*([A-Za-z][A-Za-z /&()\-]{1,50}?)[ \t]*:", re.M)
FAMILY_SECTIONS = frozenset({"FAMILY HISTORY", "FHX"})
HISTORY_SECTIONS = frozenset({"PAST MEDICAL HISTORY", "PMH", "PAST SURGICAL HISTORY", "PSH"})
INSTRUCTION_SECTIONS = frozenset({"DISCHARGE INSTRUCTIONS", "PATIENT EDUCATION", "FOLLOWUP INSTRUCTIONS"})


def sections(text: str) -> list[tuple[int, int, str]]:
    heads = []
    for m in _SEC_RX.finditer(text):
        name = re.sub(r"\s+", " ", m.group(1).strip()).upper()
        if name in KNOWN_SECTIONS or (m.group(1).isupper() and len(name) >= 3):
            heads.append((m.start(), m.end(), name))
    out = []
    for i, (s, e, name) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        out.append((e, end, name))
    return out


def section_at(secs: list[tuple[int, int, str]], pos: int) -> str | None:
    for s, e, name in secs:
        if s <= pos < e:
            return name
    return None


_ABBR = re.compile(r"\b(?:dr|mr|mrs|ms|vs|e\.g|i\.e|approx|pt|hx|st|no)\.$", re.I)


def sentences(norm: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    i, n = 0, len(norm)
    while i < n:
        ch = norm[i]
        cut = False
        if ch in ".;!?":
            nxt = norm[i + 1] if i + 1 < n else " "
            if nxt in " \n" and not (ch == "." and _ABBR.search(norm[max(start, i - 6):i + 1])):
                cut = True
        elif ch == "\n":
            nxt_line = norm[i + 1:i + 3]
            if nxt_line.startswith(("\n", "-", "*", "•")) or re.match(r"\s*\d+[.)]", norm[i + 1:i + 5] or "") or \
                    re.match(r"[ \t]*[a-z][a-z /&()\-]{1,50}:", norm[i + 1:i + 55]):
                cut = True
        if cut:
            spans.append((start, i + 1))
            start = i + 1
        i += 1
    if start < n:
        spans.append((start, n))
    return [(s, e) for s, e in spans if norm[s:e].strip()]


# ── STEP3 문맥 단서 ──
CLAUSE_BREAK = re.compile(r"\b(?:but|however|although|though|except|aside from|apart from|whereas|while)\b|"
                          r"\b(?:reports?|reporting|reported|endorses?|endorsing|complains? of|c/o|positive for|"
                          r"presents? with|presenting with|admits? to|notes?|now|currently|today|this admission)\b|[;:]")
PSEUDO_NEG = re.compile(r"\bno (?:significant |interval |appreciable )?(?:change|increase|decrease)\b|\bnot only\b|"
                        r"\bnot certain\b|\bnot sure\b|\bno longer\b")
NEG_PRE = re.compile(r"\b(?:no|not|denies|denied|deny|denying|without|w/o|negative for|free of|absence of|never had|"
                     r"never|neither|nor|none|no evidence of|no signs? of)\b")
NEG_POST = re.compile(r"^[\s,]*(?:is |are |was |were )?(?:not present|absent|denied|negative|none)\b")
HIST_POST = re.compile(r"^[\s,]*(?:has |have )?(?:resolved|since resolved|in the past)\b")
UNC_PRE = re.compile(r"\b(?:possible|possibly|probable|probably|questionable|suspected|suspect|suspicious for|"
                     r"concern(?:ing)? for|r/o|rule out|ruling out|may have|might have|could be|unclear (?:if|whether)|"
                     r"cannot (?:exclude|rule out)|equivocal|vs\.?|versus|likely)\b|\?\s*$")
UNC_POST = re.compile(r"^\s*\?|^[\s,]*(?:cannot be (?:excluded|ruled out)|is (?:possible|questionable|unclear))")
HIST_PRE = re.compile(r"\b(?:history of|h/o|hx of|hx|prior(?! to)|previous|previously|past (?:medical )?history|"
                      r"in the past|remote|former|s/p|status post|"
                      r"in (?:19|20)\d\d|\d+ (?:years?|yrs?|months?) ago|years ago|months ago)\b")
HIST_TIME_POST = re.compile(r"^[^.;]{0,40}?\b(?:in (?:19|20)\d\d|\d+ (?:years?|yrs?|months?) ago|years ago)\b")
EXPERIENCER = re.compile(r"\b(?:mother|father|mom|dad|brother|sister|son|daughter|aunt|uncle|grandmother|grandfather|"
                         r"cousin|sibling|wife|husband|spouse|roommate|friend|family member|relative)s?(?:'s)?\s+"
                         r"(?:has|had|have|with|was diagnosed with|diagnosed with|died of|died from|suffers from|"
                         r"history of|hx of|h/o|developed|is being treated for)\b|\bfamily history of\b|\bfhx?\b|\bfh:")
CONDITIONAL = re.compile(r"\b(?:if you|if (?:he|she|they|patient|pt) (?:develops?|has|experiences?)|should you|"
                         r"in case of|return to (?:the )?(?:ed|er|emergency|hospital)|call (?:your|the) (?:doctor|physician|pcp)|"
                         r"seek (?:immediate )?(?:medical )?(?:care|attention)|watch for|monitor for|warning signs?|"
                         r"signs? and symptoms of|unless)\b")
FUTURE = re.compile(r"\b(?:will (?:start|begin|be started|initiate|need)|plan(?:ned)? (?:to|for)|scheduled for|"
                    r"to be started on|consider(?:ing)? (?:starting )?)\b")
PRE_WINDOW_TOKENS = 12

# ── STEP4 속성 ──
LAT_RX = (("BILATERAL", re.compile(r"\b(?:bilateral(?:ly)?|both|b/l|ble|bilat)\b")),
          ("LEFT", re.compile(r"\b(?:left|lt|lle|l)\b(?!\s*/)")),
          ("RIGHT", re.compile(r"\b(?:right|rt|rle|r)\b(?!\s*/)")))
ONSET_PATTERN = (("ACUTE", re.compile(r"\b(?:sudden|acute|abrupt)(?:ly)?[- ]onset\b|\bsuddenly\b|\babrupt(?:ly)?\b|"
                                      r"\bacute(?:ly)?\b")),
                 ("GRADUAL", re.compile(r"\bgradual(?:ly)?\b|\binsidious\b")),
                 ("PROGRESSIVE", re.compile(r"\bprogressive(?:ly)?\b|\bprogressively\b")))
ONSET_TIME = re.compile(r"\b(?:since (?:yesterday|this morning|last night|today|\w+day)|"
                        r"(?:started|began|onset) (?:\w+ )?(?:yesterday|today|this morning|last night)|"
                        r"(?:\d+|one|two|three|four|five|six|seven|several|few) (?:hours?|hrs?|days?|weeks?|months?) ago)\b")
DURATION = re.compile(r"\b(?:for|x|times|over the (?:past|last))\s*(?:the )?(?:past |last )?(?:\d+|one|two|three|four|five|six|"
                      r"seven|several|few)\s*(?:hours?|hrs?|days?|weeks?|wks?|months?)\b")
CHANGE = (("WORSENING", re.compile(r"\b(?:worse than (?:baseline|usual)|worse|worsening|worsened|increased|increasing|"
                                   r"more than (?:his|her|their)? ?(?:baseline|usual))\b")),
          ("IMPROVING", re.compile(r"\b(?:improving|improved|better|resolving)\b")),
          ("BASELINE", re.compile(r"\b(?:at (?:his |her |their )?baseline|unchanged|chronic|stable)\b")))
EXERTION = (("REST", re.compile(r"\bat rest\b|\bwhile resting\b|\brest dyspnea\b")),
            ("EXERTION", re.compile(r"\b(?:on|with) (?:exertion|activity|ambulation)\b|\bclimbing stairs\b|\bwalking\b")))
SEVERITY = re.compile(r"\b(mild|moderate|severe|(?:\d{1,2})/10)\b")
AGGR_BREATH = re.compile(r"\b(?:worse|worsens|worsened|increases?|aggravated|exacerbated) (?:with|by|on|when) (?:taking a )?"
                         r"(?:deep )?(?:breath(?:s|ing)?|inspiration|inhalation|breathing in)\b|"
                         r"\bpain (?:on|with) (?:deep )?(?:inspiration|breathing|inhalation)\b|"
                         r"\b(?:hurts|painful) to (?:take a deep )?breathe?\b|\bpleuritic\b")
AGGR_OTHER = re.compile(r"\b(?:worse|reproducible|tender) (?:with|on|by) (?:movement|palpation|exertion|position)\b")
CANCER_STATUS = (("METASTATIC", re.compile(r"\bmetasta\w*|\bmets\b|\bstage iv\b")),
                 ("RECURRENT", re.compile(r"\brecurren\w*|\brelaps\w*")),
                 ("ON_TREATMENT", re.compile(r"\b(?:on|receiving|undergoing|currently (?:on|receiving)) (?:active )?"
                                             r"(?:chemo\w*|radiation|radiotherapy|immunotherapy|treatment|xrt)\b|"
                                             r"\bc\d+d\d+\b")),
                 ("REMISSION", re.compile(r"\bin remission\b|\bremission\b|\bno evidence of disease\b|\bned\b")),
                 ("TREATMENT_COMPLETED", re.compile(r"\bs/p (?:\w+ ){0,3}(?:resection|mastectomy|lobectomy|"
                                                    r"prostatectomy|colectomy|chemo\w*|radiation|xrt|surgery)\b|"
                                                    r"\bcompleted (?:chemo\w*|radiation|treatment)\b|"
                                                    r"\btreated with .{0,40}\b(?:19|20)\d\d\b")),
                 ("ACTIVE", re.compile(r"\bactive (?:\w+ )?(?:cancer|malignancy|disease)\b|\bnewly diagnosed\b|"
                                       r"\bcurrent (?:cancer|malignancy)\b")),
                 ("HISTORY", re.compile(r"\bhistory of\b|\bh/o\b|\bhx\b|\bremote\b|\bprior\b")))
CANCER_ACTIVE = frozenset({"METASTATIC", "RECURRENT", "ON_TREATMENT", "ACTIVE"})
CANCER_PAST = frozenset({"REMISSION", "TREATMENT_COMPLETED", "HISTORY"})
CATEGORY_RX = re.compile(r"\b(low|intermediate|moderate|high)\b")
NOT_EVAL_RX = re.compile(r"\b(?:unclear|uncertain|unknown|not (?:assessed|calculated|documented|available|done)|"
                         r"indeterminate|unable to (?:assess|calculate))\b")


@lru_cache(maxsize=1)
def code_sha() -> str:
    h = hashlib.sha256()
    for f in ("extractor.py", "concepts.py", "time_policy.py"):
        h.update((Path(__file__).resolve().parent / f).read_bytes())
    return h.hexdigest()[:16]


@dataclasses.dataclass(frozen=True)
class Mention:
    concept: C.ConceptDef
    form_index: int
    form: C.SurfaceForm
    start: int
    end: int


_FORMS = None


def _forms():
    global _FORMS
    if _FORMS is None:
        _FORMS = C.compiled_forms()
    return _FORMS


def detect(norm: str) -> list[Mention]:
    """STEP2. 모든 후보 → 겹침 해소(긴 것 우선, 같으면 앞선 것, 그다음 사전 순서)."""
    cands = []
    for idx, cf in enumerate(_forms()):
        for m in cf.rx.finditer(norm):
            if m.end() > m.start():
                cands.append(Mention(cf.concept, idx, cf.form, m.start(), m.end()))
    cands.sort(key=lambda x: (-(x.end - x.start), x.start, x.form_index))
    taken: list[Mention] = []
    for c in cands:
        if all(c.end <= t.start or c.start >= t.end for t in taken):
            taken.append(c)
    return sorted(taken, key=lambda x: (x.start, x.form_index))


def _clause(norm: str, sent: tuple[int, int], m: Mention) -> tuple[str, str, int]:
    """언급 앞(절 시작~언급)·뒤(언급~절 끝) 텍스트. 앞쪽은 마지막 절 끊김 이후, 최대 PRE_WINDOW_TOKENS 토큰."""
    s, e = sent
    pre_full = norm[s:m.start]
    cut = 0
    for b in CLAUSE_BREAK.finditer(pre_full):
        cut = b.end()
    pre = pre_full[cut:]
    toks = pre.split()
    if len(toks) > PRE_WINDOW_TOKENS:
        pre = " ".join(toks[-PRE_WINDOW_TOKENS:])
    post_full = norm[m.end:e]
    b = CLAUSE_BREAK.search(post_full)
    post = post_full[:b.start()] if b else post_full
    return pre, post, s + cut


def context(pre: str, post: str, section: str | None, concept: C.ConceptDef) -> tuple[str, str, str, list[str]]:
    """STEP3 → (assertion, temporality, experiencer, cues)."""
    cues: list[str] = []
    pre_c = PSEUDO_NEG.sub(" ", pre)
    if EXPERIENCER.search(pre) or (section in FAMILY_SECTIONS):
        cues.append("EXPERIENCER_OTHER" if section not in FAMILY_SECTIONS else "SECTION_FAMILY_HISTORY")
        return "NOT_PATIENT", "UNKNOWN", "FAMILY", cues
    if CONDITIONAL.search(pre) or section in INSTRUCTION_SECTIONS:
        cues.append("CONDITIONAL_OR_EDUCATION" if section not in INSTRUCTION_SECTIONS else "SECTION_INSTRUCTIONS")
        return "CONDITIONAL", "UNKNOWN", "PATIENT", cues
    if FUTURE.search(pre):
        cues.append("FUTURE_PLAN")
        return "CONDITIONAL", "FUTURE_PLAN", "PATIENT", cues
    neg = bool(NEG_PRE.search(pre_c)) or bool(NEG_POST.search(post))
    unc = bool(UNC_PRE.search(pre)) or bool(UNC_POST.search(post))
    hist = bool(HIST_PRE.search(pre)) or bool(HIST_POST.search(post)) or bool(HIST_TIME_POST.search(post)) \
        or section in HISTORY_SECTIONS
    if hist and section in HISTORY_SECTIONS:
        cues.append("SECTION_PAST_HISTORY")
    temporality = "PAST" if hist else "CURRENT"
    if neg:
        cues.append("NEGATION")
        return "ABSENT", temporality, "PATIENT", cues
    if unc:
        cues.append("UNCERTAINTY")
        return "UNCERTAIN", temporality, "PATIENT", cues
    if hist:
        cues.append("HISTORICAL")
        if concept.key in CHRONIC_KEYS:
            cues.append("CHRONIC_CONDITION_HISTORY_CUE_READ_AS_CURRENT")
            return "PRESENT", "CURRENT", "PATIENT", cues
        return "HISTORICAL", "PAST", "PATIENT", cues
    return "PRESENT", "CURRENT", "PATIENT", cues


def attributes(norm: str, m: Mention, pre: str, post: str, sentence: str = "") -> dict:
    """STEP4. 같은 절(언급 포함) 안에서만 찾는다 — 다른 절의 좌우·시점을 끌어오지 않음."""
    c = m.concept
    span_txt = norm[m.start:m.end]
    window = f"{pre} {span_txt} {post}"
    a: dict = {}
    if "laterality" in c.attrs:
        near = f"{pre[-30:]} {span_txt} {post[:25]}"
        found = [lab for lab, rx in LAT_RX if rx.search(near)]
        if "BILATERAL" in found or ("LEFT" in found and "RIGHT" in found):
            a["laterality"] = "BILATERAL"
            if "BILATERAL" not in found:
                a["laterality_note"] = "LEFT_AND_RIGHT_BOTH_MENTIONED"
        elif found:
            a["laterality"] = found[0]
        else:
            a["laterality"] = "UNSPECIFIED"
    if "onset" in c.attrs or "duration" in c.attrs:
        for lab, rx in ONSET_PATTERN:
            if rx.search(window):
                a["onset_pattern"] = lab
                a["onset_pattern_code"] = {"ACUTE": "HP:0011009", "PROGRESSIVE": "HP:0003676"}.get(lab)
                break
        ot = ONSET_TIME.search(window)
        if ot:
            a["onset_time_text"] = ot.group(0)
        du = DURATION.search(window)
        if du:
            a["duration_text"] = du.group(0)
    if "change" in c.attrs:
        for lab, rx in CHANGE:
            if rx.search(window):
                a["change"] = lab
                break
    if "exertion" in c.attrs:
        for lab, rx in EXERTION:
            if rx.search(window):
                a["exertion_context"] = lab
                break
    if "severity" in c.attrs:
        sv = SEVERITY.search(window)
        if sv:
            a["severity"] = sv.group(1)
    if "aggravation" in c.attrs:
        if AGGR_BREATH.search(window):
            a["aggravation"] = "DEEP_INSPIRATION" if "deep" in window and re.search(r"deep|inspir", window) else "BREATHING"
            if c.key == "CHEST_PAIN":
                a["candidate_narrower_concept"] = "HP:0033771"
                a["candidate_mapping"] = "RELATED_MATCH"
                a["candidate_requires_expert_review"] = True
        elif AGGR_OTHER.search(window):
            a["aggravation"] = "OTHER"
    if "cancer_status" in c.attrs:
        status = "UNKNOWN"
        swin = sentence or window            # 암 상태 단서는 같은 문장 전체(쉼표·'currently' 뒤 서술 포함)
        for lab, rx in CANCER_STATUS:
            if rx.search(swin):
                status = lab
                break
        a["cancer_status"] = status
        site = re.search(r"\b([a-z]+)\s+(?:cancer|carcinoma)\b", window)
        if site and site.group(1) not in ("of", "no", "for", "with", "and", "the", "active", "metastatic", "recurrent"):
            a["cancer_site_text"] = site.group(1)
    if c.value_pattern:
        tail = norm[m.start:m.start + 80].split("\n")[0]
        vm = re.compile(c.value_pattern, re.I).search(tail)
        val = next((g for g in vm.groups() if g), None) if vm else None
        if val is None:
            cat = CATEGORY_RX.search(window)
            if cat and c.key in ("WELLS_SCORE", "GENEVA_SCORE", "PRETEST_PROBABILITY"):
                val = f"CATEGORY:{cat.group(1)}"
        a["documented_value"] = val
        if c.key == "WELLS_SCORE":
            a["score_variant"] = "PE" if re.search(r"\bpe\b|pulmonary embol", window) else \
                ("DVT" if re.search(r"\bdvt\b|deep vein", window) else "UNSPECIFIED")
        a["not_evaluable_cue"] = bool(NOT_EVAL_RX.search(window))
    return a


def _eid(*parts) -> str:
    return "do02a:" + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:20]


def _mapping(m: Mention) -> str:
    if m.concept.hpo_id is None:
        return "UNMAPPED"
    return m.form.mapping_status or m.concept.default_mapping


def _permitted(td: TP.TimeDecision, mapping: str, concept: C.ConceptDef, assertion: str) -> tuple[str, list[str]]:
    why = []
    uses = [td.permitted_use_cap, "UNVALIDATED"]
    if mapping in ("UNMAPPED", "RELATED_MATCH"):
        uses.append("REFERENCE_ONLY")
        why.append(f"MAPPING_{mapping}")
    if concept.target_outcome and assertion != "HISTORICAL":
        uses.append("PROHIBITED_FOR_REASONING")
        why.append("TARGET_OUTCOME_CONCEPT")
    if assertion in ("NOT_PATIENT", "CONDITIONAL"):
        uses.append("REFERENCE_ONLY")
    return TP.min_use(*uses), why


def extract_document(doc: TP.DocumentMeta, text: str, decision_time: datetime, *, strict_time: bool = False,
                     emit_not_mentioned: bool = False, not_mentioned_groups: str = "ABCDEFG") -> list[ClinicalEvidence]:
    if not isinstance(text, str):
        raise TypeError("text must be str")
    norm = normalize(text)
    secs = sections(text)
    sents = sentences(norm)
    vstat = ValidationStatus.SYNTHETIC_TEST_ONLY if doc.is_synthetic else ValidationStatus.UNVALIDATED
    out: list[ClinicalEvidence] = []
    seen_keys = set()
    for m in detect(norm):
        sent = next(((s, e) for s, e in sents if s <= m.start < e), (0, len(norm)))
        section = section_at(secs, m.start)
        pre, post, _ = _clause(norm, sent, m)
        assertion, temporality, experiencer, cues = context(pre, post, section, m.concept)
        attrs = attributes(norm, m, pre, post, norm[sent[0]:sent[1]])
        if "cancer_status" in attrs and assertion in ("PRESENT", "HISTORICAL"):
            cs = attrs["cancer_status"]
            if cs in CANCER_ACTIVE:
                assertion, temporality = "PRESENT", "CURRENT"
            elif cs in CANCER_PAST:
                assertion, temporality = "HISTORICAL", "PAST"
            else:
                assertion, temporality = "PRESENT", "UNKNOWN"
        uncertainty = None
        if m.concept.group == "E" and assertion == "PRESENT":
            if attrs.get("documented_value") is None:
                assertion = "NOT_EVALUABLE"
                uncertainty = "NOT_EVALUABLE_CUE" if attrs.get("not_evaluable_cue") else "NO_DOCUMENTED_VALUE"
        if attrs.get("cancer_status") == "UNKNOWN" and assertion == "PRESENT":
            uncertainty = "CANCER_ACTIVITY_UNKNOWN"
        td = TP.assess(doc, decision_time, section=section, strict=strict_time)
        mapping = _mapping(m)
        use, use_why = _permitted(td, mapping, m.concept, assertion)
        prov = {
            "extraction_method": EXTRACTOR_VERSION, "contract_version": CONTRACT_VERSION,
            "concept_dict_version": C.CONCEPT_DICT_VERSION, "time_policy_version": TP.POLICY_VERSION,
            "code_sha": code_sha(), "concept_key": m.concept.key, "group": m.concept.group,
            "rule_id": f"{m.concept.key}#form{m.form_index}", "lexicon_source": m.form.lexicon_source,
            "context_cues": cues, "section": section, "time_reasons": list(td.reasons), "time_basis": td.time_basis,
            "permitted_use_reasons": use_why, "attributes": attrs, "patient_key": doc.patient_key,
            "encounter_key": doc.encounter_key, "decision_time": decision_time.isoformat(),
            "form_mapping_if_unmapped": (m.form.mapping_status if m.concept.hpo_id is None else None),
        }
        key = (m.concept.key, m.start, m.end)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        out.append(ClinicalEvidence(
            evidence_id=_eid(doc.source_id, m.concept.key, m.start, m.end, m.form_index),
            concept_id=m.concept.concept_id, concept_type=m.concept.concept_type, concept_name=m.concept.name,
            original_concept=text[m.start:m.end], assertion_status=AssertionStatus(assertion),
            time_availability=TimeAvailability(td.availability), observed_at=td.observed_at,
            documented_at=td.documented_at, available_at=td.available_at, source_id=doc.source_id,
            source_type=doc.source_type, ontology_version=C.ONTOLOGY_VERSION, mapping_status=MappingStatus(mapping),
            validation_status=vstat, permitted_use=PermittedUse(use), provenance=prov, temporality=temporality,
            experiencer=experiencer, laterality=attrs.get("laterality"), severity=attrs.get("severity"),
            source_span=(m.start, m.end), extraction_method=EXTRACTOR_VERSION, extraction_uncertainty=uncertainty))
    if emit_not_mentioned:
        found = {e.provenance["concept_key"] for e in out}
        td = TP.assess(doc, decision_time, section=None, strict=strict_time)
        for c in C.CONCEPTS:
            if c.group in not_mentioned_groups and c.key not in found:
                mapping = "UNMAPPED" if c.hpo_id is None else c.default_mapping
                use, why = _permitted(td, mapping, c, "NOT_MENTIONED")
                out.append(ClinicalEvidence(
                    evidence_id=_eid(doc.source_id, c.key, "NOT_MENTIONED"), concept_id=c.concept_id,
                    concept_type=c.concept_type, concept_name=c.name, original_concept="",
                    assertion_status=AssertionStatus.NOT_MENTIONED, time_availability=TimeAvailability(td.availability),
                    observed_at=None, documented_at=td.documented_at, available_at=td.available_at,
                    source_id=doc.source_id, source_type=doc.source_type, ontology_version=C.ONTOLOGY_VERSION,
                    mapping_status=MappingStatus(mapping), validation_status=vstat, permitted_use=PermittedUse(use),
                    provenance={"extraction_method": EXTRACTOR_VERSION, "concept_key": c.key, "group": c.group,
                                "note": "document-level: no mention found (NOT a negative finding)",
                                "time_reasons": list(td.reasons), "patient_key": doc.patient_key,
                                "encounter_key": doc.encounter_key, "permitted_use_reasons": why},
                    temporality=None, experiencer=None, extraction_method=EXTRACTOR_VERSION))
    return sorted(out, key=lambda e: (e.source_id, e.source_span or (10**9, 10**9), e.concept_id, e.evidence_id))


def extract_many(items: list[tuple[TP.DocumentMeta, str]], decision_time: datetime, **kw) -> list[ClinicalEvidence]:
    """여러 문서. 입력 순서와 무관한 결과(문서 ID 순으로 처리 후 정렬) + 반복·모순 표시."""
    evs: list[ClinicalEvidence] = []
    for doc, text in sorted(items, key=lambda x: x[0].source_id):
        evs.extend(extract_document(doc, text, decision_time, **kw))
    return link_repeats(evs)


_ASSERTED = frozenset({"PRESENT", "ABSENT", "UNCERTAIN"})


def link_repeats(evs: list[ClinicalEvidence]) -> list[ClinicalEvidence]:
    """같은 환자·같은 개념·같은 좌우의 반복 기록을 한 묶음으로 표시(삭제·병합하지 않음).
    - repeat_group: 묶음 ID, repeat_count: 묶음 크기 — 독립 근거 수로 세지 말 것(동일 사건 가능성)
    - conflict: 묶음 안에 PRESENT 와 ABSENT 가 함께 있으면 True(덮어쓰지 않고 표시만)"""
    groups: dict[tuple, list[ClinicalEvidence]] = {}
    for e in evs:
        if e.assertion_status.value not in _ASSERTED:
            continue
        k = (e.provenance.get("patient_key"), e.concept_id, e.laterality or "-", e.temporality or "-")
        groups.setdefault(k, []).append(e)
    upd: dict[str, dict] = {}
    for k, g in groups.items():
        if len(g) < 2:
            continue
        gid = _eid("repeat", *k)
        sts = {x.assertion_status.value for x in g}
        conflict = "PRESENT" in sts and "ABSENT" in sts
        srcs = sorted({x.source_id for x in g})
        for x in g:
            upd[x.evidence_id] = {"repeat_group": gid, "repeat_count": len(g), "repeat_sources": srcs,
                                  "repeat_conflict": conflict, "repeat_note": "possible same event; not independent"}
    out = []
    for e in evs:
        if e.evidence_id in upd:
            e = dataclasses.replace(e, provenance={**e.provenance, **upd[e.evidence_id]})
        out.append(e)
    return sorted(out, key=lambda e: (e.source_id, e.source_span or (10**9, 10**9), e.concept_id, e.evidence_id))
