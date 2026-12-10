"""89회차 4번: 판단 지식 자동 검증기(질환 지식 YAML 전부, 정확 계산 — 조건 배정 전수).

기여 대상(연구 규칙 §2): 1번 판단 검증 — 검증 근거(지식) 자체의 결함을 실행 전에 찾는다.
검사(모두 '지식 작성자 검토 대상' 보고 — 자동 수정하지 않음):
  V1 충족 불가 경로      진단 기준·기각·중증도 경로 하나가 어떤 조건 배정으로도 참이 될 수 없음(수치 범위 모순·같은 검사 범주 배타·부정 충돌)
  V2 진단·기각 동시 충족  진단 기준 경로와 기각 경로가 함께 참이 되는 조건 배정이 존재(예시 배정 포함) — 지침 문장끼리 겹치는 상태
  V3 입력 출처 없음      조건이 어떤 입력으로도 만들어지지 않음(판단 엔진 관찰 코드·발화 해석기·파생 규칙·검사 개념 어디에도 없음) → 그 경로는 실제로 발동 불가
  V4 발동 불가 안전 규칙   중증도·안전 규칙이 V1 또는 V3 로 발동할 수 없음
  V5 정의 안 된 조건 이름  경로가 쓰는 이름이 조건 정의(findings)에도 코드 형식(MM:/OBS:/FIND:/state:)에도 맞지 않음
배정 일관성: 같은 검사 수치 조건끼리 값 범위(vcore.mds.numeric_feasible) · 같은 범주 관찰은 결과 하나(값 집합 = 모든 지식에 나온 범주 ∪ 그 밖).
입력: jv87 판단 지식(knowledge/diseases, 읽기 전용) · 엔진 관찰 목록 스냅샷 · lexicon87.FINDINGS · derived_documentation.yaml.
"""
from __future__ import annotations

import argparse
import itertools
import json
import runpy
import sys
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
JV87 = HERE.parent / "jv87_20261209"
sys.path.insert(0, str(JV87))
from vcore import mds  # noqa: E402

MAX_LEAVES = 18
CODE_PREFIX = ("MM:", "OBS:", "FIND:", "state:")
# BASE-09/10B 등록 규칙(registry_b09.EXISTING_LITERAL_PATTERNS)이 '기존 해석 계층이 만드는 이름'으로 허용하는 형식
import re  # noqa: E402
LAB_REF_RX = re.compile(r"^([a-z0-9_]+)_(above|below)_lab_ref$")
ROME_RX = re.compile(r"^rome_[a-z0-9_]+$")


# ---------------- 조건 배정 일관성 ----------------
class Space:
    """한 논리식의 조건들 + 범주 값 집합 → 일관된 배정 전수."""

    def __init__(self, leaves: dict, cat_universe: dict, exclusive=()):
        self.leaves = leaves
        self.exclusive = [[n for n, m in leaves.items() if m["kind"] == "CODE" and (m.get("code") or n) in g] for g in exclusive]
        self.cat = defaultdict(list)    # code → [leaf]
        self.num = defaultdict(list)    # num key → [leaf]
        for n, m in leaves.items():
            if m["kind"] == "OBS_CATEGORY" and m.get("code") and m.get("match"):
                self.cat[m["code"]].append(n)
            k = mds.Logic.num_key(m)
            if k:
                self.num[k].append(n)
        self.cat_universe = cat_universe

    def consistent(self, assign: dict) -> bool:
        for g in self.exclusive:
            if sum(1 for n in g if assign.get(n) == "T") > 1:
                return False
        for _k, names in self.num.items():
            cons = [(self.leaves[n]["op"], self.leaves[n]["value"], assign[n] == "T") for n in names if n in assign]
            if len(cons) > 1 and not mds.numeric_feasible(cons):
                return False
        for code, names in self.cat.items():
            fixed = [(set(self.leaves[n]["match"]), assign[n] == "T") for n in names if n in assign]
            if len(fixed) < 2 and not any(t for _, t in fixed):
                continue
            vals = self.cat_universe.get(code, set()) | {"__OTHER__"}
            if not any(all((v in mt) == t for mt, t in fixed) for v in vals):
                return False
        return True


def ev(node, a):
    t = node[0]
    if t == "LEAF":
        return a[node[1]] == "T"
    if t == "NOT":
        return not ev(node[1], a)
    if t == "AND":
        return all(ev(k, a) for k in node[1])
    if t == "OR":
        return any(ev(k, a) for k in node[1])
    if t == "ATLEAST":
        return sum(ev(k, a) for k in node[2]) >= node[1]
    raise ValueError(t)


