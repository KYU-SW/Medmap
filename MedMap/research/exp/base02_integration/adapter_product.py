"""어댑터 B: 제품 세션(medmap-session-v1 / PatientState) → 통합 근거.

제품 코드는 import 만(medmap.evidence.EvidenceCatalog·serialization.deserialize_session — 수정 없음). 세션 JSON 에는 시각이 없으므로
호출자가 '시스템이 이 세션을 받은 시각'(received_at)을 준다(관측 시각은 모름 = None, 임의 대체 금지).

상태 대응: POSITIVE → PRESENT, NEGATIVE → ABSENT, VALUE → VALUE(값 ID 배열 원형 보존, 범주 값은 축소하지 않음),
  NOT_APPLICABLE → NOT_APPLICABLE, UNKNOWN(환자 모름) → PATIENT_UNKNOWN, 키 없음(UNASKED) → include_not_asked=True 일 때만 NOT_ASKED 근거.
initial_evidence(시작 증상)는 POSITIVE 답과 같은 사건으로 표시(provenance initial=True).
"""
from __future__ import annotations

from datetime import datetime

import b02paths  # noqa: F401
import mapping_tables as M
import ucontract as U
from contract import MappingStatus as MS

SOURCE_VERSION = "MedMap product medmap-session-v1 (DDXPlus release_evidences)"
STATE = {"POSITIVE": "PRESENT", "NEGATIVE": "ABSENT", "VALUE": "VALUE", "NOT_APPLICABLE": "NOT_APPLICABLE", "UNKNOWN": "PATIENT_UNKNOWN"}


def _catalog():
    from medmap.evidence import EvidenceCatalog
    return EvidenceCatalog()


def convert(session: dict, *, patient_key: str, encounter_key: str | None, session_id: str, received_at: datetime, include_not_asked: bool = False,
            catalog=None) -> list:
    from medmap.serialization import deserialize_session
    if received_at is None or received_at.tzinfo is None:
        raise U.ContractError("received_at 필요(tz)")
    cat = catalog or _catalog()
    snap = deserialize_session(session, cat)                       # 제품 계약 검사를 그대로 통과해야 함
    ps = snap.state
    out = []
    base = dict(patient_key=patient_key, encounter_key=encounter_key, source_type="PRODUCT_SESSION", source_version=SOURCE_VERSION, available_at=received_at,
                documented_at=received_at)

    def ev(eid, st, values=(), initial=False):
        q = cat.question(eid)
        ctype, tbasis = M.ddx_concept_type(eid)
        prov = {"question_en": q.text, "answer_type": q.answer_type, "parent_id": q.parent_id, "concept_type_basis": tbasis, "initial": initial}
        extra = {}
        if ctype == "FamilyHistory" and st in ("PRESENT", "ABSENT"):
            # 가족력 문항: '가족에게 있음' 은 환자 소견이 아님 → OTHER_PERSON(경험자 FAMILY), 'NEGATIVE' 는 가족력 없음 진술 → ABSENT 유지(경험자 FAMILY)
            extra = {"experiencer": "FAMILY"}
            st = "OTHER_PERSON" if st == "PRESENT" else st
        if eid in M.DDXPLUS_TO_ENGINE and st in ("PRESENT", "ABSENT"):
            cid, _ = M.DDXPLUS_TO_ENGINE[eid]
            return U.make(evidence_id=f"{session_id}:{eid}", source_record_key=f"{session_id}:{eid}", clinical_event_key=f"{session_id}:{eid}",
                          concept_id=cid, concept_type=ctype, mapping=MS.EXACT_MATCH, info_state=st, source_raw={"question_id": eid, "kind": st},
                          usability="ENGINE_INPUT", mapping_basis=M.ENGINE_BASIS, original_code=eid, code_system="DDXPLUS", values=values,
                          extra_provenance=prov, **base, **extra)
        return U.make(evidence_id=f"{session_id}:{eid}", source_record_key=f"{session_id}:{eid}", clinical_event_key=f"{session_id}:{eid}",
                      concept_id=f"DDXPLUS:{eid}", concept_type=ctype, mapping=MS.EXACT_MATCH, info_state=st,
                      source_raw={"question_id": eid, "kind": st, "values": list(values)}, usability="STANDARD_ONLY",
                      mapping_basis="DDXPlus 문항 ID 그대로(엔진 개념 없음)", original_code=eid, code_system="DDXPLUS", values=values,
                      extra_provenance={**prov, "value_labels": {v: q.value_labels.get(v, "") for v in values}}, **base, **extra)
    for eid, a in sorted(ps.answers.items()):
        st = STATE[a.status.value]
        out.append(ev(eid, st, tuple(a.values), initial=(eid == ps.initial_evidence)))
    if ps.initial_evidence not in ps.answers:
        out.append(ev(ps.initial_evidence, "PRESENT", initial=True))
    out.append(U.make(evidence_id=f"{session_id}:age", source_record_key=f"{session_id}:age", concept_id=U.unmapped_id("DEMOGRAPHIC", "AGE_YEARS"),
                      concept_type="Demographic", mapping=MS.UNMAPPED, info_state="VALUE", source_raw={"age": ps.age}, numeric_value=float(ps.age), unit="a",
                      usability="PRESERVED_ONLY", mapping_basis="나이 원값", **base))
    out.append(U.make(evidence_id=f"{session_id}:age65", source_record_key=f"{session_id}:age", concept_id="MM:AGE_OVER_65", concept_type="Demographic",
                      mapping=MS.EXACT_MATCH, info_state="PRESENT" if ps.age > 65 else "ABSENT", source_raw={"age": ps.age}, usability="ENGINE_INPUT",
                      mapping_basis="age>65 결정적 파생(01A 정의)", extra_provenance={"derived_from": f"{session_id}:age"}, **base))
    out.append(U.make(evidence_id=f"{session_id}:sex", source_record_key=f"{session_id}:sex", concept_id=U.unmapped_id("DEMOGRAPHIC", "SEX"),
                      concept_type="Demographic", mapping=MS.UNMAPPED, info_state="VALUE", source_raw={"sex": ps.sex}, values=(ps.sex,),
                      usability="PRESERVED_ONLY", mapping_basis="성별 원값", **base))
    if include_not_asked:
        for eid in cat.selectable_ids():
            if eid not in ps.answers and eid != ps.initial_evidence:
                out.append(ev(eid, "NOT_ASKED"))
    return out
