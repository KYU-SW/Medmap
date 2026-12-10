"""수정 전 재현: 04B-FIX 증분(evaluate_inc)에서 의료정보가 같고 판단 시점만 바뀌면 재사용 0. 합성 전용."""
import json, sys
from datetime import timedelta
from pathlib import Path
E = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(E / "exp_do04b_fix"))
import _paths  # noqa: E402,F401
import cases_04a as CA  # noqa: E402
from md04.patient import PatientRecord  # noqa: E402
from md04bfix import scenarios as SC, kb_fix as KF, engine_fix as EF, compare_fix as CF, labs_v3 as L3  # noqa: E402
store = KF.KnowledgeStore(SC.kb_modules()); kb = KF.build_kb(store)
evs = SC.base_events()
rows = []
st = EF.IncFixState()
for k, dt in enumerate((0, 60, 120, 600)):
    rec = L3.interpret(PatientRecord("P1", SC.T0 + timedelta(minutes=dt), tuple(evs)))[0]
    x = EF.evaluate_inc(kb, store, rec, st)[0]
    b0 = EF.evaluate(kb, store, rec, "04B-B0")[0]
    rows.append({"step": k, "as_of_plus_min": dt, "equal_B0": not CF.compare(b0, x), **{k2: st.log.get(k2) for k2 in ("recomputed_rules", "reused_rules", "selected", "changed_concepts", "semantic_changed_concepts", "cache_invalidations")}})
x = PatientRecord("P1", SC.T0, tuple(evs))
from md04bfix.record_fix import FixRecord
a, b = FixRecord("P1", SC.T0, tuple(evs)), FixRecord("P1", SC.T0 + timedelta(minutes=60), tuple(evs))
rows.append({"concept_hash_same_events_diff_as_of_equal": a.concept_hash("s") == b.concept_hash("s"), "fact_equal": a.fact("s") == b.fact("s")})
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=False)
(out / "repro_t0t1.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(json.dumps(rows, ensure_ascii=False))
