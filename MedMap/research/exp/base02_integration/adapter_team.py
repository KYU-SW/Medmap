"""어댑터 A: 팀 앱(Medmap_minwoo) 구조화 의료정보 → 통합 근거(R1EvidenceV2).

입력 = 팀 추출기 출력 형식(apps/web/src/intake/extractor.ts 의 IntakeExtraction) + 기록 단위 겉봉:
  {"schema": "team-intake-record-v1", "patient_key", "encounter_key", "record_id", "recorded_at"(ISO, tz), "extraction": IntakeExtraction}
팀 원본 코드·매핑표는 수정하지 않는다. 증상 → DDXPlus 는 TRACK B mm2_symptom_ddxplus.json, 과거력 → DDXPlus 는 mm2_history_profile_ddxplus.json(읽기만).

규칙
  - present/absent/uncertain → PRESENT/ABSENT/UNCERTAIN. 시작(onset)·강도·빈도·추세·부위·원문은 provenance 에 보존(onset_date 는 증상 시작 진술이지 관측 시각이 아님).
  - 관측·가용 시각 = 기록 시각(recorded_at). 기록 시각이 없으면 가용 시각 None(TIME_UNCERTAIN — 엔진 입력 불가).
  - 타인 증상(others_symptoms) → OTHER_PERSON, 경험자 FAMILY(가족어) / OTHER. 환자 증상으로 넣지 않는다.
  - 과거력 → PAST. 약 → 복용 시점 미확인(provenance temporality_unverified). 알레르기·흡연·음주·임신 → 각 개념 종류. 인식 못 한 조각 → 미매핑 보존.
  - 증상 → DDXPlus → (DDXPLUS_TO_ENGINE 에 있으면) 엔진 개념 EXACT. CONFLICT·UNMAPPED 는 미매핑 보존(원 이름 유지).
"""
from __future__ import annotations

from datetime import datetime

import b02paths  # noqa: F401
import mapping_tables as M
import ucontract as U
from contract import MappingStatus as MS

SOURCE_VERSION = "Medmap_minwoo extractor.ts IntakeExtraction (팀 저장소, 형식 기준)"
STATUS = {"present": "PRESENT", "absent": "ABSENT", "uncertain": "UNCERTAIN"}


def _t(s):
    if not s:
        return None
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise U.ContractError("recorded_at 시간대 없음 — 추정하지 않음")
    return d


