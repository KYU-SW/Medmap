"""3-2 최소 결손 해석 시험: criterion_roles(의미론) vs 독립 완전 탐색(모든 총 배정 열거) · 수정 전 JV 해석(개수상 최소 경로 교집합)과 대조.
작은 논리식만(미확인 ≤ 7). 자체 개발 시험. 실행: ~/ai_env/bin/python -I tests/test_roles.py → outputs/test_roles.json, 종료 코드 = 실패 수."""
import itertools
import json
import random
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import criteria_logic as CL, mds  # noqa: E402

RES = []


def leafmeta(names):
    return {n: {"kind": "CODE", "name": n, "label": n} for n in names}


def ev_of(root, names, status=None):
    st = {n: "U" for n in names}
    st.update(status or {})
    lg = mds.Logic(root, leafmeta(names), st)
    a = lg.analyze()
    a["accuracy"] = "EXACT" if a["complete"] and a["semantic_exact"] else "APPROX"
    return a, lg


def brute_necessary(lg, names):
    """독립 정답: x=v 필수 ⇔ x=¬v 인 일관된 총 배정 중 평가가 T 인 것이 없음(그리고 T 인 총 배정이 하나라도 있음)."""
    U = [n for n in names if lg.status.get(n, "U") in ("U", "C")]
    tots = []
    for vals in itertools.product("TF", repeat=len(U)):
        a = dict(zip(U, vals))
        if lg.consistent(a):
            tots.append((a, lg.eval(assign=a)))
    if not any(r == "T" for _a, r in tots):
        return set()
    nec = set()
    for x in U:
        for v, nv in (("T", "F"), ("F", "T")):
            if not any(a[x] == nv and r == "T" for a, r in tots):
                nec.add(f"{x}={v}")
    return nec


def old_jv(ev):
    sat = ev.get("sat_min_cardinality") or ev.get("sat_paths") or []
    return set.intersection(*[set(p) for p in sat]) if sat else set()


L = lambda n: ("LEAF", n)
# 손 계산: A OR (B AND C) → 필수 없음, A 는 최소 경로 전용, B·C 는 경로 특이
root = ("OR", [L("A"), ("AND", [L("B"), L("C")])])
ev, lg = ev_of(root, ["A", "B", "C"])
ro = CL.criterion_roles(ev)
RES.append({"name": "H1 A OR (B AND C): 필수 없음", "pass": ro["necessary_all"] == [], "detail": ro})
RES.append({"name": "H1 A = 개수상 최소 경로 공통이지만 필수 아님", "pass": ro["necessary_min_only"] == ["A=T"], "detail": ro["necessary_min_only"]})
RES.append({"name": "H1 수정 전 해석은 A 를 필수로 분류(결함 재현)", "pass": old_jv(ev) == {"A"}, "detail": sorted(old_jv(ev))})
RES.append({"name": "H1 B·C 경로 특이 + 대체 경로 있음", "pass": set(ro["path_specific"]) >= {"B=T", "C=T", "A=T"} and all(ro["substitutes"][k] for k in ro["path_specific"])})
# A AND (B OR C) → A 필수
root2 = ("AND", [L("A"), ("OR", [L("B"), L("C")])])
ev2, lg2 = ev_of(root2, ["A", "B", "C"])
ro2 = CL.criterion_roles(ev2)
RES.append({"name": "H2 A AND (B OR C): A 만 필수", "pass": ro2["necessary_all"] == ["A=T"], "detail": ro2})
# ATLEAST 2 of (A,B,C) → 필수 없음
root3 = ("ATLEAST", 2, [L("A"), L("B"), L("C")])
ev3, _ = ev_of(root3, ["A", "B", "C"])
RES.append({"name": "H3 3개 중 2개: 필수 없음", "pass": CL.criterion_roles(ev3)["necessary_all"] == []})
# 이미 A=T 확인된 상태의 A AND B → B 필수
ev4, _ = ev_of(("AND", [L("A"), L("B")]), ["A", "B"], {"A": "T"})
RES.append({"name": "H4 A 확인 후 A AND B: B 필수", "pass": CL.criterion_roles(ev4)["necessary_all"] == ["B=T"]})
# NOT: A AND NOT D → D=F 필수
ev5, _ = ev_of(("AND", [L("A"), ("NOT", L("D"))]), ["A", "D"])
RES.append({"name": "H5 A AND NOT D: A=T·D=F 필수", "pass": CL.criterion_roles(ev5)["necessary_all"] == ["A=T", "D=F"]})

# 무작위 차등 시험
rng = random.Random(11)


def rand_node(names, d=0):
    if d >= 2 or rng.random() < 0.35:
        n = rng.choice(names)
        return ("NOT", L(n)) if rng.random() < 0.15 else L(n)
    t = rng.choice(["AND", "OR", "ATLEAST"])
    kids = [rand_node(names, d + 1) for _ in range(rng.randint(2, 3))]
    return ("ATLEAST", rng.randint(1, len(kids)), kids) if t == "ATLEAST" else (t, kids)


mism, n, cons_bad, n_exact = 0, 0, 0, 0
for it in range(500):
    names = [f"x{i}" for i in range(rng.randint(2, 6))]
    root = rand_node(names)
    used = mds.leaf_names(root)
    names = [x for x in names if x in used]
    st = {x: rng.choice(["U", "U", "U", "T", "F"]) for x in names}
    ev, lg = ev_of(root, names, st)
    if ev["state"] != "UNDETERMINED":
        continue
    ro = CL.criterion_roles(ev)
    n += 1
    if not ro["exact"]:
        continue
    n_exact += 1
    if set(ro["necessary_all"]) != brute_necessary(lg, names):
        mism += 1
    if not ro["consistency"]["semantic_equals_all_path_intersection"]:
        cons_bad += 1
RES.append({"name": f"R 무작위 논리식 필수 조건 = 완전 탐색(미결정 {n}, 정확 {n_exact})", "pass": mism == 0 and n_exact > 100, "detail": {"mismatch": mism}})
RES.append({"name": "R 의미론 필수 = 전체 충족 경로 교집합(정확 탐색일 때)", "pass": cons_bad == 0, "detail": {"bad": cons_bad}})

fails = sum(not r["pass"] for r in RES)
(H / "outputs" / "test_roles.json").write_text(json.dumps({"fails": fails, "rows": RES}, ensure_ascii=False, indent=1, default=str))
for r in RES:
    print("PASS" if r["pass"] else "FAIL", r["name"])
sys.exit(fails)
