"""실데이터 원천 테이블 로더 v3(v5 실제 분기 전용, 실데이터에서 실행된 적 없음). loader_real.py 보존.
차이: labevents 에 specimen_id·value 열 추가(검체 종류 판정용). 그 외 필터·참조 기준 미적재 규칙은 loader_real 그대로."""
from __future__ import annotations

from . import loader_real as LR

COLS = {**LR.COLS, "labevents": LR.COLS["labevents"] + ["specimen_id", "value"]}


def load_tables(subjects: set, stays: set, hosp_dir, ed_zip) -> dict:
    out = {k: [] for k in COLS}
    for t in LR.HOSP:
        for r in LR._gz(f"{hosp_dir}/{t}.csv.gz", COLS[t]):
            if t == "d_labitems" or r.get("subject_id") in subjects:
                out[t].append(r)
    for t in LR.EDT:
        for r in LR._ed(ed_zip, t, COLS[t]):
            if r.get("stay_id") in stays or (t == "edstays" and r.get("subject_id") in subjects):
                out[t].append(r)
    return out
