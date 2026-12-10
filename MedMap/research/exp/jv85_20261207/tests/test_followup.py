"""3-7 반례: v0.3 규칙 vs 수정 규칙(같은 입력). 기대 = 수정 규칙에서 독립 재검사만 연결."""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv.followup import find_followup_v03 as OLD, find_followup_v2 as NEW  # noqa: E402

TR = "2026-01-01T10:00:00+00:00"
prior = [{"b09_test": "HBA1C", "value": 7.0, "observed_at": "2026-01-01T08:00:00+00:00", "available_at": "2026-01-01T09:00:00+00:00", "specimen_id": "S1"}]
X = lambda **k: {"b09_test": "HBA1C", "value": 7.0, **k}
CASES = [
    ("같은 채취 시각의 늦은 정정 기록", [X(observed_at="2026-01-01T08:00:00+00:00", available_at="2026-01-01T12:00:00+00:00", is_correction=True)], None),
    ("같은 채취 시각(같은 검체) 중복 행", [X(observed_at="2026-01-01T08:00:00+00:00", available_at="2026-01-01T11:00:00+00:00", specimen_id="S1")], None),
    ("다른 채취 시각 같은 검체 번호", [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", specimen_id="S1")], None),
    ("판단 이전 확인된 결과가 future 에 섞임", [X(observed_at="2026-01-01T07:00:00+00:00", available_at="2026-01-01T09:30:00+00:00")], None),
    ("대기 상태", [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", test_status="PENDING", value=None)], None),
    ("독립 재검사(다른 채취·다른 검체)", [X(observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00", specimen_id="S2")], "2026-01-02T08:00:00+00:00"),
    ("결과 시각 없음(채취 시각만)", [X(observed_at="2026-01-02T08:00:00+00:00", available_at=None)], None),
]
out, fails = [], 0
for name, fut, want in CASES:
    o, n = OLD({"HBA1C"}, set(), "REPEAT", prior, fut, TR, 72), NEW({"HBA1C"}, set(), "REPEAT", prior, fut, TR, 72)
    got_new = n["observed_at"] if n else None
    ok = got_new == want
    fails += not ok
    out.append({"case": name, "v03_linked": o is not None, "v2_linked": n is not None, "want_linked": want is not None, "pass_v2": ok})
print(json.dumps(out, ensure_ascii=False, indent=1))
(H / "outputs").mkdir(exist_ok=True)
(H / "outputs" / "test_followup.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
sys.exit(fails)
