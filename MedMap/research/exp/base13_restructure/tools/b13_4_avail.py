"""BASE-13 4단계 ①② — 시간 연결·질환별 자료 가용성 집계(2026-12-03, 사용자 승인 76회차).

DEV2(BASE-12C DEV − TEST2) 환자만. 출력은 집계(outputs/b13_4_avail.json) + 표본 추출용 note 단위 표시
(local_protected/rad_flags_b13_4.parquet — note_id·시각·질환 표시만, 원문 없음, 반출 금지).

시간 연결 규칙(결과 보기 전 고정):
- 판독문 ↔ poe 영상 주문: 같은 hadm_id · 같은 검사 종류(CT/MRI/US/XRAY) · ordertime ∈ [charttime − 48h, charttime].
  후보 1개 = 연결, 0 = 실패(주문 없음), ≥2 = 모호(연결로 세지 않음). 판독문 hadm_id 없음 = poe 가 입원 주문만이라 연결 불가.
- 판독문 charttime·storetime 의미는 공식 문서 미확인(문서 열람 차단) — 이번 집계는 실제 시간 차 분포만 보고.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_audit_b13 as SA  # IND·SUSP·DIS_RE·dev2_ids 재사용

HERE = Path(__file__).resolve().parents[1]
M = SA.M
OUT = HERE / "outputs" / "b13_4_avail.json"
FLAGS = HERE / "local_protected" / "rad_flags_b13_4.parquet"
T0 = time.time()
WIN_H = 48


def log(m):
    print(f"[{time.time() - T0:7.1f}s] {m}", flush=True)


def sc(n):
    n = int(n)
    return n if n >= 10 or n == 0 else "<10"


def q(s: pl.Series) -> dict:
    s = s.drop_nulls()
    if s.len() == 0:
        return {"n": 0}
    return {"n": sc(s.len()), **{f"p{p}": round(float(s.quantile(p / 100)), 1) for p in (5, 25, 50, 75, 95)},
            "neg": sc(int((s < 0).sum()))}


def modality_expr(col: str) -> pl.Expr:
    c = pl.col(col).fill_null("").str.to_uppercase()
    return (pl.when(c.str.contains(r"^\"?CTA?\b")).then(pl.lit("CT"))
            .when(c.str.contains(r"^\"?MR[AIV]?\b")).then(pl.lit("MRI"))
            .when(c.str.contains(r"U\.?S\.?\b|ULTRASOUND|DUPLEX|DOPPLER|VEINS")).then(pl.lit("US"))
            .when(c.str.contains(r"CHEST|ABDOMEN|PORTABLE|SPINE|FOOT|ANKLE|KNEE|SHOULDER|HAND|WRIST|ELBOW|HIP|RIBS|SKULL|\(AP")).then(pl.lit("XRAY"))
            .otherwise(pl.lit("OTHER")))


POE_MOD = {"CT Scan": "CT", "MRI": "MRI", "Ultrasound": "US", "Noninvasive Vascular": "US", "General Xray": "XRAY"}


def radiology_flags(ids: set[int]) -> pl.DataFrame:
    log("판독문 읽기(DEV2) — 의뢰 사유 질환 표시만 남기고 원문 버림")
    rows = []
    rd = pl.read_csv_batched(M / "mimic-iv-note_2.2/note/radiology.csv.gz",
                             columns=["note_id", "subject_id", "hadm_id", "charttime", "storetime", "text"],
                             schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64}, batch_size=50000)
    idl = list(ids)
    while True:
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            b = b.select(["note_id", "subject_id", "hadm_id", "charttime", "storetime", "text"]).filter(pl.col("subject_id").is_in(idl))
            ind = []
            for t in b["text"].fill_null("").to_list():
                m = SA.IND.search(t)
                if not m:
                    ind.append((False, False) + (False,) * len(SA.DIS_RE))
                    continue
                s = m.group(1)
                ind.append((True, bool(SA.SUSP.search(s))) + tuple(bool(r.search(s)) for r in SA.DIS_RE.values()))
            cols = ["has_ind", "susp"] + [f"d_{k}" for k in SA.DIS_RE]
            f = pl.DataFrame(ind, schema=cols, orient="row")
            rows.append(pl.concat([b.drop("text"), f], how="horizontal"))
    df = pl.concat(rows)
    df = df.with_columns(pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False))
    log(f"  DEV2 판독문 {df.height:,}")
    det = (pl.scan_csv(M / "mimic-iv-note_2.2/note/radiology_detail.csv.gz", infer_schema_length=10000)
           .select(["note_id", "field_name", "field_value", "field_ordinal"])
           .filter(pl.col("field_name") == "exam_name").sort("field_ordinal").group_by("note_id").first()
           .select(["note_id", pl.col("field_value").alias("exam_name")]).collect(engine="streaming"))
    df = df.join(det, on="note_id", how="left").with_columns(modality_expr("exam_name").alias("modality"))
    return df


def link_poe(rad: pl.DataFrame, ids: set[int]) -> tuple[pl.DataFrame, dict]:
    log("poe 영상 주문 읽기(DEV2)")
    poe = (pl.scan_csv(M / "mimiciv_3.1/hosp/poe.csv.gz", schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64},
                       infer_schema_length=10000)
           .select(["poe_id", "subject_id", "hadm_id", "ordertime", "order_type", "order_subtype"])
           .filter((pl.col("order_type") == "Radiology") & pl.col("subject_id").is_in(list(ids)))
           .collect(engine="streaming"))
    poe = poe.with_columns(pl.col("ordertime").str.to_datetime(strict=False),
                           pl.col("order_subtype").replace_strict(POE_MOD, default="OTHER").alias("modality"))
    log(f"  DEV2 영상 주문 {poe.height:,}")
    r = rad.filter(pl.col("hadm_id").is_not_null() & (pl.col("modality") != "OTHER")).select(
        ["note_id", "hadm_id", "modality", "charttime"])
    out = []
    hadms = r["hadm_id"].unique().to_list()
    step = 20000
    for i in range(0, len(hadms), step):
        h = hadms[i:i + step]
        j = (r.filter(pl.col("hadm_id").is_in(h))
             .join(poe.filter(pl.col("hadm_id").is_in(h)).select(["hadm_id", "modality", "ordertime"]), on=["hadm_id", "modality"], how="inner")
             .filter((pl.col("ordertime") <= pl.col("charttime")) & (pl.col("ordertime") >= pl.col("charttime") - pl.duration(hours=WIN_H))))
        out.append(j.group_by("note_id").agg(pl.len().alias("n_cand"), pl.col("ordertime").max().alias("ordertime")))
    cand = pl.concat(out) if out else pl.DataFrame(schema={"note_id": pl.String, "n_cand": pl.UInt32, "ordertime": pl.Datetime})
    rad = rad.join(cand, on="note_id", how="left").with_columns(pl.col("n_cand").fill_null(0))
    rad = rad.with_columns(
        pl.when(pl.col("hadm_id").is_null()).then(pl.lit("NO_HADM"))
        .when(pl.col("modality") == "OTHER").then(pl.lit("MODALITY_OTHER"))
        .when(pl.col("n_cand") == 0).then(pl.lit("NO_ORDER"))
        .when(pl.col("n_cand") == 1).then(pl.lit("LINKED"))
        .otherwise(pl.lit("AMBIGUOUS")).alias("link"))
    rad = rad.with_columns(pl.when(pl.col("link") == "LINKED").then(pl.col("ordertime")).alias("ordertime"))
    mins = lambda a, b: ((pl.col(b) - pl.col(a)).dt.total_seconds() / 60)
    lk = rad.filter(pl.col("link") == "LINKED")
    summ = {
        "rule": f"같은 hadm·같은 검사 종류·ordertime ∈ [charttime−{WIN_H}h, charttime], 후보 1개만 연결",
        "dev2_reports": sc(rad.height),
        "link_counts": {k: sc(v) for k, v in rad["link"].value_counts().iter_rows()},
        "modality_counts": {k: sc(v) for k, v in rad["modality"].value_counts().iter_rows()},
        "all_three_times_linked": sc(lk.filter(pl.col("storetime").is_not_null() & pl.col("charttime").is_not_null()).height),
        "order_lt_chart_lt_store_linked": sc(lk.filter((pl.col("ordertime") <= pl.col("charttime")) & (pl.col("charttime") <= pl.col("storetime"))).height),
        "min_chart_to_store_all": q(rad.select(mins("charttime", "storetime")).to_series()),
        "min_order_to_chart_linked": q(lk.select(mins("ordertime", "charttime")).to_series()),
        "min_order_to_store_linked": q(lk.select(mins("ordertime", "storetime")).to_series()),
        "storetime_null": sc(rad["storetime"].is_null().sum()),
    }
    return rad, summ


def by_disease(rad: pl.DataFrame) -> dict:
    res = {}
    for k in SA.DIS_RE:
        d = rad.filter(pl.col(f"d_{k}"))
        ds = d.filter(pl.col("susp"))
        res[k] = {"mention": sc(d.height), "mention_susp": sc(ds.height), "patients_susp": sc(ds["subject_id"].n_unique()),
                  "susp_with_hadm": sc(ds["hadm_id"].is_not_null().sum()),
                  "susp_linked_order": sc((ds["link"] == "LINKED").sum()),
                  "susp_by_modality": {m: sc(v) for m, v in ds["modality"].value_counts().iter_rows()}}
    return res


ICD = {  # 질환 → (ICD-10 접두, ICD-9 접두) — 규모 참고용(청구 코드, 정답 아님)
    "PE": (["I26"], ["4151"]), "pneumonia": (["J12", "J13", "J14", "J15", "J16", "J17", "J18"], ["480", "481", "482", "483", "484", "485", "486"]),
    "MI": (["I21", "I22"], ["410"]), "HF": (["I50"], ["428"]), "COPD": (["J44"], ["4912", "496"]),
    "AKI": (["N17"], ["584"]), "CKD": (["N18"], ["585"]), "T2D": (["E11"], ["250"]), "IDA": (["D50"], ["280"]),
    "lung_cancer": (["C34"], ["162"]), "DVT": (["I824", "I825", "I826"], ["4534", "4538"]),
    "ischemic_stroke": (["I63"], ["433", "434"]), "ICH": (["I61", "I62"], ["431", "432"]),
}


def icd_counts(ids: set[int]) -> dict:
    log("diagnoses_icd 집계(DEV2)")
    dx = (pl.scan_csv(M / "mimiciv_3.1/hosp/diagnoses_icd.csv.gz", schema_overrides={"subject_id": pl.Int64, "icd_code": pl.String},
                      infer_schema_length=10000)
          .select(["subject_id", "hadm_id", "icd_code", "icd_version"]).filter(pl.col("subject_id").is_in(list(ids)))
          .collect(engine="streaming"))
    res = {}
    for k, (p10, p9) in ICD.items():
        cond10 = pl.any_horizontal([pl.col("icd_code").str.starts_with(p) for p in p10]) & (pl.col("icd_version") == 10)
        cond9 = pl.any_horizontal([pl.col("icd_code").str.starts_with(p) for p in p9]) & (pl.col("icd_version") == 9)
        d = dx.filter(cond10 | cond9)
        res[k] = {"hadm": sc(d["hadm_id"].n_unique()), "patients": sc(d["subject_id"].n_unique())}
    return res


LABS = {"troponin_T": [51003], "troponin_I": [51002, 52642], "NTproBNP": [50963], "D_dimer": [50915, 51196, 52551],
        "ferritin": [50924], "lactate": [50813, 52442, 53154], "creatinine": [50912, 52546]}


def lab_counts(ids: set[int]) -> dict:
    log("labevents 핵심 검사 집계(DEV2)")
    allid = [i for v in LABS.values() for i in v]
    lab = (pl.scan_csv(M / "mimiciv_3.1/hosp/labevents.csv.gz", schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64, "itemid": pl.Int64},
                       infer_schema_length=10000)
           .select(["subject_id", "hadm_id", "itemid", "charttime", "storetime"])
           .filter(pl.col("itemid").is_in(allid) & pl.col("subject_id").is_in(list(ids)))
           .collect(engine="streaming"))
    lab = lab.with_columns(pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False))
    res = {}
    for k, v in LABS.items():
        d = lab.filter(pl.col("itemid").is_in(v))
        res[k] = {"rows": sc(d.height), "hadm": sc(d["hadm_id"].drop_nulls().n_unique()), "patients": sc(d["subject_id"].n_unique()),
                  "storetime_null": sc(d["storetime"].is_null().sum()),
                  "min_chart_to_store": q(((d["storetime"] - d["charttime"]).dt.total_seconds() / 60))}
    return res


def main():
    ids = SA.dev2_ids()
    log(f"DEV2 {len(ids):,}")
    out = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "dev2_patients": len(ids), "scope": "집계만 · DEV2 · 10 미만 '<10'"}

    def save():
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(OUT)

    rad = radiology_flags(ids)
    rad, out["time_link"] = link_poe(rad, ids)
    out["indication_by_disease"] = by_disease(rad)
    FLAGS.parent.mkdir(parents=True, exist_ok=True)
    FLAGS.parent.chmod(0o700)
    rad.write_parquet(FLAGS)
    save()
    log("시간 연결 저장")
    del rad
    out["icd_by_disease"] = icd_counts(ids)
    save()
    out["labs"] = lab_counts(ids)
    out["elapsed_s"] = round(time.time() - T0, 1)
    save()
    log("완료")


if __name__ == "__main__":
    main()
