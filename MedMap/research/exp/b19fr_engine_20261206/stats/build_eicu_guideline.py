"""BASE-19 A — eICU 임상 지침 기준 상태(79회차 2차 지시 2항 C, 2026-12-05).

검사실 기준범위와 별개의 '지침 진단 기준 충족 여부'를 다른 표에 저장한다(검사실 범위처럼 쓰지 않음).
현재 구현 기준: KDIGO AKI — 기존 BASE-08 aki_state_b08.assess(BASE-07B-2 D 기반, 원본 무수정 import) 를 eICU 크레아티닌(mg/dL, τ 이전 가용 결과)에 적용.
  소변량·체중·신대체요법 자료는 이 입력에 없음 → 그 부분은 '판정 불가'(0 으로 두지 않음) — 기존 함수 규칙 그대로(크레아티닌 기준 미충족 + 다른 기준 미확인 = UNDETERMINED).
환자군·판단 시점·분할: build_eicu_lab 과 같음(DEV, ICU 입실 + 6·24시간, 그 시점 ICU 잔류, 환자 5분할). 시각 = ICU 입실 기준 분(offset) → 같은 기준일에 더한 상대 시각.
저장: eicu_lab.sqlite guideline(cohort, cid, criterion, state, fold, n) — state = assess().status (ACTIVE_EARLY·ACTIVE_PERSISTENT·NO_AKI_OBSERVED·UNDETERMINED 등).
실행: tools/safe_run.py 경유(제한 자료), 출력 숫자만.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base08_cdss"))
sys.path.insert(0, str(HERE))
import aki_state_b08 as AKI  # noqa: E402
from build_eicu_lab import CONV, OUT, REPD, SPLIT, E, fold_of, MIN_VIS, MIN_PAT, eicu_visit_concepts  # noqa: E402
from build_lablik_v3 import Concepts, KB  # noqa: E402

BASE = datetime(2000, 1, 1)


def main():
    t0 = time.time()
    sp = pl.read_parquet(SPLIT).filter(pl.col("split") == "DEV")
    pid_of = dict(zip(sp["patientunitstayid"].cast(pl.Int64).to_list(), sp["uniquepid"].cast(pl.Utf8).to_list()))
    pat = pl.read_csv(E / "patient.csv.gz", columns=["patientunitstayid", "unitdischargeoffset"], infer_schema=False).with_columns(
        [pl.col("patientunitstayid").cast(pl.Int64), pl.col("unitdischargeoffset").cast(pl.Int64, strict=False)]).filter(pl.col("patientunitstayid").is_in(list(pid_of)))
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    conc = Concepts(kb)
    vd = eicu_visit_concepts(conc, set(pid_of))   # 체류 × 개념 표(메모리 수정)
    lab = pl.read_parquet(CONV / "eicu_lab_dev.parquet").filter(
        (pl.col("labname").str.to_lowercase() == "creatinine") & (pl.col("labmeasurenamesystem").fill_null("").str.to_lowercase() == "mg/dl") & pl.col("labresult").is_not_null())
    lab = lab.with_columns(pl.coalesce(["labresultrevisedoffset", "labresultoffset"]).alias("t_avail"))
    db = sqlite3.connect(OUT)
    db.execute("CREATE TABLE IF NOT EXISTS guideline(cohort TEXT, cid TEXT, criterion TEXT, state TEXT, fold INT, n INT)")
    rep_all = {}
    for tau_h in (6, 24):
        cohort = f"EICU_ICU_T{tau_h:02d}"
        db.execute("DELETE FROM guideline WHERE cohort=?", (cohort,))
        tau = tau_h * 60
        present = set(pat.filter(pl.col("unitdischargeoffset").is_null() | (pl.col("unitdischargeoffset") > tau))["patientunitstayid"].to_list())
        L = lab.filter((pl.col("t_avail") <= tau) & (pl.col("labresultoffset") <= tau) & pl.col("patientunitstayid").is_in(list(present)))
        T = BASE + timedelta(minutes=tau)
        state = {}
        for (s,), g in L.sort("labresultoffset").group_by(["patientunitstayid"]):
            scr = [(BASE + timedelta(minutes=int(o)), float(v), float(v), []) for o, v in zip(g["labresultoffset"], g["labresult"])]
            ser = {"scr": scr, "uo": [], "weight": None, "krt": []}
            try:
                state[int(s)] = AKI.assess(ser, T)["status"]
            except Exception as e:  # noqa: BLE001 — 내용 출력 없이 종류만 집계
                state[int(s)] = f"ERROR:{type(e).__name__}"
        sv = pl.DataFrame({"vid": list(present)}, schema={"vid": pl.Int64}).with_columns([
            pl.col("vid").map_elements(lambda v: pid_of[v], return_dtype=pl.Utf8).alias("pid"),
            pl.col("vid").map_elements(lambda v: state.get(v, "NO_CREATININE_OBSERVED"), return_dtype=pl.Utf8).alias("state")]).with_columns(
            pl.col("pid").map_elements(fold_of, return_dtype=pl.Int8).alias("fold"))
        dj = vd.join(sv, on="vid")
        keep = dj.group_by("cid").agg([pl.len().alias("n"), pl.col("pid").n_unique().alias("np")]).filter((pl.col("n") >= MIN_VIS) & (pl.col("np") >= MIN_PAT)).select("cid")
        cd = dj.join(keep, on="cid").group_by(["cid", "state", "fold"]).agg(pl.len().alias("n"))
        ca = sv.group_by(["state", "fold"]).agg(pl.len().alias("n")).with_columns(pl.lit("ALL").alias("cid"))
        db.executemany("INSERT INTO guideline VALUES(?,?,?,?,?,?)", [(cohort, c, "KDIGO_AKI_SCR_ONLY", st, fo, n) for c, st, fo, n in
                                                                    pl.concat([cd.select(["cid", "state", "fold", "n"]), ca.select(["cid", "state", "fold", "n"])]).iter_rows()])
        keep = set(keep["cid"].to_list()) | {"ALL"}
        db.commit()
        from collections import Counter
        rep_all[cohort] = {"stays_present": len(present), "stays_with_creatinine": len(state),
                           "states_all": dict(Counter(state.get(s, "NO_CREATININE_OBSERVED") for s in present)), "diseases_kept": len(keep) - 1}
    rep_all["sec"] = round(time.time() - t0)
    (REPD / "eicu_guideline.json").write_text(json.dumps(rep_all, indent=1))


if __name__ == "__main__":
    main()
