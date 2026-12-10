"""테스트 공통: (1) 실데이터 차단 가드(02A·02B 재사용, 감사 훅 — 해제 불가) 설치 (2) R1 테스트 프로세스 표식 (3) 합성 헬퍼.
합성 입력만 쓴다. 이 파일을 import 한 프로세스에서는 run_r1 실행기가 무조건 거부한다(이중 장치: 표식 + unittest 모듈 감지 + 가드 감지)."""
import os
import sys
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
os.environ["DO03A_R1_UNDER_TEST"] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from r1 import _paths  # noqa: E402,F401
from md03a.guards import install_all  # noqa: E402

install_all()

from r1.copd_mapping import DiagnosisRecord, StandardMappingTable  # noqa: E402
from r1.structural import StructCase  # noqa: E402

UTC = timezone.utc
BASE = datetime(2100, 1, 1, 8, 0, tzinfo=UTC)


@lru_cache(maxsize=1)
def core():
    from md03a.module_loader import default_modules, index_modules
    from ontology.migrate_relations import build_core_store
    store, _ = build_core_store()
    return store, index_modules(store, default_modules())


@lru_cache(maxsize=1)
def table():
    return StandardMappingTable()


def iso(m):
    return (BASE + timedelta(minutes=m)).isoformat()


def row(key, i, c, m, lag=0, **k):
    return dict(case_key=key, row_id=str(i), concept=c, performed_at=iso(m), available_at=iso(m + lag), **k)


def dx(key, code, system="ICD10CM", days_before=400, src="HOSP_DIAGNOSES_ICD", enc="prior_adm_0", **k):
    t = BASE - timedelta(days=days_before)
    return DiagnosisRecord(patient_key=key, source_record_key=f"{key}:{enc}:{code}", code_system=system, original_code=code,
                           available_at=t, source_type=src, encounter_key=enc, **k)


def case(key="syn_a", rows=(), records=(), ctpa_min=240):
    return StructCase(key, BASE, BASE + timedelta(minutes=ctpa_min) - timedelta(seconds=1), tuple(rows), tuple(records))


def pipeline(c, T=None, variant="LOCAL_TERM_CONFIRMED", with_hypothesis=False, extra_r1=()):
    """합성 사례 → (변환, KG, 모듈 판단, M0 입력). 03A·02B 재사용 경로 그대로."""
    from md03a.integration import run_modules
    from ontology.patient_kg import build_patient_kg, to_m3_inputs
    from r1.structural import convert_case, current_encounter
    store, mis = core()
    T = T or c.t1
    cv = convert_case(c, T, table(), variant, with_hypothesis=with_hypothesis, extra_r1=tuple(extra_r1))
    kg = build_patient_kg(store, c.case_key, current_encounter(c.case_key), T, cv.legacy, cv.hypotheses, cv.measurements)
    return cv, kg, run_modules(store, mis, kg), to_m3_inputs(store, kg)


def roles(a):
    return {i.role for i in a.supporting_evidence}


def active_states(a):
    return set(a.temporal_information["active_states"])
