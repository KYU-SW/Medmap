"""의사 웹 ↔ 실제 환자 앱(친구 앱) 연결(연구용 시연). 원본 medmap/api.py 수정 없음 — app.py 에서 붙인다.

짝짓기: 의사 웹이 환자별 1회용 연결 코드(8자리, 15분)를 만들고, 환자 앱이 코드를 입력하면 기기 토큰을 받는다.
이후 환자 앱의 모든 요청은 토큰(X-MedMap-Link 헤더)으로만 환자를 정한다(경로에 환자 번호를 받지 않음 → 다른 환자 자료 혼입 차단).
서버에는 토큰의 SHA-256 만 저장한다. 연결 정보·진료 전 자료·치료 기간 기록은 MEDMAP_VISIT_STORE 아래 파일(서버 재시작 후에도 유지).

환자 앱 → 의사 웹
- previsit: 친구 앱의 구조화 인계(MM2 형식 JSON, medmap.clinical-handoff v2) 그대로. 서버가 형식·개수·digest 를 다시 검사(mm2_schema).
- reply: 진료 중 검사 설명에 대한 응답(결정·증상 체크). 같은 환자·같은 방문에 보낸 메시지에만(api_relay 규칙).
- followup: 치료 기간 기록 묶음(증상 기록·복약/생활 체크·받은 안내). 환자 자기보고로만 저장.
의사 웹 → 환자 앱
- inbox: api_relay 의 to-patient 메시지(검사 설명·진료 기록·지침 갱신).
- records: 의사가 승인해 저장한 환자 공개 기록(api_visits)만.
같은 message_id 는 한 번만 받는다(중복 전송 방지).

V9(SQLite 기본, store_sqlite.py): 연결 코드·기기 토큰·진료 전 기록·치료 기간 기록을 테이블에 나눠 저장한다.
- message_id 는 저장이 실제로 성공한 뒤에만 '처리됨'이 된다(V8 은 응답 전 표시 → 거절된 응답을 다시 보내면 DUPLICATE 로 사라짐).
- 보내는 쪽이 patient_id·visit_id 를 적어 보내면 토큰의 환자·현재 방문과 비교해 다르면 409(다른 환자 기록 혼입 차단).
- 연결 해제(revoke): 의사 웹·환자 앱 어느 쪽에서든. 해제된 토큰은 더 쓰지 못한다.
MEDMAP_STORE_BACKEND=json 이면 V8 의 links.json 방식으로 동작한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import api_relay
from . import store_sqlite as db
from .api_visits import PID_RE, VID_RE, _load as load_visits, _store_dir
from . import link_sqlite as L
from .mm2_schema import HandoffSchemaError, check_handoff

router = APIRouter()
_LOCK = threading.Lock()
CODE_TTL = timedelta(minutes=15)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 0/O/1/I 제외


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="seconds")


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _path() -> Path:
    return _store_dir() / "links.json"


def _read() -> dict:
    p = _path()
    if not p.is_file():
        return {"codes": {}, "links": {}, "patients": {}, "seen": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def _write(data: dict) -> None:
    d = _store_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / ".links.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    json.loads(tmp.read_text(encoding="utf-8"))
    os.replace(tmp, _path())


def _h(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _patient(data: dict, pid: str) -> dict:
    return data["patients"].setdefault(pid, {"current_visit": None, "previsit": [], "followup": []})


def _by_token(data: dict, token: str | None):
    if not token:
        return None
    link = data["links"].get(_h(token))
    if not link or link.get("revoked"):
        return None
    return link


def _seen(data: dict, pid: str, message_id: str) -> bool:
    key = f"{pid}:{message_id}"
    if key in data["seen"]:
        return True
    data["seen"][key] = _iso(_now())
    return False


# ---------- 의사 웹 쪽 ----------

@router.post("/v1/integration/link/{patient_id}/code")
def make_code(patient_id: str):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 연결은 합성 환자(SYN-0000)만 받습니다")
    if db.backend() == "sqlite":
        return L.make_code(patient_id)
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    exp = _now() + CODE_TTL
    with _LOCK:
        data = _read()
        data["codes"] = {c: v for c, v in data["codes"].items() if v["expires_at"] > _iso(_now()) and not v.get("used")}
        data["codes"][code] = {"patient_id": patient_id, "expires_at": _iso(exp), "used": False}
        _patient(data, patient_id)
        _write(data)
    return {"code": code, "expires_at": _iso(exp)}


class VisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_id: str | None


@router.put("/v1/integration/link/{patient_id}/visit")
def set_visit(patient_id: str, body: VisitIn):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if body.visit_id is not None and not VID_RE.match(body.visit_id):
        return _err(422, "BAD_VISIT_ID", "visit_id 형식")
    if db.backend() == "sqlite":
        return L.set_visit(patient_id, body.visit_id)
    with _LOCK:
        data = _read()
        _patient(data, patient_id)["current_visit"] = body.visit_id
        _write(data)
    return {"patient_id": patient_id, "current_visit": body.visit_id}


@router.get("/v1/integration/link/{patient_id}/status")
def link_status(patient_id: str):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if db.backend() == "sqlite":
        return L.status(patient_id)
    with _LOCK:
        data = _read()
    devices = [{"link_id": k[:8], "device_label": v.get("device_label"), "claimed_at": v["claimed_at"], "last_seen": v.get("last_seen")}
               for k, v in data["links"].items() if v["patient_id"] == patient_id and not v.get("revoked")]
    p = data["patients"].get(patient_id) or {}
    return {"patient_id": patient_id, "linked": bool(devices), "devices": devices, "current_visit": p.get("current_visit"),
            "previsit_count": len(p.get("previsit", [])), "followup_count": len(p.get("followup", []))}


@router.get("/v1/integration/link/{patient_id}/previsit")
def get_previsit(patient_id: str):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if db.backend() == "sqlite":
        return L.previsit(patient_id)
    with _LOCK:
        p = (_read()["patients"].get(patient_id) or {})
    items = p.get("previsit", [])
    return {"patient_id": patient_id, "latest": items[-1] if items else None, "count": len(items)}


@router.get("/v1/integration/link/{patient_id}/followup")
def get_followup(patient_id: str):
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if db.backend() == "sqlite":
        return L.followup(patient_id)
    with _LOCK:
        p = (_read()["patients"].get(patient_id) or {})
    items = p.get("followup", [])
    return {"patient_id": patient_id, "latest": items[-1] if items else None, "count": len(items)}


class RevokeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    link_id: str | None = Field(default=None, min_length=8, max_length=8)


@router.post("/v1/integration/link/{patient_id}/revoke")
def revoke_link(patient_id: str, body: RevokeIn):
    """의사 웹에서 이 환자의 기기 연결 해제(link_id 없으면 전부)."""
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if db.backend() == "sqlite":
        return L.revoke_by_doctor(patient_id, body.link_id)
    with _LOCK:
        data = _read()
        n = 0
        for k, v in data["links"].items():
            if v["patient_id"] == patient_id and not v.get("revoked") and (body.link_id is None or k[:8] == body.link_id):
                v["revoked"] = _iso(_now())
                n += 1
        _write(data)
    return {"patient_id": patient_id, "revoked": n}


@router.get("/v1/integration/link/{patient_id}/adherence")
def get_adherence(patient_id: str, date_from: str = Query(alias="from", pattern=r"^\d{4}-\d{2}-\d{2}$"), date_to: str = Query(alias="to", pattern=r"^\d{4}-\d{2}-\d{2}$")):
    """날짜별 예정 횟수 기준 복약·생활 관리 집계(SQLite 만). 환자 표시는 자기보고."""
    if not PID_RE.match(patient_id):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "합성 환자만")
    if db.backend() != "sqlite":
        return _err(501, "SQLITE_ONLY", "예정 일정 기준 집계는 SQLite 저장소에서만 됩니다")
    return db.adherence(patient_id, date_from, date_to)


# ---------- 환자 앱 쪽(토큰) ----------

class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=8, max_length=8)
    device_label: str | None = Field(default=None, max_length=40)


@router.post("/v1/integration/patient-link/claim")
def claim(body: ClaimIn):
    code = body.code.strip().upper()
    if db.backend() == "sqlite":
        return L.claim(code, body.device_label)
    with _LOCK:
        data = _read()
        c = data["codes"].get(code)
        if not c or c.get("used") or c["expires_at"] <= _iso(_now()):
            return _err(404, "CODE_INVALID", "연결 코드가 맞지 않거나 시간이 지났습니다. 의사에게 새 코드를 받아 주세요")
        c["used"] = True
        token = secrets.token_urlsafe(32)
        data["links"][_h(token)] = {"patient_id": c["patient_id"], "claimed_at": _iso(_now()), "device_label": body.device_label}
        pid = c["patient_id"]
        cur = _patient(data, pid)["current_visit"]
        _write(data)
    return {"token": token, "patient_id": pid, "current_visit": cur}


def _auth(token: str | None):
    data = _read()
    link = _by_token(data, token)
    return data, link


@router.get("/v1/integration/patient-link/me")
def me(x_medmap_link: str | None = Header(default=None)):
    if db.backend() == "sqlite":
        return L.me(x_medmap_link)
    with _LOCK:
        data, link = _auth(x_medmap_link)
        if not link:
            return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
        link["last_seen"] = _iso(_now())
        _write(data)
        pid = link["patient_id"]
        cur = _patient(data, pid)["current_visit"]
    return {"patient_id": pid, "current_visit": cur}


class PrevisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=6, max_length=80)
    handoff: dict
    patient_id: str | None = None   # V9: 보낼 때의 환자·방문(있으면 서버가 토큰과 대조)
    visit_id: str | None = None
    summary_text: str | None = Field(default=None, max_length=20000)  # V9: 환자 앱 '진료 전 요약' 문장(보여 주기만, 다시 분석하지 않음)


@router.post("/v1/integration/patient-link/previsit")
def send_previsit(body: PrevisitIn, x_medmap_link: str | None = Header(default=None)):
    try:
        check_handoff(body.handoff)  # 형식·개수·digest 재검사(친구 앱 MM2 규칙)
    except HandoffSchemaError as e:
        return _err(422, "HANDOFF_INVALID", f"진료 전 기록 형식이 맞지 않습니다({e.code if hasattr(e, 'code') else 'INVALID'})")
    if db.backend() == "sqlite":
        return L.send_previsit(x_medmap_link, body.message_id, body.handoff, body.patient_id, body.visit_id, body.summary_text)
    with _LOCK:
        data, link = _auth(x_medmap_link)
        if not link:
            return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
        pid = link["patient_id"]
        if body.patient_id is not None and body.patient_id != pid:
            return _err(409, "PATIENT_MISMATCH", "다른 환자의 기록입니다")
        if _seen(data, pid, body.message_id):
            _write(data)
            return {"status": "DUPLICATE", "patient_id": pid}
        p = _patient(data, pid)
        p["previsit"].append({"received_at": _iso(_now()), "message_id": body.message_id, "handoff_id": body.handoff.get("handoffId"),
                              "content_digest": body.handoff.get("contentDigest"), "visit_id": p["current_visit"], "handoff": body.handoff, "summary_text": body.summary_text})
        p["previsit"] = p["previsit"][-5:]
        _write(data)
    return {"status": "RECEIVED", "patient_id": pid, "visit_id": p["current_visit"]}


@router.get("/v1/integration/patient-link/inbox")
def inbox(after: int = 0, x_medmap_link: str | None = Header(default=None)):
    if db.backend() == "sqlite":
        return L.inbox(x_medmap_link, after)
    with _LOCK:
        data, link = _auth(x_medmap_link)
    if not link:
        return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
    return api_relay.fetch_for_patient(link["patient_id"], after)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=6, max_length=80)
    visit_id: str
    kind: Literal["DECISION", "SYMPTOM_CHECK"]
    reply_to: int
    payload: dict = Field(default_factory=dict)
    patient_id: str | None = None   # V9: 있으면 토큰 환자와 대조


class InboxAckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/v1/integration/patient-link/inbox/ack")
def inbox_ack(body: InboxAckIn, x_medmap_link: str | None = Header(default=None)):
    """환자 앱이 받은 메시지를 저장·표시한 뒤 수신 확인(의사 화면에 '환자 앱 수신 확인')."""
    if db.backend() == "sqlite":
        return L.inbox_ack(x_medmap_link, body.ids)
    with _LOCK:
        data, link = _auth(x_medmap_link)
    if not link:
        return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
    return api_relay.ack_for_patient(link["patient_id"], body.ids)


@router.post("/v1/integration/patient-link/unlink")
def unlink(x_medmap_link: str | None = Header(default=None)):
    """환자 앱에서 연결 해제. 이 토큰은 더 쓸 수 없다."""
    if db.backend() == "sqlite":
        return L.revoke_self(x_medmap_link)
    with _LOCK:
        data, link = _auth(x_medmap_link)
        if not link:
            return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
        link["revoked"] = _iso(_now())
        _write(data)
    return {"status": "REVOKED"}


@router.post("/v1/integration/patient-link/reply")
def reply(body: ReplyIn, x_medmap_link: str | None = Header(default=None)):
    if db.backend() == "sqlite":
        return L.reply(x_medmap_link, body.message_id, body.visit_id, body.kind, body.reply_to, body.payload, body.patient_id)
    with _LOCK:
        data, link = _auth(x_medmap_link)
        if not link:
            return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
        pid = link["patient_id"]
        if body.patient_id is not None and body.patient_id != pid:
            return _err(409, "PATIENT_MISMATCH", "다른 환자의 기록입니다")
        if f"{pid}:{body.message_id}" in data["seen"]:
            return {"status": "DUPLICATE"}
    out = api_relay.send_to_doctor(pid, api_relay.ToDoctor(visit_id=body.visit_id, kind=body.kind, reply_to=body.reply_to, payload={**body.payload, "source": "PATIENT_APP"}))
    if isinstance(out, dict):  # V9: 중계에 실제로 들어간 뒤에만 처리됨으로 표시(거절된 응답은 다시 보낼 수 있게)
        with _LOCK:
            data = _read()
            _seen(data, pid, body.message_id)
            _write(data)
    return out


@router.get("/v1/integration/patient-link/records")
def records(x_medmap_link: str | None = Header(default=None)):
    if db.backend() == "sqlite":
        return L.records(x_medmap_link)
    with _LOCK:
        data, link = _auth(x_medmap_link)
    if not link:
        return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
    pid = link["patient_id"]
    v = load_visits(pid)
    visits = sorted(v["visits"].values(), key=lambda x: (x["date"], x["visit_no"]))
    out = []
    for x in visits:
        versions = x["records"].get("PATIENT") or []
        if versions:
            last = versions[-1]
            out.append({"visit_id": x["visit_id"], "visit_no": x["visit_no"], "date": x["date"], "kind": x["kind"], "version": last["version"],
                        "sha256": last["sha256"], "saved_at": last["saved_at"], "approved_by": last["approved_by"], "content": last["content"]})
    return {"patient_id": pid, "records": out}


class FollowupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(min_length=6, max_length=80)
    bundle: dict


@router.post("/v1/integration/patient-link/followup")
def send_followup(body: FollowupIn, x_medmap_link: str | None = Header(default=None)):
    if db.backend() == "sqlite":
        return L.send_followup(x_medmap_link, body.message_id, body.bundle)
    with _LOCK:
        data, link = _auth(x_medmap_link)
        if not link:
            return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")
        pid = link["patient_id"]
        if body.bundle.get("patient_id") not in (None, pid):
            return _err(409, "PATIENT_MISMATCH", "다른 환자의 기록입니다")
        if _seen(data, pid, body.message_id):
            _write(data)
            return {"status": "DUPLICATE"}
        p = _patient(data, pid)
        p["followup"].append({"received_at": _iso(_now()), "message_id": body.message_id, "bundle": {**body.bundle, "provenance": "patient_self_report"}})
        p["followup"] = p["followup"][-5:]
        _write(data)
    return {"status": "RECEIVED", "patient_id": pid}
