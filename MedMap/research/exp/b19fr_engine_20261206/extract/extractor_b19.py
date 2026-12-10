"""BASE-19 S2 — 공통 의료정보 추출기 (기존 EXP-DO-02A 규칙 추출기 확장, 2026-12-04).

재사용(수정 없이 import): exp_do02a_temporal_extraction/extractor.py 의
  normalize(길이 보존 정규화) · sections(섹션 구간) · section_at · sentences(문장 경계) · _clause(절 범위) ·
  context(부정·불확실·과거·경험자·조건부·계획) · attributes(좌우·발생 양상·시점·변화·중증도 …) · CLAUSE_BREAK 등.
바꾼 것: STEP2 개념 탐지만 — 02A 의 소규모 정규식 사전(COPD·PE 중심) 대신 통합 지식 저장소(b19_kb) 용어 사전(UMLS 전체 영어 +
  HPO + OptimusKG + DisMech 동의어)으로 최장 일치. 짧은 약어를 길이로 삭제하지 않는다:
  약어·다의어(한 표현이 여러 개념)는 '후보 개념 여러 개'로 두고 문맥(섹션 종류·같은 문서 개념과의 지식 관계·대문자 표기)으로 고른다.
  못 고르면 sense_status='AMBIGUOUS' 로 보존하고 판단 근거로 쓰지 않는다(engine 쪽에서 제외).
출력: Ev(R1EvidenceV2 호환 필드 — to_r1() 로 변환) 목록.
"""
from __future__ import annotations

import os

import pickle
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

EXP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(EXP / "exp_do02a_temporal_extraction"))
import extractor as X02  # noqa: E402  (기존 02A 추출기 — 함수 재사용)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import labs_b19 as LB  # noqa: E402
import concepts as C02  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
LEX_CACHE = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "lexicon_v6.pkl"
EXTRACTOR_VERSION = "b19-extract-0.1.0(02A-context-reuse)"
TOKRX = re.compile(r"[a-z0-9]+")
MAXLEN = 8
DETECT_KINDS = ("disease", "finding", "test", "drug")
# 흔한 영어 단어와 겹치는 1토큰 용어(연구자 고정 목록 — 질환 목록에 맞춘 것이 아니라 일반 영어 기능어·흔한 단어).
STOP1 = frozenset("""a an and are as at be been but by can could did do does for from had has have he her his i if in into is it its may me might
must my no not of on or our she should so than that the their them then there these they this those to was we were what when which who will with
would you your all any each few more most other some such only own same very just also now one two three four five six seven eight nine ten
left right patient patients today day days week weeks month months year years time times per normal well good bad new old high low up down
case cases report reports history given take taken took make made use used using found show showed shows seen see noted note notes
called state status test tests result results level levels lead fall falls cold hot dry wet stable cell cells blood unit units mass
none male female man woman age aged care oral increased decreased intensity rural urban present absent positive negative mild moderate
severe acute chronic recurrent intermittent persistent recent history information complaint chief illness exam examination
pt pts hx dx sx tx rx fx yo y o s p w wo
diagnosis diagnoses finding findings evaluation assessment pathology imaging study studies workup follow plan procedure therapy treatment
mg ml dl mmol meq kg cm mm hr hrs min mins sec mcg ug iu bpm mmhg gm l""".split())
SECTION_KIND_HINT = {  # 섹션 종류 → 기대 개념 종류(약어 판별 보조)
    "LABS": ("test", "finding"), "LABORATORY": ("test", "finding"), "PERTINENT RESULTS": ("test", "finding"),
    "PHYSICAL EXAM": ("finding",), "PHYSICAL EXAMINATION": ("finding",), "EXAM": ("finding",),
    "MEDICATIONS": ("drug",), "DISCHARGE MEDICATIONS": ("drug",), "MEDICATIONS ON ADMISSION": ("drug",),
    "PAST MEDICAL HISTORY": ("disease",), "PMH": ("disease",), "DISCHARGE DIAGNOSIS": ("disease",), "DISCHARGE DIAGNOSES": ("disease",),
    "ASSESSMENT": ("disease", "finding"), "ASSESSMENT AND PLAN": ("disease", "finding"), "IMPRESSION": ("disease", "finding"),
}
SECTION_TITLE_ABBR = frozenset({"pe", "ros", "hpi", "pmh", "psh", "cc", "fh", "sh", "a p", "ap", "hx"})


