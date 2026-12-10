"""PHASE A(합성): 정정 반례(R2), TEMP 35반례·FIX 회귀를 R2 로 재실행, 환자·방문 혼입 시험, 재사용 분류(성분 단위 신선 재계산 대조).
사용: ~/ai_env/bin/python -I evaluation/phase_a.py --out outputs/phase_a_<ts>"""
import argparse, json, sys, time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.TEMP / "evaluation"))
import run_temporal as RTV  # noqa: E402
from md04.tms import _uf_components  # noqa: E402
from md04b import engine as EN  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF  # noqa: E402
from mdtemp import scenarios_t as SC, compare_t as CT, inc_t as IT, record_t as RT  # noqa: E402
from mdr2 import pipeline_r2 as P2, inc_r2 as I2, record_r2 as R2, corr_cases as K  # noqa: E402

MODES = ("TEMP-B3", "TEMP-B4")


def raw(pid, as_of, evs):
    return SimpleNamespace(patient_id=pid, as_of=as_of, events=tuple(evs))


def component_audit(kb, rec, state, prev_fp):
    """정답 대조(평가 전용): 이번 단계 성분마다 신선하게 다시 계산한 결과 = 엔진이 낸(재사용 포함) 결과인가 + 서명 변화 분류."""
    plain = EF.usable_record(rec)
    crec = EN.CountingRecord(plain)
    rules = [kb.rules[i] for i in sorted(EN.select_closure(kb, crec))]
    comps, atoms_of = _uf_components(rules)
    out = {"stale": 0, "must_recompute": 0, "may_reuse": 0, "reused_ok": 0, "recomputed_unneeded": 0}
    fps = {}
    for root, rs in comps.items():
        rk = tuple(sorted(f"{r.module_id}/{r.rule_id}" for r in rs))
        fp = tuple((a, rec.effective_signature(a)) for a in sorted(atoms_of[root]))
        fps[rk] = fp
        fresh = IT._comp_result(rs, crec, atoms_of[root])
        served = state.prev["results"].get(rk)
        if served != fresh:
            out["stale"] += 1
        if prev_fp.get(rk) == fp:
            out["may_reuse"] += 1
        else:
            out["must_recompute"] += 1
    return out, fps


def scenarios_r2(audit=True):
    stores, kbs = RTV.stores_kbs()
    rows = []
    for c in SC.cases():
        states = {m: IT.TempState() for m in MODES}
        prev_fp = {m: {} for m in MODES}
        for i, st in enumerate(c["steps"]):
            kb, store = kbs[st["kb"]], stores[st["kb"]]
            rec = P2.interpret(raw(st["events"][0].patient_id, SC.t(st["at"]), st["events"]), SC.kb_spec(st["kb"])[1])
            b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
            row = {"case": c["id"], "step": i, "expect_fail": RTV.check(b0, rec, st["expect"])}
            for m in MODES:
                x = I2.evaluate(kb, store, rec, states[m], "TEMP-B3", st["scope"], opt=(m == "TEMP-B4"))[0]
                a = None
                if audit and states[m].prev is not None:
                    k2 = kbs[st["kb"]] if not states[m].log.get("reset_reason") else kb
                    a, prev_fp[m] = component_audit(KF.ensure_current(k2, store)[0], rec, states[m], prev_fp[m] if not states[m].log.get("reset_reason") else {})
                row[m] = {"diff": sorted(CT.compare(b0, x)), "recomputed": states[m].log.get("recomputed_rules"), "selected": states[m].log.get("selected"),
                          "comp_recomputed": states[m].log.get("components_recomputed"), "audit": a, "reset": states[m].log.get("reset_reason"),
                          "fallback": x.fallback}
            rows.append(row)
    return rows


