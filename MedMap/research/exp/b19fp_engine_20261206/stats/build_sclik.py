"""BASE-19 A — 자체 통계 모델 4: 증상 기록 조건부 긍정률 S_C(f|d) (ADD-1 1-2, 79회차 4차 지시 9항, 2026-12-05).

정의(ADD-1): S_C(f|d) = 질환 d 입원 중 증상 f 가 '명시적 있음' / ('명시적 있음' + '명시적 없음'). 언급 없음은 분모에 넣지 않음(음성 아님).
자료: MIMIC-IV-Note 2.2 discharge 중 개발 허용 환자(b19_guard) 입원의 '현병력(HPI)'·'계통 문진(ROS)' 구역 — 통계 추정 전용(판단 시점 입력 아님).
  퇴원 기록은 퇴원 시 작성 — 이 표는 '질환별 증상 기록 분포' 추정에만 쓰고, 개별 환자 판단의 입력으로 쓰지 않는다.
추출: base19 extractor_b19(로컬 결정적). 소견(finding)만. 상태 구분: PRESENT(환자·현재) · ABSENT(명시적 부정) · UNCERTAIN(불확실) ·
  HISTORICAL(과거) · FAMILY(가족 등 다른 경험자) · CONFLICT(같은 입원에서 있음·없음 동시). 의료진 질문 문장('?')은 extractor 문맥 규칙이 불확실로 처리하는 범위만.
질환 = 그 입원 진단 코드(라벨). 환자 단위 5분할. 분모 기준(질환 30 입원·10 환자) 미달 질환은 저장 안 함.
출력: prior.sqlite sc_lik(cohort, cid, fcid, fold, n_pos, n_neg, n_unc, n_hist, n_fam, n_conf) · sc_marg(cohort, cid, fold, n_d)(질환별 HPI/ROS 있는 입원 수)
     체류 단위 소견 상태 = local_protected/sc_states/*.parquet(보호). 숫자 요약 = base19_eval/outputs/s3_sc/sclik_summary.json. 실행: tools/safe_run.py 경유.
사용: python build_sclik.py [limit_notes]  — limit 은 실측용(30초 측정).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sqlite3
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
sys.path.insert(0, str(HERE))
import b19_guard as G  # noqa: E402
from build_lablik_v3 import Concepts, KB, H  # noqa: E402

NOTE = Path.home() / "medmap_ext_data" / "mimic4" / "mimic-iv-note_2.2" / "note" / "discharge.csv.gz"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
PROT = EXP / "base19_eval" / "local_protected" / "sc_states"
REPD = EXP / "base19_eval" / "outputs" / "s3_sc"
COHORT = "MIMIC4_NOTE_HPI_ROS"
HEAD_RX = re.compile(r"^\s*([A-Z][A-Za-z /&]{2,40}):", re.M)
KEEP = ("history of present illness", "review of systems")
MIN_VIS, MIN_PAT = 30, 10


def fold_of(pid) -> int:
    return int(hashlib.md5(f"B19K|{pid}".encode()).hexdigest()[:8], 16) % 5


def slices(text: str) -> str:
    """구역 머리말('Xxx:') 기준으로 현병력·계통 문진 구역만 이어 붙임."""
    hs = [(m.start(), m.end(), m.group(1).strip().lower()) for m in HEAD_RX.finditer(text or "")]
    out = []
    for i, (s, e, name) in enumerate(hs):
        if name in KEEP:
            end = hs[i + 1][0] if i + 1 < len(hs) else len(text)
            out.append(text[e:end])
    return "\n".join(out)


_X = {}


def _init():
    import extractor_b19 as X
    _X["X"] = X


def work(args):
    hadm, txt = args
    X = _X["X"]
    st = {}
    try:
        evs = X.extract(txt, "", f"n{hadm}")
    except Exception as e:  # noqa: BLE001 — 내용 없이 종류만
        return hadm, None, type(e).__name__
    for e in evs:
        if e.concept_type != "finding" or e.sense_status == "AMBIGUOUS":
            continue
        if e.experiencer != "PATIENT":
            s = "FAMILY"
        elif e.temporality == "PAST" or e.assertion_status == "HISTORICAL":
            s = "HISTORICAL"
        elif e.assertion_status == "PRESENT":
            s = "PRESENT"
        elif e.assertion_status == "ABSENT":
            s = "ABSENT"
        else:
            s = "UNCERTAIN"
        prev = st.get(e.concept_id)
        if prev and {prev, s} == {"PRESENT", "ABSENT"}:
            s = "CONFLICT"
        elif prev in ("PRESENT", "ABSENT", "CONFLICT") and s in ("UNCERTAIN", "HISTORICAL", "FAMILY"):
            s = prev
        st[e.concept_id] = s
    return hadm, st, None


def main():
    t0 = time.time()
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    REPD.mkdir(parents=True, exist_ok=True)
    PROT.mkdir(parents=True, exist_ok=True)
    # 메모리: 압축 노트를 묶음 단위로 스트리밍(통째로 풀지 않음), 허용 환자의 현병력·ROS 구역만 남김
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.csv as pv
    adm = pl.read_csv(H / "admissions.csv.gz", columns=["subject_id"], infer_schema=False)["subject_id"].unique().to_list()
    allowed = pa.array(sorted(int(s) for s in adm if G.mimic4_allowed(int(s))), type=pa.int64())
    jobs, pid_of = [], {}
    with gzip.open(NOTE, "rb") as fh:
        rd = pv.open_csv(fh, read_options=pv.ReadOptions(block_size=64 << 20), parse_options=pv.ParseOptions(newlines_in_values=True),
                         convert_options=pv.ConvertOptions(include_columns=["subject_id", "hadm_id", "text"],
                                                           column_types={"subject_id": pa.int64(), "hadm_id": pa.int64(), "text": pa.string()}))
        for b_ in rd:
            t = pa.Table.from_batches([b_])
            t = t.filter(pc.and_(pc.is_in(t["subject_id"], value_set=allowed), pc.is_valid(t["hadm_id"])))
            for sid, h, txt in zip(t["subject_id"].to_pylist(), t["hadm_id"].to_pylist(), t["text"].to_pylist()):
                sl = slices(txt)
                if sl.strip():
                    jobs.append((h, sl))
                    pid_of[h] = sid
            if limit and len(jobs) >= limit:
                jobs = jobs[:limit]
                break
    import extractor_b19 as X   # 부모에서 사전 1회 적재 → fork 후 자식 공유(메모리)
    X.lexicon()
    rep = {"notes_allowed_with_hpi_or_ros": len(jobs), "extract_errors": {}}
    rows = []
    with Pool(4, initializer=_init) as pool:
        for k, (h, st, err) in enumerate(pool.imap_unordered(work, jobs, chunksize=20)):
            if err:
                rep["extract_errors"][err] = rep["extract_errors"].get(err, 0) + 1
                continue
            for f, s in st.items():
                rows.append((h, f, s))
            if k % 5000 == 0:
                print("notes", k, round(time.time() - t0), flush=True)
    rep["extract_sec"] = round(time.time() - t0)
    del jobs
    fs = pl.DataFrame(rows, schema={"vid": pl.Int64, "fcid": pl.Utf8, "s": pl.Utf8}, orient="row")
    del rows
    vs = pl.DataFrame({"vid": list(pid_of), "pid": [str(pid_of[v]) for v in pid_of]}).with_columns(
        pl.col("pid").map_elements(fold_of, return_dtype=pl.Int8).alias("fold"))
    fs.join(vs, on="vid").write_parquet(PROT / f"{COHORT}{'_lim' + str(limit) if limit else ''}.parquet")
    rep["state_counts"] = {k: int(n) for k, n in fs.group_by("s").agg(pl.len()).iter_rows()}
    if limit:
        rep["sec"] = round(time.time() - t0)
        (REPD / f"sclik_probe_{limit}.json").write_text(json.dumps(rep, indent=1))
        return
    # 질환 라벨(체류 × 코드 × 개념 결합)
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    conc = Concepts(kb)
    dx = pl.read_csv(H / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], infer_schema=False).with_columns(
        pl.col("hadm_id").cast(pl.Int64)).filter(pl.col("hadm_id").is_in(list(pid_of)))
    codes = dx.select(["icd_code", "icd_version"]).unique()
    cc, kk, vv = [], [], []
    for code, ver in codes.iter_rows():
        for c in conc("ICD9CM" if ver == "9" else "ICD10CM", code):
            cc.append(code)
            vv.append(ver)
            kk.append(c)
    cmap = pl.DataFrame({"icd_code": cc, "icd_version": vv, "cid": kk})
    vd = dx.join(cmap, on=["icd_code", "icd_version"]).select([pl.col("hadm_id").alias("vid"), "cid"]).unique()
    dst = vd.join(vs, on="vid").group_by("cid").agg([pl.len().alias("n"), pl.col("pid").n_unique().alias("np")])
    keep = dst.filter((pl.col("n") >= MIN_VIS) & (pl.col("np") >= MIN_PAT)).select("cid")
    vdk = vd.join(keep, on="cid").join(vs.select(["vid", "fold"]), on="vid")
    db = sqlite3.connect(OUT)
    db.execute("CREATE TABLE IF NOT EXISTS sc_lik(cohort TEXT, cid TEXT, fcid TEXT, fold INT, n_pos INT, n_neg INT, n_unc INT, n_hist INT, n_fam INT, n_conf INT)")
    db.execute("CREATE TABLE IF NOT EXISTS sc_marg(cohort TEXT, cid TEXT, fold INT, n_d INT)")
    db.execute("DELETE FROM sc_lik WHERE cohort=?", (COHORT,))
    db.execute("DELETE FROM sc_marg WHERE cohort=?", (COHORT,))
    marg = vdk.group_by(["cid", "fold"]).agg(pl.len().alias("n_d"))
    allm = vs.group_by("fold").agg(pl.len().alias("n_d")).with_columns(pl.lit("ALL").alias("cid"))
    db.executemany("INSERT INTO sc_marg VALUES(?,?,?,?)", [(COHORT, c, f, n) for c, f, n in pl.concat([marg.select(["cid", "fold", "n_d"]), allm.select(["cid", "fold", "n_d"])]).iter_rows()])
    SUM = [(pl.col("s") == x).sum().alias(c) for x, c in (("PRESENT", "n_pos"), ("ABSENT", "n_neg"), ("UNCERTAIN", "n_unc"), ("HISTORICAL", "n_hist"), ("FAMILY", "n_fam"), ("CONFLICT", "n_conf"))]
    fsv = fs.join(vs.select(["vid", "fold"]), on="vid")
    fl = fsv.group_by("fcid").agg(pl.len().alias("n")).sort("n", descending=True)
    batch, acc, nrows = [], 0, 0
    for f, n in fl.iter_rows():   # 소견 묶음 단위 결합(메모리 — 체류 × 소견 × 질환 한 번에 결합 금지)
        batch.append(f)
        acc += n
        if acc >= 150_000 or f == fl["fcid"][-1]:
            sub = fsv.filter(pl.col("fcid").is_in(batch))
            j = sub.join(vdk.select(["vid", "cid"]), on="vid").group_by(["cid", "fcid", "fold"]).agg(SUM)
            a = sub.group_by(["fcid", "fold"]).agg(SUM).with_columns(pl.lit("ALL").alias("cid"))
            cols = ["cid", "fcid", "fold", "n_pos", "n_neg", "n_unc", "n_hist", "n_fam", "n_conf"]
            out = [(COHORT, *r) for r in pl.concat([j.select(cols), a.select(cols)]).iter_rows()]
            db.executemany("INSERT INTO sc_lik VALUES(?,?,?,?,?,?,?,?,?,?)", out)
            db.commit()
            nrows += len(out)
            batch, acc = [], 0
    db.execute("CREATE INDEX IF NOT EXISTS i_sc ON sc_lik(cohort, cid, fcid)")
    db.commit()
    rep.update({"admissions": vs.height, "patients": vs["pid"].n_unique(), "diseases_kept": keep.height, "findings": fl.height, "sc_rows": nrows,
                "sec": round(time.time() - t0)})
    (REPD / "sclik_summary.json").write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
