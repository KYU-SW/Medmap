"""테스트 공통: 실데이터 차단 가드(02A·02B 재사용) 설치 + 저장소·모듈·시나리오 실행 헬퍼. 합성 입력만."""
import sys
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from md03a import _paths  # noqa: E402,F401
from md03a.guards import G02A, G02B, install_all  # noqa: E402

install_all()

from md03a.module_loader import default_modules, index_modules  # noqa: E402
from md03a.integration import integrate_m1, integrate_m2, integrate_m3, run_modules  # noqa: E402
from scenarios.synthetic_scenarios import scenarios, variants, ev, copd_hx, EXAC, T0  # noqa: E402,F401
from ontology.patient_kg import build_patient_kg  # noqa: E402


@lru_cache(maxsize=1)
def core():
    from ontology.migrate_relations import build_core_store
    store, _ = build_core_store()
    return store, index_modules(store, default_modules())


def scen(sid):
    allv = {s.sid: s for s in scenarios()} | variants()
    return allv[sid]


def kg_of(s, store=None, pid=None):
    store = store or core()[0]
    return build_patient_kg(store, pid or f"SYN-{s.sid}", f"ENC-{s.sid}", s.as_of, s.evidences, s.hypotheses, s.measurements)


def run(s):
    store, mis = core()
    kg = kg_of(s, store)
    a = run_modules(store, mis, kg)
    return kg, a


def run_evs(evs, hyps=(), ms=(), as_of=None):
    from scenarios.synthetic_scenarios import Scenario
    return run(Scenario("TMP", "tmp", list(evs), list(hyps), list(ms), as_of or T0))