def satisfying(root, leaves, cat_universe, limit=1, exclusive=()):
    """root 를 참으로 만드는 일관된 배정(최대 limit 개). 조건 수 초과면 None(판정 불가)."""
    names = sorted(mds.leaf_names(root))
    if len(names) > MAX_LEAVES:
        return None
    sp = Space({n: leaves[n] for n in names}, cat_universe, exclusive)
    out = []
    # T 개수 적은 배정부터(예시가 짧게)
    for k in range(len(names) + 1):
        for ts in itertools.combinations(names, k):
            a = {n: ("T" if n in ts else "F") for n in names}
            if ev(root, a) and sp.consistent(a):
                out.append(a)
                if len(out) >= limit:
                    return out
    return out


# ---------------- 입력 출처 ----------------
def producers(support_path: Path, lexicon_path: Path, derived_path: Path):
    sup = json.loads(support_path.read_text(encoding="utf-8"))
    eng = {o["code"] for d in sup["observations_by_disease"].values() for o in d["observations"]}
    labs = set(sup.get("lab_tests") or [])
    interp = set(runpy.run_path(str(lexicon_path))["FINDINGS"])
    der = yaml.safe_load(derived_path.read_text(encoding="utf-8"))
    derived = {r["derive"] for r in der.get("rules") or [] if r.get("derive")}
    return {"engine": eng, "interp": interp, "derived": derived, "labs": labs}


def leaf_source(m, prod, lab_concepts, states):
    k = m["kind"]
    lr = LAB_REF_RX.match(m["name"])
    if k == "CODE" and lr:   # base04 검사실 참고범위 해석: <개념>_below_lab_ref (개념이 검사 목록에 있을 때)
        return "lab_ref(base04)" if lr.group(1).upper() in lab_concepts else None
    if k == "CODE" and m["name"] in prod["derived"]:   # 파생 규칙(derived_documentation.yaml)이 만드는 이름
        return "derived"
    if k == "CODE" and ROME_RX.match(m["name"]):
        # 89회차 2차 확인: 등록 규칙(registry_b09)은 이름을 허용하지만, 서비스 경로(BASE-10B·통합 서버 엔진) 코드 어디에도 생성하는 곳이 없음
        # (exp_do04 계열 실험 코드에만 존재) → 출처 없음으로 판정
        return None
    if k == "STATE":
        return "state" if m["name"].split(":", 1)[1].rsplit("_CRITERIA_MET", 1)[0] in states else None
    if k in ("LAB_THRESHOLD", "LAB_REF", "LAB_REF_ANY", "SERIAL_CHANGE_ASSERTED"):
        c = m.get("concept")
        if c is None:
            return "lab(concept 없음 — 조건 정의 확인)"
        cs = c if isinstance(c, list) else str(c).split("|")
        return "lab" if any(x in lab_concepts for x in cs) else None
    code = m.get("code") or m["name"]
    for src in ("engine", "interp", "derived"):
        if code in prod[src]:
            return src
    return None


