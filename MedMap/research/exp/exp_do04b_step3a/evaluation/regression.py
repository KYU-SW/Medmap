"""STEP 3-A 회귀(합성): B6s-v2·INC-v2 대 04B-B0(같은 FIX/R2 경로). 사례 91 · 무작위 480 · TEMP 35반례 · 선택 상태별 단위 사례."""
import json, sys
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.D04B / "evaluation"))
sys.path.insert(0, str(_paths.FIX / "evaluation"))
sys.path.insert(0, str(_paths.TEMP / "evaluation"))
import run_04b as RB  # noqa: E402
import run_fix as RF  # noqa: E402
import run_temporal as RTV  # noqa: E402
import cases_04b as CB  # noqa: E402
import cases_04a as CA  # noqa: E402
from cases.abstract_cases import M, R as RULE  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF  # noqa: E402
from mdtemp import compare_t as CT, inc_t as IT, scenarios_t as SC  # noqa: E402
from mdr2 import pipeline_r2 as P2  # noqa: E402
from md3a import engine3a as E3, inc3a as I3  # noqa: E402


def both(kb, store, rec, st):
    b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
    x = E3.evaluate(kb, store, rec)[0]
    y = I3.evaluate(kb, store, rec, st, "TEMP-B3", (), opt=True)[0]
    old = EF.evaluate(kb, store, rec, "04B-B6s")[0]
    return {"v2": sorted(CT.compare(b0, x)), "inc": sorted(CT.compare(b0, y)), "old_b6s": sorted(CT.compare(b0, old)),
            "sel_v2": x.selected, "sel_old": old.selected, "fb": "FALLBACK" in (x.fallback or "") + (y.fallback or "")}


def unit_cases():
    """선택 상태별(실행 전 고정): 각 사례에서 B6s-v2 = B0(발화 집합 포함)."""
    E = CA.E
    C = []
    a = lambda cid, rules, evs: C.append((cid, [M("X", "X", rules)], CA.R(evs)))  # noqa: E731
    a("U01 TRUE", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p"), E("b", "q")])
    a("U02 FALSE", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p"), E("b", "q", "ABSENT")])
    a("U03 UNKNOWN(기록 없음)", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p")])
    a("U04 UNKNOWN(대기)", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p"), E("b", "q", "PENDING")])
    a("U05 CONFLICT 기록 + 미확인", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p"), E("a2", "p", "ABSENT")])
    a("U06 CONFLICT 기록이 조건", [RULE("r", ("q",), "cue:X", cond=("p",))], [E("a", "p"), E("a2", "p", "ABSENT")])
    a("U07 미확인 조건", [RULE("r", ("q",), "cue:X", cond=("p",))], [E("b", "q")])
    a("U08 다른 규칙 결론을 전제(충돌 도출)", [RULE("r1", ("s",), "m"), RULE("r2", ("t",), "-m"), RULE("r3", ("m", "z"), "cue:X")], [E("a", "s"), E("b", "t")])
    a("U09 기록 사실과 반대 도출", [RULE("r1", ("s",), "-m"), RULE("r3", ("m", "z"), "cue:X")], [E("a", "s"), E("b", "m")])
    a("U10 예외만 충돌", [RULE("r", ("q",), "cue:X", exc=("p",))], [E("b", "q"), E("a", "p"), E("a2", "p", "ABSENT")])
    a("U11 명시적 부정 전제", [RULE("r", ("-p", "q"), "cue:X")], [E("a", "p", "ABSENT"), E("b", "q")])
    a("U12 부정 전제 + 정보 부족", [RULE("r", ("-p", "q"), "cue:X")], [E("b", "q")])
    a("U13 충돌 연쇄 2단계", [RULE("r1", ("s",), "m"), RULE("r2", ("t",), "-m"), RULE("r3", ("m", "z"), "n"), RULE("r4", ("n", "y"), "cue:X")], [E("a", "s"), E("b", "t")])
    a("U14 충돌 전제 + 명시적 거짓 전제", [RULE("r", ("p", "q"), "cue:X")], [E("a", "p"), E("a2", "p", "ABSENT"), E("b", "q", "ABSENT")])
    return C


def main():
    out = {"unit": [], "cases91": [], "random480": [], "temporal35": []}
    for cid, mods, rec in unit_cases():
        s = KF.KnowledgeStore(mods)
        out["unit"].append({"id": cid, **both(KF.build_kb(s), s, P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=rec.events)), IT.TempState())})
    stores = {}
    for sname, cid, mods, rec, raw in RF.fix_case_sets():
        if id(mods) not in stores:
            s = KF.KnowledgeStore(mods)
            stores[id(mods)] = (s, KF.build_kb(s))
        s, kb = stores[id(mods)]
        out["cases91"].append({"set": sname, "case": cid, **both(kb, s, rec, IT.TempState())})
    for gi, g in enumerate(RB.GRID):
        for seed in range(60):
            mods, rec = CB.random_graph(seed, **g)
            s = KF.KnowledgeStore(mods)
            out["random480"].append({"grid": gi, "seed": seed, **both(KF.build_kb(s), s, rec, IT.TempState())})
    st_, kbs = RTV.stores_kbs()
    for c in SC.cases():
        st = IT.TempState()
        for i, x in enumerate(c["steps"]):
            rec = P2.interpret(SimpleNamespace(patient_id=x["events"][0].patient_id, as_of=SC.t(x["at"]), events=tuple(x["events"])), SC.kb_spec(x["kb"])[1])
            out["temporal35"].append({"case": c["id"], "step": i, **both(kbs[x["kb"]], st_[x["kb"]], rec, st)})
    o = Path(sys.argv[1]); o.mkdir(parents=True, exist_ok=False)
    (o / "regression.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    for k, rows in out.items():
        print(k, len(rows), "v2 diff", sum(bool(r["v2"]) for r in rows), "inc diff", sum(bool(r["inc"]) for r in rows), "old B6s diff", sum(bool(r["old_b6s"]) for r in rows),
              "fallback", sum(r["fb"] for r in rows), "selected v2/old", sum(r["sel_v2"] for r in rows), sum(r["sel_old"] for r in rows))
    for r in out["unit"]:
        print("  ", r["id"], r["v2"], r["old_b6s"], r["sel_v2"], r["sel_old"])


if __name__ == "__main__":
    main()
