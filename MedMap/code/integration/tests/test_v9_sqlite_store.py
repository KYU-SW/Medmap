"""V9 SQLite 저장소: 재시작 유지, 동시 저장 유실 없음, 메시지 상태·중복·복구, 환자·방문 범위 거부, 예정 횟수 기준 복약 집계,
지침 변경 시 이후 일정만 바뀜, JSON 이전(백업·반복 실행 중복 없음)·되돌리기, 백업·복원(epoch 변경). 합성 환자만."""
import json
import os
import tempfile
import threading
import unittest
import warnings
from pathlib import Path

from helpers import VECTORS

warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap_integration import dbtools, store_sqlite as db  # noqa: E402
from medmap_integration.app import app  # noqa: E402

C = TestClient(app)
TMP = tempfile.TemporaryDirectory()
H = lambda t: {"X-MedMap-Link": t}  # noqa: E731
HANDOFF = VECTORS["cases"]["full_qr"]["handoff"]


_PREV_BACKEND = None


def setUpModule():
    global _PREV_BACKEND
    os.environ["MEDMAP_VISIT_STORE"] = TMP.name
    _PREV_BACKEND = os.environ.pop("MEDMAP_STORE_BACKEND", None)  # 이 모듈은 SQLite 시험(끝나면 원래 값으로)


def tearDownModule():
    os.environ.pop("MEDMAP_VISIT_STORE", None)
    if _PREV_BACKEND is not None:
        os.environ["MEDMAP_STORE_BACKEND"] = _PREV_BACKEND
    TMP.cleanup()


def pair(pid):
    code = C.post(f"/v1/integration/link/{pid}/code").json()["code"]
    return C.post("/v1/integration/patient-link/claim", json={"code": code}).json()["token"]


def save(pid, vid, kind, content, *, no=1, date="2026-12-01", vkind="FIRST", by="담당 의사"):
    return C.post(f"/v1/integration/visits/{pid}/{vid}/records", json={"record_kind": kind, "visit": {"visit_no": no, "date": date, "kind": vkind}, "content": content, "approved_by": by})


def med(gid, per_day, times, start, end=None, vid="V-20261201-a"):
    return {"id": gid, "patient_id": "x", "visit_id": vid, "type": "MED", "plain": "약 드세요(시연)", "start": start, "end": end, "repeat": "DAILY", "reminder": True,
            "med": {"name": "약A", "dose": "1", "unit": "정", "per_day": per_day, "times": times, "note": None}, "approved": True, "demo": True}


def patient_record(pid, vid, date, guidelines, changes=()):
    return {"schema": "t", "patient": {"id": pid, "name": "합성"}, "visit": {"visit_id": vid, "date": date},
            "care_plan": {"demo": True, "guidelines": guidelines} if guidelines else None, "guideline_changes": list(changes), "symptoms": [{"name": "기침", "detail": ""}]}


def restart():
    """서버 재시작 흉내: 연결 캐시를 비우고 새 연결로만 읽는다(실제 프로세스 재시작 시험은 integration/tools/v9_restart_check)."""
    db._INITED.clear()


