"""병목 탐색(합성): 큰 무작위 그래프에서 시간만 바뀐 두 번째 단계의 TEMP-B3·B6s 프로파일."""
import cProfile, pstats, sys, time, io
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: F401
import cases_04b as CB
from md04bfix import kb_fix as KF, engine_fix as EF
from mdtemp import pipeline_t as PT, inc_t as IT
n_mod, rp = int(sys.argv[1]), int(sys.argv[2])
mods, rec = CB.random_graph(0, n_mod=n_mod, rules_per=rp, density="medium", shared=0.2, cross=0.1)
s = KF.KnowledgeStore(mods); kb = KF.build_kb(s)
raw = lambda k: SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of + timedelta(hours=k), events=rec.events)
st = IT.TempState()
t = time.perf_counter(); r0 = PT.interpret(raw(0)); IT.evaluate(kb, s, r0, st, "TEMP-B3"); print("rules", len(kb.rules), "events", len(rec.events), "step0 B3", round(time.perf_counter() - t, 3))
r1 = PT.interpret(raw(1))
for name, fn in (("B3", lambda: IT.evaluate(kb, s, r1, st, "TEMP-B3")), ("B6s", lambda: EF.evaluate(kb, s, r1, "04B-B6s"))):
    pr = cProfile.Profile(); t = time.perf_counter(); pr.enable(); fn(); pr.disable(); dt = time.perf_counter() - t
    b = io.StringIO(); pstats.Stats(pr, stream=b).sort_stats("cumulative").print_stats(22); print(name, round(dt, 3), st.log if name == "B3" else ""); print("\n".join(b.getvalue().splitlines()[6:34]))
t = time.perf_counter(); PT.interpret(raw(2)); print("pipeline interpret", round(time.perf_counter() - t, 4))
