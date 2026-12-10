"""진단 조건 논리 평가 · 최소 결손 집합 탐색(v0.2 신규 계산층).

입력: BASE-10B 기준 정의(YAML, 읽기 전용) + 조건(리터럴)별 상태(BASE-10B 실행 결과 + 근거 장부의 상충·대기 정보).
BASE-10B 를 대체하지 않는다 — BASE-10B 가 내는 경로별 상태와 이 계층의 3값 평가를 대조(consistency)해 차이를 기록한다.

논리식: LEAF · AND · OR · NOT · ATLEAST(k, …)  (YAML: criteria = 경로 OR, all_of = AND, kind ANY = OR, COUNT_DISTINCT = ATLEAST, '-' 접두 = NOT)
조건 상태: T(충족) · F(불충족) · U(미확인) · C(기록 상충 — 3값 평가에선 U, 단 '재확인' 대상으로 표시)
평가: Kleene 3값(+ 같은 검사·관찰 값에 걸린 수치 조건끼리 함의·모순 반영).

충족 가능 경로(sat) = 미확인 조건에 어떤 값을 주면 기준이 '충족'으로 확정되는 최소 부분 배정들
불충족 가능 경로(unsat) = '불충족'으로 확정되는 최소 부분 배정들
  - 생성: 구문 재귀(AND=곱, OR=합, NOT=교환, ATLEAST=k-조합) → 모순 배정 제거(같은 조건 T/F · 같은 값의 수치 범위 모순) → 각 배정을 3값 평가로 충분성 확인 후 원소 하나씩 빼 보며 최소화 → 포함 관계 상위집합 제거
  - '포함 관계상 최소'(inclusion-minimal) 와 '개수상 최소'(min-cardinality) 를 따로 출력
판정 결정 분석: 미확인 조건 x 마다 x=T / x=F / x=모름 을 가정해 같은 평가기로 상태와 남은 경로를 다시 계산(응답에 따라 남는 확인이 다름).
완전 탐색 검증기: 미확인 조건 ≤ 10 이면 모든 부분 배정(3^n)을 의미론적으로 평가(모든 일관된 완성이 충족 ⇔ 충분)해 최소 충분 집합을 구하고 알고리즘 결과와 비교.
"""
from __future__ import annotations

import ast
import copy
import itertools
import os
from functools import lru_cache
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2]
B10 = EXP / "base10b_general"
# 85회차: 질환 지식 묶음 = 이 작업 공간 사본(knowledge/diseases, BASE-10B 원본에서 복사 후 직접 수정 — 원본 무수정). 사본이 없으면 원본.
PACK_DIR = (Path(__file__).resolve().parents[1] / "knowledge" / "diseases")
if not PACK_DIR.exists():
    PACK_DIR = B10 / "knowledge" / "diseases"
OPS = ("<", "<=", ">", ">=", "range_incl")
NUM_OPS = OPS + ("==", "!=", "range_excl")   # 85회차(4-6): 가상 응답·경계 분할이 지원하는 전체 연산(같음·같지 않음·범위 제외 포함)


def num_cmp(v, op, x) -> bool:
    """85회차 공통 수치 조건(진단 기준 평가기 finding_interp_b09._cmp 와 같은 의미 + 확장 연산). 모든 모듈이 이 함수를 쓴다."""
    if op == ">=":
        return v >= x
    if op == ">":
        return v > x
    if op == "<":
        return v < x
    if op == "<=":
        return v <= x
    if op == "==":
        return v == x
    if op == "!=":
        return v != x
    if op == "range_incl":
        return x[0] <= v <= x[1]
    if op == "range_excl":
        return not (x[0] <= v <= x[1])
    raise ValueError(f"알 수 없는 수치 연산: {op}")


