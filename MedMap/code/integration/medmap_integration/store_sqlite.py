"""SQLite 영구 저장소(V9). 방문 기록·중계 메시지·환자 앱 연결·치료 기간 기록을 한 파일 DB 에 나눠 저장한다.

- 위치: MEDMAP_DB_PATH(기본 MEDMAP_VISIT_STORE/medmap.sqlite3). Docker 에서는 볼륨 경로를 가리킨다.
- 백엔드 선택: MEDMAP_STORE_BACKEND=sqlite(기본) | json(V8 파일 저장 방식, 되돌리기용). backend() 로 확인.
- 쓰기는 모두 BEGIN IMMEDIATE 트랜잭션 하나로 묶는다(동시에 여러 요청이 와도 판 번호·메시지 번호가 겹치거나 유실되지 않게).
  WAL·busy_timeout 으로 읽기와 쓰기가 서로 막지 않게 한다. 외래키 ON.
- 방문 기록의 원본은 visit_records.content_json(받은 그대로)이고, 증상·판단·질환 상태·검사·관리 지침은 같은 트랜잭션에서
  별도 테이블로 풀어 둔다(조회·집계용). 원본과 풀어 둔 값이 어긋나면 원본이 기준이다.
- 합성 환자(SYN-0000)만. 스키마 CHECK 로도 막는다.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1
SCHEDULE_DAYS_WITHOUT_END = 30  # 종료일 없는 매일 지침은 시작일부터 이 기간만 일정을 펼친다(다음 저장 때 다시 펼침)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_migrations (
  version INTEGER PRIMARY KEY,
  applied_at TEXT NOT NULL
);

-- 환자 식별(합성 환자만)·현재 연결된 방문
CREATE TABLE IF NOT EXISTS patients (
  patient_id TEXT PRIMARY KEY CHECK (patient_id GLOB 'SYN-[0-9][0-9][0-9][0-9]'),
  created_at TEXT NOT NULL,
  current_visit_id TEXT
);

-- 방문(환자별 visit_id 유일)
CREATE TABLE IF NOT EXISTS visits (
  visit_pk INTEGER PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  visit_id TEXT NOT NULL,
  visit_no INTEGER NOT NULL CHECK (visit_no >= 1),
  visit_date TEXT NOT NULL,
  visit_kind TEXT NOT NULL CHECK (visit_kind IN ('FIRST', 'RESULT', 'REVISIT')),
  created_at TEXT NOT NULL,
  UNIQUE (patient_id, visit_id)
);
CREATE INDEX IF NOT EXISTS ix_visits_patient_date ON visits(patient_id, visit_date, visit_no);

-- 진료 기록 판(수정 이력). 같은 방문·같은 종류에서 version 은 1부터 하나씩. 환자 공개 기록은 승인자 필수.
CREATE TABLE IF NOT EXISTS visit_records (
  record_pk INTEGER PRIMARY KEY,
  visit_pk INTEGER NOT NULL REFERENCES visits(visit_pk),
  record_kind TEXT NOT NULL CHECK (record_kind IN ('PATIENT', 'DOCTOR')),
  version INTEGER NOT NULL CHECK (version >= 1),
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  saved_at TEXT NOT NULL,
  approved_by TEXT,
  content_json TEXT NOT NULL,
  UNIQUE (visit_pk, record_kind, version),
  CHECK (record_kind = 'DOCTOR' OR (approved_by IS NOT NULL AND length(trim(approved_by)) > 0))
);

-- 기록에서 풀어 둔 값(조회용). 기록 판마다 따로 → 이전 판 값도 남는다.
CREATE TABLE IF NOT EXISTS record_symptoms (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  visit_id TEXT NOT NULL,
  name TEXT NOT NULL,
  status TEXT,
  is_baseline INTEGER NOT NULL DEFAULT 0,
  is_history INTEGER NOT NULL DEFAULT 0,
  onset TEXT,
  intensity TEXT,
  source TEXT,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_record_symptoms ON record_symptoms(patient_id, name);

CREATE TABLE IF NOT EXISTS record_judgments (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  visit_id TEXT NOT NULL,
  label TEXT NOT NULL,
  certainty TEXT,
  verified INTEGER NOT NULL DEFAULT 0,
  source TEXT,
  said_text TEXT
);
CREATE INDEX IF NOT EXISTS ix_record_judgments ON record_judgments(patient_id, label);

CREATE TABLE IF NOT EXISTS record_conditions (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  visit_id TEXT NOT NULL,
  label TEXT NOT NULL,
  status TEXT NOT NULL,
  since TEXT,
  changed_at TEXT,
  reason TEXT,
  history_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_record_conditions ON record_conditions(patient_id, label);

CREATE TABLE IF NOT EXISTS record_tests (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  visit_id TEXT NOT NULL,
  test_key TEXT NOT NULL,
  label TEXT,
  status TEXT,
  result_value TEXT,
  result_label TEXT,
  ordered_at TEXT,
  result_at TEXT,
  reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_record_tests ON record_tests(patient_id, test_key);

-- 의사가 승인한 관리 지침(약·생활·재방문·조건부 재방문·응급). 환자 공개 기록 판마다.
CREATE TABLE IF NOT EXISTS care_guidelines (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  visit_id TEXT NOT NULL,
  visit_date TEXT NOT NULL,
  guideline_id TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('MED', 'LIFESTYLE', 'REVISIT', 'CONDITIONAL', 'EMERGENCY')),
  related TEXT,
  plain TEXT,
  start_date TEXT,
  end_date TEXT,
  repeat TEXT,
  reminder INTEGER NOT NULL DEFAULT 0,
  per_day INTEGER,
  times_json TEXT,
  revisit_date TEXT,
  condition_json TEXT,
  action TEXT,
  approved_at TEXT,
  demo INTEGER NOT NULL DEFAULT 0,
  body_json TEXT NOT NULL,
  UNIQUE (record_pk, guideline_id)
);
CREATE INDEX IF NOT EXISTS ix_care_guidelines ON care_guidelines(patient_id, guideline_id);

CREATE TABLE IF NOT EXISTS guideline_changes (
  record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  patient_id TEXT NOT NULL,
  guideline_id TEXT NOT NULL,
  action TEXT NOT NULL,
  at TEXT,
  reason TEXT,
  UNIQUE (record_pk, guideline_id, action)
);

-- 날짜별 일정(약 복용 시각·매일 생활 관리). 지침이 바뀌거나 끝나면 바뀐 날부터만 CANCELLED, 이전 날은 그대로.
CREATE TABLE IF NOT EXISTS care_schedule (
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  guideline_id TEXT NOT NULL,
  sched_date TEXT NOT NULL,
  slot TEXT NOT NULL,
  kind TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('PLANNED', 'CANCELLED')),
  source_record_pk INTEGER NOT NULL REFERENCES visit_records(record_pk),
  changed_at TEXT NOT NULL,
  change_reason TEXT,
  PRIMARY KEY (patient_id, guideline_id, sched_date, slot)
);

-- 환자 앱 연결: 1회용 코드, 기기 토큰(SHA-256 만)
CREATE TABLE IF NOT EXISTS link_codes (
  code TEXT PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used_at TEXT
);
CREATE TABLE IF NOT EXISTS device_links (
  token_sha256 TEXT PRIMARY KEY CHECK (length(token_sha256) = 64),
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  claimed_at TEXT NOT NULL,
  device_label TEXT,
  last_seen TEXT,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_device_links_patient ON device_links(patient_id);

-- 진료 전 기록(MM2 그대로)·치료 기간 기록 묶음. message_id 로 한 번만.
CREATE TABLE IF NOT EXISTS previsit_handoffs (
  previsit_pk INTEGER PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  visit_id TEXT,
  message_id TEXT NOT NULL,
  handoff_id TEXT,
  content_digest TEXT,
  received_at TEXT NOT NULL,
  handoff_json TEXT NOT NULL,
  summary_text TEXT,
  UNIQUE (patient_id, message_id)
);
CREATE TABLE IF NOT EXISTS followup_bundles (
  bundle_pk INTEGER PRIMARY KEY,
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  visit_id TEXT,
  message_id TEXT NOT NULL,
  from_date TEXT,
  to_date TEXT,
  received_at TEXT NOT NULL,
  bundle_json TEXT NOT NULL,
  UNIQUE (patient_id, message_id)
);
-- 치료 기간 기록에서 풀어 둔 값(환자 자기보고)
CREATE TABLE IF NOT EXISTS symptom_logs (
  bundle_pk INTEGER NOT NULL REFERENCES followup_bundles(bundle_pk),
  patient_id TEXT NOT NULL,
  name TEXT NOT NULL,
  at TEXT NOT NULL,
  status TEXT,
  severity TEXT,
  score INTEGER,
  trend TEXT,
  UNIQUE (bundle_pk, name, at)
);
CREATE TABLE IF NOT EXISTS adherence_marks (
  bundle_pk INTEGER NOT NULL REFERENCES followup_bundles(bundle_pk),
  patient_id TEXT NOT NULL,
  guideline_id TEXT NOT NULL,
  mark_date TEXT NOT NULL,
  slot TEXT NOT NULL,
  mark TEXT NOT NULL CHECK (mark IN ('DONE_REPORTED', 'NOT_DONE_REPORTED')),
  UNIQUE (bundle_pk, guideline_id, mark_date, slot)
);
CREATE INDEX IF NOT EXISTS ix_adherence ON adherence_marks(patient_id, guideline_id, mark_date);
CREATE TABLE IF NOT EXISTS care_alerts (
  bundle_pk INTEGER NOT NULL REFERENCES followup_bundles(bundle_pk),
  patient_id TEXT NOT NULL,
  at TEXT NOT NULL,
  level INTEGER,
  level_ko TEXT,
  items_json TEXT,
  response TEXT,
  UNIQUE (bundle_pk, at)
);

-- 의사 화면 ↔ 환자 앱 메시지. 상태 = 서버 저장(STORED) → 상대 앱 전달(DELIVERED) → 상대 앱 수신 확인(ACKED).
-- 보내는 쪽이 붙인 client_msg_id 가 같으면 한 번만 저장(재전송·중복 전송).
CREATE TABLE IF NOT EXISTS relay_messages (
  msg_id INTEGER PRIMARY KEY AUTOINCREMENT,
  patient_id TEXT NOT NULL REFERENCES patients(patient_id),
  visit_id TEXT NOT NULL,
  direction TEXT NOT NULL CHECK (direction IN ('TO_PATIENT', 'TO_DOCTOR')),
  kind TEXT NOT NULL,
  reply_to INTEGER REFERENCES relay_messages(msg_id),
  client_msg_id TEXT,
  payload_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('STORED', 'DELIVERED', 'ACKED')),
  stored_at TEXT NOT NULL,
  delivered_at TEXT,
  acked_at TEXT,
  UNIQUE (patient_id, direction, client_msg_id)
);
CREATE INDEX IF NOT EXISTS ix_relay ON relay_messages(patient_id, direction, msg_id);
"""

