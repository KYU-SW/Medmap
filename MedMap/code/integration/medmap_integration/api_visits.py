"""방문별 진료 기록 저장(연구용 시연 저장소). 원본 medmap/api.py 수정 없음 — app.py 에서 붙인다.

환자 MedMap 데이터셋 = 환자 1명의 방문 목록. 방문마다 기록 두 종류를 따로 둔다.
- PATIENT: 환자에게 공개되는 진료 기록(쉬운 말). 의사 승인(approved_by) 없으면 저장 거부.
- DOCTOR: 의사 내부 기록(소견·판단·검사·대화에서 연결한 발화). 환자 앱 경로로는 내보내지 않는다.

규칙
- 덮어쓰지 않는다: 같은 방문·같은 종류에 새 내용이 오면 version 을 하나 올려 뒤에 붙인다(수정 이력 보존).
- 중복 저장 방지: 내용(content)의 SHA-256 이 마지막 판과 같으면 저장하지 않고 DUPLICATE 로 답한다.
- 합성 환자만: patient_id 가 SYN-0000 형식이 아니면 거부(실제 환자 자료를 이 시연 저장소에 넣지 않게).
- 저장 위치(V9): 기본 = SQLite(store_sqlite.py, MEDMAP_DB_PATH 또는 MEDMAP_VISIT_STORE/medmap.sqlite3, 트랜잭션·외래키).
  MEDMAP_STORE_BACKEND=json 이면 V8 방식(MEDMAP_VISIT_STORE 아래 환자별 JSON 파일 1개, 서버 프로세스 안 잠금)으로 되돌린다.

이것은 시연용 파일 저장소다. 친구 환자 앱(MM2) 데이터베이스와 연결된 것이 아니다(연결 계약은 CONSULT_DEMO.md §6).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import store_sqlite as db

router = APIRouter()
_LOCK = threading.Lock()
PID_RE = re.compile(r"^SYN-\d{4}$")
VID_RE = re.compile(r"^V-\d{8}-[A-Za-z0-9]{1,16}$")
KINDS = ("PATIENT", "DOCTOR")


def _store_dir() -> Path:
    default = Path(__file__).resolve().parents[1] / ".demo_visit_store"
    return Path(os.environ.get("MEDMAP_VISIT_STORE", str(default)))


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def digest(content: Any) -> str:
    raw = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _path(pid: str) -> Path:
    return _store_dir() / f"{pid}.json"


def _load(pid: str) -> dict:
    if db.backend() == "sqlite":
        return db.load_visits_dict(pid)
    p = _path(pid)
    if not p.is_file():
        return {"patient_id": pid, "visits": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def _save(pid: str, data: dict) -> None:
    # 임시 파일에 다 쓴 뒤 교체(쓰다 실패해도 기존 파일이 잘리지 않게)
    d = _store_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{pid}.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    json.loads(tmp.read_text(encoding="utf-8"))
    os.replace(tmp, _path(pid))


class VisitMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_no: int = Field(ge=1)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    kind: Literal["FIRST", "RESULT", "REVISIT"]


class RecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_kind: Literal["PATIENT", "DOCTOR"]
    visit: VisitMeta
    content: dict
    approved_by: str | None = Field(default=None, max_length=40)


def _summary(v: dict, kinds=KINDS) -> dict:
    out = {"visit_id": v["visit_id"], "visit_no": v["visit_no"], "date": v["date"], "kind": v["kind"]}
    for k in kinds:
        versions = v["records"].get(k, [])
        out[k.lower()] = ({**versions[-1], "n_versions": len(versions)} if versions else None)
    return out


@router.post("/v1/integration/visits/{patient_id}/{visit_id}/records")
def save_record(patient_id: str, visit_id: str, body: RecordIn):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 저장소는 합성 환자(SYN-0000)만 받습니다")
    if not VID_RE.match(visit_id):
        return _err(422, "BAD_VISIT_ID", "visit_id 형식: V-YYYYMMDD-문자")
    if body.record_kind == "PATIENT" and not (body.approved_by or "").strip():
        return _err(422, "APPROVAL_REQUIRED", "환자 공개 기록은 의사 승인 후에만 저장합니다")
    h = digest(body.content)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if db.backend() == "sqlite":
        try:
            r = db.save_record(patient_id, visit_id, body.record_kind, body.visit.model_dump(), body.content, body.approved_by, h)
        except db.VisitMetaConflict:
            return _err(409, "VISIT_META_CONFLICT", "같은 visit_id 에 다른 방문 정보가 왔습니다")
        return {"visit_id": visit_id, "record_kind": body.record_kind, **r}
    with _LOCK:
        data = _load(patient_id)
        v = data["visits"].get(visit_id)
        if v is None:
            v = {"visit_id": visit_id, **body.visit.model_dump(), "records": {}}
            data["visits"][visit_id] = v
        elif (v["visit_no"], v["date"], v["kind"]) != (body.visit.visit_no, body.visit.date, body.visit.kind):
            return _err(409, "VISIT_META_CONFLICT", "같은 visit_id 에 다른 방문 정보가 왔습니다")
        versions = v["records"].setdefault(body.record_kind, [])
        if versions and versions[-1]["sha256"] == h:
            return {"status": "DUPLICATE", "visit_id": visit_id, "record_kind": body.record_kind, "version": versions[-1]["version"], "sha256": h}
        entry = {"version": len(versions) + 1, "sha256": h, "saved_at": now, "approved_by": body.approved_by, "content": body.content}
        versions.append(entry)
        _save(patient_id, data)
    return {"status": "SAVED", "visit_id": visit_id, "record_kind": body.record_kind, "version": entry["version"], "sha256": h, "saved_at": now}


@router.get("/v1/integration/visits/{patient_id}")
def list_visits(patient_id: str):
    """의사 화면용: 방문별 최신 판(환자 공개 + 의사 내부)과 판 수."""
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 저장소는 합성 환자(SYN-0000)만 받습니다")
    with _LOCK:
        data = _load(patient_id)
    visits = sorted(data["visits"].values(), key=lambda v: (v["date"], v["visit_no"]))
    return {"patient_id": patient_id, "store": "SQLITE" if db.backend() == "sqlite" else "DEMO_FILE_STORE", "visits": [_summary(v) for v in visits]}


@router.get("/v1/integration/visits/{patient_id}/{visit_id}/history")
def record_history(patient_id: str, visit_id: str, record_kind: Literal["PATIENT", "DOCTOR"] = "PATIENT"):
    """한 방문 기록의 모든 판(수정 이력)."""
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 저장소는 합성 환자(SYN-0000)만 받습니다")
    with _LOCK:
        v = _load(patient_id)["visits"].get(visit_id)
    if v is None:
        return _err(404, "VISIT_NOT_FOUND", "방문 기록이 없습니다")
    return {"visit_id": visit_id, "record_kind": record_kind, "versions": v["records"].get(record_kind, [])}


@router.get("/v1/integration/visits/{patient_id}/{visit_id}/fhir")
def visit_fhir(patient_id: str, visit_id: str):
    """의사 승인 환자 기록(최신 판) → HL7 FHIR R4 Bundle(표준 형식 내보내기, fhir_export.py). 합성 환자만."""
    from fastapi.responses import JSONResponse
    from . import fhir_export
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 저장소는 합성 환자(SYN-0000)만 받습니다")
    with _LOCK:
        v = _load(patient_id)["visits"].get(visit_id)
    versions = (v or {}).get("records", {}).get("PATIENT") or []
    if not versions:
        return _err(404, "PATIENT_RECORD_NOT_FOUND", "의사가 승인한 환자 기록이 없습니다")
    last = versions[-1]
    return JSONResponse(fhir_export.bundle(last["content"], last.get("approved_by"), last.get("saved_at")), media_type="application/fhir+json")


@router.get("/v1/integration/patient-app/{patient_id}/records")
def patient_app_records(patient_id: str):
    """환자 화면용: 승인된 환자 공개 기록의 최신 판만. 의사 내부 기록은 내보내지 않는다."""
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 저장소는 합성 환자(SYN-0000)만 받습니다")
    with _LOCK:
        data = _load(patient_id)
    visits = sorted(data["visits"].values(), key=lambda v: (v["date"], v["visit_no"]), reverse=True)
    return {"patient_id": patient_id, "records": [_summary(v, ("PATIENT",)) for v in visits if v["records"].get("PATIENT")]}