def mixing():
    """환자·방문·매핑·가설 범위: 정상 / F6(범위 키 제거) / F6b(범위 키 + 서명·내용의 환자 id 제거) 에서 실제 판단·근거 귀속 비교."""
    mods, spec = SC.kb_spec("main")
    store = KF.KnowledgeStore(mods, {"time_spec": spec})
    kb = KF.build_kb(store)
    A = SC.base("PA")
    B = [replace(e, status="ABSENT") if e.event_id == "es" else e for e in SC.base("PB")]       # 같은 id·개념, 상태 다름
    B2 = SC.base("PB")                                                                          # 같은 id·내용(환자만 다름)
    seqs = {"MIX-01 다른 환자·같은 id·다른 상태": [("PA", A, ()), ("PB", B, ())],
            "MIX-02 다른 환자·같은 id·같은 내용": [("PA", A, ()), ("PB", B2, ())],
            "MIX-03 같은 환자 두 방문·다른 기록": [("PA", A, ("V1",)), ("PA", [e for e in A if e.event_id != "es"], ("V2",))],
            "MIX-04 같은 환자·같은 기록·다른 매핑 변형": [("PA", A, ("MAP-R1", "H0")), ("PA", A, ("MAP-04A", "H0"))],
            "MIX-05 H0 대 H1(실험 가설 사건)": [("PA", A, ("H0",)), ("PA", A + [replace(SC.E("h1", "hyp:X", pid="PA"), kind="HYPOTHESIS", hyp_origin="EXPERIMENTAL")], ("H1",))],
            "MIX-06 같은 서명·출처만 다름(다른 환자)": [("PA", A, ()), ("PB", [replace(e, source_doc="dZ") for e in B2], ())]}

    def run(label):
        out = {}
        for name, seq in seqs.items():
            st = IT.TempState()
            res = []
            for pid, evs, scope in seq:
                rec = P2.interpret(raw(pid, SC.t(0), evs), spec)
                x = I2.evaluate(kb, store, rec, st, "TEMP-B3", scope)[0]
                b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
                foreign = [a for a in x.alerts for ev in a[2] if ev not in {e.event_id for e in rec.events}]
                pat = {e.patient_id for e in rec.events}
                res.append({"diff": sorted(CT.compare(b0, x)), "reused": st.log.get("reused_rules"), "foreign_evidence": len(foreign), "patients_in_record": sorted(pat)})
            out[name] = res
        return out

    nopat = lambda rec, scope: ("ANY",)  # noqa: E731
    never = lambda p, sc, kb, rec: ""  # noqa: E731
    orig_sig = R2.R2Record.effective_signature

    def sig_nopat(self, concept, logic_only=False):                         # 서명에서 환자 id 를 뺀 돌연변이(평가 전용)
        evs = self._index.get(concept, ())
        f = self.fact(concept)
        body = sorted(json.dumps(RT.full_content(self._orig.get(e.event_id, e))[2:] + [e.status], default=str) for e in evs)
        return RT._h([concept, [f.value, f.reason, list(f.events)], body])
    res = {"normal": run("normal")}
    with mock.patch.object(I2, "scope_of", nopat), mock.patch.object(I2, "reset_reason", never):
        res["F6_scope_removed"] = run("F6")
        with mock.patch.object(R2.R2Record, "effective_signature", sig_nopat):
            res["F6b_scope_and_patient_signature_removed"] = run("F6b")
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=False)
    from repro.repro_corr import run as corr_run  # noqa: E402
    res = {"corr_r2": corr_run(R2.R2Record), "corr_temp": corr_run(RT.TemporalRecord)}
    t = time.perf_counter(); res["scenarios_r2"] = scenarios_r2(); res["t_scen"] = time.perf_counter() - t
    res["mixing"] = mixing()
    reg = None
    with mock.patch.object(RTV, "PT", P2):
        reg = RTV.fix_regression()
    res["fix_regression_r2"] = {"cache_cases": [r for r in reg["cache_cases"]], "cases91_diffs": {m: sum(bool(r[m]) for r in reg["cases91"]) for m in RTV.MODES},
                                "TEMP_B0_vs_FIX_B0": sum(bool(r["TEMP_B0_vs_FIX_B0"]) for r in reg["cases91"])}
    (out / "phase_a.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    rows = res["scenarios_r2"]
    for m in MODES:
        aud = [r[m]["audit"] for r in rows if r[m]["audit"]]
        print(m, "diff_steps", sum(bool(r[m]["diff"]) for r in rows), "fallback_steps", sum("FALLBACK" in (r[m]["fallback"] or "") for r in rows), "stale", sum(x["stale"] for x in aud), "must", sum(x["must_recompute"] for x in aud), "may", sum(x["may_reuse"] for x in aud))
    print("B0 expect fail", sum(bool(r["expect_fail"]) for r in rows), "corr fails r2/temp", sum(not x["ok"] for x in res["corr_r2"]), sum(not x["ok"] for x in res["corr_temp"]))
    for k, v in res["mixing"].items():
        print(k, {n: [(s["diff"], s["reused"], s["foreign_evidence"]) for s in seq] for n, seq in v.items()})
    print("fix regression", res["fix_regression_r2"]["cases91_diffs"], sum(any(r[m] for m in RTV.MODES) for r in reg["cache_cases"]))
    (out / "DONE").write_text("ok\n")


if __name__ == "__main__":
    main()
