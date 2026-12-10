"""STEP 3-A 사전 선택 v2 = md04b select_closure(무수정) + 충돌 값 전파.

수정 전 재현(outputs/repro_fired_before_*): md04 conj 는 F > C > U > T 우선 → 전제 하나가 C 면 나머지가 U(기록 없음·미도출)여도 FIRED_CONFLICT 로 발화하고
결론에 C 를 도출한다. select_closure 는 '모든 필요 원자가 알려짐(기록 또는 선택 규칙의 결론)'일 때만 선택 → 이런 규칙 누락(대량 변경 72단계 중 10단계, 규칙 60개).
수정(정적 과대 근사, 누락 방지 방향):
  C 원자 = 기록 사실이 CONFLICT 인 원자 ∪ 선택 규칙이 양·음 두 극성으로 결론 내는 원자 ∪ 기록 사실(T/F)과 반대 극성 결론이 선택된 원자 ∪ C 경로로 선택된 규칙의 결론
  필요 원자(전제·조건) 중 하나라도 C 원자인 규칙은 다른 원자가 미확인이어도 선택(C 경로), 이미 선택된 규칙이면 그 결론을 C 원자에 추가. 고정점까지 반복.
  도출 가능한 원자를 부정으로만 쓰는 전제(-x)는 실패-부정으로 참이 될 수 있으므로 '알려짐'으로 간주(v2c, 무작위 그래프 5건 재현).
  그 뒤 선택 규칙이 쓰는 파생 원자의 생산자 역방향 폐쇄를 더하고, 그 결론으로 다시 전방 선택 — 고정점(v2b).
F(명시적 부정·실패-부정)는 정적으로 알 수 없으므로 C 경로 규칙은 F 여부와 무관하게 포함(실제 발화 여부는 평가가 결정).
"""
from __future__ import annotations

from collections import defaultdict, deque

from md04.model import atom, is_neg
from md04b import engine as EN


def select_closure_v2(kb, record) -> set:
    """전방(카운터 + 충돌 전파) ↔ 역방향 생산자 폐쇄를 고정점까지 반복(v2b: 역방향으로 들어온 생산자의 결론이
    실패-부정으로 부정 전제 규칙을 발화시킬 수 있음 — 무작위 그래프 6건에서 재현)."""
    pre = set()
    while True:
        sel = _forward(kb, record, pre)
        extra = EN._backward_producers(kb, EN._required_derivable(kb, sel))
        if extra <= sel:
            return sel
        pre = sel | extra


_NAF = {}


def _naf_only(kb) -> dict:
    """규칙별 '도출 가능한 원자를 부정으로만 쓰는' 필요 원자(v2c). 실패-부정으로 거짓이 될 수 있어 기록·선택 결론이 없어도 발화 가능."""
    k = id(kb)
    if k not in _NAF or _NAF[k][0] is not kb:
        out = {}
        for i, r in enumerate(kb.rules):
            lits = r.premises + r.conditions
            pos = {atom(x) for x in lits if not is_neg(x)}
            neg = {atom(x) for x in lits if is_neg(x) and atom(x) in kb.producers}
            if neg - pos:
                out[i] = neg - pos
        _NAF[k] = (kb, out)
    return _NAF[k][1]


def _forward(kb, record, pre) -> set:
    known = set(EN._record_atoms(record))
    fact = {a: record.fact(a).value for a in known}
    c_atoms = {a for a, v in fact.items() if v == "CONFLICT"}
    naf = _naf_only(kb)
    missing = {i: len((kb.req[i] - naf.get(i, set())) - known) for i in kb.req}
    sel, via_c = set(), set()
    pol = defaultdict(set)
    q = deque([i for i, n in missing.items() if n == 0] + sorted(pre))
    cq = deque(c_atoms)
    newly = defaultdict(set)

    def add_c(a):
        if a not in c_atoms:
            c_atoms.add(a)
            cq.append(a)

    while q or cq:
        while q:
            i = q.popleft()
            if i in sel:
                continue
            sel.add(i)
            r = kb.rules[i]
            c, neg = atom(r.conclusion), is_neg(r.conclusion)
            pol[c].add(neg)
            if len(pol[c]) == 2 or (fact.get(c) == "TRUE" and neg) or (fact.get(c) == "FALSE" and not neg) or i in via_c or (kb.req[i] & c_atoms):
                add_c(c)
            if c not in known:
                known.add(c)
                for j in kb.users.get(c, ()):
                    if j not in sel and c in kb.req[j] and c not in naf.get(j, ()) and c not in newly[j]:
                        newly[j].add(c)
                        missing[j] -= 1
                        if missing[j] == 0:
                            q.append(j)
        while cq and not q:
            a = cq.popleft()
            for j in kb.users.get(a, ()):
                if a not in kb.req.get(j, ()):
                    continue                       # 예외에만 쓰이면 발화 값에 영향 없음
                if j in sel:
                    add_c(atom(kb.rules[j].conclusion))
                else:
                    via_c.add(j)
                    q.append(j)
    return sel