@dataclass
class Ev:
    """R1EvidenceV2 호환 필드(필요한 것만) + BASE-19 추가 필드."""
    patient_key: str
    evidence_id: str
    source_record_key: str
    concept_id: str                      # 통합 지식 저장소 cid
    concept_type: str                    # disease/finding/test/drug
    concept_name: str
    original_text: str
    span: tuple
    assertion_status: str                # PRESENT/ABSENT/UNCERTAIN/HISTORICAL/CONDITIONAL/NOT_PATIENT
    temporality: str                     # CURRENT/PAST/FUTURE_PLAN/UNKNOWN
    experiencer: str                     # PATIENT/FAMILY
    section: str | None
    sense_status: str = "RESOLVED"      # RESOLVED / AMBIGUOUS
    sense_candidates: tuple = ()
    sense_basis: str = ""
    mapping_basis: str = ""             # 용어 출처(SAB·TTY)
    attributes: dict = field(default_factory=dict)
    numeric_value: float | None = None
    measurement_unit: str | None = None
    diagnosis_status: str | None = None  # SUSPECTED/CONFIRMED/RULED_OUT/WITHDRAWN (질환 언급의 의사 판단 상태)
    cues: tuple = ()
    available_at: object = None
    clinical_event_key: str | None = None
    lab_group: str | None = None         # 공통 검사 개념 그룹(labs_b19) — 구조화 검사와 같은 ID
    lab_state: str | None = None         # NORMAL/ABNORMAL_LOW/ABNORMAL_HIGH/ABNORMAL/UNKNOWN (자유문은 정성 표현·BASE-04 로만)


HPO_EXCLUDE_ROOTS = ("HP:0012823", "HP:0040279", "HP:0000005", "HP:0031797", "HP:0012824", "HP:0003674", "HP:0011008", "HP:0025280")
# 임상 수식어·빈도·유전 방식·임상 경과·중증도·발병 시기·시간 양상·진행 — '소견'이 아니라 소견의 속성(02A attributes 가 따로 추출)


