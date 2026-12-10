"""MM2 구조화 인계(medmap.clinical-handoff v2) 검사 — 팀 clinicalHandoff.ts 의 checkClinicalHandoff·fromWire 규칙을 Python 으로 옮김.

원칙(원본과 동일): 형식·버전 → 항목 형태 → 기록 수·기간 → counts 재계산 → contentDigest(SHA-256, 정렬 키 JSON) 재계산.
하나라도 다르면 거부. 오류에는 code 만(환자 내용 비포함).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

HANDOFF_FORMAT = "medmap.clinical-handoff"
HANDOFF_VERSION = 2
WIRE_FORMAT = "mmh"
STATUSES = ("present", "absent", "uncertain")
TRENDS = {"improving", "worsening", "unchanged"}
STATUS_NAME = ["absent", "present", "uncertain"]
TREND_NAME = {"i": "improving", "w": "worsening", "u": "unchanged"}
COUNT_KEYS = ["records", "symptomObservations", "present", "absent", "uncertain", "othersReports", "medications",
              "allergies", "medicalHistory", "unrecognizedFragments"]
ABSENT = 0
_MISSING = object()


class HandoffSchemaError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _broken(code: str):
    raise HandoffSchemaError(code)


def _is_text(v) -> bool:
    return isinstance(v, str)


def _is_date(v) -> bool:
    if not isinstance(v, str):
        return False
    try:
        datetime.fromisoformat(v.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _is_text_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def canonical(value) -> str:
    """팀 canonical(): 모든 단계에서 키 정렬, undefined(여기서는 키 없음) 제외, 원소는 JSON.stringify."""
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{canonical(value[k])}" for k in sorted(value)) + "}"
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return json.dumps(value)
    _broken("canonical.type")


def content_digest(handoff: dict) -> str:
    body = canonical({"recordGroup": handoff["recordGroup"], "profile": handoff["profile"], "records": handoff["records"]})
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def count_handoff(records: list) -> dict:
    symptoms = [s for r in records for s in r["intake"]["symptoms"]]
    return {
        "records": len(records),
        "symptomObservations": len(symptoms),
        "present": sum(s["status"] == "present" for s in symptoms),
        "absent": sum(s["status"] == "absent" for s in symptoms),
        "uncertain": sum(s["status"] == "uncertain" for s in symptoms),
        "othersReports": sum(len(r["intake"].get("others_symptoms") or []) for r in records),
        "medications": sum(len(r["intake"]["medications"]) for r in records),
        "allergies": sum(len(r["intake"]["allergies"]) for r in records),
        "medicalHistory": sum(len(r["intake"].get("medical_history") or []) for r in records),
        "unrecognizedFragments": sum(len(r["intake"]["unrecognized_fragments"]) for r in records),
    }


def _check_symptom(v) -> None:
    if not isinstance(v, dict):
        _broken("symptom")
    if not _is_text(v.get("name")) or not v["name"].strip():
        _broken("symptom.name")
    if v.get("status") not in STATUSES:
        _broken("symptom.status")
    for key in ("body_site", "onset", "severity"):
        if key not in v or not (v[key] is None or _is_text(v[key])):
            _broken(f"symptom.{key}")
    for key in ("onset_date", "frequency"):
        if key in v and not (v[key] is None or _is_text(v[key])):
            _broken(f"symptom.{key}")
    if v.get("trend") is not None and v["trend"] not in TRENDS:
        _broken("symptom.trend")
    if not _is_text(v.get("source_text")):
        _broken("symptom.source_text")
    if "details" in v and not (isinstance(v["details"], list) and all(_is_text(x) for x in v["details"])):
        _broken("symptom.details")  # V9: 친구 앱 규칙의 특징(악화 요인·퍼지는 곳 등), 선택 항목


def _check_record(v, transcript_included: bool) -> None:
    if not isinstance(v, dict):
        _broken("record")
    if not _is_text(v.get("id")) or not v["id"]:
        _broken("record.id")
    if not _is_date(v.get("recordedAt")):
        _broken("record.recordedAt")
    if v.get("source") != "patient_confirmed_entry" or v.get("patientConfirmed") is not True:
        _broken("record.source")
    if (not _is_text(v.get("transcript"))) if transcript_included else (v.get("transcript") is not None):
        _broken("record.transcript")
    intake = v.get("intake")
    if not isinstance(intake, dict) or not isinstance(intake.get("symptoms"), list):
        _broken("record.intake")
    for s in intake["symptoms"]:
        _check_symptom(s)
    if not _is_text_list(intake.get("medications")) or not _is_text_list(intake.get("allergies")):
        _broken("record.lists")
    if "medical_history" in intake and not _is_text_list(intake["medical_history"]):
        _broken("record.medical_history")
    if not _is_text_list(intake.get("unrecognized_fragments")):
        _broken("record.unrecognized_fragments")
    if not isinstance(intake.get("needs_user_confirmation"), bool):
        _broken("record.needs_user_confirmation")
    if "others_symptoms" in intake:
        others = intake["others_symptoms"]
        if not isinstance(others, list) or not all(
                isinstance(i, dict) and _is_text(i.get("person")) and _is_text(i.get("symptom")) and _is_text(i.get("source_text"))
                for i in others):
            _broken("record.others_symptoms")


_PROFILE_RULES = {
    "age": lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 150,
    "sex": lambda x: x in ("female", "male"),
    "pregnancy": lambda x: x in ("yes", "no", "unknown"),
    "smoking": lambda x: x in ("current", "former", "never"),
    "drinking": lambda x: x in ("yes", "no"),
}


def _check_profile(v) -> None:
    if not isinstance(v, dict):
        _broken("profile")
    for key, item in v.items():
        rule = _PROFILE_RULES.get(key)
        if rule is None or not rule(item):
            _broken(f"profile.{key}")


def check_handoff(value) -> dict:
    """전체 형태(ClinicalHandoffV2) 검사. 통과하면 그대로 돌려준다."""
    if not isinstance(value, dict) or value.get("format") != HANDOFF_FORMAT:
        _broken("format")
    if value.get("version") != HANDOFF_VERSION:
        v = value.get("version")
        _broken("version.newer" if isinstance(v, int) and not isinstance(v, bool) and v > HANDOFF_VERSION else "version")
    if not _is_text(value.get("handoffId")) or not value["handoffId"]:
        _broken("handoffId")
    if not _is_date(value.get("createdAt")):
        _broken("createdAt")
    if value.get("transport") not in ("qr", "encrypted_file", "direct_link"):  # direct_link = 환자 앱 연결로 직접 전송(V8)
        _broken("transport")
    if not isinstance(value.get("transcriptIncluded"), bool):
        _broken("transcriptIncluded")
    prov = value.get("provenance")
    if not isinstance(prov, dict) or prov.get("clinicallyVerified") is not False or prov.get("records") != "patient_confirmed_entry" \
            or prov.get("notMentioned") != "unknown" or prov.get("medicationCurrentUse") != "unknown":
        _broken("provenance")
    _check_profile(value.get("profile"))
    records = value.get("records")
    if not isinstance(records, list) or not records:
        _broken("records")
    for r in records:
        _check_record(r, value["transcriptIncluded"])
    if len({r["id"] for r in records}) != len(records):
        _broken("records.duplicate")
    group = value.get("recordGroup")
    if not isinstance(group, dict) or not _is_text(group.get("id")) or not group["id"] or group.get("patientConfirmed") is not True \
            or not _is_date(group.get("firstRecordedAt")) or not _is_date(group.get("lastRecordedAt")):
        _broken("recordGroup")
    times = sorted(r["recordedAt"] for r in records)
    if group.get("recordCount") != len(records) or group["firstRecordedAt"] != times[0] or group["lastRecordedAt"] != times[-1]:
        _broken("recordGroup.count")
    if canonical(value.get("counts")) != canonical(count_handoff(records)):
        _broken("counts")
    if value.get("contentDigest") != content_digest(value):
        _broken("digest")
    return value


def _list(v, code):
    return v if isinstance(v, list) else _broken(code)


def _restore(v):
    return _MISSING if type(v) is int and v == ABSENT else v     # wire 의 정수 0 = 원래 키 없음(bool·null 과 구분)


def from_wire(value) -> dict:
    """compact wire(f="mmh") → 전체 형태. 팀 fromWire 와 같은 위치·코드 규칙."""
    if not isinstance(value, dict) or value.get("f") != WIRE_FORMAT:
        _broken("wire")
    group = _list(value.get("g"), "wire.group")
    counts = _list(value.get("n"), "wire.counts")
    if len(counts) != len(COUNT_KEYS) or len(group) != 5:
        _broken("wire.counts" if len(counts) != len(COUNT_KEYS) else "wire.group")
    records = []
    for item in _list(value.get("r"), "wire.records"):
        row = _list(item, "wire.record")
        if len(row) != 13:
            _broken("wire.record")
        extra = row[12]
        if isinstance(extra, dict):
            intake = dict(extra)
        elif _restore(extra) is _MISSING:
            intake = {}
        else:
            _broken("wire.extra")
        symptoms = []
        for entry in _list(row[5], "wire.symptoms"):
            cells = _list(entry, "wire.symptom")
            if len(cells) not in (9, 10):
                _broken("wire.symptom")
            status = cells[1]
            if isinstance(status, int) and not isinstance(status, bool):
                if not 0 <= status < 3:
                    _broken("wire.status")
                status = STATUS_NAME[status]
            trend = cells[7]
            trend = TREND_NAME.get(trend, trend) if isinstance(trend, str) else _restore(trend)
            s = {"name": cells[0], "status": status, "body_site": cells[2], "onset": cells[3],
                 "onset_date": _restore(cells[4]), "severity": cells[5], "frequency": _restore(cells[6]),
                 "trend": trend, "source_text": cells[8]}
            if len(cells) == 10:  # V9: 선택 10번째 칸 = details
                s["details"] = cells[9]
            symptoms.append({k: v for k, v in s.items() if v is not _MISSING})
        intake.update({"symptoms": symptoms, "medications": row[6], "allergies": row[7],
                       "medical_history": _restore(row[8]),
                       "others_symptoms": _MISSING if _restore(row[9]) is _MISSING else [
                           {"person": c[0], "symptom": c[1], "source_text": c[2]}
                           for c in (_list(e, "wire.other") for e in _list(row[9], "wire.others"))
                           if len(c) == 3 or _broken("wire.other")],
                       "unrecognized_fragments": row[10], "needs_user_confirmation": row[11]})
        intake = {k: v for k, v in intake.items() if v is not _MISSING}
        records.append({"id": row[0], "recordedAt": row[1], "source": row[2], "patientConfirmed": row[3],
                        "transcript": row[4], "intake": intake})
    return {
        "format": HANDOFF_FORMAT, "version": value.get("v"), "handoffId": value.get("i"), "createdAt": value.get("c"),
        "transport": value.get("t"), "transcriptIncluded": value.get("x"),
        "recordGroup": {"id": group[0], "firstRecordedAt": group[1], "lastRecordedAt": group[2],
                        "recordCount": group[3], "patientConfirmed": group[4]},
        "profile": value.get("p"),
        "provenance": {"records": "patient_confirmed_entry", "transcript": "patient_self_report",
                       "medicalHistory": "patient_self_report", "medications": "patient_self_report",
                       "clinicallyVerified": value.get("o"), "notMentioned": "unknown", "medicationCurrentUse": "unknown"},
        "records": records,
        "counts": dict(zip(COUNT_KEYS, counts)),
        "contentDigest": value.get("d"),
    }


def open_wire_json(text: str, kind: str) -> dict:
    """복호화된 wire JSON 문자열 → 검사 통과한 전체 형태. kind 는 mm_crypto.received_kind 값."""
    try:
        wire = json.loads(text)
    except json.JSONDecodeError:
        _broken("json")
    if isinstance(wire, dict) and wire.get("f") == WIRE_FORMAT and wire.get("v") != HANDOFF_VERSION:
        v = wire.get("v")
        _broken("version.newer" if isinstance(v, int) and v > HANDOFF_VERSION else "version")
    handoff = check_handoff(from_wire(wire))
    if (handoff["transport"] == "qr") != (kind == "handoff_qr"):
        _broken("transport.mismatch")
    return handoff
