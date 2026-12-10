"""STEP 4 최소 구현 — 기존 질환(C)이 있는 환자에서 신규 질환(N) 평가 근거 보존. 합성 논리 시험 전용(실제 의학 지식·확률·가중치 없음).

기호 지식: 소견(finding)마다 그것을 설명할 수 있는 상태 집합(C_STATE=만성 보유 상태, C_EXAC=만성 악화, N=신규 질환), N 지지·반박 역할,
'지침상 필수 검토 유발'(기호) 표시. 관측(Observation)은 원본 사건(root)·파생 부모·상태·철회 여부를 가진다.

방법(모두 같은 관측·같은 지식을 받는다 — 공정 비교):
  M_GEN   질병별 독립(일반 CDSS): N 지지 소견 존재 + 반박 없음 → 검토. 만성 질환 정보를 쓰지 않음.
  M_FLAT  같은 지식 단일 엔진 — 이 추상화에서는 M_GEN 과 같은 규칙 집합(구조적으로 동일, 확인용).
  M_RESID 잔여 근거(EXP-DO-01B coexistence_audit 원리 재구현): 만성 상태(+악화 가설이 있으면 악화 범위)로 설명되는 소견 제외 후 남은 N 지지가 있을 때만 검토.
  M_PCT   절약 피복(Reggia·Peng 최소 기수 피복): 양성 소견을 덮는 최소 크기 질병 집합들에 N 이 있으면 검토.
  M_ADI   후보(귀속 보존 + 전 피복 가설 집합 + 근거 단위 의존성 + 불확실성 + 반박 + 등급 경고):
          (1) '만성 질환으로 설명 가능'은 N 의 반박이 아니다 — 공통 근거는 N 지지에서 제거하지 않고 SHARED 로 표시.
          (2) 가설 H00/H10/H01/H11 중 양성 소견을 모두 설명하고 구성원이 반박되지 않은 것을 '전부' 반환(최소성으로 고르지 않음). 없으면 HU.
          (3) 근거 단위 = 원본 사건(root). 같은 원본의 파생 근거는 1 단위. 서로 다른 원본이어도 독립은 지식이 선언할 때만(기본 UNKNOWN).
          (4) 미확인(UNCERTAIN·PENDING·UNINTERPRETABLE)은 음성이 아니다 — 정보 요청으로.
          (5) N 검토 결정은 만성 질환 맥락(보유·악화 가설·가설 출처)에 따라 바뀌지 않는다(불변성). 맥락은 가설 집합·설명에만 영향.
          (6) 등급: MANDATORY > DISCRIMINATING(_MULTI_SOURCE) > SHARED_ONLY > HOLD_INFO > NO_SIGNAL / NO_REVIEW_REFUTED.
점수·확률·임의 임계값 없음. '2개 이상 원본'은 설명용 표시이며 임상 기준이 아니다.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations

STATES = ("C_STATE", "C_EXAC", "N")
UNKNOWN = ("UNCERTAIN", "PENDING", "UNINTERPRETABLE")


@dataclass(frozen=True)
class Finding:
    name: str
    explains: frozenset            # 이 소견을 일으킬 수 있는 상태
    supports_n: bool = False
    refutes_n: bool = False        # 해석 조건이 충족된 양성일 때 N 반박
    mandatory_n: bool = False      # 지침상 필수 검토 유발(기호)


@dataclass(frozen=True)
class Obs:
    oid: str
    finding: str
    status: str                    # PRESENT / ABSENT / UNCERTAIN / PENDING / UNINTERPRETABLE
    root: str                      # 원본 사건 id
    retracted: bool = False


@dataclass(frozen=True)
class Context:
    c_present: bool = True         # H0: 기록된 만성 질환 보유(철회되면 False)
    exac_hyp: str | None = None    # None / RESEARCHER(H1) / PHYSICIAN(H2)


@dataclass
class Result:
    review: str
    tier: int                      # 0 없음, 1 최고
    hyps: tuple = ()
    shared: tuple = ()
    discriminating: tuple = ()
    n_disc_sources: int = 0
    independence: str = "UNKNOWN"
    info_requests: tuple = ()
    notes: tuple = ()


def _f(kb, o):
    return kb[o.finding]


def live(obs):
    return [o for o in obs if not o.retracted]


def active_states(ctx: Context):
    return {"C_STATE"} if ctx.c_present else set()


# ── 기준선 ──
def m_gen(obs, kb, ctx, **_):
    ob = live(obs)
    sup = [o for o in ob if _f(kb, o).supports_n and o.status == "PRESENT"]
    ref = [o for o in ob if _f(kb, o).refutes_n and o.status == "PRESENT"]
    unk = [o for o in ob if (_f(kb, o).supports_n or _f(kb, o).refutes_n) and o.status in UNKNOWN]
    if ref and not sup:
        return Result("NO_REVIEW_REFUTED", 0)
    if ref and sup:
        return Result("NO_REVIEW_REFUTED", 0, notes=("SUPPORT_AND_REFUTATION",))
    if sup:
        return Result("REVIEW", 1)
    if unk:
        return Result("HOLD_INFO", 3)
    return Result("NO_SIGNAL", 0)


m_flat = m_gen


def m_resid(obs, kb, ctx, **_):
    ob = live(obs)
    scope = set(active_states(ctx)) | ({"C_EXAC"} if ctx.c_present and ctx.exac_hyp else set())
    sup = [o for o in ob if _f(kb, o).supports_n and o.status == "PRESENT"]
    resid = [o for o in sup if not (_f(kb, o).explains & scope)]
    ref = [o for o in ob if _f(kb, o).refutes_n and o.status == "PRESENT"]
    unk = [o for o in ob if (_f(kb, o).supports_n or _f(kb, o).refutes_n) and o.status in UNKNOWN]
    if ref:
        return Result("NO_REVIEW_REFUTED", 0)
    if resid:
        return Result("REVIEW", 1)
    if unk:
        return Result("HOLD_INFO", 3)
    return Result("NO_ADDITIONAL_SIGNAL", 0)


def m_pct(obs, kb, ctx, **_):
    ob = [o for o in live(obs) if o.status == "PRESENT"]
    man = {o.finding for o in ob if not _f(kb, o).refutes_n}
    cands = (["C_EXAC"] if ctx.c_present else []) + ["N"]
    base = active_states(ctx)
    covered = lambda S: all(kb[m].explains & (set(S) | base) for m in man)  # noqa: E731
    for k in range(0, len(cands) + 1):
        covers = [set(S) for S in combinations(cands, k) if covered(S)]
        if covers:
            break
    else:
        return Result("HOLD_INFO", 3, notes=("NO_COVER",))
    if any(_f(kb, o).refutes_n for o in ob):
        covers = [S for S in covers if "N" not in S] or covers
    return Result("REVIEW", 1, hyps=tuple(sorted("+".join(sorted(S)) or "BASE" for S in covers))) if any("N" in S for S in covers) \
        else Result("NO_ADDITIONAL_SIGNAL", 0, hyps=tuple(sorted("+".join(sorted(S)) or "BASE" for S in covers)))


# ── 후보 ──
HYP_SETS = {"H00": {"C_STATE"}, "H10": {"C_STATE", "C_EXAC"}, "H01": {"C_STATE", "N"}, "H11": {"C_STATE", "C_EXAC", "N"}}


def hypotheses(ob, kb, ctx, refuted_n, no_coexistence=False):
    pres = [o for o in ob if o.status == "PRESENT" and not _f(kb, o).refutes_n]
    out = []
    for h, S in HYP_SETS.items():
        S = set(S) if ctx.c_present else {x for x in S if x != "C_STATE"}
        if "C_EXAC" in S and not ctx.c_present:
            continue
        if "N" in S and (refuted_n or not any(_f(kb, o).supports_n for o in pres)):
            continue                                     # N 구성원 = N 지지 양성이 있을 때만(근거 없는 구성원 금지)
        if "C_EXAC" in S and not any("C_EXAC" in _f(kb, o).explains for o in pres):
            continue                                     # 악화 구성원 = 악화로 설명 가능한 양성이 있을 때만
        if all(_f(kb, o).explains & S for o in pres):
            out.append(h)
    if no_coexistence:                                   # 제거 시험: 최소 설명 하나만(질병 수 최소)
        size = {h: len(HYP_SETS[h]) for h in out}
        out = [h for h in out if size[h] == min(size.values())] if out else out
    if not out or any(o.status in UNKNOWN for o in ob) and not pres:
        out.append("HU")
    return tuple(out)


def m_adi(obs, kb, ctx, *, shared_preservation=True, coexistence=True, dedup=True, dependency=True, uncertainty=True, refutation=True,
          selection=True, independent_pairs=frozenset()):
    ob = live(obs)
    if not uncertainty:                                  # 제거 시험: 미확인을 음성으로
        ob = [replace(o, status="ABSENT") if o.status in UNKNOWN else o for o in ob]
    chronic_scope = set(active_states(ctx)) | ({"C_EXAC"} if ctx.c_present else set())    # 맥락의 '가능성'(가설 출처와 무관)
    sup = [o for o in ob if _f(kb, o).supports_n and o.status == "PRESENT"]
    ref = [o for o in ob if _f(kb, o).refutes_n and o.status == "PRESENT"] if refutation else []
    shared = [o for o in sup if _f(kb, o).explains & chronic_scope]
    disc = [o for o in sup if not (_f(kb, o).explains & chronic_scope)]
    mand = [o for o in sup if _f(kb, o).mandatory_n]
    unit = (lambda o: o.root) if dedup else (lambda o: o.oid)
    srcs = sorted({unit(o) for o in disc})
    if len(srcs) >= 2:
        indep = "DECLARED_INDEPENDENT" if (dependency and frozenset(srcs[:2]) in independent_pairs) else ("UNKNOWN" if dependency else "ASSUMED_INDEPENDENT")
    else:
        indep = "SINGLE_SOURCE" if srcs else "NONE"
    info = tuple(sorted({f"{o.status}:{o.finding}" for o in ob if (_f(kb, o).supports_n or _f(kb, o).refutes_n) and o.status in UNKNOWN}))
    missing_disc = tuple(sorted(f"NOT_OBSERVED:{n}" for n, f in kb.items() if (f.refutes_n or (f.supports_n and not (f.explains & chronic_scope)))
                                and n not in {o.finding for o in ob}))
    hy = hypotheses(ob, kb, ctx, bool(ref) and not disc, no_coexistence=not coexistence)
    base = dict(hyps=hy, shared=tuple(sorted(o.finding for o in shared)), discriminating=tuple(sorted(o.finding for o in disc)),
                n_disc_sources=len(srcs), independence=indep)
    if mand:
        r = Result("REVIEW_MANDATORY", 1, info_requests=info, notes=("GUIDELINE_TRIGGER_KEPT",), **base)
    elif ref and not disc:
        r = Result("NO_REVIEW_REFUTED", 0, **base)
    elif disc:
        r = Result("REVIEW_DISCRIMINATING_MULTI_SOURCE" if len(srcs) >= 2 else "REVIEW_DISCRIMINATING", 1, info_requests=info,
                   notes=(("SUPPORT_AND_REFUTATION",) if ref else ()), **base)
    elif shared and shared_preservation:
        r = Result("REVIEW_SHARED_ONLY", 2, info_requests=info + missing_disc, notes=("EXPLAINABLE_BY_CHRONIC_IS_NOT_REFUTATION",), **base)
    elif shared:
        r = Result("NO_ADDITIONAL_SIGNAL", 0, **base)
    elif info:
        r = Result("HOLD_INFO", 3, info_requests=info + missing_disc, **base)
    else:
        r = Result("NO_SIGNAL", 0, **base)
    if not selection and r.tier in (1, 2):
        r = replace(r, tier=1)
    return r


def chronic_invariance(fn, obs, kb, ctx, **kw):
    """같은 관측에서 만성 맥락만 바꿨을 때 N 검토 결정 변화(알고리즘 내부 의존성 분석 — 의학적 인과 개입 아님)."""
    variants = [Context(ctx.c_present, None), Context(ctx.c_present, "RESEARCHER"), Context(ctx.c_present, "PHYSICIAN")]
    got = {v.exac_hyp or "NONE": fn(obs, kb, v, **kw).review for v in variants}
    return got, len(set(got.values())) == 1


REVIEWED = ("REVIEW", "REVIEW_MANDATORY", "REVIEW_DISCRIMINATING", "REVIEW_DISCRIMINATING_MULTI_SOURCE", "REVIEW_SHARED_ONLY")
METHODS = {"M_GEN": m_gen, "M_FLAT": m_flat, "M_RESID": m_resid, "M_PCT": m_pct, "M_ADI": m_adi}
ABLATIONS = {"no_shared_preservation": dict(shared_preservation=False), "no_coexistence": dict(coexistence=False), "no_dedup": dict(dedup=False),
             "no_dependency": dict(dependency=False), "no_uncertainty": dict(uncertainty=False), "no_refutation": dict(refutation=False),
             "no_selection": dict(selection=False)}