@lru_cache(maxsize=1)
def lexicon():
    """norm 문자열 → ((cid, kind, abbr, sab), …). 탐지 대상 = 질환 전체 + 지식 관계(degree>0)가 있는 소견·검사·약물.
    제외: HPO 수식어 계열(HPO_EXCLUDE_ROOTS 의 하위 전부) · LOINC 형식 이름(':' 포함) · 1토큰 기능어(STOP1)·숫자. 캐시(재배포 금지 경로)."""
    if LEX_CACHE.exists():
        return pickle.loads(LEX_CACHE.read_bytes())
    con = sqlite3.connect(KB)
    child = {}
    for c_, p_ in con.execute("SELECT child, parent FROM uhier WHERE sab='HPO_OBO'"):
        child.setdefault(p_, []).append(c_)
    excl, stack = set(), list(HPO_EXCLUDE_ROOTS)
    while stack:
        x = stack.pop()
        if x in excl:
            continue
        excl.add(x)
        stack += child.get(x, [])
    deg = dict(con.execute("SELECT cid, n_edge + n_urel FROM degree"))
    names = {}
    kinds = {}
    for cid, nm, kd in con.execute("SELECT cid, name, kind FROM concept WHERE kind IN ('disease','finding','test','drug')"):
        if cid in excl or (":" in (nm or "") and kd in ("finding", "test")):
            continue
        if kd in ("finding", "drug") and not deg.get(cid):
            continue
        names[cid] = nm
        kinds[cid] = kd
    acc: dict = {}
    for n, cid, sab, tty, abbr, raw in con.execute("SELECT norm, cid, sab, tty, abbr, str FROM term"):
        kd = kinds.get(cid)
        if kd is None or (sab, tty) in BAD_TTY or sab in BAD_SAB or (sab == "OMIM" and tty == "ACR"):
            continue
        toks = n.split()
        if not toks or len(toks) > MAXLEN:
            continue
        if len(toks) == 1:
            if toks[0] in STOP1 or toks[0].isdigit() or len(toks[0]) == 1:
                continue
            upper_abbr = bool(raw) and raw.strip().isupper() and 2 <= len(raw.strip()) <= 5
            if not ((sab in TRUST1_SAB and tty in TRUST1_TTY) or int(abbr or 0) == 1 or upper_abbr):
                continue
            if upper_abbr:
                abbr = 1
        a = acc.setdefault((n, cid), [kd, 0, sab])
        a[1] = max(a[1], int(abbr or 0))
    lex: dict = {}
    for (n, cid), (kd, abbr, sab) in acc.items():
        lex.setdefault(n, []).append((cid, kd, abbr, sab))
    con.close()
    out = ({k: tuple(v) for k, v in lex.items()}, names)
    LEX_CACHE.write_bytes(pickle.dumps(out, protocol=5))
    return out


BAD_SAB = frozenset({"LNC", "HL7V3.0", "HL7V2.5", "CST", "LCH", "LCH_NW", "CSP", "NCI_CDISC", "NCI_CDISC-GLOSS", "AOD", "CCPSS", "SNM", "SNMI"})
BAD_TTY = frozenset({("MTHICD9", "ET"), ("ICD10CM", "ET"), ("MDR", "OL"), ("MDR", "LLT_OL")})
TRUST1_SAB = frozenset({"SNOMEDCT_US", "MSH", "NCI", "HPO", "HPO_OBO", "MTH", "MEDLINEPLUS", "ICPC2P", "MDR", "RXNORM", "DRUGBANK", "MMSL", "ORPHANET", "OKG_phenotype", "DISMECH"})
TRUST1_TTY = frozenset({"PT", "SY", "PN", "FN", "MH", "AB", "ACR", "IN", "PIN", "BN", "LLT", "PEP", "SY_EXACT", "SY_RELATED"})
SECTION_TITLE_RX = re.compile(r"^[\s\-*•]*$")


@lru_cache(maxsize=200_000)
def _neighbors(cid: str) -> frozenset:
    """판별용: 지식 관계로 이어진 개념(질환↔소견·검사, 상하위 1단계)."""
    con = _con()
    out = set()
    for (x,) in con.execute("SELECT x FROM edge WHERE d=? LIMIT 400", (cid,)):
        out.add(x)
    for (d,) in con.execute("SELECT d FROM edge WHERE x=? LIMIT 400", (cid,)):
        out.add(d)
    for (p,) in con.execute("SELECT parent FROM uhier WHERE child=? LIMIT 50", (cid,)):
        out.add(p)
    return frozenset(out)


@lru_cache(maxsize=1)
def _con():
    return sqlite3.connect(f"file:{KB}?mode=ro", uri=True, check_same_thread=False)


def _concept_stub(cid, kind, name):
    attrs = ("laterality", "onset_pattern", "onset_time", "duration", "change", "exertion", "severity", "aggravating")
    return C02.ConceptDef(key=cid, group="X", concept_type=kind, name=name, hpo_id=None, default_mapping="EXACT_MATCH", forms=(), attrs=attrs)


@dataclass
class _M:  # 02A Mention 과 같은 필드(attributes() 가 쓰는 것)
    concept: object
    start: int
    end: int
    form_index: int = 0
    form: object = None