def num_partition(conds, valid=None):
    """85회차(4-6): 수치 조건 목록[(op, x)] → 결과 구간 분할의 대표값 목록.
    경계값 자체(점)와 경계 사이 열린 구간(중점)·양 끝 구간을 모두 포함한다. valid=(lo, hi) 가 있으면 그 범위 밖 값은 만들지 않는다(불가능한 검사값 생성 금지).
    반환: [{"value": v, "region": "POINT"|"OPEN", "lo": a, "hi": b}] — 각 구간 안에서 모든 조건의 참·거짓은 일정하다(경계가 모든 임계값을 포함하므로)."""
    th = sorted({float(y) for op, x in conds for y in (x if isinstance(x, (list, tuple)) else [x])})
    lo_v, hi_v = (valid or (None, None))
    if not th:
        return []
    out = []

    def ok(v):
        return (lo_v is None or v >= lo_v) and (hi_v is None or v <= hi_v)
    step = max(1.0, abs(th[0]) * 0.1)
    below = th[0] - step
    if lo_v is not None and below < lo_v:
        below = (lo_v + th[0]) / 2 if lo_v < th[0] else None
    if below is not None and ok(below):
        out.append({"value": round(below, 6), "region": "OPEN", "lo": None, "hi": th[0]})
    for i, t in enumerate(th):
        if ok(t):
            out.append({"value": t, "region": "POINT", "lo": t, "hi": t})
        if i + 1 < len(th):
            m = (t + th[i + 1]) / 2
            if ok(m):
                out.append({"value": round(m, 6), "region": "OPEN", "lo": t, "hi": th[i + 1]})
    stepu = max(1.0, abs(th[-1]) * 0.1)
    above = th[-1] + stepu
    if hi_v is not None and above > hi_v:
        above = (hi_v + th[-1]) / 2 if hi_v > th[-1] else None
    if above is not None and ok(above):
        out.append({"value": round(above, 6), "region": "OPEN", "lo": th[-1], "hi": None})
    return out


def num_region_of(value, conds):
    """실제 값 → 같은 결과 구간의 조건 참·거짓 벡터(대표값 중점 분류 대신 실제 조건식에 적용)."""
    return tuple(num_cmp(value, op, x) for op, x in conds)


# ---------------- 기준 정의 읽기 ----------------
@lru_cache(maxsize=None)
def packs():
    out = {}
    for p in sorted(PACK_DIR.glob("*.yaml")):
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        d["_file"] = p.name
        for lab in d.get("labels") or []:
            out[str(lab).strip().lower()] = d
        out[d["disease"]] = d
    return out


def pack_by_label(label):
    return packs().get(str(label).strip().lower())


