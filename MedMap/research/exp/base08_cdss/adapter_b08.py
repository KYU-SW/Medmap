"""BASE-08 어댑터 v3(시간 단위 표 → MedMap 사례). v2(KRT 상태 변화 사건)와 같고, 크레아티닌 측정 = timeseries_common_b08.measured_points(값 변화 + 결측 뒤 재등장)."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for q in (HERE, HERE.parent / "base07b2_aki_state"):
    if str(q) not in sys.path:
        sys.path.insert(0, str(q))
import medmap_adapter_b07b2 as A2  # noqa: E402
import timeseries_common_b08 as TS  # noqa: E402

at = A2.at


def build_case_v3(rows, h, mode="detect"):
    case = A2.build_case_v2(rows, h, mode)
    case["items"] = [it for it in case["items"] if not (it["kind"] == "LAB" and it["code"] == "LOINC:2160-0")]
    pts = TS.measured_points([{"t": r["hour"], "value": r["creat"]} for r in rows if r["hour"] <= h])
    for hh, v in pts:
        t = at(hh)
        case["items"].append({"kind": "LAB", "rid": f"c{hh}", "code": "LOINC:2160-0", "value": float(v), "unit": "mg/dL", "collected_at": t, "available_at": t,
                              "ref": None, "method": None, "specimen_id": None, "corrects": None, "patient": None})
    return case