DX_STATUS = (("RULED_OUT", re.compile(r"\b(?:ruled out|r/o'?d|excluded|no evidence of|negative for)\b")),
             ("WITHDRAWN", re.compile(r"\b(?:no longer (?:thought|felt|believed|considered)|unlikely|less likely)\b")),
             ("SUSPECTED", re.compile(r"\b(?:r/o|rule out|concern(?:ing)? for|suspect(?:ed)?|possible|probable|likely|presumed|differential|ddx|vs\.?|versus|cannot exclude|c/f)\b")),
             ("CONFIRMED", re.compile(r"\b(?:diagnosed with|confirmed|consistent with|c/w|known|dx of|diagnosis of|secondary to|due to)\b")))


_GAP_OK = re.compile(r"^[\s\-/']*$")


def _tokens_with_pos(norm_text: str):
    """토큰 + 앞 토큰과의 사이가 구두점(쉼표·괄호·마침표·콜론 등)이면 경계 표시 — n-gram 이 경계를 넘지 않게."""
    out, prev_end = [], None
    for m in TOKRX.finditer(norm_text):
        brk = prev_end is not None and not _GAP_OK.match(norm_text[prev_end:m.start()])
        out.append((m.group(0), m.start(), m.end(), brk))
        prev_end = m.end()
    return out


def detect(norm_text: str, raw_text: str):
    """최장 일치(토큰 n-gram). 반환: [(start, end, senses)] — senses = ((cid, kind, abbr, sab), …)."""
    lex, _ = lexicon()
    toks = _tokens_with_pos(norm_text)
    out, i = [], 0
    while i < len(toks):
        hit = None
        for L in range(min(MAXLEN, len(toks) - i), 0, -1):
            if any(toks[j][3] for j in range(i + 1, i + L)):
                continue
            key = " ".join(t[0] for t in toks[i:i + L])
            s = lex.get(key)
            if s and L == 1 and len(key) <= 3 and all(x[2] for x in s):
                raw_tok = raw_text[toks[i][1]:toks[i][2]]
                if not raw_tok.isupper():
                    s = None
            if s:
                hit = (toks[i][1], toks[i + L - 1][2], s, L)
                break
        if hit:
            out.append(hit[:3])
            i += hit[3]
        else:
            i += 1
    return out


@lru_cache(maxsize=500_000)
def degree(cid: str) -> int:
    r = _con().execute("SELECT n_edge + n_urel FROM degree WHERE cid=?", (cid,)).fetchone()
    return int(r[0]) if r and r[0] else 0


@lru_cache(maxsize=500_000)
def gid(cid: str) -> str:
    r = _con().execute("SELECT gid FROM cgroup WHERE cid=?", (cid,)).fetchone()
    return r[0] if r else cid


@lru_cache(maxsize=500_000)
def _parents(cid: str) -> frozenset:
    return frozenset(p for (p,) in _con().execute(
        "SELECT parent FROM uhier WHERE child=? AND sab IN ('SNOMEDCT_US','MSH','ICD10CM','NCI','HPO_OBO','OKG')", (cid,)))


def _link_count(cid: str, doc: frozenset) -> int:
    """cid(그와 교차 연결된 동의 개념 포함)와 문서의 다른 개념 사이 지식 관계 수(제한 없이 정확히)."""
    ids = list({cid} | set(_linked(cid)))
    ds = [x for x in doc if x not in ids]
    if not ds:
        return 0
    con = _con()
    q1 = ",".join("?" * len(ids))
    q2 = ",".join("?" * len(ds))
    n = con.execute(f"SELECT count(DISTINCT x) FROM edge WHERE d IN ({q1}) AND x IN ({q2})", ids + ds).fetchone()[0]
    n += con.execute(f"SELECT count(DISTINCT d) FROM edge WHERE x IN ({q1}) AND d IN ({q2})", ids + ds).fetchone()[0]
    n += con.execute(f"SELECT count(DISTINCT c2) FROM urel WHERE c1 IN ({q1}) AND c2 IN ({q2})", ids + ds).fetchone()[0]
    return int(n)


