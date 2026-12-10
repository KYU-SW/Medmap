"""테스트 공통: 실데이터 차단 가드를 첫 동작으로 설치(02A·02B 가드 재사용 + md04 실데이터 실행기 거부) 후 헬퍼 제공. 합성 입력만."""
import os
import sys
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from md04 import _paths  # noqa: E402,F401
from md03a.guards import install_all  # noqa: E402

install_all()


@lru_cache(maxsize=1)
def core03a():
    from md03a.module_loader import default_modules, index_modules
    from ontology.migrate_relations import build_core_store
    store, _ = build_core_store()
    return store, index_modules(store, default_modules())


@lru_cache(maxsize=1)
def core_modules():
    from md04.adapter03a import module_from_03a
    store, mis = core03a()
    return tuple(module_from_03a(store, mi) for mi in mis)


def scenarios03a():
    import importlib.util
    name = "do03a_synthetic_scenarios"
    if name not in sys.modules:                       # 이름 충돌(exp03 scenarios.py) 방지: 파일 경로로 로드
        spec = importlib.util.spec_from_file_location(name, _paths.D03A / "scenarios" / "synthetic_scenarios.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    mod = sys.modules[name]
    scenarios, variants = mod.scenarios, mod.variants
    allv = {s.sid: s for s in scenarios()} | variants()
    return allv


def kg_of(s, store=None):
    from ontology.patient_kg import build_patient_kg
    store = store or core03a()[0]
    return build_patient_kg(store, f"SYN-{s.sid}", f"ENC-{s.sid}", s.as_of, s.evidences, s.hypotheses, s.measurements)