@lru_cache(maxsize=1)
def lab_short_to_loinc():
    """서비스 코드의 LAB_CODES(검사 약어 → LOINC) 를 소스에서 읽기만(ast). BASE-08 기본 + BASE-09 추가."""
    out = {}
    for f in (EXP / "base08_cdss" / "service_b08.py", B10 / "service_b09.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "LAB_CODES" for t in node.targets) and isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values):
                    if k is not None and isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                        out[k.value] = v.value.replace("LOINC:", "")
    return out


@lru_cache(maxsize=1)
def concept_to_loinc():
    out = {}
    for f in (B10 / "knowledge" / "lab_catalog_b09_add.yaml", EXP / "base05_dx_review" / "knowledge" / "lab_catalog_b05.yaml"):
        if f.exists():
            d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            for c, v in (d.get("concepts") or {}).items():
                out.setdefault(c, set()).update((v.get("loinc") or {}).keys())
    return out


def concept_of_short(short):
    lo = lab_short_to_loinc().get(short)
    return {c for c, ls in concept_to_loinc().items() if lo and lo in ls}


# ---------------- 논리식 ----------------
def build_tree(pack, which="criteria"):
    """which = criteria | refuting. 반환 (root, leaves{name: meta})."""
    F = pack.get("findings") or {}
    leaves = {}

    def lit(l, depth=0):
        if depth > 6:
            raise ValueError(f"논리식 깊이 초과(순환?): {l}")
        if l.startswith("-"):
            return ("NOT", lit(l[1:], depth + 1))
        f = F.get(l)
        if f and f.get("kind") == "ANY":
            return ("OR", [lit(x, depth + 1) for x in f["of"]])
        if f and f.get("kind") == "COUNT_DISTINCT":
            return ("ATLEAST", int(f["min"]), [lit(x, depth + 1) for x in f["of"]])
        meta = {"name": l, "kind": (f or {}).get("kind") or ("STATE" if l.startswith("state:") else "CODE"), "label": (f or {}).get("label_ko") or l,
                "code": (f or {}).get("code") or (l if not f else None), "concept": (f or {}).get("concept"), "op": (f or {}).get("op"),
                "value": (f or {}).get("value"), "unit": (f or {}).get("unit"), "source": (f or {}).get("source"),
                "window_hours": (f or {}).get("window_hours"), "match": (f or {}).get("match")}
        leaves[l] = meta
        return ("LEAF", l)
    paths = []
    for c in pack.get(which) or []:
        paths.append(("AND", [lit(x) for x in c["all_of"]]))
    return ("OR", paths), leaves


def leaf_names(node):
    t = node[0]
    if t == "LEAF":
        return {node[1]}
    if t == "NOT":
        return leaf_names(node[1])
    kids = node[2] if t == "ATLEAST" else node[1]
    return set().union(*[leaf_names(k) for k in kids]) if kids else set()


# ---------------- 수치 일관성 ----------------
def _interval(op, v, truth):
    """조건(op, v)의 참/거짓 → 값 범위 [(lo, lo_incl, hi, hi_incl)] 목록(합집합)."""
    inf = float("inf")
    if op == "range_incl":
        a, b = v
        return [(a, True, b, True)] if truth else [(-inf, False, a, False), (b, False, inf, False)]
    table = {"<": (-inf, False, v, False), "<=": (-inf, False, v, True), ">": (v, False, inf, False), ">=": (v, True, inf, False)}
    neg = {"<": ">=", "<=": ">", ">": "<=", ">=": "<"}
    return [table[op]] if truth else [table[neg[op]]]


def _intersect(a, b):
    lo, loi = (a[0], a[1]) if (a[0] > b[0] or (a[0] == b[0] and not a[1])) else (b[0], b[1])
    hi, hii = (a[2], a[3]) if (a[2] < b[2] or (a[2] == b[2] and not a[3])) else (b[2], b[3])
    if lo < hi or (lo == hi and loi and hii):
        return (lo, loi, hi, hii)
    return None


def numeric_feasible(constraints):
    """[(op, v, truth)] → 함께 만족하는 값이 있는가."""
    cur = [(-float("inf"), False, float("inf"), False)]
    for op, v, t in constraints:
        nxt = []
        for x in cur:
            for y in _interval(op, v, t):
                z = _intersect(x, y)
                if z:
                    nxt.append(z)
        cur = nxt
        if not cur:
            return False
    return True


_LOGIC_CACHE = {}   # 87회차: (논리식·상태·조건 메타·백엔드) → 결과
import pickle as _pickle


def _dcopy(x):
    """깊은 복사(원시값·dict·list·tuple 구조) — pickle 왕복이 copy.deepcopy 보다 빠름. 결과 구조·값 동일."""
    return _pickle.loads(_pickle.dumps(x, protocol=_pickle.HIGHEST_PROTOCOL))


class Logic:
    """한 기준 논리식 + 조건 메타 + 현재 상태로 평가·경로 계산."""

    def __init__(self, root, leaves, status, known_values=None):
        self.root, self.leaves = root, leaves
        self.status = dict(status)            # name → T/F/U/C
        self.known_values = known_values or {}   # 수치 관측 키 → 값(알려진 값이 있으면 수치 조건은 그 값으로 이미 T/F)
        self.truncated, self.semantic_exact = False, True
        self.groups = {}                       # 수치 키 → [leaf]
        in_formula = leaf_names(root)
        for n, m in leaves.items():
            if n not in in_formula:   # 논리식 밖 조건은 수치 대체 경로·일관성에 쓰지 않음
                continue
            k = self.num_key(m)
            if k:
                self.groups.setdefault(k, []).append(n)

    @staticmethod
    def num_key(m):
        if m.get("op") in OPS and m.get("value") is not None:
            if m["kind"] in ("LAB_THRESHOLD",) and m.get("concept"):
                return ("LAB", m["concept"])
            if m["kind"] == "OBS_THRESHOLD" and m.get("code"):
                return ("OBS", m["code"])
        return None

    def unknowns(self):
        u = self.__dict__.get("_unk")   # 87회차: 상태는 생성 후 바뀌지 않음 — 같은 객체에서 반복 계산 안 함(결과 동일)
        if u is None:
            if "_names" not in self.__dict__:
                self._names = leaf_names(self.root)
            u = sorted(n for n in self._names if self.status.get(n, "U") in ("U", "C"))
            self._unk = u
        return list(u)

    # 배정 일관성(같은 조건 T/F 동시 · 같은 수치 값 범위 모순)
    def consistent(self, assign):
        full = {n: v for n, v in self.status.items() if v in ("T", "F")}
        for n, v in assign.items():
            if full.get(n, v) != v:
                return False
            full[n] = v
        for _k, names in self.groups.items():
            cons = [(self.leaves[n]["op"], self.leaves[n]["value"], full[n] == "T") for n in names if n in full]
            if len(cons) > 1 and not numeric_feasible(cons):
                return False
        return True

    def _leafval(self, n, assign):
        v = assign.get(n) or (self.status.get(n) if self.status.get(n) in ("T", "F") else None)
        if v:
            return v
        m = self.leaves.get(n, {})
        k = self.num_key(m)
        if k:   # 같은 값에 걸린 다른 수치 조건이 이 조건의 참·거짓을 함의하는가
            cons = [(self.leaves[x]["op"], self.leaves[x]["value"], (assign.get(x) or self.status.get(x)) == "T")
                    for x in self.groups[k] if x != n and (assign.get(x) or self.status.get(x)) in ("T", "F")]
            if cons:
                can_t = numeric_feasible(cons + [(m["op"], m["value"], True)])
                can_f = numeric_feasible(cons + [(m["op"], m["value"], False)])
                if can_t and not can_f:
                    return "T"
                if can_f and not can_t:
                    return "F"
        return "U"

    def eval(self, node=None, assign=None):
        node = self.root if node is None else node
        assign = assign or {}
        t = node[0]
        if t == "LEAF":
            return self._leafval(node[1], assign)
        if t == "NOT":
            v = self.eval(node[1], assign)
            return {"T": "F", "F": "T"}.get(v, "U")
        if t == "AND":
            vs = [self.eval(k, assign) for k in node[1]]
            return "F" if "F" in vs else ("T" if all(v == "T" for v in vs) else "U")
        if t == "OR":
            vs = [self.eval(k, assign) for k in node[1]]
            return "T" if "T" in vs else ("F" if vs and all(v == "F" for v in vs) else "U")
        if t == "ATLEAST":
            k, vs = node[1], [self.eval(c, assign) for c in node[2]]
            nt, nu = vs.count("T"), vs.count("U")
            return "T" if nt >= k else ("F" if nt + nu < k else "U")
        raise ValueError(t)

    # 구문 재귀 경로 생성
    def _merge(self, A, B):
        out = []
        for a in A:
            for b in B:
                m = dict(a)
                ok = True
                for n, v in b.items():
                    if m.get(n, v) != v:
                        ok = False
                        break
                    m[n] = v
                if ok and self.consistent(m):
                    out.append(m)
        return self._dedup(out)

    def _dedup(self, sets):
        """중간 단계: 중복·모순만 제거(상위집합은 최소화 뒤에만 제거 — 함의로 줄어들 집합을 미리 지우지 않음). 상한 초과 시 상위집합 제거 + 불완전 표시."""
        uniq = {}
        for x in sets:
            uniq[frozenset(x.items())] = x
        out = list(uniq.values())
        if len(out) > self.CAP:
            self.truncated = True
            out = self._minimal(out)
        return out

    @staticmethod
    def _minimal(sets):
        uniq = {}
        for s in sets:
            uniq[frozenset(s.items())] = s
        keys = sorted(uniq, key=len)
        keep = []
        for k in keys:
            if not any(p <= k for p in keep):
                keep.append(k)
        return [dict(k) for k in keep]

    def _paths(self, node, want):
        """want = 'T' 또는 'F' 로 확정시키는 부분 배정 목록(미최소화 가능)."""
        t = node[0]
        if t == "LEAF":
            v = self._leafval(node[1], {})
            if v == want:
                return [{}]
            if v in ("T", "F"):
                return []
            out = [{node[1]: want}] if self.consistent({node[1]: want}) else []
            m = self.leaves.get(node[1], {})
            k = self.num_key(m)
            if k:   # 같은 값의 다른 수치 조건이 이 조건을 함의하는 대체 경로(예: G≥120 → G≥100)
                for y in self.groups[k]:
                    if y == node[1] or self.status.get(y) in ("T", "F"):
                        continue
                    for yv in ("T", "F"):
                        if self.consistent({y: yv}) and self._leafval(node[1], {y: yv}) == want:
                            out.append({y: yv})
            return out
        if t == "NOT":
            return self._paths(node[1], "F" if want == "T" else "T")
        if t in ("AND", "OR"):
            kids = node[1]
            if not kids:
                return [{}] if (t == "AND") == (want == "T") else []
            conj = (t == "AND") == (want == "T")
            if conj:
                acc = [{}]
                for k in kids:
                    acc = self._merge(acc, self._paths(k, want))
                    if not acc:
                        return []
                return acc
            return self._dedup([p for k in kids for p in self._paths(k, want)])
        if t == "ATLEAST":
            k, kids = node[1], node[2]
            need = k if want == "T" else len(kids) - k + 1
            if need <= 0:
                return [{}]
            if need > len(kids):
                return []
            out = []
            sub = [self._paths(c, want) for c in kids]
            for combo in itertools.combinations(range(len(kids)), need):
                acc = [{}]
                for i in combo:
                    acc = self._merge(acc, sub[i])
                    if not acc:
                        break
                out.extend(acc)
            return self._dedup(out)
        raise ValueError(t)

    CAP = 20000
    SEM_MAX = 14

    def sufficient(self, p, want):
        backend = os.environ.get("MEDMAP_SUFFICIENT_BACKEND", "reference")
        if backend == "vector":   # 87회차: 넘파이 진리표(정확 동치 — tests/test_sufficient87.py 가 reference 와 대조)
            from .sufficient87 import sufficient as _s87
            return _s87(self, p, want)
        if backend == "worldmask":
            from .sufficient86 import sufficient
            return sufficient(self, p, want, reference=self._sufficient_reference)
        if backend != "reference":
            raise ValueError("Unsupported sufficiency backend")
        return self._sufficient_reference(p, want)

    def _sufficient_reference(self, p, want):
        """의미론적 충분성: p 의 모든 일관된 완성(남은 미확인 조건 전부에 T/F)에서 평가 = want. 미확인이 SEM_MAX 초과면 3값 평가로 대체(semantic_exact=False)."""
        rest = [n for n in self.unknowns() if n not in p]
        if len(rest) > self.SEM_MAX:
            self.semantic_exact = False
            return self.eval(assign=p) == want
        any_c = False
        for vals in itertools.product("TF", repeat=len(rest)):
            a = {**p, **dict(zip(rest, vals))}
            if not self.consistent(a):
                continue
            any_c = True
            if self.eval(assign=a) != want:
                return False
        return any_c

    def _shrink(self, s, want):
        s = dict(s)
        for n in sorted(list(s)):
            t = {x: v for x, v in s.items() if x != n}
            if self.sufficient(t, want):
                s = t
        return s

    def _covers(self, x, vx, y, vy):
        """조건 x=vx 와 y=vy 가 '모든 경우를 덮는가'(둘 다 거짓인 값이 없음) — 같은 조건이면 vx≠vy, 같은 수치 값이면 두 부정의 교집합이 빈 집합."""
        if x == y:
            return vx != vy
        mx, my = self.leaves.get(x, {}), self.leaves.get(y, {})
        kx, ky = self.num_key(mx), self.num_key(my)
        if kx and kx == ky:
            return not numeric_feasible([(mx["op"], mx["value"], vx != "T"), (my["op"], my["value"], vy != "T")])
        return False

    def _consensus(self, sets, want, cap=400):
        """Quine 합의 닫힘: 보완 쌍(x∈P, y∈Q 가 모든 경우를 덮음)에서 (P−x)∪(Q−y) 를 만들어 충분성 확인·최소화 후 추가, 고정점까지(상한 cap 회)."""
        cur = self._minimal(sets)
        seen = {frozenset(p.items()) for p in cur}
        for _ in range(cap):
            new = []
            for i in range(len(cur)):
                for j in range(i + 1, len(cur)):
                    P, Q = cur[i], cur[j]
                    for x, vx in P.items():
                        for y, vy in Q.items():
                            if not self._covers(x, vx, y, vy):
                                continue
                            R = {k: v for k, v in P.items() if k != x}
                            ok = True
                            for k, v in Q.items():
                                if k == y:
                                    continue
                                if R.get(k, v) != v:
                                    ok = False
                                    break
                                R[k] = v
                            if not ok or not self.consistent(R) or frozenset(R.items()) in seen:
                                continue
                            seen.add(frozenset(R.items()))
                            if self.sufficient(R, want):
                                new.append(self._shrink(R, want))
            if not new:
                return cur
            merged = self._minimal(cur + new)
            if {frozenset(p.items()) for p in merged} == {frozenset(p.items()) for p in cur}:
                return cur
            cur = merged
        self.truncated = True
        return cur

    def paths(self, want):
        raw = self._paths(self.root, want)
        ok = [p for p in raw if self.sufficient(p, want)]
        base = self._minimal([self._shrink(p, want) for p in ok])
        return self._consensus(base, want) if self.semantic_exact else base, len(raw) - len(ok)

    def _ckey(self):
        k = self.__dict__.get("_ck")
        if k is None:
            # 입력 순서까지 같을 때만 재사용(결과 안 나열 순서가 입력 순서를 따르므로 — 87회차 대조에서 순서 차이 발견 후 수정)
            k = (repr(self.root), tuple(self.status.items()), tuple(self.known_values.items()),
                 repr([(n, tuple((a, repr(b)) for a, b in m.items() if a != "source")) for n, m in self.leaves.items()]),
                 os.environ.get("MEDMAP_SUFFICIENT_BACKEND", "reference"), self.CAP, self.SEM_MAX)
            self._ck = k
        return k

    def resolved(self):
        """87회차: 같은 논리식·같은 상태의 결과 재사용(MEDMAP_LOGIC_CACHE=1). 결과·플래그는 계산 결과 그대로(깊은 복사)."""
        if os.environ.get("MEDMAP_LOGIC_CACHE") != "1":
            return self._resolved_impl()
        k = ("R",) + self._ckey()
        hit = _LOGIC_CACHE.get(k)
        if hit is None:
            out = self._resolved_impl()
            hit = (_dcopy(out), self.truncated, self.semantic_exact)
            _LOGIC_CACHE[k] = hit
        self.truncated, self.semantic_exact = hit[1], hit[2]
        return _dcopy(hit[0])

    def _resolved_impl(self):
        """3값 평가 + 의미론 보정: 충족 경로가 하나도 없으면 불충족 확정, 불충족 경로가 없으면 충족 확정(수치 모순 등으로 3값 평가가 미확인으로 남는 경우)."""
        state = self.eval()
        if state == "U" and self.sufficient({}, "T"):
            state = "T"
        elif state == "U" and self.sufficient({}, "F"):
            state = "F"
        sat, sat_drop = self.paths("T")
        unsat, unsat_drop = self.paths("F")
        note = None
        if state == "U" and not sat:
            state, unsat, note = "F", [{}], "충족 가능한 일관된 배정 없음 → 불충족 확정(의미론 보정)"
        elif state == "U" and not unsat:
            state, sat, note = "T", [{}], "불충족 가능한 일관된 배정 없음 → 충족 확정(의미론 보정)"
        return state, sat, unsat, sat_drop + unsat_drop, note

    def analyze(self):
        if os.environ.get("MEDMAP_LOGIC_CACHE") != "1":
            return self._analyze_impl()
        k = ("A",) + self._ckey()
        hit = _LOGIC_CACHE.get(k)
        if hit is None:
            out = self._analyze_impl()
            hit = (_dcopy(out), self.truncated, self.semantic_exact)
            _LOGIC_CACHE[k] = hit
        self.truncated, self.semantic_exact = hit[1], hit[2]
        return _dcopy(hit[0])

    def _analyze_impl(self):
        state, sat, unsat, drop, note = self.resolved()
        res = {"state": {"T": "MET", "F": "NOT_MET", "U": "UNDETERMINED"}[state], "state_note": note, "sat_paths": sat, "unsat_paths": unsat,
               "sat_min_cardinality": [p for p in sat if sat and len(p) == min(len(x) for x in sat)],
               "unsat_min_cardinality": [p for p in unsat if unsat and len(p) == min(len(x) for x in unsat)],
               "dropped_not_sufficient": drop, "unknown_leaves": self.unknowns(),
               "conflict_leaves": sorted(n for n in leaf_names(self.root) if self.status.get(n) == "C"),
               "complete": not self.truncated, "semantic_exact": self.semantic_exact}
        outcomes = {}
        if state == "U":
            for x in res["unknown_leaves"]:
                o = {}
                for v in ("T", "F"):
                    if not self.consistent({x: v}):
                        o[v] = {"state": "INCONSISTENT"}
                        continue
                    sub = Logic(self.root, self.leaves, {**self.status, x: v})
                    st, s2, u2, _d, _n = sub.resolved()
                    o[v] = {"state": {"T": "MET", "F": "NOT_MET", "U": "UNDETERMINED"}[st], "remaining_sat": s2, "remaining_unsat": u2}
                o["decides_alone"] = all(o[v].get("state") in ("MET", "NOT_MET") for v in ("T", "F"))
                o["in_min_sat"] = any(x in p for p in res["sat_min_cardinality"])
                outcomes[x] = o
        res["outcomes"] = outcomes
        return res


# ---------------- 완전 탐색 검증기 ----------------
def brute_force(lg, want, max_unknown=10):
    """의미론적 정답: 부분 배정 P 가 충분 ⇔ P 의 모든 일관된 완성에서 평가가 want. 최소 충분 집합 반환(미확인 > max_unknown 이면 None)."""
    U = lg.unknowns()
    if len(U) > max_unknown:
        return None
    totals = []
    for vals in itertools.product("TF", repeat=len(U)):
        a = dict(zip(U, vals))
        if lg.consistent(a):
            totals.append((a, lg.eval(assign=a)))
    suff = []
    for vals in itertools.product("TF-", repeat=len(U)):
        p = {n: v for n, v in zip(U, vals) if v != "-"}
        if not lg.consistent(p):
            continue
        comps = [r for a, r in totals if all(a[n] == v for n, v in p.items())]
        if comps and all(r == want for r in comps):
            suff.append(p)
    return Logic._minimal(suff)


def same_sets(a, b):
    return {frozenset(x.items()) for x in a} == {frozenset(x.items()) for x in b}