# ---------------- 검증 ----------------
def verify(packs: list[dict], prod: dict, lab_concepts: set, exclusive=()) -> dict:
    cat_universe = defaultdict(set)
    for p in packs:
        for f in (p.get("findings") or {}).values():
            if f.get("kind") == "OBS_CATEGORY" and f.get("code"):
                cat_universe[f["code"]] |= set(f.get("match") or [])
    states = {p["disease"] for p in packs}
    issues, stats = [], defaultdict(int)

    def tree_of(p, paths):
        q = dict(p)
        q["criteria"] = paths
        return mds.build_tree(q, "criteria")

    for p in packs:
        dz = p["disease"]
        F = p.get("findings") or {}
        groups = {w: (p.get(w) or []) for w in ("criteria", "refuting", "severity")}
        # V5
        for w, paths in groups.items():
            for c in paths:
                for lit in c["all_of"]:
                    nm = lit.lstrip("-")
                    if nm not in F and not nm.startswith(CODE_PREFIX) and not LAB_REF_RX.match(nm) and not ROME_RX.match(nm):
                        issues.append({"check": "V5", "disease": dz, "group": w, "path": c["id"], "literal": lit, "msg": "정의 안 된 조건 이름"})
        # V1 · V3 (경로별)
        sat_cache = {}
        for w, paths in groups.items():
            for c in paths:
                stats[f"paths_{w}"] += 1
                root, leaves = tree_of(p, [c])
                s = satisfying(root, leaves, cat_universe, exclusive=exclusive)
                sat_cache[(w, c["id"])] = (root, leaves, s)
                if s is None:
                    issues.append({"check": "V1", "disease": dz, "group": w, "path": c["id"], "msg": f"조건 {len(mds.leaf_names(root))}개 > {MAX_LEAVES} — 판정 불가(검사 범위 밖)"})
                elif not s:
                    issues.append({"check": "V1" if w != "severity" else "V4", "disease": dz, "group": w, "path": c["id"], "label": c.get("label_ko"), "msg": "어떤 조건 배정으로도 참이 될 수 없음"})
                nos = sorted(n for n, m in leaves.items() if n in mds.leaf_names(root) and leaf_source(m, prod, lab_concepts, states) is None)
                # 부정 조건(-X)만으로 쓰인 조건은 입력이 없어도 '없음'으로 둘 수 있어 발동을 막지 않는다 — 긍정으로 쓰인 것만
                pos = {x.lstrip("-") for x in c["all_of"] if not x.startswith("-")}
                pos_leaves = set().union(*[mds.leaf_names(tree_of(p, [{"id": "_", "all_of": [x]}])[0]) for x in pos]) if pos else set()
                blocking = [n for n in nos if n in pos_leaves]
                unv = sorted(n for n, m in leaves.items() if n in mds.leaf_names(root) and str(leaf_source(m, prod, lab_concepts, states) or "").startswith("UNVERIFIED"))
                if unv:
                    issues.append({"check": "V3U", "disease": dz, "group": w, "path": c["id"], "label": c.get("label_ko"), "leaves": unv,
                                   "msg": "입력 출처 확인 필요 — 등록 규칙상 다른 계층이 만든다고 허용된 이름이나 이 경로에서 생성 확인 안 됨"})
                if nos:
                    stats["leaves_without_source"] += len(nos)
                if blocking:
                    # ANY/COUNT 안의 출처 없는 조건은 다른 하위 조건으로 대체될 수 있음 → 출처 있는 조건만으로 참 가능한지 다시 확인
                    alt = satisfying_with_forced(root, leaves, cat_universe, {n: "F" for n in blocking}, exclusive)
                    issues.append({"check": "V3" if w != "severity" else "V4", "disease": dz, "group": w, "path": c["id"], "label": c.get("label_ko"),
                                   "leaves": blocking, "still_satisfiable_without": bool(alt),
                                   "msg": ("입력 출처 없는 조건 — 다른 하위 조건으로는 발동 가능" if alt else "입력 출처 없는 조건 때문에 실제 입력으로 발동 불가")})
        # V2: 진단 기준 경로 × 기각 경로
        for c in groups["criteria"]:
            for r in groups["refuting"]:
                stats["pairs_criteria_refuting"] += 1
                root, leaves = tree_of(p, [{"id": f"{c['id']}&{r['id']}", "all_of": list(c["all_of"]) + list(r["all_of"])}])
                s = satisfying(root, leaves, cat_universe, exclusive=exclusive)
                if s:
                    wit = sorted(n for n, v in s[0].items() if v == "T")
                    issues.append({"check": "V2", "disease": dz, "criteria": c["id"], "refuting": r["id"], "criteria_label": c.get("label_ko"), "refuting_label": r.get("label_ko"),
                                   "witness_true": wit, "msg": "진단 기준과 기각 조합이 동시에 참이 되는 상태가 있음"})
    return {"n_packs": len(packs), "stats": dict(stats), "issues": issues,
            "summary": {k: sum(1 for i in issues if i["check"] == k) for k in ("V1", "V2", "V3", "V3U", "V4", "V5")}}


def satisfying_with_forced(root, leaves, cat_universe, forced, exclusive=()):
    names = sorted(mds.leaf_names(root))
    if len(names) > MAX_LEAVES:
        return None
    sp = Space({n: leaves[n] for n in names}, cat_universe, exclusive)
    free = [n for n in names if n not in forced]
    for k in range(len(free) + 1):
        for ts in itertools.combinations(free, k):
            a = {n: ("T" if n in ts else "F") for n in free}
            a.update({n: forced[n] for n in names if n in forced})
            if ev(root, a) and sp.consistent(a):
                return a
    return None


def load_packs(d: Path):
    out = []
    for f in sorted(d.glob("*.yaml")):
        x = yaml.safe_load(f.read_text(encoding="utf-8"))
        x["_file"] = f.name
        out.append(x)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", default=str(JV87 / "knowledge/diseases"))
    ap.add_argument("--support", default=str(HERE / "outputs/engine_support_snapshot.json"))
    ap.add_argument("--lexicon", default=str(JV87 / "speech/lexicon87.py"))
    ap.add_argument("--derived", default=str(JV87 / "knowledge/derived_documentation.yaml"))
    ap.add_argument("--exclusive", default=str(HERE / "knowledge/exclusive_codes89.yaml"))
    ap.add_argument("--out", default=str(HERE / "outputs/kb_verify89.json"))
    a = ap.parse_args()
    prod = producers(Path(a.support), Path(a.lexicon), Path(a.derived))
    labs = set(mds.concept_to_loinc()) | {c for c in prod["labs"]}
    excl = [set(g["codes"]) for g in (yaml.safe_load(Path(a.exclusive).read_text(encoding="utf-8")) or {}).get("groups", [])] if a.exclusive else []
    res = verify(load_packs(Path(a.packs)), prod, labs, excl)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res["summary"], ensure_ascii=False), json.dumps(res["stats"], ensure_ascii=False))
    for i in res["issues"]:
        print(json.dumps(i, ensure_ascii=False)[:300])


if __name__ == "__main__":
    main()
