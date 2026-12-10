"""의사 승인 환자 기록(medmap-patient-visit-record/v1) → HL7 FHIR R4 Bundle(type=collection).

목적: 병원 전산(EHR)·다른 앱과 주고받을 수 있는 표준 형식으로 내보내기. 시연 저장소의 합성 환자(SYN-0000)만 다룬다.
대응(사람이 정한 것만, 모르면 글자만 남김 — 코드를 지어내지 않는다):
  Patient    ← patient(id·표시 이름) · 합성 자료 표시(meta.tag)
  Encounter  ← visit(날짜·초진/재진) · 외래(AMB)
  Condition  ← confirmed(확정) · unconfirmed(의심·검사 중 = provisional) · ruled_out(배제 = refuted) · known(원래 있던 병 = 문제 목록)
               코드: 아래 ICD10 표에 있는 이름만 ICD-10(WHO) 코드를 붙이고, 나머지는 code.text 만
  Observation← symptoms(환자가 말한 증상, '있음') — 통합 증상 어휘(symptom_vocab89.json)에 HPO 코드가 있으면 붙임
             ← tests(결과가 나온 검사) — 쉬운 말 결과 문자열
  CarePlan   ← care_plan.guidelines(의사가 승인한 관리 지침)
검증: 시험에서 HL7 공식 FHIR R4 JSON 스키마(fhir.schema.json)로 Bundle 전체를 검사한다(integration/tests/test_fhir_export.py)."""
from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path

NS = uuid.UUID("6f1f3c1e-6b5d-4b8e-9a59-89a1d0c0f001")   # 결정적 UUID 이름공간(같은 기록 → 같은 fullUrl)
ICD10 = {   # 상담 화면 진단 이름 → ICD-10(WHO) — 질환이 특정되지 않으면 '상세불명' 코드
    "폐색전증": ("I26.9", "Pulmonary embolism without acute cor pulmonale"),
    "COPD 급성 악화": ("J44.1", "Chronic obstructive pulmonary disease with acute exacerbation, unspecified"),
    "COPD": ("J44.9", "Chronic obstructive pulmonary disease, unspecified"),
    "지역사회 획득 폐렴": ("J18.9", "Pneumonia, unspecified"),
    "심부전": ("I50.9", "Heart failure, unspecified"),
    "급성 심근경색": ("I21.9", "Acute myocardial infarction, unspecified"),
    "폐암": ("C34.9", "Malignant neoplasm of bronchus or lung, unspecified"),
}
ICD10_SYSTEM = "http://hl7.org/fhir/sid/icd-10"
HPO_SYSTEM = "http://human-phenotype-ontology.org"
VOCAB = Path(__file__).resolve().parents[2] / "medmap-web" / "src" / "generated" / "symptom_vocab89.json"


@lru_cache(maxsize=1)
def _vocab() -> dict:
    try:
        return json.loads(VOCAB.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"alias": {}, "concepts": {}}


def _hpo_of(name: str) -> str | None:
    v = _vocab()
    cid = v["alias"].get("".join(str(name).split()).lower())
    return (v["concepts"].get(cid) or {}).get("hpo") if cid else None


def _uid(*parts) -> str:
    return f"urn:uuid:{uuid.uuid5(NS, '|'.join(map(str, parts)))}"


def _cc(text: str, coding: list | None = None) -> dict:
    out = {"text": text}
    if coding:
        out["coding"] = coding
    return out


def _condition(pid, enc, name, plain, ver, cat, clinical="active"):
    code = ICD10.get(name)
    res = {"resourceType": "Condition",
           "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical", "code": clinical}]},
           "verificationStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status", "code": ver}]},
           "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category", "code": cat}]}],
           "code": _cc(name, [{"system": ICD10_SYSTEM, "code": code[0], "display": code[1]}] if code else None),
           "subject": {"reference": pid}}
    if enc:
        res["encounter"] = {"reference": enc}
    if plain:
        res["note"] = [{"text": plain}]
    if ver == "refuted":
        res.pop("clinicalStatus")   # FHIR 규칙(con-5): 배제(refuted)면 clinicalStatus 를 두지 않는다
    return res


def bundle(record: dict, approved_by: str | None = None, saved_at: str | None = None) -> dict:
    p = record.get("patient") or {}
    v = record.get("visit") or {}
    key = (p.get("id"), v.get("visit_id"))
    entries = []

    def add(res, *k):
        url = _uid(*key, *k)
        res["id"] = url.split(":")[-1]
        entries.append({"fullUrl": url, "resource": res})
        return url

    pid = add({"resourceType": "Patient", "meta": {"tag": [{"system": "urn:medmap:data-origin", "code": "SYNTHETIC", "display": "합성 환자(시연)"}]},
               "identifier": [{"system": "urn:medmap:synthetic-patient", "value": str(p.get("id"))}],
               "name": [{"text": str(p.get("name") or "")}]}, "patient")
    enc = add({"resourceType": "Encounter", "status": "finished",
               "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB", "display": "ambulatory"},
               "type": [_cc({"FIRST": "초진", "RESULT": "검사 결과 확인 방문", "REVISIT": "재진"}.get(v.get("kind"), str(v.get("kind"))))],
               "subject": {"reference": pid}, "period": {"start": str(v.get("date"))}}, "encounter")
    for c in record.get("confirmed") or []:
        add(_condition(pid, enc, c["name"], c.get("plain"), "confirmed", "encounter-diagnosis"), "dx", c["name"])
    for c in record.get("unconfirmed") or []:
        add(_condition(pid, enc, c["name"], c.get("plain"), "provisional", "encounter-diagnosis"), "pdx", c["name"])
    for c in record.get("ruled_out") or []:
        add(_condition(pid, enc, c["name"], c.get("plain"), "refuted", "encounter-diagnosis"), "rdx", c["name"])
    for c in record.get("known") or []:
        add(_condition(pid, None, c["name"], c.get("plain"), "confirmed", "problem-list-item"), "known", c["name"])
    for s in record.get("symptoms") or []:
        hpo = _hpo_of(s["name"])
        obs = {"resourceType": "Observation", "status": "final",
               "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "survey"}]}],
               "code": _cc(s["name"], [{"system": HPO_SYSTEM, "code": hpo}] if hpo else None),
               "subject": {"reference": pid}, "encounter": {"reference": enc}, "valueBoolean": True}
        if s.get("detail"):
            obs["note"] = [{"text": s["detail"]}]
        add(obs, "sym", s["name"])
    for t in record.get("tests") or []:
        if not t.get("result"):
            continue
        add({"resourceType": "Observation", "status": "final", "code": _cc(t["title"]),
             "subject": {"reference": pid}, "encounter": {"reference": enc}, "valueString": t["result"]}, "test", t["title"])
    gl = (record.get("care_plan") or {}).get("guidelines") or []
    if gl:
        add({"resourceType": "CarePlan", "status": "active", "intent": "plan", "title": "의사가 승인한 관리 지침",
             "subject": {"reference": pid}, "encounter": {"reference": enc},
             "activity": [{"detail": {"status": "scheduled", "description": g.get("plain") or g.get("type")}} for g in gl]}, "careplan")
    out = {"resourceType": "Bundle", "type": "collection", "entry": entries,
           "meta": {"tag": [{"system": "urn:medmap:data-origin", "code": "SYNTHETIC"}]}}
    if saved_at:
        out["timestamp"] = saved_at
    if approved_by:
        out["meta"]["tag"].append({"system": "urn:medmap:approved-by", "code": "DOCTOR_APPROVED", "display": str(approved_by)[:40]})
    return out
