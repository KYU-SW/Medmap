"""SQLite 저장소 관리 도구(V9). 합성 환자 자료만 다룬다.

  python -m medmap_integration.dbtools migrate-json  --src <V8 JSON 저장소 폴더> [--db <sqlite>] [--backup-dir <폴더>]
      V8 JSON(환자별 SYN-xxxx.json + links.json)을 SQLite 로 옮긴다. 먼저 원본 폴더를 통째로 백업(tar.gz + SHA-256)하고,
      원본 파일은 지우거나 고치지 않는다. 같은 기록(방문·종류·판 번호, 코드, 토큰, message_id)은 다시 넣지 않으므로 여러 번 돌려도 그대로.
  python -m medmap_integration.dbtools export-json   --out <새 폴더> [--db <sqlite>]
      SQLite → V8 JSON 형식(되돌리기). 그 폴더를 MEDMAP_VISIT_STORE 로, MEDMAP_STORE_BACKEND=json 으로 켜면 V8 방식으로 돈다.
      (중계 메시지는 V8 에서 메모리였으므로 JSON 으로는 옮기지 않는다 → relay_messages.json 으로 따로 남김)
  python -m medmap_integration.dbtools backup        --out <파일.sqlite3> [--db <sqlite>]
      서버가 켜진 채로도 안전한 온라인 백업(sqlite backup API) + 무결성 검사 + SHA-256 기록(<파일>.sha256).
  python -m medmap_integration.dbtools restore       --src <백업.sqlite3> [--db <sqlite>] [--force]
      서버를 끈 뒤 실행. 백업 무결성·SHA-256 확인 → 지금 DB 를 <db>.before-restore-<시각> 으로 남기고 교체.
      복원하면 중계 epoch 를 새로 만든다(앱이 메시지를 처음부터 다시 받게 → 번호가 되돌아가도 놓치지 않음).
  python -m medmap_integration.dbtools check         [--db <sqlite>]
      무결성(integrity_check)·외래키(foreign_key_check)·테이블별 행 수.
  python -m medmap_integration.dbtools reset-demo    --db <시연용 sqlite> --confirm-demo
      시연용 DB 만 비운다. 파일 이름에 'demo' 가 없으면 거부(운영·시험 기록을 실수로 지우지 않게). 비우기 전에 자동 백업.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tarfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import store_sqlite as db

PID_RE_GLOB = "SYN-"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------- migrate ----------------

def backup_json_dir(src: Path, backup_dir: Path) -> dict:
    backup_dir.mkdir(parents=True, exist_ok=True)
    out = backup_dir / f"json_store_backup_{_stamp()}.tar.gz"
    with tarfile.open(out, "w:gz") as t:
        for f in sorted(src.iterdir()):
            if f.is_file() and f.suffix == ".json":
                t.add(f, arcname=f.name)
    digest = sha256_file(out)
    (out.parent / (out.name + ".sha256")).write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return {"backup": str(out), "sha256": digest}


def migrate_json(src: Path, dbp: Path, backup_dir: Path | None) -> dict:
    if not src.is_dir():
        raise SystemExit(f"원본 폴더 없음: {src}")
    bk = backup_json_dir(src, backup_dir or (src.parent / "backups"))
    before = {f.name: sha256_file(f) for f in src.iterdir() if f.is_file() and f.suffix == ".json"}
    stats = {"visits_new": 0, "records_new": 0, "records_same": 0, "codes_new": 0, "links_new": 0, "previsit_new": 0, "followup_new": 0, "skipped_non_synthetic": 0}
    con = db.connect(dbp)
    try:
        con.execute("BEGIN IMMEDIATE")
        try:
            for f in sorted(src.glob("SYN-*.json")):
                data = json.loads(f.read_text(encoding="utf-8"))
                pid = data.get("patient_id") or f.stem
                if not pid.startswith(PID_RE_GLOB):
                    stats["skipped_non_synthetic"] += 1
                    continue
                db.ensure_patient(con, pid)
                touched_dates = []
                for vid, v in sorted(data.get("visits", {}).items(), key=lambda kv: (kv[1]["date"], kv[1]["visit_no"])):
                    row = con.execute("SELECT * FROM visits WHERE patient_id=? AND visit_id=?", (pid, vid)).fetchone()
                    if row is None:
                        vpk = con.execute("INSERT INTO visits(patient_id, visit_id, visit_no, visit_date, visit_kind, created_at) VALUES (?,?,?,?,?,?)",
                                          (pid, vid, v["visit_no"], v["date"], v["kind"], db.now_iso())).lastrowid
                        stats["visits_new"] += 1
                    else:
                        vpk = row["visit_pk"]
                    for kind, versions in v.get("records", {}).items():
                        for e in versions:
                            got = con.execute("SELECT sha256 FROM visit_records WHERE visit_pk=? AND record_kind=? AND version=?", (vpk, kind, e["version"])).fetchone()
                            if got is not None:
                                if got["sha256"] != e["sha256"]:
                                    raise SystemExit(f"충돌: {pid} {vid} {kind} v{e['version']} 내용이 이미 다른 값으로 있음(중단, 아무것도 바꾸지 않음)")
                                stats["records_same"] += 1
                                continue
                            rpk = con.execute("INSERT INTO visit_records(visit_pk, record_kind, version, sha256, saved_at, approved_by, content_json) VALUES (?,?,?,?,?,?,?)",
                                              (vpk, kind, e["version"], e["sha256"], e["saved_at"], e.get("approved_by"), db.dumps(e["content"]))).lastrowid
                            db._project_record(con, rpk, pid, vid, v["date"], kind, e["content"])
                            stats["records_new"] += 1
                            if kind == "PATIENT":
                                touched_dates.append((v["date"], rpk))
                for d, rpk in sorted(touched_dates):
                    db._rebuild_schedule(con, pid, rpk, d)
            links = src / "links.json"
            if links.is_file():
                L = json.loads(links.read_text(encoding="utf-8"))
                for pid, p in L.get("patients", {}).items():
                    if not pid.startswith(PID_RE_GLOB):
                        continue
                    db.ensure_patient(con, pid)
                    if p.get("current_visit"):
                        con.execute("UPDATE patients SET current_visit_id=COALESCE(current_visit_id, ?) WHERE patient_id=?", (p["current_visit"], pid))
                    for it in p.get("previsit", []):
                        cur = con.execute("INSERT OR IGNORE INTO previsit_handoffs(patient_id, visit_id, message_id, handoff_id, content_digest, received_at, handoff_json, summary_text) VALUES (?,?,?,?,?,?,?,?)",
                                          (pid, it.get("visit_id"), it["message_id"], it.get("handoff_id"), it.get("content_digest"), it["received_at"], db.dumps(it["handoff"]), it.get("summary_text")))
                        stats["previsit_new"] += cur.rowcount
                    for it in p.get("followup", []):
                        b = it["bundle"]
                        cur = con.execute("INSERT OR IGNORE INTO followup_bundles(patient_id, visit_id, message_id, from_date, to_date, received_at, bundle_json) VALUES (?,?,?,?,?,?,?)",
                                          (pid, it.get("visit_id"), it["message_id"], b.get("from"), b.get("to"), it["received_at"], db.dumps(b)))
                        if cur.rowcount:
                            stats["followup_new"] += 1
                            db.project_followup(con, cur.lastrowid, pid, b)
                for code, c in L.get("codes", {}).items():
                    if c["patient_id"].startswith(PID_RE_GLOB):
                        db.ensure_patient(con, c["patient_id"])
                        cur = con.execute("INSERT OR IGNORE INTO link_codes(code, patient_id, created_at, expires_at, used_at) VALUES (?,?,?,?,?)",
                                          (code, c["patient_id"], c["expires_at"], c["expires_at"], c["expires_at"] if c.get("used") else None))
                        stats["codes_new"] += cur.rowcount
                for th, k in L.get("links", {}).items():
                    if k["patient_id"].startswith(PID_RE_GLOB):
                        db.ensure_patient(con, k["patient_id"])
                        cur = con.execute("INSERT OR IGNORE INTO device_links(token_sha256, patient_id, claimed_at, device_label, last_seen, revoked_at) VALUES (?,?,?,?,?,?)",
                                          (th, k["patient_id"], k["claimed_at"], k.get("device_label"), k.get("last_seen"), k.get("revoked") if isinstance(k.get("revoked"), str) else (db.now_iso() if k.get("revoked") else None)))
                        stats["links_new"] += cur.rowcount
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()
    after = {f.name: sha256_file(f) for f in src.iterdir() if f.is_file() and f.suffix == ".json"}
    if before != after:
        raise SystemExit("원본 JSON 이 이전 중에 바뀌었습니다(확인 필요)")
    return {"source_unchanged": True, **bk, **stats, "db": str(dbp), "counts": db.counts(dbp)}


# ---------------- export (rollback to JSON) ----------------

def export_json(dbp: Path, out: Path) -> dict:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"내보낼 폴더가 비어 있지 않습니다(덮어쓰지 않음): {out}")
    out.mkdir(parents=True, exist_ok=True)
    con = db.connect(dbp)
    n_files = 0
    try:
        pids = [r[0] for r in con.execute("SELECT patient_id FROM patients ORDER BY patient_id")]
        links = {"codes": {}, "links": {}, "patients": {}, "seen": {}}
        relay = []
        for pid in pids:
            visits = {}
            for v in con.execute("SELECT * FROM visits WHERE patient_id=? ORDER BY visit_date, visit_no", (pid,)):
                recs: dict = {}
                for r in con.execute("SELECT * FROM visit_records WHERE visit_pk=? ORDER BY record_kind, version", (v["visit_pk"],)):
                    recs.setdefault(r["record_kind"], []).append({"version": r["version"], "sha256": r["sha256"], "saved_at": r["saved_at"], "approved_by": r["approved_by"], "content": json.loads(r["content_json"])})
                visits[v["visit_id"]] = {"visit_id": v["visit_id"], "visit_no": v["visit_no"], "date": v["visit_date"], "kind": v["visit_kind"], "records": recs}
            if visits:
                (out / f"{pid}.json").write_text(json.dumps({"patient_id": pid, "visits": visits}, ensure_ascii=False, indent=1), encoding="utf-8")
                n_files += 1
            cur = con.execute("SELECT current_visit_id FROM patients WHERE patient_id=?", (pid,)).fetchone()[0]
            pv = [{"received_at": r["received_at"], "message_id": r["message_id"], "handoff_id": r["handoff_id"], "content_digest": r["content_digest"], "visit_id": r["visit_id"], "handoff": json.loads(r["handoff_json"]), "summary_text": r["summary_text"]}
                  for r in con.execute("SELECT * FROM previsit_handoffs WHERE patient_id=? ORDER BY previsit_pk", (pid,))]
            fu = [{"received_at": r["received_at"], "message_id": r["message_id"], "bundle": json.loads(r["bundle_json"])}
                  for r in con.execute("SELECT * FROM followup_bundles WHERE patient_id=? ORDER BY bundle_pk", (pid,))]
            links["patients"][pid] = {"current_visit": cur, "previsit": pv[-5:], "followup": fu[-5:]}
            for x in pv + fu:
                links["seen"][f"{pid}:{x['message_id']}"] = x["received_at"]
        for r in con.execute("SELECT * FROM link_codes"):
            links["codes"][r["code"]] = {"patient_id": r["patient_id"], "expires_at": r["expires_at"], "used": bool(r["used_at"])}
        for r in con.execute("SELECT * FROM device_links"):
            links["links"][r["token_sha256"]] = {"patient_id": r["patient_id"], "claimed_at": r["claimed_at"], "device_label": r["device_label"], "last_seen": r["last_seen"], **({"revoked": r["revoked_at"]} if r["revoked_at"] else {})}
        for r in con.execute("SELECT * FROM relay_messages ORDER BY msg_id"):
            relay.append({k: r[k] for k in r.keys()})
    finally:
        con.close()
    (out / "links.json").write_text(json.dumps(links, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "relay_messages.json").write_text(json.dumps(relay, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"out": str(out), "patient_files": n_files, "relay_messages": len(relay), "note": "MEDMAP_STORE_BACKEND=json MEDMAP_VISIT_STORE=<out> 으로 V8 방식 실행"}


# ---------------- backup / restore / check ----------------

def check(dbp: Path) -> dict:
    con = sqlite3.connect(str(dbp))
    try:
        integ = con.execute("PRAGMA integrity_check").fetchone()[0]
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        con.close()
    return {"db": str(dbp), "integrity": integ, "foreign_key_violations": len(fk), "counts": db.counts(dbp)}


def backup(dbp: Path, out: Path) -> dict:
    if out.exists():
        raise SystemExit(f"백업 파일이 이미 있습니다(덮어쓰지 않음): {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    src = db.connect(dbp)
    dst = sqlite3.connect(str(out))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    c = check(out)
    if c["integrity"] != "ok" or c["foreign_key_violations"]:
        raise SystemExit(f"백업 검사 실패: {c}")
    digest = sha256_file(out)
    (out.parent / (out.name + ".sha256")).write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    return {"backup": str(out), "sha256": digest, **c}


def restore(src: Path, dbp: Path, force: bool) -> dict:
    side = src.parent / (src.name + ".sha256")
    if side.is_file():
        want = side.read_text(encoding="utf-8").split()[0]
        if sha256_file(src) != want:
            raise SystemExit("백업 파일 SHA-256 이 기록과 다릅니다(복원 중단)")
    elif not force:
        raise SystemExit("백업 옆 .sha256 기록이 없습니다(--force 로만 진행)")
    c = check(src)
    if c["integrity"] != "ok" or c["foreign_key_violations"]:
        raise SystemExit(f"백업 무결성 실패: {c}")
    kept = None
    if dbp.exists():
        kept = dbp.with_name(dbp.name + f".before-restore-{_stamp()}")
        # 서버가 쓰는 중이면 WAL 까지 합쳐 온전한 사본으로 남긴다
        s = sqlite3.connect(str(dbp))
        d = sqlite3.connect(str(kept))
        try:
            s.backup(d)
        finally:
            d.close()
            s.close()
    tmp = dbp.with_name(dbp.name + ".restoring")
    shutil.copyfile(src, tmp)
    con = sqlite3.connect(str(tmp))
    try:
        new_epoch = uuid.uuid4().hex[:12]
        con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('relay_epoch', ?)", (new_epoch,))
        con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('restored_from', ?)", (f"{src.name} @ {_stamp()}",))
        con.commit()
    finally:
        con.close()
    for suffix in ("-wal", "-shm"):
        w = dbp.with_name(dbp.name + suffix)
        if w.exists():
            w.unlink()
    os.replace(tmp, dbp)
    db._INITED.clear()
    return {"restored": str(dbp), "from": str(src), "previous_kept_as": str(kept) if kept else None, "new_relay_epoch": new_epoch, **check(dbp)}


def reset_demo(dbp: Path, confirm: bool) -> dict:
    if not confirm or "demo" not in dbp.name.lower():
        raise SystemExit("시연용 DB(파일 이름에 demo 포함)만, --confirm-demo 와 함께 비울 수 있습니다")
    out = {}
    if dbp.exists():
        out["backup_before_reset"] = backup(dbp, dbp.with_name(dbp.name + f".before-reset-{_stamp()}"))["backup"]
        for suffix in ("", "-wal", "-shm"):
            w = dbp.with_name(dbp.name + suffix)
            if w.exists():
                w.unlink()
    db._INITED.clear()
    out.update(check_new(dbp))
    return out


def check_new(dbp: Path) -> dict:
    db.connect(dbp).close()
    return check(dbp)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="medmap_integration.dbtools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate-json"); m.add_argument("--src", required=True); m.add_argument("--db"); m.add_argument("--backup-dir")
    e = sub.add_parser("export-json"); e.add_argument("--out", required=True); e.add_argument("--db")
    b = sub.add_parser("backup"); b.add_argument("--out", required=True); b.add_argument("--db")
    r = sub.add_parser("restore"); r.add_argument("--src", required=True); r.add_argument("--db"); r.add_argument("--force", action="store_true")
    c = sub.add_parser("check"); c.add_argument("--db")
    z = sub.add_parser("reset-demo"); z.add_argument("--db", required=True); z.add_argument("--confirm-demo", action="store_true")
    a = ap.parse_args(argv)
    dbp = Path(a.db) if getattr(a, "db", None) else db.db_path()
    if a.cmd == "migrate-json":
        res = migrate_json(Path(a.src), dbp, Path(a.backup_dir) if a.backup_dir else None)
    elif a.cmd == "export-json":
        res = export_json(dbp, Path(a.out))
    elif a.cmd == "backup":
        res = backup(dbp, Path(a.out))
    elif a.cmd == "restore":
        res = restore(Path(a.src), dbp, a.force)
    elif a.cmd == "check":
        res = check(dbp)
    else:
        res = reset_demo(dbp, a.confirm_demo)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
