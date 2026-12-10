"""BASE-07B-2 어댑터 v2(D·E 용). BASE-07B medmap_icu_b07b.build_case 와 같고, 신대체요법만 상태가 바뀌는 시각마다 FLAG 사건(PRESENT/ABSENT)을 만든다
(v1 은 첫 시작 하나 또는 판단 시각 ABSENT 하나 — 중단을 표현 못 함). C 는 v1 그대로 실행(재현 비교)."""
from __future__ import annotations

import b07b2spaths  # noqa: F401
import medmap_icu_b07b as M1

at = M1.at


def build_case_v2(rows, h, mode="detect"):
    case = M1.build_case(rows, h, mode)
    case["items"] = [it for it in case["items"] if not (it["kind"] == "FLAG" and it.get("flag") == "KRT_INITIATED")]
    rs = sorted([r for r in rows if r["hour"] <= h], key=lambda r: r["hour"])
    last = None
    for r in rs:
        st = "PRESENT" if r["rrt_status"] == 1 else "ABSENT"            # 원 자료 설명: 0·결측 = 없음
        if st != last:
            case["items"].append({"kind": "FLAG", "rid": f"krt{r['hour']}", "flag": "KRT_INITIATED", "d": {"at": at(r["hour"]).isoformat(), "status": st}})
            last = st
    return case
