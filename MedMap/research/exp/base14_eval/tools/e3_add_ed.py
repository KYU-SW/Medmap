"""BASE-14 실험 3 개선 — 응급실 활력징후·접수 주호소 추가(MIMIC-IV-ED 2.2, DEV2 사건만, 2026-12-04).

판단 시각 T 이전(T 전 24시간)의 ED 활력징후(vitalsign charttime ≤ T, triage 는 입실 intime ≤ T):
  최신값(B·C 공통): 심박수·호흡수·산소포화도·수축기 혈압·체온
  변화(C 전용 — 시간 구조): 접수(triage) 대비 최신 변화 · 24시간 최고 심박수 · 최저 산소포화도 · 측정 횟수
  주호소 표지(B·C 공통, 로컬 단어 표시만 — 원문 출력 없음): 흉통·호흡곤란·객혈·다리 부종/통증·실신·발열·기침
입력: local_protected/e3_events.parquet → 출력: local_protected/e3_events_v2.parquet + outputs/e3/ed_add_summary.json(집계).
"""
from __future__ import annotations

import datetime as dt
import io
import json
import zipfile
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
ZIP = Path("<WINDOWS_HOME>/Downloads/mimic-iv-ed-2.2.zip")
CC = {"cc_chestpain": r"(?i)chest pain|\bcp\b", "cc_dyspnea": r"(?i)dyspnea|\bsob\b|short(ness)? of breath|difficulty breathing",
      "cc_hemoptysis": r"(?i)hemoptysis", "cc_leg": r"(?i)leg (swelling|pain)|calf|\bdvt\b", "cc_syncope": r"(?i)syncope|passed out",
      "cc_fever": r"(?i)fever", "cc_cough": r"(?i)cough"}
VIT = {"heartrate": "hr", "resprate": "rr", "o2sat": "spo2", "sbp": "sbp", "temperature": "temp"}


def read(member, cols):
    with zipfile.ZipFile(ZIP) as z:
        data = z.read(f"mimic-iv-ed-2.2/ed/{member}")
    return pl.read_csv(io.BytesIO(data), columns=cols, infer_schema_length=20000)


def main():
    ev = pl.read_parquet(HERE / "local_protected" / "e3_events.parquet")
    subj = ev["subject_id"].unique().to_list()
    st = read("edstays.csv.gz", ["subject_id", "stay_id", "intime"]).filter(pl.col("subject_id").is_in(subj)).with_columns(pl.col("intime").str.to_datetime())
    tri = read("triage.csv.gz", ["subject_id", "stay_id", "heartrate", "resprate", "o2sat", "sbp", "temperature", "chiefcomplaint"]).filter(pl.col("subject_id").is_in(subj))
    tri = tri.join(st.select(["stay_id", "intime"]), on="stay_id", how="left")
    for c in VIT:
        tri = tri.with_columns(pl.col(c).cast(pl.Float64, strict=False))
    vs = read("vitalsign.csv.gz", ["subject_id", "stay_id", "charttime", "heartrate", "resprate", "o2sat", "sbp", "temperature"]).filter(pl.col("subject_id").is_in(subj))
    vs = vs.with_columns(pl.col("charttime").str.to_datetime(), *[pl.col(c).cast(pl.Float64, strict=False) for c in VIT])
    tri_by = {k[0]: g for k, g in tri.group_by("subject_id")}
    vs_by = {k[0]: g for k, g in vs.group_by("subject_id")}
    rows = []
    for e in ev.iter_rows(named=True):
        sid, T = e["subject_id"], e["T"]
        o = {"note_id": e["note_id"]}
        t = tri_by.get(sid)
        t = t.filter((pl.col("intime") <= T) & (pl.col("intime") >= T - dt.timedelta(hours=24))).sort("intime") if t is not None else None
        v = vs_by.get(sid)
        v = v.filter((pl.col("charttime") <= T) & (pl.col("charttime") >= T - dt.timedelta(hours=24))).sort("charttime") if v is not None else None
        tr = t.tail(1).row(0, named=True) if t is not None and t.height else None
        o["ed_triage_found"] = tr is not None
        cc = (tr or {}).get("chiefcomplaint") or ""
        for k, rx in CC.items():
            o[k] = bool(pl.Series([cc]).str.contains(rx)[0]) if cc else False
        for c, short in VIT.items():
            seq = []
            if tr is not None and tr.get(c) is not None:
                seq.append(tr[c])
            if v is not None and v.height:
                seq += [x for x in v[c].to_list() if x is not None]
            o[f"{short}_last"] = seq[-1] if seq else None
            o[f"{short}_first"] = seq[0] if seq else None
            o[f"{short}_n"] = len(seq)
            o[f"{short}_max"] = max(seq) if seq else None
            o[f"{short}_min"] = min(seq) if seq else None
        rows.append(o)
    add = pl.DataFrame(rows, infer_schema_length=None)
    out = ev.join(add, on="note_id", how="left")
    out.write_parquet(HERE / "local_protected" / "e3_events_v2.parquet")
    summ = {"events": out.height, "triage_found": int(out["ed_triage_found"].sum()),
            "vital_available": {s: int(out[f"{s}_last"].is_not_null().sum()) for s in VIT.values()},
            "cc_flags": {k: int(out[k].sum()) for k in CC}}
    (HERE / "outputs" / "e3" / "ed_add_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))


if __name__ == "__main__":
    main()