@lru_cache(maxsize=500_000)
def _linked(a: str) -> frozenset:
    return frozenset(x for (x,) in _con().execute("SELECT c2 FROM crel WHERE c1=? UNION SELECT c1 FROM crel WHERE c2=?", (a, a)))


def _equivalent(a: str, b: str) -> bool:
    """동의어 수준: 같은 그룹 · 교차 연결(EXACT/NAME_SAME/UNCERTAIN) · 직접 상하위 · 표시 이름 동일."""
    _, names = lexicon()
    na, nb = (names.get(a) or "").strip().lower(), (names.get(b) or "").strip().lower()
    return gid(a) == gid(b) or b in _linked(a) or b in _parents(a) or a in _parents(b) or (na and na == nb)


HISTORY_NAME = re.compile(r"^(?:ever told|history of|h/o|personal history|family history)", re.I)


def resolve_sense(senses, surface_raw: str, section: str | None, doc_cids: set, sentence_text: str):
    """다의어·약어 판별. 반환 (선택 sense 목록, 상태, 근거).
    1 개념 → RESOLVED. 섹션 제목 약어 → NOT_A_CONCEPT. 섹션 종류 힌트로 종류 좁히기 → 같은 문서 개념과의 지식 관계 →
    남은 후보가 모두 동의어 수준(같은 그룹·직접 상하위·같은 종류)이면 지식 차수 최대 개념으로 RESOLVED_EQUIV(근거 기록).
    그래도 서로 다른 의미가 남으면 AMBIGUOUS(판단 근거로 쓰지 않음)."""
    _, names = lexicon()
    uniq = {s[0]: s for s in senses}
    if len(uniq) == 1:
        return [senses[0]], "RESOLVED", "single_concept"
    short = len(surface_raw.replace(".", "").strip()) <= 4
    if short and surface_raw.strip().lower() in SECTION_TITLE_ABBR and re.match(r"^\s*[A-Za-z/&]{1,5}\s*:", sentence_text.strip()[:8] + ":"):
        return [], "NOT_A_CONCEPT", "section_title_abbreviation"
    cand = list(uniq.values())
    # '…병력 있음(설문)'형 개념은 과거력 문맥이 아니면 제외
    nh = [s for s in cand if not HISTORY_NAME.match(names.get(s[0], "") or "")]
    if nh and len(nh) < len(cand) and (section or "").upper() not in ("PAST MEDICAL HISTORY", "PMH"):
        cand = nh
    hint = SECTION_KIND_HINT.get((section or "").upper())
    if hint:
        h = [s for s in cand if s[1] in hint]
        if h and len(h) < len(cand):
            cand = h
    if len(cand) == 1:
        return cand, "RESOLVED", f"section_kind_or_history_filter:{section}"
    basis = ""
    if doc_cids:
        scored = [(_link_count(s[0], frozenset(doc_cids)), s) for s in cand]
        best = max(v for v, _ in scored)
        if best > 0:
            top = [s for v, s in scored if v == best]
            if len(top) == 1:
                return top, "RESOLVED", f"doc_knowledge_links:{best}"
            cand, basis = top, f"doc_knowledge_links_tie:{best};"
    kinds = {s[1] for s in cand}
    if (len(kinds) == 1 or kinds <= {"disease", "finding"}) and all(_equivalent(a[0], b[0]) for i, a in enumerate(cand) for b in cand[i + 1:]):
        top = max(cand, key=lambda s: (s[0].startswith("C"), s[1] == "disease", degree(s[0]), s[0]))
        return [top], "RESOLVED_EQUIV", basis + f"equivalent_senses_max_degree({len(cand)})"
    ds = sorted(((degree(s[0]), s) for s in cand), key=lambda t: -t[0])
    if ds[0][0] >= 20 and ds[0][0] >= 10 * max(ds[1][0], 1):
        return [ds[0][1]], "RESOLVED_PRIOR", basis + f"knowledge_degree_dominant({ds[0][0]}>{ds[1][0]})"
    return cand, "AMBIGUOUS", basis + "unresolved"


