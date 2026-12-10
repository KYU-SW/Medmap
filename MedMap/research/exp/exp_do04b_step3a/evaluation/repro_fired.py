"""B6s 발화 규칙 누락 재현(수정 전 04B 코드). R2 성능 생성기(고정 해시판)로 대량 변경 구성 탐색. 합성 전용."""
import json, sys
from datetime import timedelta
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.R2 / "evaluation"))
import perf as P  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF  # noqa: E402
from mdtemp import compare_t as CT  # noqa: E402
from mdr2 import pipeline_r2 as P2  # noqa: E402

CONFIGS = [(s, st, ch, sd) for s, st, ch in (("S500", "B", "T-F"), ("S1000", "B", "T-F"), ("S1000", "C", "T-E"), ("S1000", "E", "T-E"), ("S1000", "F", "T-E"),
                                              ("S1000", "B", "T-E")) for sd in (0, 1, 2, 3)]


def cases():
    out = []
    for size, st, ch, seed in CONFIGS:
        cfg = P.build(size, st, ch, seed)
        for k in range(P.STEPS):
            rec = P2.interpret(P.raw(cfg["pid"], cfg["T0"] + timedelta(hours=k), cfg["steps"][k]), cfg["spec"])
            out.append(((size, st, ch, seed, k), cfg["kstores"][k], rec))
    return out


def run(evaluate_b6s, label):
    rows = []
    for key, store, rec in cases():
        kb = KF.build_kb(store)
        b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
        x = evaluate_b6s(kb, store, rec)
        miss = sorted(CT.fired(b0) - CT.fired(x))
        extra = sorted(CT.fired(x) - CT.fired(b0))
        detail = []
        for k in miss[:3]:
            m, rid = k.split("/", 1)
            r = next(y for y in kb.rules if y.module_id == m and y.rule_id == rid)
            e0 = b0.rule_evals[(m, rid)]
            detail.append({"rule": k, "premises": list(r.premises), "conditions": list(r.conditions), "B0": [e0.activation, e0.firing],
                           "values": {a: rec.fact(a.lstrip('-')).value for a in r.premises + r.conditions}, "selected": (m, rid) in x.rule_evals})
        rows.append({"cfg": key, "diff": sorted(CT.compare(b0, x)), "missing_fired": miss, "extra_fired": extra, "detail": detail,
                     "selected": x.selected, "total": x.total})
    return rows


if __name__ == "__main__":
    rows = run(lambda kb, s, rec: EF.evaluate(kb, s, rec, "04B-B6s")[0], "before")
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=False)
    (out / "repro_fired_before.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))
    bad = [r for r in rows if r["diff"]]
    print("steps", len(rows), "diff_steps", len(bad), "missing_rules", sum(len(r["missing_fired"]) for r in rows), "diff_keys", sorted({k for r in bad for k in r["diff"]}))
    for r in bad[:3]:
        print(r["cfg"], r["missing_fired"][:4], json.dumps(r["detail"][:1], ensure_ascii=False))


def after(out_dir):
    from md3a import engine3a as E3, inc3a as I3
    from mdtemp import inc_t as IT
    rows = run(lambda kb, s, rec: E3.evaluate(kb, s, rec)[0], "after")
    # 증분(PERF-B4 + v2 선택)도 같은 사례 순서로(구성별 단계 연속)
    inc = []
    st, last = None, None
    for key, store, rec in cases():
        if key[:4] != last:
            st, last = IT.TempState(), key[:4]
        kb = KF.build_kb(store)
        b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
        x = I3.evaluate(kb, store, rec, st, "TEMP-B3", (), opt=True)[0]
        inc.append({"cfg": key, "diff": sorted(CT.compare(b0, x)), "fallback": x.fallback, "recomputed": st.log.get("recomputed_rules")})
    Path(out_dir).mkdir(parents=True, exist_ok=False)
    (Path(out_dir) / "repro_fired_after.json").write_text(json.dumps({"b6s_v2": rows, "inc_v2": inc}, ensure_ascii=False, indent=1, default=str))
    print("B6s-v2 diff_steps", sum(bool(r["diff"]) for r in rows), "missing", sum(len(r["missing_fired"]) for r in rows), "extra", sum(len(r["extra_fired"]) for r in rows),
          "mean selected", sum(r["selected"] for r in rows) / len(rows))
    print("INC-v2 diff_steps", sum(bool(r["diff"]) for r in inc), "fallback", sum("FALLBACK" in (r["fallback"] or "") for r in inc))
