"""테스트 공통: 데이터 차단 가드 설치(공식 원본 대용량 파일도 차단) + 합성 근거 생성기. 합성 환자만 — 실데이터 경로 없음."""
import sys
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT.parent
for p in (ROOT, EXP / "exp_do02_common"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from ontology import data_guard  # noqa: E402

data_guard.install(block_official_raw=True)

from contract import (AssertionStatus, ClinicalEvidence, MappingStatus, PermittedUse, TimeAvailability,  # noqa: E402
                      ValidationStatus)

T0 = datetime(2100, 1, 1, 12, 0, tzinfo=timezone.utc)      # 합성 판단 시점(가상 연도)


def t(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def ev(eid, concept_id, ctype="Symptom", status="PRESENT", avail=-60, ta="AVAILABLE_AS_OF", mapping="EXACT_MATCH", source=None,
       source_type="ED_TRIAGE_CC", laterality=None, temporality="CURRENT", experiencer="PATIENT", observed=None, documented=None,
       provenance=None):
    """합성 ClinicalEvidence. avail=None 이면 available_at 없음. 분 단위 상대 시각(T0 기준)."""
    a = t(avail) if avail is not None else None
    return ClinicalEvidence(
        evidence_id=eid, concept_id=concept_id, concept_type=ctype, concept_name=concept_id, original_concept=f"synthetic:{concept_id}",
        assertion_status=AssertionStatus(status), time_availability=TimeAvailability(ta),
        observed_at=t(observed) if observed is not None else a, documented_at=t(documented) if documented is not None else a,
        available_at=a, source_id=source or f"SYN-DOC-{eid}", source_type=source_type, ontology_version="do02b-test",
        mapping_status=MappingStatus(mapping), validation_status=ValidationStatus.SYNTHETIC_TEST_ONLY,
        permitted_use=PermittedUse.ACTIVE_FOR_REASONING, provenance=dict(provenance or {"extraction_method": "SYNTHETIC_FIXTURE"}),
        temporality=temporality, experiencer=experiencer, laterality=laterality)


@lru_cache(maxsize=1)
def core_store():
    from ontology.migrate_relations import build_core_store
    return build_core_store()


@lru_cache(maxsize=1)
def full_store():
    from ontology.builder import build_store
    return build_store()


def fresh_full_store():
    from ontology.builder import build_store
    return build_store()[0]
