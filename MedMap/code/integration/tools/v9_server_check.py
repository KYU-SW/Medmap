"""V9 실제 서버 프로세스 시험(합성 환자만). 서버를 진짜로 띄우고 HTTP 로만 확인한다.

1) 진료 흐름 기록(연결·진료 전 기록·검사 설명·응답·기록 저장·관리 지침·치료 기간 기록) → 2) 서버 강제 종료(SIGKILL) → 재시작 → 전부 남았는지
3) 재시작 전에 환자 앱이 가져가지 않은 메시지를 재시작 뒤 받음(복구) 4) 같은 메시지 반복 전송 = 1건
5) 서버가 꺼진 동안 보낸 것은 실패 → 켠 뒤 같은 번호로 재전송 = 1건 6) 동시 저장 30건 유실 없음
7) 켜진 채 온라인 백업 → 기록 추가 → 끄고 복원 → 켜서 백업 시점으로 돌아갔는지·epoch 바뀜
8) 다른 환자 토큰으로 보내기 거부

사용: ~/ai_env/bin/python integration/tools/v9_server_check.py --out integration/v9_results/server_check.json
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
RESULTS: list[dict] = []


def check(name: str, ok: bool, detail=None):
    RESULTS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" · {detail}" if detail is not None else ""), flush=True)


class Server:
    def __init__(self, port: int, db: Path, store: Path, log: Path):
        self.port, self.db, self.store, self.log, self.p = port, db, store, log, None

    def start(self):
        env = {**os.environ, "PYTHONPATH": f"{ROOT / 'integration'}:{ROOT}", "MEDMAP_DB_PATH": str(self.db), "MEDMAP_VISIT_STORE": str(self.store), "MEDMAP_STORE_BACKEND": "sqlite"}
        env.pop("MEDMAP_RESEARCH_CDSS", None)
        self.p = subprocess.Popen([PY, "-m", "uvicorn", "medmap_integration.app:app", "--host", "127.0.0.1", "--port", str(self.port), "--no-proxy-headers"],
                                  cwd=ROOT, env=env, stdout=self.log.open("a"), stderr=subprocess.STDOUT)
        for _ in range(240):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=1)
                return
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        raise SystemExit("서버가 뜨지 않음(로그 확인): " + str(self.log))

    def kill9(self):
        os.kill(self.p.pid, signal.SIGKILL)
        self.p.wait()

    def stop(self):
        self.p.terminate()
        self.p.wait()


def call(port, method, path, body=None, token=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"X-MedMap-Link": token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")
    except urllib.error.URLError as e:
        return 0, {"error": str(e.reason)}


def handoff():
    sys.path[:0] = [str(ROOT / "integration" / "tests"), str(ROOT / "integration"), str(ROOT)]
    from helpers import VECTORS  # noqa: E402
    return VECTORS["cases"]["full_qr"]["handoff"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=8791)
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="v9check_"))
    db, store, log = work / "live.sqlite3", work / "store", work / "server.log"
    S = Server(a.port, db, store, log)
    port = a.port
    P, V = "SYN-0961", "V-20261204-flow"
    S.start()
    # --- 1) 흐름 기록
    code = call(port, "POST", f"/v1/integration/link/{P}/code")[1]["code"]
    tok = call(port, "POST", "/v1/integration/patient-link/claim", {"code": code})[1]["token"]
    call(port, "PUT", f"/v1/integration/link/{P}/visit", {"visit_id": V})
    st, r = call(port, "POST", "/v1/integration/patient-link/previsit", {"message_id": "pv-check-01", "handoff": handoff(), "patient_id": P, "visit_id": V}, tok)
    check("진료 전 기록 수신", st == 200 and r["status"] == "RECEIVED", r.get("status"))
    st, ex = call(port, "POST", f"/v1/integration/relay/{P}/to-patient", {"visit_id": V, "kind": "TEST_EXPLAIN", "payload": {"test": "ctpa"}, "client_msg_id": "ex-check-0001"})
    check("검사 설명 서버 저장 완료(STORED)", st == 200 and ex.get("state") == "STORED", ex)
    box = call(port, "GET", "/v1/integration/patient-link/inbox?after=0", token=tok)[1]
    call(port, "POST", "/v1/integration/patient-link/inbox/ack", {"ids": [ex["id"]]}, tok)
    st, rep = call(port, "POST", "/v1/integration/patient-link/reply", {"message_id": "rep-check-01", "visit_id": V, "kind": "DECISION", "reply_to": ex["id"], "payload": {"test": "ctpa", "decision": "ACCEPT"}, "patient_id": P}, tok)
    check("환자 동의 응답 저장", st == 200 and rep.get("status") == "RECEIVED_BY_SERVER", rep)
    meta = {"visit_no": 1, "date": "2026-12-04", "kind": "FIRST"}
    guide = {"id": "g-med-1", "type": "MED", "plain": "약A 1정 하루 3번(시연용)", "start": "2026-12-04", "end": "2026-12-10", "repeat": "DAILY", "reminder": True,
             "med": {"name": "약A", "dose": "1", "unit": "정", "per_day": 3, "times": ["08:00", "13:00", "19:00"], "note": None}, "approved": True, "demo": True}
    pr = {"schema": "check", "patient": {"id": P, "name": "합성"}, "visit": {"visit_id": V, "date": "2026-12-04"}, "symptoms": [{"name": "기침", "detail": ""}], "care_plan": {"demo": True, "guidelines": [guide]}}
    st, s1 = call(port, "POST", f"/v1/integration/visits/{P}/{V}/records", {"record_kind": "PATIENT", "visit": meta, "content": pr, "approved_by": "담당 의사"})
    call(port, "POST", f"/v1/integration/visits/{P}/{V}/records", {"record_kind": "DOCTOR", "visit": meta, "content": {"conditions": [{"label": "폐렴", "status": "ACTIVE_TREATMENT"}]}, "approved_by": "담당 의사"})
    check("진료 기록 저장(판 1)", s1.get("status") == "SAVED" and s1.get("version") == 1, s1)
    bundle = {"patient_id": P, "from": "2026-12-04", "to": "2026-12-05", "adherence": [{"guideline_id": "g-med-1", "days": [{"date": "2026-12-04", "slots": [{"slot": "08:00", "mark": "DONE_REPORTED"}]}]}],
              "symptom_series": [{"name": "기침", "points": [{"at": "2026-12-05T09:00:00Z", "status": "present", "severity": "5점", "score": 5, "trend": "improving"}]}], "alerts": []}
    call(port, "POST", "/v1/integration/patient-link/followup", {"message_id": "fu-check-01", "bundle": bundle}, tok)
    # 환자 앱이 아직 가져가지 않은 메시지(재시작 뒤 복구 확인용)
    pend = call(port, "POST", f"/v1/integration/relay/{P}/to-patient", {"visit_id": V, "kind": "GUIDELINE_UPDATE", "payload": {"v": 1}, "client_msg_id": "gu-check-0001"})[1]
    ep1 = box["epoch"]
    before = {"visits": call(port, "GET", f"/v1/integration/visits/{P}")[1], "status": call(port, "GET", f"/v1/integration/link/{P}/status")[1],
              "adh": call(port, "GET", f"/v1/integration/link/{P}/adherence?from=2026-12-04&to=2026-12-04")[1]}
    d0 = before["adh"]["days"][0]
    check("복약 집계 = 예정 3·완료 표시 1·미확인 2", (d0["planned"], d0["done_reported"], d0["unchecked"]) == (3, 1, 2), d0)
    # --- 2) 강제 종료 → 재시작
    S.kill9()
    st, _ = call(port, "GET", f"/v1/integration/visits/{P}")
    check("강제 종료 후 연결 안 됨(실제로 꺼짐)", st == 0)
    # --- 5) 꺼진 동안 보낸 것
    st, _ = call(port, "POST", f"/v1/integration/relay/{P}/to-patient", {"visit_id": V, "kind": "NOTICE", "payload": {"n": 1}, "client_msg_id": "nt-check-0001"})
    check("서버 꺼짐 중 전송 = 실패로 표시(성공 아님)", st == 0)
    S.start()
    after = {"visits": call(port, "GET", f"/v1/integration/visits/{P}")[1], "status": call(port, "GET", f"/v1/integration/link/{P}/status")[1],
             "adh": call(port, "GET", f"/v1/integration/link/{P}/adherence?from=2026-12-04&to=2026-12-04")[1]}
    check("재시작 후 방문 기록 동일", before["visits"] == after["visits"])
    check("재시작 후 연결·진료 전 기록·치료 기간 기록 동일", before["status"] == after["status"], after["status"])
    check("재시작 후 복약 집계 동일", before["adh"] == after["adh"])
    check("재시작 후 토큰 유효", call(port, "GET", "/v1/integration/patient-link/me", token=tok)[1].get("patient_id") == P)
    box2 = call(port, "GET", f"/v1/integration/patient-link/inbox?after={ex['id']}", token=tok)[1]
    check("재시작 전 미전달 메시지 복구", [m["id"] for m in box2["messages"]] == [pend["id"]], [m["id"] for m in box2["messages"]])
    check("재시작 후 epoch 유지(번호 이어짐)", box2["epoch"] == ep1)
    st, ex_state = call(port, "GET", f"/v1/integration/relay/{P}/to-patient/{ex['id']}")
    check("재시작 후 수신 확인 상태 유지(ACKED)", ex_state.get("state") == "ACKED", ex_state)
    st, again = call(port, "POST", f"/v1/integration/relay/{P}/to-patient", {"visit_id": V, "kind": "NOTICE", "payload": {"n": 1}, "client_msg_id": "nt-check-0001"})
    st, again2 = call(port, "POST", f"/v1/integration/relay/{P}/to-patient", {"visit_id": V, "kind": "NOTICE", "payload": {"n": 1}, "client_msg_id": "nt-check-0001"})
    check("복구 뒤 재전송 1건 저장 + 반복 전송 = 중복", again.get("state") == "STORED" and again2.get("status") == "DUPLICATE" and again2["id"] == again["id"])
    st, rep2 = call(port, "POST", "/v1/integration/patient-link/reply", {"message_id": "rep-check-01", "visit_id": V, "kind": "DECISION", "reply_to": ex["id"], "payload": {"test": "ctpa", "decision": "ACCEPT"}}, tok)
    check("같은 응답 재전송 = 중복(1건)", rep2.get("status") == "DUPLICATE", rep2)
    # --- 8) 다른 환자
    code_b = call(port, "POST", "/v1/integration/link/SYN-0962/code")[1]["code"]
    tok_b = call(port, "POST", "/v1/integration/patient-link/claim", {"code": code_b})[1]["token"]
    st, _ = call(port, "POST", "/v1/integration/patient-link/previsit", {"message_id": "pv-cross-01", "handoff": handoff(), "patient_id": P}, tok_b)
    check("다른 환자 토큰으로 환자 A 기록 전송 거부(409)", st == 409, st)
    st, _ = call(port, "POST", "/v1/integration/patient-link/reply", {"message_id": "rep-cross-01", "visit_id": V, "kind": "DECISION", "reply_to": ex["id"], "payload": {}}, tok_b)
    check("다른 환자 토큰으로 환자 A 메시지에 응답 거부(409)", st == 409, st)
    # --- 6) 동시 저장
    outs: list = []
    def w(i):
        outs.append(call(port, "POST", f"/v1/integration/visits/{P}/V-20261205-conc/records", {"record_kind": "DOCTOR", "visit": {"visit_no": 2, "date": "2026-12-05", "kind": "REVISIT"}, "content": {"i": i}}))
    ts = [threading.Thread(target=w, args=(i,)) for i in range(30)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    vers = sorted(o[1]["version"] for o in outs if o[0] == 200)
    check("동시 저장 30건 = 판 1~30, 유실·겹침 없음", vers == list(range(1, 31)), f"{len(vers)}건")
    # --- 7) 백업 → 추가 → 복원
    bk = work / "backup1.sqlite3"
    r = subprocess.run([PY, "-m", "medmap_integration.dbtools", "backup", "--db", str(db), "--out", str(bk)], cwd=ROOT, env={**os.environ, "PYTHONPATH": f"{ROOT / 'integration'}:{ROOT}"}, capture_output=True, text=True)
    check("켜진 채 온라인 백업 + 무결성 ok", r.returncode == 0 and '"integrity": "ok"' in r.stdout, r.stderr[-300:] if r.returncode else None)
    call(port, "POST", f"/v1/integration/visits/{P}/{V}/records", {"record_kind": "DOCTOR", "visit": meta, "content": {"after_backup": True}, "approved_by": "담당 의사"})
    n_after = call(port, "GET", f"/v1/integration/visits/{P}")[1]
    S.stop()
    r = subprocess.run([PY, "-m", "medmap_integration.dbtools", "restore", "--db", str(db), "--src", str(bk)], cwd=ROOT, env={**os.environ, "PYTHONPATH": f"{ROOT / 'integration'}:{ROOT}"}, capture_output=True, text=True)
    check("복원(이전 DB 따로 보관)", r.returncode == 0 and "previous_kept_as" in r.stdout, r.stderr[-300:] if r.returncode else None)
    S.start()
    n_rest = call(port, "GET", f"/v1/integration/visits/{P}")[1]
    dv = lambda x: {v["visit_id"]: (v["doctor"] or {}).get("n_versions") for v in x["visits"]}  # noqa: E731
    check("복원 후 백업 시점 기록으로 돌아감", dv(n_rest)[V] == dv(n_after)[V] - 1, {"after": dv(n_after), "restored": dv(n_rest)})
    box3 = call(port, "GET", "/v1/integration/patient-link/inbox?after=0", token=tok)[1]
    check("복원 후 epoch 바뀜(앱이 처음부터 다시 받음)", box3["epoch"] != ep1)
    S.stop()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    n_pass = sum(x["pass"] for x in RESULTS)
    out.write_text(json.dumps({"run_at": time.strftime("%Y-%m-%d %H:%M:%S"), "synthetic_only": True, "passed": n_pass, "total": len(RESULTS), "results": RESULTS, "workdir": str(work)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{n_pass}/{len(RESULTS)} → {out}")
    return 0 if n_pass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
