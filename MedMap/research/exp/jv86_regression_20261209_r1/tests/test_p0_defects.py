"""84회차 P0 결함 재현·회귀 시험(자체 개발 시험). 정답은 자료 정의·지시문으로 실행 전에 고정.
3-1 timepolicy.cmp: 같은 절대 시각은 입력 형식(문자열·aware datetime·naive datetime+사례 시간대)과 무관하게 같은 결과 · 시간대 불명이면 비교 불가(None)
3-2 status: 채취·결과 시각 순서를 비교할 수 없으면(시간대 혼합) 확정된 당시 근거로 쓰지 않음 · '정보 부족'과 '잘못된 순서'를 다른 상태로
3-3 반복 검사 연결: 이전 검사 대기 · 이전 결과가 판단 이후 확인 · 가족 검사 · 기존 채취의 늦은 결과 · 같은 검체 중복 · 결과 정정
실행: ~/ai_env/bin/python -I tests/test_p0_defects.py → outputs/test_p0_defects.json, 종료 코드 = 실패 수"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import timepolicy as TP  # noqa: E402
from jv import followup as FU  # noqa: E402

R = []


def chk(name, ok, detail=None):
    R.append({"name": name, "pass": bool(ok), "detail": detail})


def safe(f):
    try:
        return f(), None
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__


KST = timezone(timedelta(hours=9))
s_utc = "2026-01-01T08:00:00+00:00"
d_kst = datetime(2026, 1, 1, 17, 0, tzinfo=KST)               # 같은 절대 시각
d_naive = datetime(2026, 1, 1, 8, 0)                            # 시간대 없음
v, e = safe(lambda: TP.cmp(s_utc, d_kst))
chk("3-1a 문자열(UTC) vs aware datetime(KST) 같은 시각 → 0", e is None and v == 0, (v, e))
v, e = safe(lambda: TP.cmp(d_kst, s_utc))
chk("3-1b 순서 바꿔도 0", e is None and v == 0, (v, e))
v, e = safe(lambda: TP.cmp(d_naive, s_utc, "UTC"))
chk("3-1c naive datetime + 사례 시간대(UTC) vs 같은 UTC 문자열 → 0(문자열 naive 와 같은 해석)", e is None and v == 0, (v, e))
v2, e2 = safe(lambda: TP.cmp("2026-01-01T08:00:00", s_utc, "UTC"))
chk("3-1d naive 문자열 + 사례 시간대와 naive datetime 결과 동일", e2 is None and v2 == v, (v, v2))
v, e = safe(lambda: TP.cmp(d_naive, s_utc))
chk("3-1e naive datetime(사례 시간대 없음) vs aware → 비교 불가(None)", e is None and v is None, (v, e))
v, e = safe(lambda: TP.cmp(datetime(2026, 1, 1, 8, 0, tzinfo=KST), "2026-01-01T08:00:00+00:00"))
chk("3-1f 다른 절대 시각(KST 08:00 < UTC 08:00) → -1", e is None and v == -1, (v, e))

J = "2026-01-01T10:00:00+00:00"
o_mix = {"observed_at": "2026-01-01T08:00:00", "available_at": "2026-01-01T09:00:00+00:00"}
st, e = safe(lambda: TP.status(o_mix, J))
chk("3-2a 채취(시간대 없음)·결과(시간대 있음) 순서 비교 불가 → 사용 불가 상태", e is None and not TP.usable(st), st)
o_noobs = {"observed_at": None, "available_at": "2026-01-01T09:00:00+00:00"}
st2, e = safe(lambda: TP.status(o_noobs, J))
chk("3-2b 채취 시각 없음 → 사용 불가 상태(순서 미확인)", e is None and not TP.usable(st2), st2)
o_bad = {"observed_at": "2026-01-01T09:30:00+00:00", "available_at": "2026-01-01T09:00:00+00:00"}
st3, e = safe(lambda: TP.status(o_bad, J))
chk("3-2c 잘못된 순서와 정보 부족(3-2a·b)은 다른 상태", e is None and st3 == TP.ORDER_INVALID and st not in (TP.ORDER_INVALID,) and st2 not in (TP.ORDER_INVALID,), (st, st2, st3))

TR = "2026-01-01T10:00:00+00:00"
A = lambda **k: {"b09_test": "HBA1C", "value": 7.0, "subject": "PATIENT", **k}
P_ok = A(oid="p1", observed_at="2026-01-01T07:00:00+00:00", available_at="2026-01-01T08:00:00+00:00", specimen_id="S1")
NEW = A(oid="f1", observed_at="2026-01-03T08:00:00+00:00", available_at="2026-01-03T09:00:00+00:00", specimen_id="S9")
cases = [
    ("3-3a 이전 검사가 결과 대기(결과 없음) → 후속 결과는 반복 검사 아님(이전 결과 없음)",
     [A(oid="p0", observed_at="2026-01-01T07:00:00+00:00", available_at=None, value=None, test_status="PENDING", specimen_id="S0")], [NEW], None),
    ("3-3b 이전 결과가 판단 이후 확인(기준 시점에 이전 결과 없음) → 반복 검사 아님",
     [A(oid="p0", observed_at="2026-01-01T07:00:00+00:00", available_at="2026-01-01T11:00:00+00:00", specimen_id="S0")], [NEW], None),
    ("3-3c 가족 검사 결과가 후속 관측으로 전달 → 연결 안 함", [P_ok], [dict(NEW, subject="FAMILY")], None),
    ("3-3d 기존 채취(판단 전 채취·결과 대기)의 늦은 결과 → 신규 재검 아님",
     [P_ok, A(oid="p2", observed_at="2026-01-01T09:00:00+00:00", available_at=None, value=None, test_status="PENDING", specimen_id="S2")],
     [A(oid="f2", observed_at="2026-01-01T09:00:00+00:00", available_at="2026-01-01T13:00:00+00:00", specimen_id="S2")], None),
    ("3-3d2 늦은 결과(검체 번호 없음·같은 채취 시각) → 신규 재검 아님",
     [P_ok, A(oid="p2", observed_at="2026-01-01T09:00:00+00:00", available_at=None, value=None, test_status="PENDING")],
     [A(oid="f2", observed_at="2026-01-01T09:00:00+00:00", available_at="2026-01-01T13:00:00+00:00")], None),
    ("3-3e 같은 검체 중복 기록 → 1건만", [P_ok], [NEW, dict(NEW, oid="f1b", available_at="2026-01-03T09:10:00+00:00")], "f1"),
    ("3-3f 같은 검사 결과 정정 기록 → 독립 결과 아님(원 결과 1건만)", [P_ok], [NEW, dict(NEW, oid="f1c", value=7.3, record_status="CORRECTED", corrects="f1", available_at="2026-01-03T12:00:00+00:00")], "f1"),
    ("3-3g 정상 독립 재검(대조)", [P_ok], [NEW], "f1"),
]
for name, prior, fut, want in cases:
    (hit, audit), err = safe(lambda: FU.find_followup({"HBA1C"}, set(), "REPEAT", prior, fut, TR, 24 * 7))
    got = (hit or {}).get("oid") if err is None else f"ERROR:{err}"
    chk(name, got == want, {"got": got, "audit": [a["status"] for a in (audit or [])] if err is None else None})
nf = sum(not r["pass"] for r in R)
(H / "outputs" / "test_p0_defects.json").write_text(json.dumps({"fails": nf, "rows": R}, ensure_ascii=False, indent=1, default=str))
for r in R:
    print("PASS" if r["pass"] else "FAIL", r["name"], "" if r["pass"] else json.dumps(r["detail"], ensure_ascii=False, default=str)[:300])
sys.exit(nf)
