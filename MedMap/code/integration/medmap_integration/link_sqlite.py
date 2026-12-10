"""api_link 의 SQLite 구현(V9). 응답 모양은 V8(links.json) 과 같게 둔다. 엔드포인트 정의·입력 검사는 api_link.py 에 있다."""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi.responses import JSONResponse

from . import api_relay
from . import store_sqlite as db

CODE_TTL = timedelta(minutes=15)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.isoformat(timespec="seconds")


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _h(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _link(con, token: str | None):
    if not token:
        return None
    return con.execute("SELECT * FROM device_links WHERE token_sha256=? AND revoked_at IS NULL", (_h(token),)).fetchone()


def _current_visit(con, pid: str) -> str | None:
    r = con.execute("SELECT current_visit_id FROM patients WHERE patient_id=?", (pid,)).fetchone()
    return r["current_visit_id"] if r else None


def LINK_REQUIRED():  # noqa: N802
    return _err(401, "LINK_REQUIRED", "병원 연결이 필요합니다")


def _scope_check(con, pid: str, claimed_pid: str | None, claimed_visit: str | None, allow_any_visit: bool = False):
    """보내는 쪽이 적은 환자·방문이 토큰의 환자·현재 방문과 다르면 거부."""
    if claimed_pid is not None and claimed_pid != pid:
        return _err(409, "PATIENT_MISMATCH", "다른 환자의 기록입니다")
    if claimed_visit is not None and not allow_any_visit:
        cur = _current_visit(con, pid)
        if cur is not None and claimed_visit != cur:
            return _err(409, "VISIT_MISMATCH", "지금 연결된 진료가 아닌 기록입니다")
    return None


# ---------- 의사 웹 쪽 ----------

def make_code(pid: str):
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    exp = _now() + CODE_TTL
    with db.tx() as con:
        db.ensure_patient(con, pid)
        con.execute("INSERT INTO link_codes(code, patient_id, created_at, expires_at) VALUES (?,?,?,?)", (code, pid, _iso(_now()), _iso(exp)))
    return {"code": code, "expires_at": _iso(exp)}


def set_visit(pid: str, visit_id: str | None):
    with db.tx() as con:
        db.ensure_patient(con, pid)
        con.execute("UPDATE patients SET current_visit_id=? WHERE patient_id=?", (visit_id, pid))
    return {"patient_id": pid, "current_visit": visit_id}


def status(pid: str):
    with db.ro() as con:
        devices = [{"link_id": r["token_sha256"][:8], "device_label": r["device_label"], "claimed_at": r["claimed_at"], "last_seen": r["last_seen"]}
                   for r in con.execute("SELECT * FROM device_links WHERE patient_id=? AND revoked_at IS NULL ORDER BY claimed_at", (pid,))]
        cur = _current_visit(con, pid)
        npv = con.execute("SELECT COUNT(*) FROM previsit_handoffs WHERE patient_id=?", (pid,)).fetchone()[0]
        nfu = con.execute("SELECT COUNT(*) FROM followup_bundles WHERE patient_id=?", (pid,)).fetchone()[0]
    return {"patient_id": pid, "linked": bool(devices), "devices": devices, "current_visit": cur, "previsit_count": npv, "followup_count": nfu}


def revoke_by_doctor(pid: str, link_id: str | None):
    with db.tx() as con:
        q = "UPDATE device_links SET revoked_at=? WHERE patient_id=? AND revoked_at IS NULL" + (" AND substr(token_sha256,1,8)=?" if link_id else "")
        n = con.execute(q, (_iso(_now()), pid, link_id) if link_id else (_iso(_now()), pid)).rowcount
    return {"patient_id": pid, "revoked": n}


def previsit(pid: str):
    with db.ro() as con:
        r = con.execute("SELECT * FROM previsit_handoffs WHERE patient_id=? ORDER BY previsit_pk DESC LIMIT 1", (pid,)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM previsit_handoffs WHERE patient_id=?", (pid,)).fetchone()[0]
    latest = None if r is None else {"received_at": r["received_at"], "message_id": r["message_id"], "handoff_id": r["handoff_id"],
                                     "content_digest": r["content_digest"], "visit_id": r["visit_id"], "handoff": json.loads(r["handoff_json"]), "summary_text": r["summary_text"]}
    return {"patient_id": pid, "latest": latest, "count": n}


def followup(pid: str):
    with db.ro() as con:
        r = con.execute("SELECT * FROM followup_bundles WHERE patient_id=? ORDER BY bundle_pk DESC LIMIT 1", (pid,)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM followup_bundles WHERE patient_id=?", (pid,)).fetchone()[0]
    latest = None if r is None else {"received_at": r["received_at"], "message_id": r["message_id"], "visit_id": r["visit_id"], "bundle": json.loads(r["bundle_json"])}
    return {"patient_id": pid, "latest": latest, "count": n}


# ---------- 환자 앱 쪽(토큰) ----------

def claim(code: str, device_label: str | None):
    with db.tx() as con:
        c = con.execute("SELECT * FROM link_codes WHERE code=?", (code,)).fetchone()
        if not c or c["used_at"] or c["expires_at"] <= _iso(_now()):
            return _err(404, "CODE_INVALID", "연결 코드가 맞지 않거나 시간이 지났습니다. 의사에게 새 코드를 받아 주세요")
        # 같은 코드로 동시에 두 번 오면 하나만 성공(조건부 갱신)
        if con.execute("UPDATE link_codes SET used_at=? WHERE code=? AND used_at IS NULL", (_iso(_now()), code)).rowcount != 1:
            return _err(404, "CODE_INVALID", "연결 코드가 이미 쓰였습니다")
        token = secrets.token_urlsafe(32)
        pid = c["patient_id"]
        con.execute("INSERT INTO device_links(token_sha256, patient_id, claimed_at, device_label) VALUES (?,?,?,?)", (_h(token), pid, _iso(_now()), device_label))
        cur = _current_visit(con, pid)
    return {"token": token, "patient_id": pid, "current_visit": cur}


def me(token: str | None):
    with db.tx() as con:
        link = _link(con, token)
        if not link:
            return LINK_REQUIRED()
        con.execute("UPDATE device_links SET last_seen=? WHERE token_sha256=?", (_iso(_now()), link["token_sha256"]))
        pid = link["patient_id"]
        cur = _current_visit(con, pid)
    return {"patient_id": pid, "current_visit": cur}


def revoke_self(token: str | None):
    with db.tx() as con:
        link = _link(con, token)
        if not link:
            return LINK_REQUIRED()
        con.execute("UPDATE device_links SET revoked_at=? WHERE token_sha256=?", (_iso(_now()), link["token_sha256"]))
    return {"status": "REVOKED"}


def send_previsit(token: str | None, message_id: str, handoff: dict, claimed_pid: str | None, claimed_visit: str | None, summary_text: str | None = None):
    with db.tx() as con:
        link = _link(con, token)
        if not link:
            return LINK_REQUIRED()
        pid = link["patient_id"]
        bad = _scope_check(con, pid, claimed_pid, claimed_visit)
        if bad:
            return bad
        if con.execute("SELECT 1 FROM previsit_handoffs WHERE patient_id=? AND message_id=?", (pid, message_id)).fetchone():
            return {"status": "DUPLICATE", "patient_id": pid}
        cur = _current_visit(con, pid)
        con.execute("INSERT INTO previsit_handoffs(patient_id, visit_id, message_id, handoff_id, content_digest, received_at, handoff_json, summary_text) VALUES (?,?,?,?,?,?,?,?)",
                    (pid, cur, message_id, handoff.get("handoffId"), handoff.get("contentDigest"), _iso(_now()), db.dumps(handoff), summary_text))
    return {"status": "RECEIVED", "patient_id": pid, "visit_id": cur}


def inbox(token: str | None, after: int):
    with db.ro() as con:
        link = _link(con, token)
    if not link:
        return LINK_REQUIRED()
    return api_relay.fetch_for_patient(link["patient_id"], after)


def inbox_ack(token: str | None, ids: list[int]):
    with db.ro() as con:
        link = _link(con, token)
    if not link:
        return LINK_REQUIRED()
    return api_relay.ack_for_patient(link["patient_id"], ids)


def reply(token: str | None, message_id: str, visit_id: str, kind: str, reply_to: int, payload: dict, claimed_pid: str | None):
    with db.ro() as con:
        link = _link(con, token)
        if not link:
            return LINK_REQUIRED()
        pid = link["patient_id"]
        bad = _scope_check(con, pid, claimed_pid, None)
    if bad:
        return bad
    # message_id 를 relay 의 client_msg_id 로 → 저장이 성공해야만 '받음'. 거절(409)된 응답은 처리됨으로 남지 않는다.
    out = api_relay.send_to_doctor(pid, api_relay.ToDoctor(visit_id=visit_id, kind=kind, reply_to=reply_to, payload={**payload, "source": "PATIENT_APP"}, client_msg_id=message_id))
    if isinstance(out, dict) and out.get("status") == "DUPLICATE":
        return {"status": "DUPLICATE", "id": out.get("id")}
    return out


def records(token: str | None):
    with db.ro() as con:
        link = _link(con, token)
    if not link:
        return LINK_REQUIRED()
    pid = link["patient_id"]
    v = db.load_visits_dict(pid)
    out = []
    for x in sorted(v["visits"].values(), key=lambda x: (x["date"], x["visit_no"])):
        versions = x["records"].get("PATIENT") or []
        if versions:
            last = versions[-1]
            out.append({"visit_id": x["visit_id"], "visit_no": x["visit_no"], "date": x["date"], "kind": x["kind"], "version": last["version"],
                        "sha256": last["sha256"], "saved_at": last["saved_at"], "approved_by": last["approved_by"], "content": last["content"]})
    return {"patient_id": pid, "records": out}


def send_followup(token: str | None, message_id: str, bundle: dict):
    with db.tx() as con:
        link = _link(con, token)
        if not link:
            return LINK_REQUIRED()
        pid = link["patient_id"]
        bad = _scope_check(con, pid, bundle.get("patient_id"), None)
        if bad:
            return bad
        if con.execute("SELECT 1 FROM followup_bundles WHERE patient_id=? AND message_id=?", (pid, message_id)).fetchone():
            return {"status": "DUPLICATE"}
        b = {**bundle, "provenance": "patient_self_report"}
        cur = con.execute("INSERT INTO followup_bundles(patient_id, visit_id, message_id, from_date, to_date, received_at, bundle_json) VALUES (?,?,?,?,?,?,?)",
                          (pid, _current_visit(con, pid), message_id, bundle.get("from"), bundle.get("to"), _iso(_now()), db.dumps(b)))
        db.project_followup(con, cur.lastrowid, pid, bundle)
    return {"status": "RECEIVED", "patient_id": pid}
