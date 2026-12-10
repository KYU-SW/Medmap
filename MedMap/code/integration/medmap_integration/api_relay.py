"""의사 화면 ↔ 환자 앱 메시지 중계(연구용 시연, 서버 메모리). 원본 medmap/api.py 수정 없음 — app.py 에서 붙인다.

- 의사 → 환자: 진료 중 검사 설명(TEST_EXPLAIN), 진료 기록 저장 알림(RECORD_SAVED). 환자 앱이 가져가면 delivered_at 이 찍힌다
  → 의사 화면이 '환자 앱 수신 확인'을 실제 값으로 표시할 수 있다(가져가기 전에는 '서버 전달'까지만).
- 환자 → 의사: 검사 결정(DECISION), 평소 증상 체크(SYMPTOM_CHECK). reply_to 가 같은 환자·같은 방문에 보낸 메시지가 아니면 409 로 거부
  (다른 환자·다른 방문으로 응답이 섞이지 않게). 의사 화면은 방문 visit_id 로만 가져간다.
- 합성 환자(SYN-0000)만.
- V9: 기본 = SQLite(relay_messages 테이블) → 서버를 다시 켜도 메시지·상태가 남는다. 상태는 실제 처리 순서대로
  STORED(서버 저장 완료, 응답은 저장 커밋 뒤에만) → DELIVERED(상대 앱이 가져감) → ACKED(상대 앱이 받았다고 확인).
  보내는 쪽 client_msg_id 가 같으면 한 번만 저장(DUPLICATE 로 같은 id 를 돌려줌). epoch 은 DB 에 저장(재시작해도 같음, 복원하면 바뀜).
  MEDMAP_STORE_BACKEND=json 이면 V8 방식(서버 메모리, 재시작 시 비워짐)으로 동작한다.
- 친구 환자 앱과 연결된 것이 아니다. 친구 앱이 붙을 때 이 경로(또는 같은 메시지 형식)를 쓰면 된다.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import store_sqlite as db
from .api_visits import PID_RE, VID_RE

router = APIRouter()
_LOCK = threading.Lock()
_BOX: dict[str, dict] = {}   # pid → {"to_patient": [...], "to_doctor": [...], "seq": int}
# 서버를 다시 켜면 메시지 번호가 1부터 다시 시작한다 → 받는 쪽은 epoch 가 바뀌면 after=0 으로 처음부터 다시 받는다(놓침 방지)
import uuid as _uuid
EPOCH = _uuid.uuid4().hex[:12]


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _box(pid: str) -> dict:
    return _BOX.setdefault(pid, {"to_patient": [], "to_doctor": [], "seq": 0})


def _check(pid: str, visit_id: str | None = None) -> JSONResponse | None:
    if not PID_RE.match(pid):
        return _err(422, "SYNTHETIC_PATIENT_ONLY", "시연 중계는 합성 환자(SYN-0000)만 받습니다")
    if visit_id is not None and not VID_RE.match(visit_id):
        return _err(422, "BAD_VISIT_ID", "visit_id 형식: V-YYYYMMDD-문자")
    return None


class ToPatient(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_id: str
    kind: Literal["TEST_EXPLAIN", "RECORD_SAVED", "VISIT_RECORD", "GUIDELINE_UPDATE", "RECORD_UPDATED", "NOTICE"]
    payload: dict = Field(default_factory=dict)
    client_msg_id: str | None = Field(default=None, min_length=6, max_length=80)


class ToDoctor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visit_id: str
    kind: Literal["DECISION", "SYMPTOM_CHECK"]
    reply_to: int
    payload: dict = Field(default_factory=dict)
    client_msg_id: str | None = Field(default=None, min_length=6, max_length=80)


class AckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(min_length=1, max_length=500)


def _row(r) -> dict:
    import json as _json
    m = {"id": r["msg_id"], "patient_id": r["patient_id"], "visit_id": r["visit_id"], "kind": r["kind"], "payload": _json.loads(r["payload_json"]),
         "sent_at": r["stored_at"], "state": r["status"], "delivered_at": r["delivered_at"], "acked_at": r["acked_at"]}
    if r["direction"] == "TO_DOCTOR":
        m["reply_to"] = r["reply_to"]
    return m


def _sql_send(pid: str, direction: str, visit_id: str, kind: str, payload: dict, client_msg_id: str | None, reply_to: int | None = None):
    with db.tx() as con:
        db.ensure_patient(con, pid)
        if client_msg_id:
            old = con.execute("SELECT * FROM relay_messages WHERE patient_id=? AND direction=? AND client_msg_id=?", (pid, direction, client_msg_id)).fetchone()
            if old is not None:
                if old["visit_id"] != visit_id or old["kind"] != kind:
                    return _err(409, "CLIENT_MSG_ID_REUSED", "같은 메시지 번호로 다른 내용이 왔습니다")
                return {"id": old["msg_id"], "status": "DUPLICATE", "state": old["status"], "sent_at": old["stored_at"]}
        if reply_to is not None:
            src = con.execute("SELECT visit_id FROM relay_messages WHERE msg_id=? AND patient_id=? AND direction='TO_PATIENT'", (reply_to, pid)).fetchone()
            if src is None or src["visit_id"] != visit_id:
                return _err(409, "REPLY_MISMATCH", "이 환자·이 방문에 보낸 메시지에 대한 응답이 아닙니다")
        ts = _now()
        cur = con.execute("INSERT INTO relay_messages(patient_id, visit_id, direction, kind, reply_to, client_msg_id, payload_json, status, stored_at) VALUES (?,?,?,?,?,?,?,?,?)",
                          (pid, visit_id, direction, kind, reply_to, client_msg_id, db.dumps(payload), "STORED", ts))
        mid = cur.lastrowid
    # 커밋이 끝난 뒤에만 성공으로 답한다
    return {"id": mid, "status": "QUEUED", "state": "STORED", "sent_at": ts}


def _sql_fetch(pid: str, direction: str, after: int, visit_id: str | None = None) -> tuple[str, list[dict]]:
    with db.tx() as con:
        q = "SELECT * FROM relay_messages WHERE patient_id=? AND direction=? AND msg_id>?" + (" AND visit_id=?" if visit_id else "") + " ORDER BY msg_id"
        rows = con.execute(q, (pid, direction, after, visit_id) if visit_id else (pid, direction, after)).fetchall()
        ts = _now()
        ids = [r["msg_id"] for r in rows if r["status"] == "STORED"]
        if ids:
            con.executemany("UPDATE relay_messages SET status='DELIVERED', delivered_at=? WHERE msg_id=? AND status='STORED'", [(ts, i) for i in ids])
            rows = con.execute(q, (pid, direction, after, visit_id) if visit_id else (pid, direction, after)).fetchall()
        return db.epoch(con), [_row(r) for r in rows]


def _sql_ack(pid: str, direction: str, ids: list[int]) -> dict:
    with db.tx() as con:
        ts = _now()
        n = 0
        for i in ids:
            n += con.execute("UPDATE relay_messages SET status='ACKED', acked_at=?, delivered_at=COALESCE(delivered_at, ?) WHERE msg_id=? AND patient_id=? AND direction=? AND status!='ACKED'",
                             (ts, ts, i, pid, direction)).rowcount
    return {"acked": n}


@router.post("/v1/integration/relay/{patient_id}/to-patient")
def send_to_patient(patient_id: str, body: ToPatient):
    bad = _check(patient_id, body.visit_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        return _sql_send(patient_id, "TO_PATIENT", body.visit_id, body.kind, body.payload, body.client_msg_id)
    with _LOCK:
        b = _box(patient_id)
        b["seq"] += 1
        msg = {"id": b["seq"], "patient_id": patient_id, "visit_id": body.visit_id, "kind": body.kind, "payload": body.payload, "sent_at": _now(), "delivered_at": None}
        b["to_patient"].append(msg)
    return {"id": msg["id"], "status": "QUEUED", "sent_at": msg["sent_at"]}


@router.get("/v1/integration/relay/{patient_id}/to-patient")
def fetch_for_patient(patient_id: str, after: int = 0):
    """환자 앱이 가져감 → 가져간 메시지에 delivered_at 기록."""
    bad = _check(patient_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        ep, out = _sql_fetch(patient_id, "TO_PATIENT", after)
        return {"patient_id": patient_id, "epoch": ep, "messages": out}
    with _LOCK:
        msgs = [m for m in _box(patient_id)["to_patient"] if m["id"] > after]
        for m in msgs:
            m["delivered_at"] = m["delivered_at"] or _now()
        out = [dict(m) for m in msgs]
    return {"patient_id": patient_id, "epoch": EPOCH, "messages": out}


@router.get("/v1/integration/relay/{patient_id}/to-patient/{msg_id}")
def delivery_status(patient_id: str, msg_id: int):
    bad = _check(patient_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        with db.ro() as con:
            r = con.execute("SELECT * FROM relay_messages WHERE msg_id=? AND patient_id=? AND direction='TO_PATIENT'", (msg_id, patient_id)).fetchone()
        if r is None:
            return _err(404, "MESSAGE_NOT_FOUND", "보낸 기록이 없습니다")
        # status = V8 과 같은 값(QUEUED·DELIVERED), state = V9 실제 처리 상태(STORED·DELIVERED·ACKED)
        return {"id": r["msg_id"], "status": "QUEUED" if r["status"] == "STORED" else "DELIVERED", "state": r["status"], "stored_at": r["stored_at"], "delivered_at": r["delivered_at"], "acked_at": r["acked_at"]}
    with _LOCK:
        m = next((x for x in _box(patient_id)["to_patient"] if x["id"] == msg_id), None)
    if m is None:
        return _err(404, "MESSAGE_NOT_FOUND", "보낸 기록이 없습니다")
    return {"id": m["id"], "delivered_at": m["delivered_at"], "status": "DELIVERED" if m["delivered_at"] else "QUEUED"}


@router.post("/v1/integration/relay/{patient_id}/to-doctor")
def send_to_doctor(patient_id: str, body: ToDoctor):
    bad = _check(patient_id, body.visit_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        r = _sql_send(patient_id, "TO_DOCTOR", body.visit_id, body.kind, body.payload, body.client_msg_id, body.reply_to)
        if isinstance(r, dict) and r.get("status") == "QUEUED":
            r["status"] = "RECEIVED_BY_SERVER"
        return r
    with _LOCK:
        b = _box(patient_id)
        src = next((x for x in b["to_patient"] if x["id"] == body.reply_to), None)
        if src is None or src["visit_id"] != body.visit_id:
            return _err(409, "REPLY_MISMATCH", "이 환자·이 방문에 보낸 메시지에 대한 응답이 아닙니다")
        b["seq"] += 1
        msg = {"id": b["seq"], "patient_id": patient_id, "visit_id": body.visit_id, "kind": body.kind, "reply_to": body.reply_to, "payload": body.payload, "sent_at": _now()}
        b["to_doctor"].append(msg)
    return {"id": msg["id"], "status": "RECEIVED_BY_SERVER", "sent_at": msg["sent_at"]}


@router.get("/v1/integration/relay/{patient_id}/to-doctor")
def fetch_for_doctor(patient_id: str, visit_id: str, after: int = 0):
    bad = _check(patient_id, visit_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        ep, out = _sql_fetch(patient_id, "TO_DOCTOR", after, visit_id)
        return {"patient_id": patient_id, "visit_id": visit_id, "epoch": ep, "messages": out}
    with _LOCK:
        out = [dict(m) for m in _box(patient_id)["to_doctor"] if m["id"] > after and m["visit_id"] == visit_id]
    return {"patient_id": patient_id, "visit_id": visit_id, "epoch": EPOCH, "messages": out}


@router.post("/v1/integration/relay/{patient_id}/to-doctor/ack")
def ack_for_doctor(patient_id: str, body: AckIn):
    """의사 화면이 응답을 화면에 반영한 뒤 수신 확인. JSON(메모리) 방식에서는 상태가 없으므로 받은 수만 돌려준다."""
    bad = _check(patient_id)
    if bad:
        return bad
    if db.backend() == "sqlite":
        return _sql_ack(patient_id, "TO_DOCTOR", body.ids)
    return {"acked": 0, "note": "JSON_BACKEND_NO_ACK_STATE"}


@router.post("/v1/integration/relay/{patient_id}/to-patient/ack")
def ack_for_patient_demo(patient_id: str, body: AckIn):
    """시연용 환자 화면(#/share, 같은 PC)의 수신 확인. 실제 환자 앱은 토큰 경로(/patient-link/inbox/ack)를 쓴다."""
    bad = _check(patient_id)
    if bad:
        return bad
    return ack_for_patient(patient_id, body.ids)


def ack_for_patient(patient_id: str, ids: list[int]) -> dict:
    """환자 앱 수신 확인(api_link 의 토큰 경로에서만 부른다)."""
    if db.backend() == "sqlite":
        return _sql_ack(patient_id, "TO_PATIENT", ids)
    with _LOCK:
        n = 0
        for m in _box(patient_id)["to_patient"]:
            if m["id"] in ids and not m.get("acked_at"):
                m["acked_at"] = _now()
                n += 1
    return {"acked": n}


@router.get("/v1/integration/relay/{patient_id}/outbox-status")
def relay_overview(patient_id: str):
    """의사 화면용: 이 환자에게 보낸 메시지 상태 개수(STORED·DELIVERED·ACKED)."""
    bad = _check(patient_id)
    if bad:
        return bad
    if db.backend() != "sqlite":
        return {"patient_id": patient_id, "backend": "json", "counts": None}
    with db.ro() as con:
        rows = con.execute("SELECT direction, status, COUNT(*) n FROM relay_messages WHERE patient_id=? GROUP BY direction, status", (patient_id,)).fetchall()
    return {"patient_id": patient_id, "backend": "sqlite", "counts": [{"direction": r["direction"], "status": r["status"], "n": r["n"]} for r in rows]}
