"""BASE-19 S7 — 환자별 그래프 복합질환 알고리즘 G0~G8 (엔진 prepare 결과 위, 2026-12-04).

공통 입력: 엔진 prepare() 의 근거 비교(comp: 후보별 지지 소견·등급·수치 빈도·반대), 의사 판단 D, 현재 양성 소견 F(소견 종류만).
  explains(c) = c 의 지지 소견 중 등급 ≥ 2 인 소견 집합(직접 진단 언급 제외 — 언급은 별도 근거).
알고리즘(사전 고정, 매개변수는 DEV 에서만):
  G0   그래프 없음: D 만
  G0R  그래프 없는 단순 추론: 엔진 순위(근거 우선) 1위 비-의사 후보를 검토 상태 NEEDS_CHECK/OPPOSE 일 때만 추가
  G1   활성 부분 그래프 단순 결합: D + 'D 가 설명 못 하는 소견'을 m 개 이상 설명하는 최상위 후보 1개
  G2   가중 최소 설명 집합(탐욕): D 로 설명 안 되는 소견을 등급 가중으로 가장 많이 새로 설명하는 후보를 이득 ≥ λ 일 때 추가(최대 2)
  G3   Noisy-OR: 수치 빈도(HPO %·DisMech 범주)가 있는 관계만, 누출 ε, 크기 벌점 λ — {D} 대 {D+c}
  G4   관계 종류·방향 그래프 탐색: 소견→질환(표현형 등급) + D→감별(DisMech 감별 간선) + 직접 언급, 차수 정규화 선택 가능
  G5   실제 병태생리 경로: c 의 DisMech 기전 노드에서 하류 간선을 따라 닿는 표현형이 환자 소견과 일치(경로 설명)할 때만 그 소견을 '경로 설명'으로 셈.
       D 의 경로로 이미 설명되는 소견은 제외. 경로 설명 ≥ λ 이면 추가. (기전 목록 겹침 규칙은 쓰지 않음)
  G6   인자 그래프 + 명시 제약: G3 우도 × 절대 제약 인자(환자 성별과 반대 성별 전용 질환 = 0, UMLS disease_excludes_finding 이 현재 양성 소견과 충돌 = 0).
       제약이 걸린 사례 수를 함께 보고(0 이면 G3 와 같음을 수치로 보고).
  G7   시간 동적: 단계 t 마다 그 시점 문서까지 + 그 시점 의사 판단 D_t 로 G2 를 적용, 이후 반대 근거가 생긴 추가 질환은 철회 → 마지막 단계 집합
  G8   DEV 에서 단독 성능이 G0 보다 나은 구성의 결합(합집합 후 G3 우도로 정리)
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import knowledge_b19 as K  # noqa: E402


def explains(comp_c):
    return {f for f, g, m, _ in comp_c["support"] if g >= 2 and m not in ("MENTION", "MENTION_SUSPECTED")}


def g_union(P, D, order, m=2):
    exD = set().union(*[explains(P["comp"][d]) for d in D if d in P["comp"]]) if D else set()
    F = {f for f in P["st"]["present_all"] if K.kind(f) == "finding"}
    for c in order[:20]:
        if c in D or c not in P["comp"]:
            continue
        if len((explains(P["comp"][c]) & F) - exD) >= m:
            return set(D) | {c}, [c]
    return set(D), []


def g_cover(P, D, order, lam=2, maxadd=2):
    F = {f for f in P["st"]["present_all"] if K.kind(f) == "finding"}
    S = set(D)
    un = F - set().union(*[explains(P["comp"][d]) for d in S if d in P["comp"]]) if S else set(F)
    added = []
    for _ in range(maxadd):
        best, bc = 0, None
        for c in order[:40]:
            if c in S or c not in P["comp"]:
                continue
            gain = sum(g for f, g, mm, _ in P["comp"][c]["support"] if f in un and mm not in ("MENTION", "MENTION_SUSPECTED"))
            if gain > best:
                best, bc = gain, c
        if bc is None or best < lam:
            break
        S.add(bc)
        added.append(bc)
        un -= explains(P["comp"][bc])
    return S, added


def _ll(P, S, eps=0.02, constraints=None):
    s = 0.0
    F = {f for f in P["st"]["present_all"] if K.kind(f) == "finding"}
    A = set(P["st"]["absent"])
    for f in F | A:
        q = 1 - eps
        for c in S:
            v = P["comp"].get(c, {"numeric": {}})["numeric"].get(f)
            if v is not None:
                q *= (1 - v)
        pr = 1 - q
        s += math.log(max(pr if f in F else 1 - pr, 1e-6))
    if constraints:
        for c in S:
            if c in constraints:
                return -1e9
    return s


def g_noisyor(P, D, order, eps=0.02, lam=2.0, constraints=None):
    base = _ll(P, D, eps, constraints)
    best, bc = base, None
    for c in order[:30]:
        if c in D or c not in P["comp"]:
            continue
        v = _ll(P, set(D) | {c}, eps, constraints) - lam
        if v > best:
            best, bc = v, c
    return (set(D) | ({bc} if bc else set())), ([bc] if bc else [])


def g_typed(P, D, order, tau=4.0, norm=False):
    sc = {}
    diffs = set()
    for d in D:
        diffs |= set(K.differentials(d))
    for c in order[:40]:
        if c in D or c not in P["comp"]:
            continue
        v = sum(g for _, g, _, _ in P["comp"][c]["support"])
        if c in diffs:
            v += 2
        if norm:
            v /= math.sqrt(max(P["comp"][c]["n_prof"], 1))
        sc[c] = v
    if not sc:
        return set(D), []
    c = max(sc, key=lambda x: (sc[x], x))
    return (set(D) | {c}, [c]) if sc[c] >= tau else (set(D), [])


def mech_explained(c, F):
    """c 의 DisMech 기전 경로(기전 노드 → 하류 간선 반복 → 표현형 이름)로 닿는 표현형 HP 와 일치하는 환자 소견."""
    g = K.mechanism_graph(c)
    if not g:
        return set()
    adj = {}
    for a, b in g["edges"]:
        adj.setdefault(a, set()).add(b)
    reach = set()
    stack = list(g["nodes"])
    while stack:
        x = stack.pop()
        for y in adj.get(x, ()):
            if y not in reach:
                reach.add(y)
                stack.append(y)
    reached_hp = set()
    for pn, p in g["pheno"].items():
        if pn in reach or any(s in reach for s in p["sequelae"]):
            if p["hp"]:
                reached_hp.add(p["hp"])
    out = set()
    for f in F:
        ex, gen = K.finding_family(f)
        if reached_hp & (set(ex) | {f}):
            out.add(f)
        else:
            for h in reached_hp:
                if f in K.equiv(h) or K.equiv(h) & set(ex):
                    out.add(f)
                    break
    return out


def g_mech(P, D, order, lam=1):
    F = {f for f in P["st"]["present_all"] if K.kind(f) == "finding"}
    exD = set()
    for d in D:
        exD |= mech_explained(d, F) | (explains(P["comp"][d]) if d in P["comp"] else set())
    for c in order[:30]:
        if c in D:
            continue
        if len(mech_explained(c, F) - exD) >= lam:
            return set(D) | {c}, [c]
    return set(D), []


SEX_RX = re.compile(r"\b(male|man|boy|gentleman|female|woman|girl|lady|he|she)\b", re.I)


def patient_sex(texts):
    m = [x.lower() for t in texts for x in SEX_RX.findall(t or "")[:5]]
    f = sum(x in ("female", "woman", "girl", "lady", "she") for x in m)
    mm = sum(x in ("male", "man", "boy", "gentleman", "he") for x in m)
    return "F" if f > mm else ("M" if mm > f else None)


MALE_SITE = re.compile(r"prostat|testi|testic|scrot|penis|penile|epididym|seminal vesic|spermatic", re.I)
FEMALE_SITE = re.compile(r"ovar|uter|cervix uteri|uterine cervix|vagin|vulv|fallopian|endometri|placent|myometri", re.I)


def constraints_for(P, order, sex):
    """절대 제약(명시 관계만):
    (1) 해부학 성별 불가능: 질환의 발생 부위(UMLS has_finding_site / finding_site_of)가 반대 성별 전용 구조(전립선·고환… / 난소·자궁…)
    (2) UMLS disease_excludes_finding 과 현재 양성 소견 충돌.
    HPO 주석의 sex 열(소견이 특정 성별에서 관찰됨)은 질환 성별 특이성이 아니므로 쓰지 않는다."""
    c = K.con()
    bad = {}
    F = set(P["st"]["present_all"])
    for d in order[:40]:
        ids = list(K.equiv(d))
        q = ",".join("?" * len(ids))
        if sex:
            for c1, c2 in c.execute(f"SELECT c1, c2 FROM urel WHERE rela IN ('has_finding_site','finding_site_of') AND (c1 IN ({q}) OR c2 IN ({q}))", ids + ids):
                site = c2 if c1 in ids else c1
                if K.kind(site) != "anatomy":
                    continue
                nm = K.name(site)
                if (sex == "F" and MALE_SITE.search(nm)) or (sex == "M" and FEMALE_SITE.search(nm)):
                    bad[d] = f"SEX_SITE:{nm}"
                    break
        for c1, c2 in c.execute(f"SELECT c1, c2 FROM urel WHERE rela='disease_excludes_finding' AND (c1 IN ({q}) OR c2 IN ({q}))", ids + ids):
            other = c2 if c1 in ids else c1
            if other in F:
                bad[d] = f"EXCLUDES_FINDING:{K.name(other)}"
    return bad