_INIT_LOCK = threading.Lock()
_INITED: set[tuple[str, int]] = set()


def backend() -> str:
    return "json" if os.environ.get("MEDMAP_STORE_BACKEND", "sqlite").strip().lower() == "json" else "sqlite"


def store_dir() -> Path:
    default = Path(__file__).resolve().parents[1] / ".demo_visit_store"
    return Path(os.environ.get("MEDMAP_VISIT_STORE", str(default)))


def db_path() -> Path:
    p = os.environ.get("MEDMAP_DB_PATH")
    return Path(p) if p else store_dir() / "medmap.sqlite3"


def now_iso(ms: bool = False) -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds" if ms else "seconds")


def dumps(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def _init(con: sqlite3.Connection, path: Path) -> None:
    key = (str(path.resolve()), path.stat().st_ino)
    if key in _INITED:
        return
    with _INIT_LOCK:
        if key in _INITED:
            return
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        # 스키마 2(V9 후속): 진료 전 요약 문장 칸 — 이미 만든 DB 에는 칸만 더한다(기존 행 그대로)
        cols = {r[1] for r in con.execute("PRAGMA table_info(previsit_handoffs)")}
        if "summary_text" not in cols:
            con.execute("ALTER TABLE previsit_handoffs ADD COLUMN summary_text TEXT")
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute("INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)", (SCHEMA_VERSION, now_iso()))
            con.execute("INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (2, ?)", (now_iso(),))
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('relay_epoch', ?)", (uuid.uuid4().hex[:12],))
            con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('created_at', ?)", (now_iso(),))
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        _INITED.add(key)


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA synchronous=FULL")
    _init(con, path)
    return con


@contextmanager
def tx(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """쓰기 트랜잭션 하나. 중간에 실패하면 전부 되돌린다."""
    con = connect(path)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            yield con
        except BaseException:
            con.execute("ROLLBACK")
            raise
        else:
            con.execute("COMMIT")
    finally:
        con.close()


@contextmanager
def ro(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    con = connect(path)
    try:
        yield con
    finally:
        con.close()


def epoch(con: sqlite3.Connection) -> str:
    return con.execute("SELECT value FROM meta WHERE key='relay_epoch'").fetchone()[0]


def ensure_patient(con: sqlite3.Connection, pid: str) -> None:
    con.execute("INSERT OR IGNORE INTO patients(patient_id, created_at) VALUES (?, ?)", (pid, now_iso()))


# ======================= 방문 기록 =======================

class VisitMetaConflict(Exception):
    pass


def save_record(pid: str, vid: str, record_kind: str, meta: dict, content: dict, approved_by: str | None, sha: str) -> dict:
    with tx() as con:
        ensure_patient(con, pid)
        row = con.execute("SELECT * FROM visits WHERE patient_id=? AND visit_id=?", (pid, vid)).fetchone()
        if row is None:
            cur = con.execute("INSERT INTO visits(patient_id, visit_id, visit_no, visit_date, visit_kind, created_at) VALUES (?,?,?,?,?,?)",
                              (pid, vid, meta["visit_no"], meta["date"], meta["kind"], now_iso()))
            visit_pk = cur.lastrowid
        else:
            if (row["visit_no"], row["visit_date"], row["visit_kind"]) != (meta["visit_no"], meta["date"], meta["kind"]):
                raise VisitMetaConflict()
            visit_pk = row["visit_pk"]
        last = con.execute("SELECT version, sha256 FROM visit_records WHERE visit_pk=? AND record_kind=? ORDER BY version DESC LIMIT 1",
                           (visit_pk, record_kind)).fetchone()
        if last and last["sha256"] == sha:
            return {"status": "DUPLICATE", "version": last["version"], "sha256": sha}
        version = (last["version"] if last else 0) + 1
        saved_at = now_iso()
        cur = con.execute("INSERT INTO visit_records(visit_pk, record_kind, version, sha256, saved_at, approved_by, content_json) VALUES (?,?,?,?,?,?,?)",
                          (visit_pk, record_kind, version, sha, saved_at, approved_by, dumps(content)))
        _project_record(con, cur.lastrowid, pid, vid, meta["date"], record_kind, content)
        if record_kind == "PATIENT":
            _rebuild_schedule(con, pid, cur.lastrowid, meta["date"])
    return {"status": "SAVED", "version": version, "sha256": sha, "saved_at": saved_at}


def _s(x: Any) -> str | None:
    return None if x is None else str(x)


def _project_record(con: sqlite3.Connection, rpk: int, pid: str, vid: str, vdate: str, kind: str, c: dict) -> None:
    """기록 원본에서 증상·판단·질환 상태·검사·지침을 풀어 둔다. 모양이 다른 값은 건너뛴다(원본은 그대로 남음)."""
    lst = lambda k: [x for x in (c.get(k) or []) if isinstance(x, dict)] if isinstance(c.get(k), list) else []  # noqa: E731
    if kind == "DOCTOR":
        for f in lst("findings"):
            name = f.get("symptom") or f.get("label")
            if name:
                con.execute("INSERT INTO record_symptoms(record_pk, patient_id, visit_id, name, status, is_baseline, is_history, onset, intensity, source) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (rpk, pid, vid, str(name), _s(f.get("status")), int(bool(f.get("baseline"))), int(bool(f.get("history"))), _s(f.get("onset")), _s(f.get("intensity")), _s(f.get("source"))))
        for s in lst("statements"):
            if s.get("label"):
                con.execute("INSERT INTO record_judgments(record_pk, patient_id, visit_id, label, certainty, verified, source, said_text) VALUES (?,?,?,?,?,?,?,?)",
                            (rpk, pid, vid, str(s["label"]), _s(s.get("certainty")), int(s.get("verified") is not False), _s(s.get("source")), _s(s.get("text"))))
        for t in lst("tests"):
            if t.get("key"):
                r = t.get("result") if isinstance(t.get("result"), dict) else {}
                tm = t.get("times") if isinstance(t.get("times"), dict) else {}
                con.execute("INSERT INTO record_tests(record_pk, patient_id, visit_id, test_key, label, status, result_value, result_label, ordered_at, result_at, reviewed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (rpk, pid, vid, str(t["key"]), _s(t.get("label")), _s(t.get("status")), _s(r.get("value")), _s(r.get("label")), _s(tm.get("ordered_at")), _s(tm.get("result_at")), _s(tm.get("reviewed_at"))))
        for k in lst("conditions"):
            if k.get("label") and k.get("status"):
                con.execute("INSERT INTO record_conditions(record_pk, patient_id, visit_id, label, status, since, changed_at, reason, history_json) VALUES (?,?,?,?,?,?,?,?,?)",
                            (rpk, pid, vid, str(k["label"]), str(k["status"]), _s(k.get("since")), _s(k.get("changed_at")), _s(k.get("reason")), dumps(k.get("history") or [])))
        return
    for s in lst("symptoms"):
        if s.get("name"):
            con.execute("INSERT INTO record_symptoms(record_pk, patient_id, visit_id, name, status, source, detail) VALUES (?,?,?,?,?,?,?)",
                        (rpk, pid, vid, str(s["name"]), "PRESENT", "PATIENT_RECORD", _s(s.get("detail"))))
    cp = c.get("care_plan") if isinstance(c.get("care_plan"), dict) else {}
    for g in [x for x in (cp.get("guidelines") or []) if isinstance(x, dict)]:
        if not g.get("id") or g.get("type") not in ("MED", "LIFESTYLE", "REVISIT", "CONDITIONAL", "EMERGENCY") or not g.get("approved"):
            continue
        med = g.get("med") if isinstance(g.get("med"), dict) else {}
        rv = g.get("revisit") if isinstance(g.get("revisit"), dict) else {}
        con.execute("""INSERT OR REPLACE INTO care_guidelines(record_pk, patient_id, visit_id, visit_date, guideline_id, type, related, plain, start_date, end_date, repeat, reminder,
                       per_day, times_json, revisit_date, condition_json, action, approved_at, demo, body_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (rpk, pid, vid, vdate, str(g["id"]), g["type"], _s(g.get("related")), _s(g.get("plain")), _s(g.get("start")), _s(g.get("end")), _s(g.get("repeat")),
                     int(bool(g.get("reminder"))), _int(med.get("per_day")), dumps(med.get("times") or []), _s(rv.get("date")) or None,
                     dumps(g.get("condition")) if g.get("condition") else None, _s(g.get("action")), _s(g.get("approved_at")), int(bool(g.get("demo"))), dumps(g)))
    for ch in lst("guideline_changes"):
        if ch.get("id") and ch.get("action"):
            con.execute("INSERT OR IGNORE INTO guideline_changes(record_pk, patient_id, guideline_id, action, at, reason) VALUES (?,?,?,?,?,?)",
                        (rpk, pid, str(ch["id"]), str(ch["action"]), _s(ch.get("at")), _s(ch.get("reason"))))


def _int(x: Any) -> int | None:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def latest_patient_record_pks(con: sqlite3.Connection, pid: str) -> list[sqlite3.Row]:
    """방문마다 최신 환자 공개 기록(오래된 방문부터)."""
    return con.execute("""SELECT r.record_pk, v.visit_id, v.visit_date, v.visit_no FROM visit_records r JOIN visits v ON v.visit_pk = r.visit_pk
                          WHERE v.patient_id=? AND r.record_kind='PATIENT'
                          AND r.version = (SELECT MAX(version) FROM visit_records r2 WHERE r2.visit_pk = r.visit_pk AND r2.record_kind='PATIENT')
                          ORDER BY v.visit_date, v.visit_no""", (pid,)).fetchall()


def active_guidelines(con: sqlite3.Connection, pid: str) -> dict[str, sqlite3.Row]:
    """환자 앱 activeGuidelines 와 같은 규칙: 방문 순서대로 지침을 덮어쓰고, 뒤 방문의 END 기록이 있으면 뺀다."""
    out: dict[str, sqlite3.Row] = {}
    for r in latest_patient_record_pks(con, pid):
        for g in con.execute("SELECT * FROM care_guidelines WHERE record_pk=?", (r["record_pk"],)):
            out[g["guideline_id"]] = g
        for ch in con.execute("SELECT guideline_id FROM guideline_changes WHERE record_pk=? AND action='END'", (r["record_pk"],)):
            out.pop(ch["guideline_id"], None)
    return out


def _slots(g: sqlite3.Row) -> list[str]:
    if g["type"] == "MED":
        times = [t for t in json.loads(g["times_json"] or "[]") if isinstance(t, str) and t]
        n = g["per_day"] or 0
        if len(times) >= n and times:
            return times
        # 시각이 덜 정해졌으면 남은 횟수는 순번으로(예: 하루 3회인데 시각 1개 → 08:00, #2, #3)
        return times + [f"#{i + 1}" for i in range(len(times), max(n, 1))]
    if g["type"] == "LIFESTYLE" and g["repeat"] == "DAILY":
        return ["DAY"]
    return []


def _dates(start: str, end: str) -> Iterator[str]:
    d, e = date.fromisoformat(start), date.fromisoformat(end)
    while d <= e:
        yield d.isoformat()
        d += timedelta(days=1)


def _rebuild_schedule(con: sqlite3.Connection, pid: str, rpk: int, effective: str) -> None:
    """effective(이 기록 방문일) 이후 일정만 다시 만든다. 그 전 날짜 일정은 건드리지 않는다(이력 보존)."""
    active = active_guidelines(con, pid)
    want: set[tuple[str, str, str]] = set()
    kinds: dict[str, str] = {}
    for gid, g in active.items():
        slots = _slots(g)
        if not slots:
            continue
        start = g["start_date"] or g["visit_date"]
        end = g["end_date"] or (date.fromisoformat(start) + timedelta(days=SCHEDULE_DAYS_WITHOUT_END - 1)).isoformat()
        kinds[gid] = g["type"]
        for d in _dates(max(start, effective), end) if max(start, effective) <= end else []:
            for s in slots:
                want.add((gid, d, s))
    ts = now_iso()
    existing = {(r["guideline_id"], r["sched_date"], r["slot"]): r for r in con.execute(
        "SELECT * FROM care_schedule WHERE patient_id=? AND sched_date>=?", (pid, effective))}
    for key, r in existing.items():
        if key not in want and r["status"] == "PLANNED":
            con.execute("UPDATE care_schedule SET status='CANCELLED', source_record_pk=?, changed_at=?, change_reason=? WHERE patient_id=? AND guideline_id=? AND sched_date=? AND slot=?",
                        (rpk, ts, "GUIDELINE_ENDED" if key[0] not in active else "GUIDELINE_CHANGED", pid, *key))
    for key in want:
        r = existing.get(key)
        if r is None:
            con.execute("INSERT INTO care_schedule(patient_id, guideline_id, sched_date, slot, kind, status, source_record_pk, changed_at) VALUES (?,?,?,?,?,?,?,?)",
                        (pid, *key, kinds[key[0]], "PLANNED", rpk, ts))
        elif r["status"] == "CANCELLED":
            con.execute("UPDATE care_schedule SET status='PLANNED', source_record_pk=?, changed_at=?, change_reason='GUIDELINE_RESUMED' WHERE patient_id=? AND guideline_id=? AND sched_date=? AND slot=?",
                        (rpk, ts, pid, *key))


def load_visits_dict(pid: str) -> dict:
    """V8 JSON 저장소와 같은 모양으로 돌려준다(API 응답 모양 유지)."""
    with ro() as con:
        visits = {}
        for v in con.execute("SELECT * FROM visits WHERE patient_id=? ORDER BY visit_date, visit_no", (pid,)):
            recs: dict[str, list] = {}
            for r in con.execute("SELECT * FROM visit_records WHERE visit_pk=? ORDER BY record_kind, version", (v["visit_pk"],)):
                recs.setdefault(r["record_kind"], []).append({"version": r["version"], "sha256": r["sha256"], "saved_at": r["saved_at"],
                                                              "approved_by": r["approved_by"], "content": json.loads(r["content_json"])})
            visits[v["visit_id"]] = {"visit_id": v["visit_id"], "visit_no": v["visit_no"], "date": v["visit_date"], "kind": v["visit_kind"], "records": recs}
    return {"patient_id": pid, "visits": visits}


# ======================= 복약·생활 관리 집계 =======================

def adherence(pid: str, frm: str, to: str) -> dict:
    """날짜·지침별: 예정 횟수(PLANNED 일정), 환자가 완료 표시, 미이행 표시, 아직 확인하지 않음, 일정 변경·종료로 빠진 횟수.
    환자 표시는 자기보고다(실제 복약 확인 아님). 같은 칸에 표시가 여러 번 오면 가장 늦게 받은 묶음의 표시."""
    with ro() as con:
        sched = con.execute("SELECT * FROM care_schedule WHERE patient_id=? AND sched_date BETWEEN ? AND ? ORDER BY guideline_id, sched_date, slot", (pid, frm, to)).fetchall()
        marks = {}
        for m in con.execute("""SELECT a.* FROM adherence_marks a JOIN followup_bundles b ON b.bundle_pk = a.bundle_pk
                                WHERE a.patient_id=? AND a.mark_date BETWEEN ? AND ? ORDER BY b.received_at, a.bundle_pk""", (pid, frm, to)):
            marks[(m["guideline_id"], m["mark_date"], m["slot"])] = m["mark"]
        active = active_guidelines(con, pid)
        plains = {r["guideline_id"]: r["plain"] for r in con.execute("SELECT guideline_id, plain FROM care_guidelines WHERE patient_id=? ORDER BY record_pk", (pid,))}
    rows: dict[tuple[str, str], dict] = {}
    for s in sched:
        k = (s["guideline_id"], s["sched_date"])
        r = rows.setdefault(k, {"guideline_id": k[0], "date": k[1], "kind": s["kind"], "planned": 0, "done_reported": 0, "not_done_reported": 0, "unchecked": 0, "changed": 0, "slots": []})
        mk = marks.get((s["guideline_id"], s["sched_date"], s["slot"]))
        if s["status"] == "CANCELLED":
            r["changed"] += 1
            r["slots"].append({"slot": s["slot"], "state": "CHANGED_OR_ENDED", "reason": s["change_reason"], "mark": mk})
            continue
        r["planned"] += 1
        if mk == "DONE_REPORTED":
            r["done_reported"] += 1
        elif mk == "NOT_DONE_REPORTED":
            r["not_done_reported"] += 1
        else:
            r["unchecked"] += 1
        r["slots"].append({"slot": s["slot"], "state": mk or "UNCHECKED"})
    out = sorted(rows.values(), key=lambda r: (r["guideline_id"], r["date"]))
    for r in out:
        r["plain"] = plains.get(r["guideline_id"])
        r["guideline_state"] = "ACTIVE" if r["guideline_id"] in active else "ENDED_BY_DOCTOR"
    return {"patient_id": pid, "from": frm, "to": to, "days": out, "note": "환자 완료 표시는 자기보고이며 실제 복약 확인이 아닙니다"}


# ======================= 치료 기간 기록 =======================

def project_followup(con: sqlite3.Connection, bpk: int, pid: str, bundle: dict) -> None:
    for s in [x for x in (bundle.get("symptom_series") or []) if isinstance(x, dict)]:
        for p in [x for x in (s.get("points") or []) if isinstance(x, dict)]:
            if s.get("name") and p.get("at"):
                con.execute("INSERT OR IGNORE INTO symptom_logs(bundle_pk, patient_id, name, at, status, severity, score, trend) VALUES (?,?,?,?,?,?,?,?)",
                            (bpk, pid, str(s["name"]), str(p["at"]), _s(p.get("status")), _s(p.get("severity")), _int(p.get("score")), _s(p.get("trend"))))
    for a in [x for x in (bundle.get("adherence") or []) if isinstance(x, dict)]:
        gid = a.get("guideline_id")
        for d in [x for x in (a.get("days") or []) if isinstance(x, dict)]:
            for sl in [x for x in (d.get("slots") or []) if isinstance(x, dict)]:
                if gid and d.get("date") and sl.get("slot") and sl.get("mark") in ("DONE_REPORTED", "NOT_DONE_REPORTED"):
                    con.execute("INSERT OR IGNORE INTO adherence_marks(bundle_pk, patient_id, guideline_id, mark_date, slot, mark) VALUES (?,?,?,?,?,?)",
                                (bpk, pid, str(gid), str(d["date"]), str(sl["slot"]), sl["mark"]))
    for al in [x for x in (bundle.get("alerts") or []) if isinstance(x, dict)]:
        if al.get("at"):
            con.execute("INSERT OR IGNORE INTO care_alerts(bundle_pk, patient_id, at, level, level_ko, items_json, response) VALUES (?,?,?,?,?,?,?)",
                        (bpk, pid, str(al["at"]), _int(al.get("level")), _s(al.get("level_ko")), dumps(al.get("items") or []), _s(al.get("response"))))


def counts(path: Path | None = None) -> dict[str, int]:
    tables = ["patients", "visits", "visit_records", "record_symptoms", "record_judgments", "record_conditions", "record_tests", "care_guidelines",
              "guideline_changes", "care_schedule", "link_codes", "device_links", "previsit_handoffs", "followup_bundles", "symptom_logs",
              "adherence_marks", "care_alerts", "relay_messages"]
    with ro(path) as con:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
