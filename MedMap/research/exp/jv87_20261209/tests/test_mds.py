"""최소 결손 집합 시험(C1~C18) + 무작위 논리식 완전 탐색 비교. 실행: ~/ai_env/bin/python -I tests/test_mds.py → outputs/test_mds.json · 종료 코드 = 실패 수."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

A = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(A))
from vcore import mds  # noqa: E402
from vcore.mds import Logic, brute_force, same_sets  # noqa: E402


def L(n):
    return ("LEAF", n)


def lv(*ns):
    return {n: {"name": n, "kind": "CODE"} for n in ns}


def S(*ds):
    return [dict(d) for d in ds]


NUM = {"G100": {"name": "G100", "kind": "LAB_THRESHOLD", "concept": "G", "op": ">=", "value": 100},
       "G120": {"name": "G120", "kind": "LAB_THRESHOLD", "concept": "G", "op": ">=", "value": 120},
       "H50": {"name": "H50", "kind": "LAB_THRESHOLD", "concept": "H", "op": "<", "value": 50}}
RES = []


def case(no, title, root, leaves, status, exp_state, exp_sat=None, exp_unsat=None, extra=None):
    lg = Logic(root, leaves, status)
    r = lg.analyze()
    bt, bf = brute_force(lg, "T"), brute_force(lg, "F")
    checks = {"state": r["state"] == exp_state, "bf_sat": same_sets(r["sat_paths"], bt), "bf_unsat": same_sets(r["unsat_paths"], bf)}
    if exp_sat is not None:
        checks["exp_sat"] = same_sets(r["sat_paths"], exp_sat)
    if exp_unsat is not None:
        checks["exp_unsat"] = same_sets(r["unsat_paths"], exp_unsat)
    if extra:
        checks.update({k: bool(f(r)) for k, f in extra.items()})
    ok = all(checks.values())
    RES.append({"no": no, "title": title, "pass": ok, "checks": checks, "state": r["state"], "sat": r["sat_paths"], "unsat": r["unsat_paths"],
                "sat_min_card": r["sat_min_cardinality"], "outcomes": {x: {v: o[v].get("state") for v in "TF"} | {"decides_alone": o["decides_alone"]} for x, o in r["outcomes"].items()}})
    print(f"[{'PASS' if ok else 'FAIL'}] C{no} {title} {checks}")


def main():
    case(1, "AND: A 충족·B 미확인", ("AND", [L("A"), L("B")]), lv("A", "B"), {"A": "T"}, "UNDETERMINED", S({"B": "T"}), S({"B": "F"}),
         {"B_decides": lambda r: r["outcomes"]["B"]["decides_alone"]})
    case(2, "OR: A 충족·B 미확인 → 이미 충족, B 확인 불필요", ("OR", [L("A"), L("B")]), lv("A", "B"), {"A": "T"}, "MET", S({}), S(),
         {"no_outcomes": lambda r: r["outcomes"] == {}})
    case(3, "NOT: NOT A, A 미확인", ("NOT", L("A")), lv("A"), {}, "UNDETERMINED", S({"A": "F"}), S({"A": "T"}))
    case(4, "n개 이상(2/4): A 충족·B 불충족·C·D 미확인", ("ATLEAST", 2, [L("A"), L("B"), L("C"), L("D")]), lv("A", "B", "C", "D"), {"A": "T", "B": "F"},
         "UNDETERMINED", S({"C": "T"}, {"D": "T"}), S({"C": "F", "D": "F"}), {"C_not_alone": lambda r: not r["outcomes"]["C"]["decides_alone"]})
    case(5, "중첩: A AND (B OR (C AND NOT D))", ("AND", [L("A"), ("OR", [L("B"), ("AND", [L("C"), ("NOT", L("D"))])])]), lv("A", "B", "C", "D"), {"A": "T"},
         "UNDETERMINED", S({"B": "T"}, {"C": "T", "D": "F"}))
    case(6, "복수 충족 경로: (A AND B) OR (C AND D) OR E", ("OR", [("AND", [L("A"), L("B")]), ("AND", [L("C"), L("D")]), L("E")]), lv("A", "B", "C", "D", "E"), {},
         "UNDETERMINED", S({"A": "T", "B": "T"}, {"C": "T", "D": "T"}, {"E": "T"}))
    case(7, "중복 경로: (A AND B) OR (A AND B AND C) — 상위집합 제거", ("OR", [("AND", [L("A"), L("B")]), ("AND", [L("A"), L("B"), L("C")])]), lv("A", "B", "C"), {},
         "UNDETERMINED", S({"A": "T", "B": "T"}))
    case(8, "이미 충족된 기준", ("AND", [L("A"), ("OR", [L("B"), L("C")])]), lv("A", "B", "C"), {"A": "T", "B": "T"}, "MET", S({}), S())
    case(9, "이미 불충족: A AND B, A 불충족 → B 확인 불필요", ("AND", [L("A"), L("B")]), lv("A", "B"), {"A": "F"}, "NOT_MET", S(), S({}),
         {"no_outcomes": lambda r: r["outcomes"] == {}})
    case(10, "모든 조건 미확인: A AND (B OR C)", ("AND", [L("A"), ("OR", [L("B"), L("C")])]), lv("A", "B", "C"), {}, "UNDETERMINED",
         S({"A": "T", "B": "T"}, {"A": "T", "C": "T"}), S({"A": "F"}, {"B": "F", "C": "F"}))
    case(11, "기록 상충 조건(C 상태): A AND B, B 상충", ("AND", [L("A"), L("B")]), lv("A", "B"), {"A": "T", "B": "C"}, "UNDETERMINED", S({"B": "T"}), S({"B": "F"}),
         {"conflict_listed": lambda r: r["conflict_leaves"] == ["B"]})
    case(13, "수치 경계: G≥100 AND NOT G≥120 (같은 검사)", ("AND", [L("G100"), ("NOT", L("G120"))]), NUM, {}, "UNDETERMINED",
         S({"G100": "T", "G120": "F"}), S({"G100": "F"}, {"G120": "T"}))
    case(14, "시간 조건 조건(SERIAL 리터럴)은 다른 조건과 같은 잎으로 처리", ("AND", [L("SER"), L("A")]),
         {"SER": {"name": "SER", "kind": "SERIAL_CHANGE_ASSERTED", "window_hours": 24}, "A": {"name": "A", "kind": "CODE"}}, {"A": "T"}, "UNDETERMINED", S({"SER": "T"}), S({"SER": "F"}))
    case(15, "한 관측을 여러 조건에서 사용: A AND (A OR B) → A 하나", ("AND", [L("A"), ("OR", [L("A"), L("B")])]), lv("A", "B"), {}, "UNDETERMINED", S({"A": "T"}), S({"A": "F"}))
    case(16, "모순 조합: G≥120 AND NOT G≥100 → 충족 불가(불충족 확정)", ("AND", [L("G120"), ("NOT", L("G100"))]), NUM, {}, "NOT_MET", S(), S({}))
    case(17, "포함 최소 vs 개수 최소: (A AND B) OR (C AND D AND E)", ("OR", [("AND", [L("A"), L("B")]), ("AND", [L("C"), L("D"), L("E")])]), lv("A", "B", "C", "D", "E"), {},
         "UNDETERMINED", S({"A": "T", "B": "T"}, {"C": "T", "D": "T", "E": "T"}), None,
         {"min_card_only_AB": lambda r: same_sets(r["sat_min_cardinality"], S({"A": "T", "B": "T"}))})
    case(18, "충족 경로 vs 판정 결정: A AND (B OR C), A 충족 — B 음성이면 C 남음", ("AND", [L("A"), ("OR", [L("B"), L("C")])]), lv("A", "B", "C"), {"A": "T"},
         "UNDETERMINED", S({"B": "T"}, {"C": "T"}), S({"B": "F", "C": "F"}),
         {"B_T_met": lambda r: r["outcomes"]["B"]["T"]["state"] == "MET", "B_F_undet": lambda r: r["outcomes"]["B"]["F"]["state"] == "UNDETERMINED",
          "B_F_remaining_C": lambda r: same_sets(r["outcomes"]["B"]["F"]["remaining_sat"], S({"C": "T"})), "B_not_alone": lambda r: not r["outcomes"]["B"]["decides_alone"]})
    # C12 기준 적용 대상 아님 — criteria_logic(실제 묶음)에서 시험(test_v02.py B/F 절)
    RES.append({"no": 12, "title": "기준 적용 대상 아님 — 실제 묶음 통합 시험(test_v02.py)에서 확인", "pass": None})

    # 무작위 논리식 완전 탐색 비교
    rnd = random.Random(20261206)
    names = ["A", "B", "C", "D", "E", "F"]

    def gen(d):
        if d == 0 or rnd.random() < 0.3:
            return L(rnd.choice(names + ["G100", "G120", "H50"]))
        t = rnd.choice(["AND", "OR", "NOT", "ATLEAST"])
        if t == "NOT":
            return ("NOT", gen(d - 1))
        kids = [gen(d - 1) for _ in range(rnd.randint(2, 3))]
        if t == "ATLEAST":
            return ("ATLEAST", rnd.randint(1, len(kids)), kids)
        return (t, kids)
    leaves = {**lv(*names), **NUM}
    n, bad, examples = 0, 0, []
    for _ in range(600):
        root = gen(3)
        st = {x: rnd.choice(["T", "F", "U", "U", "C"]) for x in sorted(mds.leaf_names(root))}   # v0.3: 정렬(시드·해시 순서 독립)
        lg = Logic(root, leaves, st)
        if not lg.consistent({}):
            continue
        r = lg.analyze()
        bt, bf = brute_force(lg, "T"), brute_force(lg, "F")
        if bt is None:
            continue
        n += 1
        sem = "MET" if bt == [{}] else ("NOT_MET" if bf == [{}] else "UNDETERMINED")
        okk = same_sets(r["sat_paths"], bt) and same_sets(r["unsat_paths"], bf) and r["state"] == sem
        if not okk:
            bad += 1
            if len(examples) < 5:
                examples.append({"root": str(root), "status": st, "alg": [r["state"], r["sat_paths"], r["unsat_paths"]], "bf": [sem, bt, bf]})
    RES.append({"no": "R", "title": f"무작위 논리식 {n}개 완전 탐색 비교(seed 20261206)", "pass": bad == 0, "n": n, "mismatch": bad, "examples": examples})
    print(f"[{'PASS' if bad == 0 else 'FAIL'}] 무작위 {n}개 — 불일치 {bad}")
    (A / "outputs" / "test_mds.json").write_text(json.dumps(RES, ensure_ascii=False, indent=1, default=str))
    fails = sum(1 for r in RES if r["pass"] is False)
    print(f"FAILS={fails}")
    sys.exit(fails)


if __name__ == "__main__":
    main()