def _dx_status(pre: str, post: str):
    w = f"{pre} || {post[:40]}"
    for lab, rx in DX_STATUS:
        if rx.search(w):
            return lab
    return None


NUM_AFTER = re.compile(r"^\s*(?:of|was|is|=|:|at)?\s*(-?\d+(?:\.\d+)?)\s*(%|[a-zA-Z/µμ]+(?:/[a-zA-Z0-9.]+)?)?")


def extract(text: str, patient_key: str = "", record_key: str = "", available_at=None):
    """문서 1개 → Ev 목록. 2단계: (1) 단일 의미 개념으로 문서 개념 집합 구성 (2) 다의어를 그 집합으로 판별."""
    norm_text = X02.normalize(text)
    secs = X02.sections(text)
    sents = X02.sentences(norm_text)
    hits = detect(norm_text, text)
    _, names = lexicon()
    doc_cids = {h[2][0][0] for h in hits if len({s[0] for s in h[2]}) == 1}
    for st0, en0, senses0 in hits:  # 1차 판별(문서 링크 없이) → 확정된 것도 문서 개념에 넣음
        ch0, ss0, _ = resolve_sense(senses0, text[st0:en0], None, set(), "")
        if ss0.startswith("RESOLVED") and ch0:
            doc_cids.add(ch0[0][0])
    evs = []
    for k, (st, en, senses) in enumerate(hits):
        sec = X02.section_at(secs, st)
        sent = next(((a, b) for a, b in sents if a <= st < b), (max(0, st - 200), min(len(norm_text), en + 200)))
        if text[st:en].strip().lower() in SECTION_TITLE_ABBR and norm_text[en:en + 2].lstrip().startswith(":"):
            continue  # 'PE:' 'ROS:' 같은 섹션 머리말 약어
        line_start = norm_text.rfind("\n", 0, st) + 1
        if SECTION_TITLE_RX.match(norm_text[line_start:st]) and norm_text[en:en + 2].lstrip().startswith(":"):
            continue  # 줄 첫머리 '제목:' 형식 = 섹션 제목(개념 아님)
        surf = " ".join(TOKRX.findall(text[st:en].lower()))
        if surf in LB.text_lexicon() and LB.NUM.match(norm_text[en:en + 40]) and not any(s_[1] == "test" for s_ in senses):
            continue  # '검사명 + 수치' 문맥 — 2차 검사 사전에서 처리(예: 'ALT 88' 이 질환 약어로 잡히지 않게)
        chosen, sstat, basis = resolve_sense(senses, text[st:en], sec, doc_cids, norm_text[sent[0]:sent[1]])
        if sstat == "NOT_A_CONCEPT":
            continue
        cid, kind, abbr, sab = chosen[0]
        stub = _concept_stub(cid, kind, names.get(cid, ""))
        m = _M(stub, st, en)
        pre, post, _ = X02._clause(norm_text, sent, m)
        assertion, temporality, experiencer, cues = X02.context(pre, post, sec, stub)
        try:
            attrs = X02.attributes(norm_text, m, pre, post, norm_text[sent[0]:sent[1]])
        except Exception:  # noqa: BLE001 — 02A 속성 함수가 개념별 필드를 기대하는 경우
            attrs = {}
        if kind == "test" and attrs.get("laterality"):
            attrs = {k_: v_ for k_, v_ in attrs.items() if not k_.startswith("laterality")}
        val = unit = None
        if kind in ("test", "finding"):
            mv = NUM_AFTER.match(norm_text[en:en + 40])
            if mv:
                try:
                    val = float(mv.group(1))
                    unit = mv.group(2)
                except ValueError:
                    pass
        dxs = _dx_status(pre, post) if kind == "disease" else None
        evs.append(Ev(patient_key=patient_key, evidence_id=f"{record_key}#{k}", source_record_key=record_key, concept_id=cid, concept_type=kind,
                      concept_name=names.get(cid, ""), original_text=text[st:en], span=(st, en), assertion_status=assertion, temporality=temporality,
                      experiencer=experiencer, section=sec, sense_status=sstat, sense_candidates=tuple(s[0] for s in chosen) if sstat == "AMBIGUOUS" else (),
                      sense_basis=basis, mapping_basis=f"{sab}{'|ABBR' if abbr else ''}", attributes=attrs, numeric_value=val, measurement_unit=unit,
                      diagnosis_status=dxs, cues=tuple(cues), available_at=available_at, clinical_event_key=f"{record_key}@{st}"))
    covered = [e.span for e in evs]
    for e in evs:  # 79회차: 검사 결과 문맥의 약물 의미 다의어(예: nitrite) → 바로 뒤에 정성 결과가 오고 검사 사전에 있으면 검사로 해석(문맥 판별)
        # 문맥 판별은 13:4x 부터 기본 적용(이후 평가 R0·R1·doclink·ablate 와 같은 조건) — B19_SENSE_CTX=0 으로 끔
        if os.environ.get("B19_SENSE_CTX", "1") == "1" and e.concept_type == "drug" and LB.text_lexicon().get(" ".join(TOKRX.findall(e.original_text.lower()))) \
                and LB.qual_state(norm_text[e.span[1]:e.span[1] + 40], LB.lab_single_words()):
            e.concept_type = "test"
            e.sense_status = "RESOLVED"
            e.attributes = {**(e.attributes or {}), "sense_override": "LAB_RESULT_CONTEXT"}
    for e in evs:  # 일반 사전 검사·소견 + 수치 → 공통 검사 그룹 부여
        if e.numeric_value is not None or e.concept_type in ("test",):
            c = LB.text_lexicon().get(" ".join(TOKRX.findall(e.original_text.lower())))
            if c:
                e.lab_group = c[0][0]
                after = norm_text[e.span[1]:e.span[1] + 40]
                e.lab_state = LB.qualitative(after)
                qs_ = LB.qual_state(after, LB.lab_single_words())
                if qs_:
                    e.attributes = {**(e.attributes or {}), "qual_state": qs_}
                if e.numeric_value is not None:
                    b4 = LB.b04_normalize(LB.lab_name(e.lab_group), e.numeric_value, e.measurement_unit, eid=e.evidence_id, pk=patient_key or "p")
                    if b4 is not None:
                        e.attributes = {**e.attributes, "b04_status": b4 if isinstance(b4, str) else b4.status}
                        if not e.lab_state and not isinstance(b4, str):
                            e.lab_state = LB.interpret_b04(b4)
                e.lab_state = e.lab_state or "UNKNOWN"
    evs += _lab_pass(text, norm_text, covered, record_key, patient_key, available_at, len(evs))
    return evs