class SqlitePersistence(unittest.TestCase):
    def test_records_and_history_survive_restart(self):
        self.assertEqual(save("SYN-0901", "V-20261201-a", "DOCTOR", {"findings": [{"label": "기침", "status": "PRESENT"}]}).json()["status"], "SAVED")
        self.assertEqual(save("SYN-0901", "V-20261201-a", "DOCTOR", {"findings": [{"label": "기침", "status": "ABSENT"}]}).json()["version"], 2)
        restart()
        got = C.get("/v1/integration/visits/SYN-0901").json()
        self.assertEqual(got["store"], "SQLITE")
        self.assertEqual(got["visits"][0]["doctor"]["n_versions"], 2)
        hist = C.get("/v1/integration/visits/SYN-0901/V-20261201-a/history?record_kind=DOCTOR").json()["versions"]
        self.assertEqual([v["content"]["findings"][0]["status"] for v in hist], ["PRESENT", "ABSENT"])

    def test_concurrent_saves_lose_nothing(self):
        errs, res = [], []

        def worker(i):
            try:
                res.append(save("SYN-0902", "V-20261201-a", "DOCTOR", {"n": i}).json())
            except Exception as e:  # noqa: BLE001
                errs.append(e)
        ts = [threading.Thread(target=worker, args=(i,)) for i in range(24)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(sorted(r["version"] for r in res), list(range(1, 25)))
        hist = C.get("/v1/integration/visits/SYN-0902/V-20261201-a/history?record_kind=DOCTOR").json()["versions"]
        self.assertEqual(sorted(v["content"]["n"] for v in hist), list(range(24)))

    def test_projection_tables_filled(self):
        doc = {"findings": [{"label": "기침", "symptom": "기침", "status": "PRESENT", "history": False}],
               "statements": [{"label": "폐렴", "certainty": "CONFIRMED", "verified": True}],
               "tests": [{"key": "cxr", "label": "흉부 X선", "status": "RESULTED", "result": {"value": "ABN", "label": "이상"}, "times": {"result_at": "2026-12-01T10:00:00Z"}}],
               "conditions": [{"label": "폐렴", "status": "ACTIVE_TREATMENT", "since": "2026-12-01"}]}
        save("SYN-0903", "V-20261201-a", "DOCTOR", doc)
        with db.ro() as con:
            self.assertEqual(con.execute("SELECT status FROM record_conditions WHERE patient_id='SYN-0903'").fetchone()[0], "ACTIVE_TREATMENT")
            self.assertEqual(con.execute("SELECT result_value FROM record_tests WHERE patient_id='SYN-0903'").fetchone()[0], "ABN")
            self.assertEqual(con.execute("SELECT certainty FROM record_judgments WHERE patient_id='SYN-0903'").fetchone()[0], "CONFIRMED")


class RelayV9(unittest.TestCase):
    def test_states_idempotent_and_epoch_stable(self):
        body = {"visit_id": "V-20261201-a", "kind": "TEST_EXPLAIN", "payload": {"test": "ctpa"}, "client_msg_id": "doc-msg-001"}
        a = C.post("/v1/integration/relay/SYN-0910/to-patient", json=body).json()
        self.assertEqual((a["status"], a["state"]), ("QUEUED", "STORED"))
        b = C.post("/v1/integration/relay/SYN-0910/to-patient", json=body).json()
        self.assertEqual((b["status"], b["id"]), ("DUPLICATE", a["id"]))
        e1 = C.get("/v1/integration/relay/SYN-0910/to-patient").json()["epoch"]
        restart()
        tok = pair("SYN-0910")
        box = C.get("/v1/integration/patient-link/inbox?after=0", headers=H(tok)).json()
        self.assertEqual(box["epoch"], e1)  # 재시작해도 같은 epoch(메시지가 DB 에 남아 있으므로)
        self.assertEqual([m["id"] for m in box["messages"]], [a["id"]])  # 재시작 전 보낸 메시지 복구
        self.assertEqual(C.get(f"/v1/integration/relay/SYN-0910/to-patient/{a['id']}").json()["state"], "DELIVERED")
        C.post("/v1/integration/patient-link/inbox/ack", json={"ids": [a["id"]]}, headers=H(tok))
        st = C.get(f"/v1/integration/relay/SYN-0910/to-patient/{a['id']}").json()
        self.assertEqual((st["state"], bool(st["acked_at"])), ("ACKED", True))

    def test_rejected_reply_can_be_resent(self):
        tok = pair("SYN-0911")
        m = C.post("/v1/integration/relay/SYN-0911/to-patient", json={"visit_id": "V-20261201-a", "kind": "TEST_EXPLAIN", "payload": {}}).json()
        bad = C.post("/v1/integration/patient-link/reply", json={"message_id": "rep-0001", "visit_id": "V-20261202-b", "kind": "DECISION", "reply_to": m["id"], "payload": {}}, headers=H(tok))
        self.assertEqual(bad.status_code, 409)
        ok = C.post("/v1/integration/patient-link/reply", json={"message_id": "rep-0001", "visit_id": "V-20261201-a", "kind": "DECISION", "reply_to": m["id"], "payload": {"decision": "CONSENT"}}, headers=H(tok)).json()
        self.assertEqual(ok["status"], "RECEIVED_BY_SERVER")
        again = C.post("/v1/integration/patient-link/reply", json={"message_id": "rep-0001", "visit_id": "V-20261201-a", "kind": "DECISION", "reply_to": m["id"], "payload": {"decision": "CONSENT"}}, headers=H(tok)).json()
        self.assertEqual(again["status"], "DUPLICATE")
        got = C.get("/v1/integration/relay/SYN-0911/to-doctor?visit_id=V-20261201-a").json()["messages"]
        self.assertEqual(len(got), 1)


class Isolation(unittest.TestCase):
    def test_token_scope_and_revoke(self):
        a, b = pair("SYN-0920"), pair("SYN-0921")
        C.put("/v1/integration/link/SYN-0920/visit", json={"visit_id": "V-20261201-a"})
        r = C.post("/v1/integration/patient-link/previsit", json={"message_id": "pv-00001", "handoff": HANDOFF, "patient_id": "SYN-0921"}, headers=H(a))
        self.assertEqual(r.status_code, 409)  # 환자 A 토큰으로 환자 B 기록
        r = C.post("/v1/integration/patient-link/previsit", json={"message_id": "pv-00002", "handoff": HANDOFF, "patient_id": "SYN-0920", "visit_id": "V-20261209-z"}, headers=H(a))
        self.assertEqual(r.status_code, 409)  # 다른 방문
        r = C.post("/v1/integration/patient-link/followup", json={"message_id": "fu-00001", "bundle": {"patient_id": "SYN-0921"}}, headers=H(a))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(C.get("/v1/integration/link/SYN-0921/previsit").json()["count"], 0)
        ok = C.post("/v1/integration/patient-link/previsit", json={"message_id": "pv-00003", "handoff": HANDOFF, "patient_id": "SYN-0920", "visit_id": "V-20261201-a"}, headers=H(a)).json()
        self.assertEqual(ok["status"], "RECEIVED")
        # 거절된 message_id 는 처리됨으로 남지 않음
        self.assertEqual(C.post("/v1/integration/patient-link/previsit", json={"message_id": "pv-00002", "handoff": HANDOFF, "patient_id": "SYN-0920"}, headers=H(a)).json()["status"], "RECEIVED")
        C.post("/v1/integration/patient-link/unlink", headers=H(a))
        self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H(a)).status_code, 401)
        self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H(b)).json()["patient_id"], "SYN-0921")
        C.post("/v1/integration/link/SYN-0921/revoke", json={})
        self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H(b)).status_code, 401)

    def test_code_claimed_once_under_race(self):
        code = C.post("/v1/integration/link/SYN-0922/code").json()["code"]
        out = []
        ts = [threading.Thread(target=lambda: out.append(C.post("/v1/integration/patient-link/claim", json={"code": code}).status_code)) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(out), [200] + [404] * 7)


