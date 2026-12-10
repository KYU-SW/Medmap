"""시험 공용: 합성 MM2 인계 만들기(팀 buildClinicalHandoff 와 같은 counts·digest 규칙). 실제 환자 자료 없음."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1]
ROOT = INTEGRATION.parent
for p in (str(ROOT), str(INTEGRATION)):
    if p not in sys.path:
        sys.path.insert(0, p)

from medmap_integration.mm2_schema import content_digest, count_handoff  # noqa: E402

VECTORS = json.loads((INTEGRATION / "fixtures" / "mm2_vectors_synthetic.json").read_text(encoding="utf-8"))
NUMBER = VECTORS["number"]


def sym(name, status, source_text=None, **extra):
    s = {"name": name, "status": status, "body_site": None, "onset": None, "severity": None,
         "source_text": source_text if source_text is not None else f"[합성:{name}]"}
    s.update(extra)
    return s


def rec(rid, when, symptoms, *, history=None, meds=None, allergies=None, transcript="[합성 원문]", others=None):
    intake = {"symptoms": symptoms, "medications": meds or [], "allergies": allergies or [],
              "unrecognized_fragments": [], "needs_user_confirmation": False}
    if history is not None:
        intake["medical_history"] = history
    if others is not None:
        intake["others_symptoms"] = others
    return {"id": rid, "recordedAt": when, "source": "patient_confirmed_entry", "patientConfirmed": True,
            "transcript": transcript, "intake": intake}


def handoff(records, profile=None, *, hid="hid-test", transport="qr", created="2026-11-21T10:00:00.000Z"):
    records = copy.deepcopy(records)
    times = sorted(r["recordedAt"] for r in records) if records else ["2026-11-21T00:00:00.000Z"]
    h = {"format": "medmap.clinical-handoff", "version": 2, "handoffId": hid, "createdAt": created,
         "transport": transport,
         "recordGroup": {"id": "group-1", "firstRecordedAt": times[0], "lastRecordedAt": times[-1],
                         "recordCount": len(records), "patientConfirmed": True},
         "profile": profile if profile is not None else {"age": 70, "sex": "male"},
         "provenance": {"records": "patient_confirmed_entry", "transcript": "patient_self_report",
                        "medicalHistory": "patient_self_report", "medications": "patient_self_report",
                        "clinicallyVerified": False, "notMentioned": "unknown", "medicationCurrentUse": "unknown"},
         "transcriptIncluded": True, "records": records}
    h["counts"] = count_handoff(records) if records else count_handoff([])
    h["contentDigest"] = content_digest(h)
    return h


def evidence_ids(items):
    return {i.get("question_id") or i.get("evidence_id") for i in items}
