"""지식 조회 래퍼(읽기 전용). knowledge_b19 를 그대로 쓰고, 관계를 '근거 분류용 사실'로만 돌려준다(점수·가중치 없음)."""
from __future__ import annotations

from functools import lru_cache

from . import ENG  # noqa: F401 — 경로 설정
import knowledge_b19 as K

PHENO_KINDS = ("PHENO_FREQ", "PHENO", "UMLS_FINDING")        # 질환-소견 표현형 관계(큐레이션 출처)
NEG_KINDS = ("PHENO_NOT", "UMLS_EXCLUDES")                    # 명시적 '없음' 관계
RISK_KINDS = ("RISK_ENV", "EXPOSURE")                         # 위험 요인·노출
# 비임상 후보 의미 유형(UMLS TUI): Finding·Clinical Attribute·Intellectual Product·Temporal/Qualitative/Functional/Quantitative Concept·Idea·Social/Group/Org
NONCLIN_TUIS = frozenset({"T033", "T201", "T170", "T079", "T080", "T081", "T169", "T078", "T077", "T054", "T096", "T097", "T098", "T099", "T100", "T101", "T102"})


def name(cid):
    return K.name(cid) if cid else None


def kind(cid):
    return K.kind(cid) if cid else None


@lru_cache(maxsize=200_000)
def tuis(cid):
    r = K.con().execute("SELECT tuis FROM concept WHERE cid=?", (cid,)).fetchone()
    return frozenset((r[0] or "").replace(";", ",").replace("|", ",").split(",")) - {""} if r else frozenset()


@lru_cache(maxsize=200_000)
def same(cid):
    """같은 의미 개념 집합(기존 동의 묶음 equiv — 확정 연결만)."""
    return frozenset(K.equiv(cid)) | {cid}


@lru_cache(maxsize=200_000)
def uncertain_links(cid):
    """기존 지식 구축이 '불확실(UNCERTAIN)'로 남긴 이름 연결(예: UMLS Dyspnea ↔ HPO Dyspnea). 직접 근거로 올리지 않는다."""
    out = set()
    for c in same(cid):
        for a, b in K.con().execute("SELECT c1, c2 FROM crel WHERE rel='UNCERTAIN' AND (c1=? OR c2=?)", (c, c)):
            out.add(b if a == c else a)
    res = set()
    for x in out:
        res |= same(x)
    return frozenset(res - same(cid))


@lru_cache(maxsize=200_000)
def hier(cid):
    """직접 상위·하위(1단계) — 기존 finding_family 의 일반화 집합."""
    return frozenset(K.finding_family(cid)[1])


@lru_cache(maxsize=50_000)
def profile(dcid):
    return K.disease_profile(dcid)


def has_phenotype_knowledge(dcid):
    return any(r["kind"] in PHENO_KINDS + NEG_KINDS for rels in profile(dcid).values() for r in rels)


def relations(dcid, cid):
    """질환 dcid 와 개념 cid 사이 관계 전부. match = EXACT(동의) / UNCERTAIN_LINK(불확실 이름 연결) / HIER(상·하위 1단계)."""
    prof = profile(dcid)
    out = []
    for match, fam in (("EXACT", same(cid)), ("UNCERTAIN_LINK", uncertain_links(cid)), ("HIER", hier(cid))):
        for x in sorted(fam):
            for r in prof.get(x, ()):
                out.append({"match": match, "kind": r["kind"], "origin": r["origin"], "src": r["src"], "x": x, "x_name": K.name(x),
                            "band": r.get("band"), "lo": r.get("lo"), "hi": r.get("hi")})
    return out


@lru_cache(maxsize=200_000)
def n_disease_links(cid):
    """문헌 외 관계로 이 개념과 이어진 질환 수(비임상 후보 판정용)."""
    return len({d for d, rk, _m in K.diseases_with_finding(cid) if rk not in ("LIT", "PHENO_NOT")})


def is_same_disease(a, b):
    """판단 질환과 기록 속 질환 언급이 같은 질환(동의 또는 하위 개념)인가."""
    if not a or not b:
        return False
    sa = same(a)
    if b in sa or same(b) & sa:
        return True
    ch = set()
    for x in sa:
        ch |= K.children(x)
    return b in ch or bool(same(b) & ch)


def _nname(c):
    return " ".join((K.name(c) or "").lower().replace("-", " ").split())


def same_meaning(cands):
    """다의 후보가 모두 같은 의미인가(정규화 이름 동일 · 동의 묶음 · 기존 불확실 이름 연결) — 어휘 체계 간 중복 개념이면 True."""
    cands = [c for c in dict.fromkeys(cands) if c]
    if len(cands) <= 1:
        return True
    a = cands[0]
    return all(_nname(b) == _nname(a) or b in same(a) or b in uncertain_links(a) or _nname(b) in terms(a) or _nname(a) in terms(b) for b in cands[1:])


@lru_cache(maxsize=100_000)
def terms(cid):
    """개념(동의 묶음 포함)의 기존 용어표 정규화 표현 집합."""
    ids = list(same(cid))
    q = ",".join("?" * len(ids))
    return frozenset(" ".join((n or "").replace("-", " ").split()) for (n,) in K.con().execute(f"SELECT norm FROM term WHERE cid IN ({q})", ids))