class Adherence(unittest.TestCase):
    def test_planned_count_not_marked_count(self):
        pid = "SYN-0930"
        tok = pair(pid)
        save(pid, "V-20261201-a", "PATIENT", patient_record(pid, "V-20261201-a", "2026-12-01", [med("g-med", 3, ["08:00", "13:00", "19:00"], "2026-12-01", "2026-12-03")]))
        bundle = {"patient_id": pid, "from": "2026-12-01", "to": "2026-12-03", "adherence": [{"guideline_id": "g-med", "days": [
            {"date": "2026-12-01", "slots": [{"slot": "08:00", "mark": "DONE_REPORTED"}]},
            {"date": "2026-12-02", "slots": [{"slot": "08:00", "mark": "DONE_REPORTED"}, {"slot": "13:00", "mark": "NOT_DONE_REPORTED"}]}]}]}
        self.assertEqual(C.post("/v1/integration/patient-link/followup", json={"message_id": "fu-30001", "bundle": bundle}, headers=H(tok)).json()["status"], "RECEIVED")
        ad = C.get(f"/v1/integration/link/{pid}/adherence?from=2026-12-01&to=2026-12-03").json()
        d = {r["date"]: r for r in ad["days"]}
        self.assertEqual((d["2026-12-01"]["planned"], d["2026-12-01"]["done_reported"], d["2026-12-01"]["unchecked"]), (3, 1, 2))
        self.assertEqual((d["2026-12-02"]["done_reported"], d["2026-12-02"]["not_done_reported"], d["2026-12-02"]["unchecked"]), (1, 1, 1))
        self.assertEqual((d["2026-12-03"]["planned"], d["2026-12-03"]["unchecked"]), (3, 3))

    def test_change_only_affects_later_days(self):
        pid = "SYN-0931"
        save(pid, "V-20261201-a", "PATIENT", patient_record(pid, "V-20261201-a", "2026-12-01", [med("g1", 2, ["08:00", "20:00"], "2026-12-01", "2026-12-10")]))
        # 12-05 재방문: g1 종료, 하루 1회 새 지침 g2
        save(pid, "V-20261205-b", "PATIENT", patient_record(pid, "V-20261205-b", "2026-12-05", [med("g2", 1, ["08:00"], "2026-12-05", "2026-12-10", "V-20261205-b")],
                                                             [{"id": "g1", "action": "END", "at": "2026-12-05", "reason": "의사가 종료"}]), no=2, date="2026-12-05", vkind="REVISIT")
        ad = C.get(f"/v1/integration/link/{pid}/adherence?from=2026-12-01&to=2026-12-10").json()["days"]
        g1 = {r["date"]: r for r in ad if r["guideline_id"] == "g1"}
        self.assertEqual(g1["2026-12-04"]["planned"], 2)            # 이전 일정 보존
        self.assertEqual((g1["2026-12-05"]["planned"], g1["2026-12-05"]["changed"]), (0, 2))  # 이후는 일정 변경·종료
        self.assertEqual(g1["2026-12-05"]["guideline_state"], "ENDED_BY_DOCTOR")
        g2 = {r["date"]: r for r in ad if r["guideline_id"] == "g2"}
        self.assertEqual((min(g2), g2["2026-12-05"]["planned"]), ("2026-12-05", 1))

    def test_missing_times_still_count_per_day(self):
        pid = "SYN-0932"
        save(pid, "V-20261201-a", "PATIENT", patient_record(pid, "V-20261201-a", "2026-12-01", [med("g3", 3, ["08:00"], "2026-12-01", "2026-12-01")]))
        r = C.get(f"/v1/integration/link/{pid}/adherence?from=2026-12-01&to=2026-12-01").json()["days"][0]
        self.assertEqual(r["planned"], 3)