LAB_FOLLOW_OK = frozenset("""of was is were are at level levels value values result results test tests count counts concentration measured
showed shows returned came remained remains now then on in to from increased decreased elevated high low raised reduced normal wnl within positive negative
neg pos detected undetectable not none trace equivocal indeterminate borderline pending and or with mg dl ml l mmol meq u iu g ng pg ug percent""".split())


def _lab_pass(text, norm_text, covered, record_key, patient_key, available_at, start_k):
    """2차: 일반 사전에 안 잡힌 '검사명(약어 포함) + 수치/정성 표현'. 혈액 항목 우선."""
    lexl = LB.text_lexicon()
    toks = _tokens_with_pos(norm_text)
    out, i, k = [], 0, start_k
    while i < len(toks):
        if any(a <= toks[i][1] < b for a, b in covered):
            i += 1
            continue
        hit = None
        for L in range(min(5, len(toks) - i), 0, -1):
            if any(toks[j][3] for j in range(i + 1, i + L)):
                continue
            key = " ".join(t[0] for t in toks[i:i + L])
            if key in lexl:
                st, en = toks[i][1], toks[i + L - 1][2]
                after = norm_text[en:en + 40]
                mv = LB.NUM.match(after)
                q = LB.qualitative(after)
                if mv or q:
                    hit = (st, en, lexl[key], mv, q, L)
                    break
        if not hit:
            i += 1
            continue
        st, en, cands, mv, q, L = hit
        # 79회차 4차 지시 3항: 더 긴 다른 검사명의 앞부분만 맞은 경우(예: 'leukocyte' + 'esterase') 잘라서 연결하지 않음 — 일반 규칙:
        # 바로 뒤 토큰이 같은 구간(구두점 경계 없음)의 영문 단어인데 결과·수치·연결어가 아니면 이 검사명은 미완성 → 연결 안 함(미확인)
        if os.environ.get("B19_QUAL", "0") == "1" and i + L < len(toks) and not toks[i + L][3] and toks[i + L][0].isalpha() and toks[i + L][0] not in LAB_FOLLOW_OK:
            i += 1
            continue
        lg = cands[0][0]
        val = float(mv.group(2)) if mv else None
        unit = mv.group(3) if mv else None
        cmp_ = mv.group(1) if mv else None      # 79회차: 부등호 보존('<0.3' 을 0.3 으로 읽지 않음)
        state = q
        qs_ = LB.qual_state(after, LB.lab_single_words()) if not mv else None
        b4 = LB.b04_normalize(LB.lab_name(lg), val, unit, eid=f"{record_key}#L{k}", pk=patient_key or "p") if val is not None else None
        b4_status = b4 if isinstance(b4, str) else (getattr(b4, "status", None) if b4 is not None else None)
        if not state and b4 is not None and not isinstance(b4, str):
            state = LB.interpret_b04(b4)
        if cmp_ and not q and os.environ.get("B19_QUAL", "0") == "1":
            state = "CMP_INDETERMINATE"   # 자유문에는 기준범위가 없어 부등호 구간으로 정상/이상 확정 불가 — 판정 불가로 둠
        attrs_ = ({"b04_status": b4_status} if b4_status else {}) | ({"comparator": cmp_} if cmp_ else {}) | ({"qual_state": qs_} if qs_ else {})
        out.append(Ev(patient_key=patient_key, evidence_id=f"{record_key}#L{k}", source_record_key=record_key, concept_id=lg, concept_type="lab",
                      concept_name=LB.lab_name(lg), original_text=text[st:en], span=(st, en), assertion_status="PRESENT", temporality="CURRENT",
                      experiencer="PATIENT", section=None, sense_status="RESOLVED" if len({c[0] for c in cands}) == 1 else "RESOLVED_BLOOD_DEFAULT",
                      sense_basis="lab_lexicon", mapping_basis="LAB", numeric_value=val, measurement_unit=unit, available_at=available_at,
                      clinical_event_key=f"{record_key}@{st}", lab_group=lg, lab_state=state or "UNKNOWN",
                      attributes=attrs_))
        k += 1
        i += L
    return out


def to_r1(e: Ev):
    """R1EvidenceV2 로 변환(BASE-02 ucontract 경유 계약 재사용). 실패 시 예외 그대로."""
    sys.path.insert(0, str(EXP / "base02_integration"))
    import ucontract as U  # noqa: E402
    a = {"PRESENT": U.AS.PRESENT, "ABSENT": U.AS.ABSENT, "UNCERTAIN": U.AS.UNCERTAIN, "HISTORICAL": U.AS.HISTORICAL}.get(e.assertion_status)
    return a, U  # 계약 객체 생성은 엔진 어댑터(engine_b19.to_contract)에서 — 필드 대응표 시험 대상
