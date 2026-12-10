"""실제 자료 전용 실행기(79회차 2차 지시 1항) — 04B 공통 시간 처리를 MIMIC-IV 개발 허용 환자의 검사 기록에 적용, 집계 숫자만 남긴다.

실행 조건(하나라도 없으면 거부, 자료 열기 전에 검사):
  ① 시험 프로세스 아님 — 04B 경로 import 가 표시를 켜므로 import '전' 값(_GUARD_AT_START)으로 판단 + unittest/pytest 미적재
  ② 사용자 작성 승인 파일(guard.APPROVAL_FILE: 실험 id + 승인 문구) ③ 안전 시험 10종 PASS 증거 + 코드 해시 일치
  ④ 입력 파일 허용 목록·봉인 경로 검사 ⑤ 환자 = 개발 허용 환자만(b19_guard)
출력: 환자 단위 정보 없음. 집계 JSON 만(guard.emit — 문자열 값 금지) → base19_eval/outputs/temporal_real/. 실행은 tools/safe_run.py 경유(로그는 보호 폴더).
판단 시점: 입원 + 24시간(그 시점 입원 중인 환자만). 검사 사건: 관측 = charttime, 가용 = storetime(없으면 시각 불명 → 미확인). 사후 진단은 넣지 않음.
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
from datetime import timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from temporal_b19 import guard  # noqa: E402  (guard 는 04B 경로를 import 하지 않음)

OUT = guard.EXP / "base19_eval" / "outputs" / "temporal_real"


def process(events, as_of, pid="P"):
    """합성 실행기와 같은 공통 알고리즘."""
    from temporal_b19 import common
    return common.effective(events, as_of, pid)


def preflight():
    if guard.in_test(_GUARD_AT_START):
        raise guard.Refused("TEST_PROCESS")
    guard.require_approval()
    guard.require_safety_evidence()
    return guard.check_path(guard.REAL_ALLOW[0], "real"), guard.check_path(guard.REAL_ALLOW[1], "real")


def main():
    lab_p, adm_p = preflight()
    import polars as pl
    t0 = time.time()
    adm = pl.read_csv(adm_p, columns=["subject_id", "hadm_id", "admittime", "dischtime"], infer_schema=False)
    adm = adm.with_columns([pl.col("subject_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64),
                            pl.col("admittime").str.to_datetime(strict=False), pl.col("dischtime").str.to_datetime(strict=False)])
    adm = adm.filter(pl.col("subject_id").map_elements(guard.subject_allowed, return_dtype=pl.Boolean))
    adm = adm.with_columns((pl.col("admittime") + pl.duration(hours=24)).alias("tau"))
    adm = adm.filter(pl.col("dischtime").is_null() | (pl.col("dischtime") > pl.col("tau")))
    agg = Counter()
    for c in range(16):
        a = adm.filter(pl.col("subject_id") % 16 == c)
        ev = (pl.scan_parquet(lab_p).filter((pl.col("subject_id") % 16 == c) & pl.col("hadm_id").is_not_null())
              .join(a.select(["hadm_id", "tau"]).lazy(), on="hadm_id")
              .filter(pl.col("charttime") <= pl.col("tau") + pl.duration(hours=24))   # 판단 시점 이후 24시간 사건까지 넣어 미래 제외가 작동하는지 집계
              .select(["hadm_id", "itemid", "charttime", "storetime", "tau"]).collect(engine="streaming"))
        for (h,), g in ev.group_by(["hadm_id"]):
            tau = g["tau"][0].replace(tzinfo=timezone.utc)
            items = [{"event_id": f"{i}", "concept": f"LAB:{it}", "status": "PRESENT", "kind": "LAB",
                      "observed_at": ct.replace(tzinfo=timezone.utc) if ct else None, "available_at": stt.replace(tzinfo=timezone.utc) if stt else None,
                      "source_event_key": f"{it}|{ct}"}
                     for i, (it, ct, stt) in enumerate(zip(g["itemid"], g["charttime"], g["storetime"]))]
            r = process(items, tau, pid=f"h{h}")
            agg["admissions"] += 1
            agg["events"] += len(items)
            agg["excluded_future"] += sum(1 for v in r["excluded"].values() if v == "AVAILABLE_AFTER_AS_OF")
            agg["uncertain_time"] += len(r["uncertain"])
            agg["merged_duplicates"] += r["merged_duplicates"]
            agg["facts_true"] += sum(1 for v in r["facts"].values() if v == "TRUE")
            agg["facts_unknown"] += sum(1 for v in r["facts"].values() if v == "UNKNOWN")
            agg["future_leak"] += r["future_leak"]
    OUT.mkdir(parents=True, exist_ok=True)
    rep = guard.emit({**dict(agg), "sec": round(time.time() - t0)})
    (OUT / f"temporal_real_T24_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