def convert(rec: dict) -> list:
    if rec.get("schema") != "team-intake-record-v1":
        raise U.ContractError("schema")
    pk, enc, rid = rec["patient_key"], rec.get("encounter_key"), rec["record_id"]
    t = _t(rec.get("recorded_at"))
    x = rec["extraction"]
    sym_map, sym_sha = M.track_b_symptom_map()
    hx_map, hx_sha = M.track_b_history_map()
    out = []
    base = dict(patient_key=pk, encounter_key=enc, source_type="TEAM_APP_INTAKE", source_version=SOURCE_VERSION, observed_at=t, available_at=t,
                documented_at=t)

    def add(i, **kw):
        out.append(U.make(evidence_id=f"{rid}:{i}", source_record_key=f"{rid}:{i}", clinical_event_key=f"{rid}:{i}", **base, **kw))

    for i, s in enumerate(x.get("symptoms", [])):
        st = STATUS.get(s.get("status"))
        if st is None:
            raise U.ContractError(f"symptom status {s.get('status')}")
        name = s["name"]
        m = sym_map.get(name)
        eid = (m or {}).get("evidence_id")
        detail = {k: s.get(k) for k in ("body_site", "onset", "onset_date", "severity", "frequency", "trend", "source_text")}
        if eid and eid in M.DDXPLUS_TO_ENGINE:
            cid, ctype = M.DDXPLUS_TO_ENGINE[eid]
            add(f"sym{i}", concept_id=cid, concept_type=ctype, mapping=MS.EXACT_MATCH, info_state=st, source_raw=name, usability="ENGINE_INPUT",
                mapping_basis=f"TRACK_B mm2_symptom_ddxplus({sym_sha[:12]}) {name}->{eid} + {M.ENGINE_BASIS}", original_code=eid, code_system="DDXPLUS",
                extra_provenance={"symptom_detail": detail, "many_to_one": m.get("many_to_one")})
        elif eid:
            add(f"sym{i}", concept_id=f"DDXPLUS:{eid}", concept_type="Symptom", mapping=MS.EXACT_MATCH if not m.get("many_to_one") else MS.BROAD_MATCH,
                info_state=st, source_raw=name, usability="STANDARD_ONLY", mapping_basis=f"TRACK_B mm2_symptom_ddxplus({sym_sha[:12]}) {name}->{eid}",
                original_code=eid, code_system="DDXPLUS", extra_provenance={"symptom_detail": detail, "many_to_one": m.get("many_to_one")})
        else:
            add(f"sym{i}", concept_id=U.unmapped_id("TEAM_SYMPTOM", name), concept_type="Symptom", mapping=MS.UNMAPPED, info_state=st, source_raw=name,
                usability="PRESERVED_ONLY", mapping_basis=f"TRACK_B mm2_symptom_ddxplus({sym_sha[:12]}) source={(m or {}).get('source', 'NOT_IN_TABLE')}",
                extra_provenance={"symptom_detail": detail})
    for i, o in enumerate(x.get("others_symptoms", [])):
        who = "FAMILY" if M.FAMILY_WORDS.search(o.get("person") or "") else "OTHER"
        add(f"oth{i}", concept_id=U.unmapped_id("TEAM_OTHER_PERSON_SYMPTOM", o["symptom"]), concept_type="FamilyHistory" if who == "FAMILY" else "Exposure",
            mapping=MS.UNMAPPED, info_state="OTHER_PERSON", experiencer=who, source_raw=o, usability="PRESERVED_ONLY",
            mapping_basis="타인 증상 — 환자 소견 아님")
    for i, h in enumerate(x.get("medical_history", [])):
        m = hx_map.get(h)
        if m:
            add(f"hx{i}", concept_id=f"DDXPLUS:{m['evidence_id']}", concept_type="MedicalHistory", mapping=MS.EXACT_MATCH, info_state="PAST", source_raw=h,
                usability="STANDARD_ONLY", mapping_basis=f"TRACK_B mm2_history_profile_ddxplus({hx_sha[:12]})", original_code=m["evidence_id"],
                code_system="DDXPLUS", extra_provenance={"self_reported": True})
        else:
            add(f"hx{i}", concept_id=U.unmapped_id("TEAM_HISTORY", h), concept_type="MedicalHistory", mapping=MS.UNMAPPED, info_state="PAST", source_raw=h,
                usability="PRESERVED_ONLY", mapping_basis="과거력 매핑표에 없음", extra_provenance={"self_reported": True})
    for i, d in enumerate(x.get("medications", [])):
        add(f"med{i}", concept_id=U.unmapped_id("TEAM_MEDICATION", d), concept_type="Medication", mapping=MS.UNMAPPED, info_state="PRESENT", temporality="UNKNOWN",
            source_raw=d, usability="PRESERVED_ONLY", mapping_basis="약 이름 표준화(RxNorm) 미구현", extra_provenance={"temporality_unverified": True})
    for i, a in enumerate(x.get("allergies", [])):
        add(f"alg{i}", concept_id=U.unmapped_id("TEAM_ALLERGY", a), concept_type="MedicalHistory", mapping=MS.UNMAPPED, info_state="PRESENT", source_raw=a,
            usability="PRESERVED_ONLY", mapping_basis="알레르기 표준화 미구현", extra_provenance={"subtype": "ALLERGY"})
    pr = x.get("profile") or {}
    if pr.get("age") is not None:
        add("age", concept_id=U.unmapped_id("DEMOGRAPHIC", "AGE_YEARS"), concept_type="Demographic", mapping=MS.UNMAPPED, info_state="VALUE",
            source_raw={"age": pr["age"]}, numeric_value=float(pr["age"]), unit="a", usability="PRESERVED_ONLY", mapping_basis="나이 원값(개념 연결은 MM:AGE_OVER_65 파생)")
        add("age65", concept_id="MM:AGE_OVER_65", concept_type="Demographic", mapping=MS.EXACT_MATCH, info_state="PRESENT" if pr["age"] > 65 else "ABSENT",
            source_raw={"age": pr["age"]}, usability="ENGINE_INPUT", mapping_basis="age>65 결정적 파생(01A 와 같은 정의)", extra_provenance={"derived_from": f"{rid}:age"})
    for key, ctype, states in (("sex", "Demographic", {"female": "VALUE", "male": "VALUE"}),
                               ("pregnancy", "Demographic", {"yes": "PRESENT", "no": "ABSENT", "unknown": "PATIENT_UNKNOWN"}),
                               ("smoking", "LifestyleFactor", {"current": "PRESENT", "former": "PAST", "never": "ABSENT"}),
                               ("drinking", "LifestyleFactor", {"yes": "PRESENT", "no": "ABSENT"})):
        v = pr.get(key)
        if v is None:
            continue
        add(key, concept_id=U.unmapped_id("TEAM_PROFILE", key.upper()), concept_type=ctype, mapping=MS.UNMAPPED, info_state=states[v], source_raw={key: v},
            values=(v,) if states[v] == "VALUE" else (), usability="PRESERVED_ONLY", mapping_basis="프로필 개념 표준화 미구현")
    for i, f in enumerate(x.get("unrecognized_fragments", [])):
        add(f"frag{i}", concept_id=U.unmapped_id("TEAM_UNRECOGNIZED", f), concept_type="UnstructuredText", mapping=MS.UNMAPPED, info_state="UNCERTAIN",
            source_raw=f, usability="PRESERVED_ONLY", mapping_basis="추출기가 인식하지 못한 조각")
    return out
