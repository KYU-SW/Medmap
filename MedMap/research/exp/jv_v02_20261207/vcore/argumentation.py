"""구조적 논증(ASPIC+ 계열 단순화) · 추상 논증 틀(Dung) 수용 상태 계산 — JV v0.2 신규(수치 확률 불필요).

구조
- 전제(premise): 환자 사실. kind = OBSERVED(독립 확인된 환자 관측) | CITED(의료진 인용 — 기록 대조 결과를 가짐)
- 규칙(rule): 전제들 → 결론. strict(엄격: 정의상 성립) / defeasible(취소 가능: 의료 지식·지침 연결). 출처 필수.
  예외 조건(exceptions) = 이 규칙의 적용을 막는 사실(공격 = undercut).
- 논증(argument): 규칙 하나 + 그 전제를 받치는 하위 논증(전제 논증) — 결론·최상위 규칙·전제 집합.
공격 종류(지시 6절)
- UNDERMINE  : 전제 자체를 공격(인용 사실이 기록과 상충·미확인·대기). 관측 전제는 공격받지 않음(입력 장부가 이미 검증).
- UNDERCUT   : 추론 연결을 공격(규칙의 예외 조건·적용 범위 밖·그 단계에 충분하지 않음).
- REBUT      : 결론을 직접 공격(반대 결론 — 예: 지침 기각 조합 → ¬질환). 엄격 규칙 결론은 취소 가능 결론에게 반박당하지 않음.
수용 상태: grounded(근거) 확장 — 가장 회의적·유일. 검증용 brute_force_extensions(작은 틀) = 모든 완전(complete) 확장을 정의로 열거해 grounded = 최소 완전 확장과 비교.
근거 없는 수치 가중치·선호를 쓰지 않는다. 선호(preference)는 '엄격 > 취소 가능' 하나만(정의상).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rule:
    rid: str
    premises: tuple            # 결론 문자열(사실 또는 다른 규칙 결론) 목록
    conclusion: str
    strict: bool = False
    exceptions: tuple = ()     # 이 사실이 성립(수용)하면 이 규칙 적용 공격(undercut)
    source: str | None = None
    label: str | None = None


@dataclass
class Argument:
    aid: str
    conclusion: str
    rule: Rule | None          # None = 전제 논증
    subs: tuple = ()           # 하위 논증 aid
    premise_kind: str | None = None   # OBSERVED/CITED (전제 논증일 때)
    premise_ok: bool = True    # CITED 전제가 기록과 일치하는가
    premise_note: str | None = None
    strict_all: bool = True    # 모든 규칙이 엄격인가
    leaves: frozenset = field(default_factory=frozenset)   # 사용한 전제 aid


def neg(x: str) -> str:
    return x[1:] if x.startswith("~") else "~" + x


class AF:
    """논증 생성 · 공격 계산 · grounded 확장."""

    def __init__(self, premises: dict, rules: list, max_args: int = 4000):
        """premises: {사실: {'kind': OBSERVED|CITED, 'ok': bool, 'note': str}}. 같은 사실이 관측·인용 둘 다면 둘 다 넣음(키에 '@CITED' 접미사 금지 — 리스트 허용)."""
        self.rules = list(rules)
        self.args: dict[str, Argument] = {}
        self.by_concl: dict[str, list[str]] = {}
        n = 0
        for fact, metas in premises.items():
            for m in (metas if isinstance(metas, list) else [metas]):
                n += 1
                a = Argument(f"P{n}", fact, None, (), m.get("kind", "OBSERVED"), bool(m.get("ok", True)), m.get("note"), True, frozenset({f"P{n}"}))
                self._add(a)
        # 규칙 적용 고정점(같은 규칙·같은 하위 논증 조합은 1회)
        seen = set()
        changed = True
        k = 0
        while changed and len(self.args) < max_args:
            changed = False
            for r in self.rules:
                pools = [self.by_concl.get(p, []) for p in r.premises]
                if any(not p for p in pools):
                    continue
                for combo in itertools.product(*pools):
                    key = (r.rid, combo)
                    if key in seen:
                        continue
                    seen.add(key)
                    if r.conclusion in {self.args[z].conclusion for c in combo for z in self.subargs(c)}:
                        continue   # 순환 논증 금지(결론이 하위 논증 어디에든 이미 있으면 만들지 않음)
                    k += 1
                    subs = tuple(combo)
                    leaves = frozenset().union(*[self.args[c].leaves for c in subs]) if subs else frozenset()
                    a = Argument(f"A{k}", r.conclusion, r, subs, None, True, None, r.strict and all(self.args[c].strict_all for c in subs), leaves)
                    self._add(a)
                    changed = True
        self.truncated = len(self.args) >= max_args
        self.attacks = self._attacks()

    def _add(self, a):
        self.args[a.aid] = a
        self.by_concl.setdefault(a.conclusion, []).append(a.aid)

    def subargs(self, aid):
        out, st = set(), [aid]
        while st:
            x = st.pop()
            if x in out:
                continue
            out.add(x)
            st.extend(self.args[x].subs)
        return out

    def _attacks(self):
        """(공격자, 피공격자, 종류, 이유). 하위 논증을 공격하면 상위 논증도 공격(ASPIC+ 정의)."""
        A = self.args
        direct = []
        for x in A.values():
            # UNDERMINE: 인용 전제가 기록과 맞지 않음 → 그 인용 전제를 쓰는 논증 공격. 공격자 = '기록 대조' 가상 논증
            if x.rule is None and x.premise_kind == "CITED" and not x.premise_ok:
                direct.append(("RECORD_CHECK:" + x.aid, x.aid, "UNDERMINE", x.premise_note or "인용 사실이 기록으로 확인되지 않음"))
        for y in A.values():
            if y.rule is None:
                continue
            for e in y.rule.exceptions:
                for x in self.by_concl.get(e, []):
                    direct.append((x, y.aid, "UNDERCUT", f"규칙 {y.rule.rid} 예외 조건 '{e}' 성립"))
            # REBUT: 반대 결론(최상위 규칙이 취소 가능할 때만 반박당함)
            if not y.rule.strict:
                for x in self.by_concl.get(neg(y.conclusion), []):
                    # 선호(정의상 하나만): 엄격 논증은 취소 가능 논증에게 패하지 않음 → 공격 성립 = 공격자가 엄격이거나 피공격자가 엄격이 아님
                    if A[x].strict_all or not y.strict_all:
                        direct.append((x, y.aid, "REBUT", f"반대 결론 {A[x].conclusion}"))
        # 하위 논증 공격 전파
        full = set()
        for (s, t, kind, why) in direct:
            for z in A.values():
                if t in self.subargs(z.aid):
                    full.add((s, z.aid, kind if z.aid == t else kind + "_ON_SUB", why))
        return sorted(full)

    def attackers(self, aid):
        return [s for s, t, _k, _w in self.attacks if t == aid]

    def grounded(self):
        """특성 함수 F(S) = S 가 방어하는 논증 집합의 최소 고정점. 외부 공격자(RECORD_CHECK:*)는 항상 수용(공격받지 않음)."""
        ext_attackers = {s for s, _t, _k, _w in self.attacks if s.startswith("RECORD_CHECK:")}
        S = set(ext_attackers)
        while True:
            defeated = {t for s, t, _k, _w in self.attacks if s in S}
            new = set(ext_attackers)
            for a in self.args:
                atk = self.attackers(a)
                if all(b in defeated for b in atk):
                    new.add(a)
            if new == S:
                break
            S = new
        IN = {a for a in S if a in self.args}
        OUT = {t for s, t, _k, _w in self.attacks if s in S and t in self.args}
        UNDEC = set(self.args) - IN - OUT
        return IN, OUT, UNDEC

    def status_of(self, concl):
        """결론 수용 상태: ACCEPTED(어떤 논증이 IN) · REJECTED(모든 논증 OUT) · UNDECIDED · NO_ARGUMENT."""
        IN, OUT, _U = self.grounded()
        ids = self.by_concl.get(concl, [])
        if not ids:
            return "NO_ARGUMENT"
        if any(a in IN for a in ids):
            return "ACCEPTED"
        if all(a in OUT for a in ids):
            return "REJECTED"
        return "UNDECIDED"

    def explain(self, concl):
        IN, OUT, U = self.grounded()
        rows = []
        for aid in self.by_concl.get(concl, []):
            a = self.args[aid]
            rows.append({"argument": aid, "label": "IN" if aid in IN else ("OUT" if aid in OUT else "UNDEC"),
                         "rule": a.rule.rid if a.rule else None, "rule_source": a.rule.source if a.rule else None,
                         "premises": sorted({self.args[p].conclusion + ("(인용)" if self.args[p].premise_kind == "CITED" else "") for p in a.leaves}),
                         "attacked_by": [{"by": s, "kind": k, "why": w} for s, t, k, w in self.attacks if t == aid]})
        return rows


def brute_force_extensions(af: AF, max_n: int = 11):
    """검증기(독립 계산): 모든 부분집합 중 충돌 없음·자기 방어·완전성 조건을 정의대로 검사해 완전 확장 목록. grounded = 포함 관계 최소 완전 확장."""
    ids = sorted(af.args)
    if len(ids) > max_n:
        return None
    ext = {s for s, _t, _k, _w in af.attacks if s.startswith("RECORD_CHECK:")}
    att = {(s, t) for s, t, _k, _w in af.attacks}
    attackers = {a: {s for s, t in att if t == a} for a in ids}
    out = []
    for r in range(len(ids) + 1):
        for combo in itertools.combinations(ids, r):
            S = set(combo) | ext
            if any((x, y) in att for x in S for y in S):
                continue

            def defends(a, S=S):
                return all(any((d, b) in att for d in S) for b in attackers[a])
            if not all(defends(a) for a in combo):
                continue
            if any(defends(a) for a in ids if a not in S):   # 완전성: 방어되는 논증은 모두 포함
                continue
            out.append(frozenset(combo))
    return out


def grounded_by_brute(af: AF):
    exts = brute_force_extensions(af)
    if exts is None:
        return None
    m = [e for e in exts if not any(o < e for o in exts)]
    return set(m[0]) if len(m) == 1 else None
