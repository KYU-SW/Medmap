"""3-1 후속 반복 검사 연결 반례: 기존 7 + 신규 4(시간대 표현·결과<채취·이전 검사 없음·시간대 혼합).
정답은 연결 규칙(자료 정의)으로 실행 전에 고정 — 자체 개발 시험(임상 전문가 정답 아님).
대상: jv.followup.find_followup(공통 시간·관측 검증 사용) · 대조: find_followup_v03(v0.3 원 규칙 재현) · find_followup_v01(JV v0.1 규칙 재현).
실행: ~/ai_env/bin/python -I tests/test_followup_v2.py → outputs/test_followup_v2.json, 종료 코드 = 실패 수.
"""
import json
import sys
import traceback
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import followup as F  # noqa: E402

TR = "2026-01-01T10:00:00+00:00"
P1 = {"b09_test": "HBA1C", "value": 7.0, "observed_at": "2026-01-01T08:00:00+00:00", "available_at": "2026-01-01T09:00:00+00:00", "specimen_id": "S1"}
X = lambda **k: {"b09_test": "HBA1C", "value": 7.0, **k}
# (이름, prior, future, t_ref, 기대 연결 채취 시각(None = 연결 없음), 기대 사유 코드(연결 없음일 때 대상 관측의 판정))
CASES = [
    ("O1 같은 채취 시각의 늦은 정정 기록", [P1], [X(observed_at="2026-01-01T08:00:00+00:00", available_at="2026-01-01T12:00:00+00:00", is_correction=True)], TR, None, "CORRECTION_RECORD"),
    ("O2 같은 채취 시각(같은 검체) 중복 행", [P1], [X(observed_at="2026-01-01T08:00:00+00:00", available_at="2026-01-01T11:00:00+00:00", specimen_id="S1")], TR, None, "SAME_SPECIMEN"),
    ("O3 다른 채취 시각 같은 검체 번호", [P1], [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", specimen_id="S1")], TR, None, "SAME_SPECIMEN"),
    ("O4 판단 이전 확인된 결과가 future 에 섞임", [P1], [X(observed_at="2026-01-01T07:00:00+00:00", available_at="2026-01-01T09:30:00+00:00")], TR, None, "NOT_AFTER_REFERENCE"),
    ("O5 대기 상태", [P1], [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", test_status="PENDING", value=None)], TR, None, "NOT_RESULTED"),
    ("O6 독립 재검사(다른 채취·다른 검체)", [P1], [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", specimen_id="S2")], TR, "2026-01-02T08:00:00+00:00", None),
    ("O7 결과 시각 없음(채취 시각만)", [P1], [X(observed_at="2026-01-02T08:00:00+00:00", available_at=None)], TR, None, "RESULT_TIME_UNKNOWN"),
    # 신규 반례 4
    ("N1 같은 절대 시각을 다른 시간대로 표현(검체 번호 없음)", [dict(P1, specimen_id=None)],
     [X(observed_at="2026-01-01T17:00:00+09:00", available_at="2026-01-01T20:00:00+09:00")], TR, None, "SAME_COLLECTION_TIME"),
    ("N2 결과 확인 시각이 채취보다 빠름", [P1], [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T07:00:00+00:00", specimen_id="S2")], TR, None, "RESULT_BEFORE_COLLECTION"),
    ("N3 이전 검사 자체가 없음", [], [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", specimen_id="S2")], TR, None, "NO_PRIOR_TEST"),
    ("N4 시간대 있는 시각과 없는 시각 비교(실행 오류 금지)", [P1], [X(observed_at="2026-01-02T08:00:00", available_at="2026-01-02T09:00:00", specimen_id="S2")], TR, None, "TIME_INCOMPARABLE"),
]
# 추가(같은 규칙의 경계): 시간대 혼합이라도 case 시간대가 명시되면 비교 가능 — 임의 시간대가 아니라 자료 계약으로 주어진 시간대
EXTRA = [
    ("E1 시간대 없는 기록 + 사례 시간대(UTC) 명시", [P1], [X(observed_at="2026-01-02T08:00:00", available_at="2026-01-02T09:00:00", specimen_id="S2")], TR, "2026-01-02T08:00:00", None, "UTC"),
    ("E2 같은 채취 시각·같은 값 중복 행 2개(다른 검체 번호 없음) → 1개", [P1],
     [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00"), X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:05:00+00:00")],
     TR, "2026-01-02T08:00:00+00:00", None, None),
    ("E3 기간 밖", [P1], [X(observed_at="2026-01-10T08:00:00+00:00", available_at="2026-01-10T09:00:00+00:00", specimen_id="S9")], TR, None, "OUT_OF_WINDOW", None),
    ("E4 이전 검사 채취 시각이 시간대 없음·후보는 있음 → 비교 불가", [dict(P1, observed_at="2026-01-01T08:00:00", specimen_id=None)],
     [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00")], TR, None, "TIME_INCOMPARABLE", None),
]


def run_one(fn, prior, fut, tr, tz):
    try:
        r = fn({"HBA1C"}, set(), "REPEAT", prior, fut, tr, 72, tz=tz) if fn is F.find_followup else fn({"HBA1C"}, set(), "REPEAT", prior, fut, tr, 72)
        return r, None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}"


def main():
    out, fails = [], 0
    rows = [c + (None,) for c in CASES] + EXTRA
    for name, prior, fut, tr, want, want_code, tz in rows:
        res, err = run_one(F.find_followup, prior, fut, tr, tz)
        hit, audit = (res if res else (None, []))
        got = hit.get("observed_at") if hit else None
        codes = [a["status"] for a in audit]
        ok = err is None and got == want and (want_code is None or want_code in codes)
        r03, e03 = run_one(F.find_followup_v03, prior, fut, tr, tz)
        r01, e01 = run_one(F.find_followup_v01, prior, fut, tr, tz)
        fails += not ok
        out.append({"case": name, "pass": ok, "got": got, "want": want, "audit_codes": codes, "want_code": want_code, "error": err,
                    "v03_linked": (r03 is not None) if e03 is None else f"ERROR:{e03}", "v01_linked": (r01 is not None) if e01 is None else f"ERROR:{e01}"})
    res = {"n": len(out), "fails": fails, "rows": out}
    (H / "outputs").mkdir(exist_ok=True)
    (H / "outputs" / "test_followup_v2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for r in out:
        print(("PASS " if r["pass"] else "FAIL ") + r["case"], "| v03:", r["v03_linked"], "| v01:", r["v01_linked"], "|", r["audit_codes"], r["error"] or "")
    print("fails", fails)
    sys.exit(fails)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(99)