class MigrationAndBackup(unittest.TestCase):
    def test_migrate_idempotent_backup_and_export_roundtrip(self):
        base = Path(TMP.name) / "mig"
        src = base / "json_store"
        src.mkdir(parents=True)
        os.environ["MEDMAP_STORE_BACKEND"] = "json"
        os.environ["MEDMAP_VISIT_STORE"] = str(src)
        try:
            save("SYN-0940", "V-20261201-a", "PATIENT", patient_record("SYN-0940", "V-20261201-a", "2026-12-01", [med("gm", 2, ["08:00", "20:00"], "2026-12-01", "2026-12-02")]))
            save("SYN-0940", "V-20261201-a", "DOCTOR", {"findings": []})
            save("SYN-0940", "V-20261201-a", "DOCTOR", {"findings": [{"label": "기침", "status": "PRESENT"}]})
            tok = pair("SYN-0940")
            C.post("/v1/integration/patient-link/followup", json={"message_id": "fu-40001", "bundle": {"patient_id": "SYN-0940", "from": "2026-12-01", "to": "2026-12-02"}}, headers=H(tok))
        finally:
            os.environ.pop("MEDMAP_STORE_BACKEND", None)
            os.environ["MEDMAP_VISIT_STORE"] = TMP.name
        dbp = base / "mig.sqlite3"
        r1 = dbtools.migrate_json(src, dbp, base / "bk")
        self.assertTrue(r1["source_unchanged"])
        self.assertTrue(Path(r1["backup"]).is_file())
        self.assertEqual((r1["records_new"], r1["links_new"], r1["followup_new"]), (3, 1, 1))
        r2 = dbtools.migrate_json(src, dbp, base / "bk")
        self.assertEqual((r2["records_new"], r2["records_same"], r2["links_new"], r2["followup_new"]), (0, 3, 0, 0))
        self.assertEqual(r1["counts"], r2["counts"])
        # 옮긴 토큰이 그대로 통한다
        os.environ["MEDMAP_DB_PATH"] = str(dbp)
        try:
            restart()
            self.assertEqual(C.get("/v1/integration/patient-link/me", headers=H(tok)).json()["patient_id"], "SYN-0940")
            self.assertEqual(C.get("/v1/integration/visits/SYN-0940").json()["visits"][0]["doctor"]["n_versions"], 2)
        finally:
            os.environ.pop("MEDMAP_DB_PATH", None)
        out = base / "export"
        dbtools.export_json(dbp, out)
        a = json.loads((src / "SYN-0940.json").read_text(encoding="utf-8"))
        b = json.loads((out / "SYN-0940.json").read_text(encoding="utf-8"))
        self.assertEqual(a, b)  # 되돌린 JSON 이 원래 JSON 과 같음

    def test_backup_restore_changes_epoch(self):
        base = Path(TMP.name) / "bkr"
        dbp = base / "live.sqlite3"
        os.environ["MEDMAP_DB_PATH"] = str(dbp)
        try:
            restart()
            save("SYN-0950", "V-20261201-a", "DOCTOR", {"v": 1})
            m = C.post("/v1/integration/relay/SYN-0950/to-patient", json={"visit_id": "V-20261201-a", "kind": "NOTICE", "payload": {}}).json()
            e1 = C.get("/v1/integration/relay/SYN-0950/to-patient").json()["epoch"]
            bk = dbtools.backup(dbp, base / "b1.sqlite3")
            self.assertEqual(bk["integrity"], "ok")
            save("SYN-0950", "V-20261201-a", "DOCTOR", {"v": 2})
            rs = dbtools.restore(base / "b1.sqlite3", dbp, force=False)
            self.assertTrue(Path(rs["previous_kept_as"]).is_file())
            restart()
            got = C.get("/v1/integration/visits/SYN-0950").json()["visits"][0]["doctor"]
            self.assertEqual((got["n_versions"], got["content"]["v"]), (1, 1))
            box = C.get("/v1/integration/relay/SYN-0950/to-patient").json()
            self.assertNotEqual(box["epoch"], e1)
            self.assertEqual([x["id"] for x in box["messages"]], [m["id"]])
        finally:
            os.environ.pop("MEDMAP_DB_PATH", None)
            restart()

    def test_reset_demo_refuses_non_demo(self):
        with self.assertRaises(SystemExit):
            dbtools.reset_demo(Path(TMP.name) / "medmap.sqlite3", True)


class Mm2Details(unittest.TestCase):
    def test_details_accepted_and_bad_details_refused(self):
        from helpers import handoff, rec, sym
        from medmap_integration.mm2_schema import HandoffSchemaError, check_handoff
        ok = handoff([rec("r1", "2026-11-16T09:00:00.000Z", [sym("기침", "present", details=["누우면 심해짐"])])])
        check_handoff(ok)
        bad = handoff([rec("r1", "2026-11-16T09:00:00.000Z", [sym("기침", "present", details="누우면")])])
        with self.assertRaises(HandoffSchemaError):
            check_handoff(bad)


if __name__ == "__main__":
    unittest.main()
