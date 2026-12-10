"""BASE-14 실험 3 — MIMIC 폐색전증(PE) 시간 기반 판단 코호트 구축(DEV2 만, 2026-12-04).

판단 사건 = DEV2 환자의 흉부 CT 혈관조영(CTA CHEST) 판독 1건. 판단 시각 T = 검사 charttime(결과 저장 storetime 전).
입력은 T 에 이용 가능했던 것만:
  T0(기본): 나이·성별·이전 입원 진단(퇴원 < T)·T 전 30일 시술
  T1(검사 직전): + 검사실 결과(storetime ≤ T, T 전 48시간) + 대기 중 결과(채취 ≤ T < 저장) + 환자 기저값(T 30일 이전 중앙값)
  의사 가설: 의뢰 사유 PE 언급(판독문에 저장 — 'T 에 있었다'는 가정 기반)
정답(검증 안 된 자동 추출): 판독 결론(IMPRESSION, 없으면 본문)의 PE 양성/음성 — 부정 표현 규칙, 애매하면 제외.
출력: local_protected/e3_events.parquet(환자 단위 — 반출 금지) · outputs/e3/build_summary.json(집계).
원문은 표준 출력에 내지 않는다.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
B13 = EXP / "base13_restructure"
sys.path.insert(0, str(B13 / "tools"))
import source_audit_b13 as SA  # noqa: E402

M = SA.M
LP = HERE / "local_protected"
OUT = HERE / "outputs" / "e3"
T0 = time.time()

LABS = {"ddimer": [50915, 51196, 52551], "tropT": [51003], "ntprobnp": [50963], "creat": [50912, 52546],
        "wbc": [51301], "hgb": [51222], "lactate": [50813, 52442, 53154]}
ICD = {"copd": (["J44", "J43"], ["491", "492", "496"]), "hf": (["I50"], ["428"]), "ckd": (["N18"], ["585"]),
       "cancer": ([f"C{i:02d}" for i in range(0, 97)], [str(i) for i in range(140, 209)]),
       "vte": (["I26", "I80", "I81", "I82"], ["4151", "451", "452", "453"]), "pneumonia": (["J12", "J13", "J14", "J15", "J16", "J17", "J18"], ["480", "481", "482", "483", "484", "485", "486"])}

NEG = re.compile(r"(?i)\b(no|without|negative for|not? (?:see|identif)\w*|free of|resolved|resolution of)\b[^.;\n]{0,60}?(pulmonary embol\w*|\bPE\b|filling defects?)")
POS = re.compile(r"(?i)(pulmonary embol\w*|\bPE\b|filling defects?)")
IMP = re.compile(r"(?is)IMPRESSION:\s*(.*)$")


def log(m):
    print(f"[{time.time() - T0:7.1f}s] {m}", flush=True)


def label_pe(text: str) -> str:
    m = IMP.search(text or "")
    t = m.group(1) if m else (text or "")
    t = t[:2500]
    neg_spans = [mm.span(2) for mm in NEG.finditer(t)]
    pos_hits = [mm.span() for mm in POS.finditer(t)]
    if not pos_hits:
        return "UNCERTAIN"
    unneg = [p for p in pos_hits if not any(a <= p[0] < b for a, b in neg_spans)]
    if unneg:
        # '... chronic / prior PE' 만 있는 경우는 애매
        ctx = " ".join(t[max(0, s - 40):e + 10] for s, e in unneg)
        if re.search(r"(?i)chronic|prior|previous|known|history|resolv|unchanged", ctx) and not re.search(r"(?i)\bacute|new\b", ctx):
            return "UNCERTAIN"
        return "POS"
    return "NEG"


def main():
    LP.mkdir(parents=True, exist_ok=True)
    LP.chmod(0o700)
    OUT.mkdir(parents=True, exist_ok=True)
    ids = SA.dev2_ids()
    f = pl.read_parquet(B13 / "local_protected" / "rad_flags_b13_4.parquet")
    ev = f.filter(pl.col("exam_name").fill_null("").str.to_uppercase().str.contains("CTA CHEST"))
    ev = ev.filter(pl.col("subject_id").is_in(list(ids)))
    log(f"CTA 사건 {ev.height}")
    # 판독 결론 라벨(원문은 여기서만 읽고 버림)
    need = set(ev["note_id"].to_list())
    labels = {}
    rd = pl.read_csv_batched(M / "mimic-iv-note_2.2/note/radiology.csv.gz", columns=["note_id", "text"], batch_size=50000)
    while len(labels) < len(need):
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            b = b.select(["note_id", "text"]).filter(pl.col("note_id").is_in(list(need)))
            for nid, t in b.iter_rows():
                labels[nid] = label_pe(t)
    ev = ev.with_columns(pl.col("note_id").replace_strict(labels, default="MISSING").alias("pe_label"))
    log(f"라벨 {ev['pe_label'].value_counts().to_dicts()}")
    # 양방향 유일성(주문 1:1 연결 사건): 같은 주문이 여러 판독문에 연결됐는지
    poe = (pl.scan_csv(M / "mimiciv_3.1/hosp/poe.csv.gz", schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64}, infer_schema_length=10000)
           .select(["poe_id", "subject_id", "hadm_id", "ordertime", "order_type", "order_subtype"])
           .filter((pl.col("order_type") == "Radiology") & (pl.col("order_subtype") == "CT Scan") & pl.col("hadm_id").is_in(ev["hadm_id"].drop_nulls().unique().to_list()))
           .collect(engine="streaming").with_columns(pl.col("ordertime").str.to_datetime(strict=False)))
    lk = ev.filter(pl.col("link") == "LINKED").select(["note_id", "hadm_id", "ordertime"])
    j = lk.join(poe.select(["poe_id", "hadm_id", "ordertime"]), on=["hadm_id", "ordertime"], how="left")
    per_order = j.group_by("poe_id").agg(pl.len().alias("n_notes"))
    bidir = {"linked_events": lk.height, "orders_matched": int(j["poe_id"].is_not_null().sum()),
             "orders_with_multiple_notes": int((per_order["n_notes"] > 1).sum()),
             "events_on_shared_orders": int(per_order.filter(pl.col("n_notes") > 1)["n_notes"].sum() or 0)}
    log(f"양방향 {bidir}")
    # 환자 정보
    adm = pl.read_csv(M / "mimiciv_3.1/hosp/admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime"],
                      schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64}).select(["subject_id", "hadm_id", "admittime", "dischtime"]).with_columns(
        pl.col("admittime").str.to_datetime(), pl.col("dischtime").str.to_datetime())
    pat = pl.read_csv(M / "mimiciv_3.1/hosp/patients.csv.gz", columns=["subject_id", "gender", "anchor_age", "anchor_year"],
                      schema_overrides={"subject_id": pl.Int64}).select(["subject_id", "gender", "anchor_age", "anchor_year"])
    subj = ev["subject_id"].unique().to_list()
    dx = (pl.scan_csv(M / "mimiciv_3.1/hosp/diagnoses_icd.csv.gz", schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64, "icd_code": pl.String}, infer_schema_length=10000)
          .select(["subject_id", "hadm_id", "icd_code", "icd_version"]).filter(pl.col("subject_id").is_in(subj)).collect(engine="streaming"))
    dx = dx.join(adm.select(["hadm_id", "dischtime"]), on="hadm_id", how="left")
    pr = (pl.scan_csv(M / "mimiciv_3.1/hosp/procedures_icd.csv.gz", schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64, "icd_code": pl.String}, infer_schema_length=10000)
          .select(["subject_id", "chartdate"]).filter(pl.col("subject_id").is_in(subj)).collect(engine="streaming").with_columns(pl.col("chartdate").str.to_date()))
    allid = [i for v in LABS.values() for i in v]
    lab = (pl.scan_csv(M / "mimiciv_3.1/hosp/labevents.csv.gz", schema_overrides={"subject_id": pl.Int64, "itemid": pl.Int64, "valuenum": pl.Float64}, infer_schema_length=10000)
           .select(["subject_id", "itemid", "charttime", "storetime", "valuenum", "ref_range_upper"])
           .filter(pl.col("itemid").is_in(allid) & pl.col("subject_id").is_in(subj)).collect(engine="streaming")
           .with_columns(pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False),
                         pl.col("ref_range_upper").cast(pl.Float64, strict=False)))
    i2l = {i: k for k, v in LABS.items() for i in v}
    lab = lab.with_columns(pl.col("itemid").replace_strict(i2l).alias("lab"))
    log(f"lab 행 {lab.height}")
    ev = ev.with_columns(pl.col("charttime").alias("T"))
    rows = []
    dx_by = {k: g for k, g in dx.group_by("subject_id")}
    lab_by = {k: g for k, g in lab.group_by("subject_id")}
    pr_by = {k: g for k, g in pr.group_by("subject_id")}
    pat_d = {r["subject_id"]: r for r in pat.filter(pl.col("subject_id").is_in(subj)).iter_rows(named=True)}
    import datetime as dt
    for e in ev.iter_rows(named=True):
        sid, T = e["subject_id"], e["T"]
        p = pat_d.get(sid)
        o = {"note_id": e["note_id"], "subject_id": sid, "hadm_id": e["hadm_id"], "T": T, "pe_label": e["pe_label"], "link": e["link"],
             "hyp_pe": bool(e["d_PE"]), "hyp_any_susp": bool(e["susp"]),
             "age": (p["anchor_age"] + (T.year - p["anchor_year"])) if p else None, "male": (p["gender"] == "M") if p else None}
        d = dx_by.get((sid,))
        for k, (p10, p9) in ICD.items():
            if d is None:
                o[f"hx_{k}"] = False
                continue
            dd = d.filter(pl.col("dischtime") < T)
            c10 = pl.any_horizontal([pl.col("icd_code").str.starts_with(x) for x in p10]) & (pl.col("icd_version") == 10)
            c9 = pl.any_horizontal([pl.col("icd_code").str.starts_with(x) for x in p9]) & (pl.col("icd_version") == 9)
            o[f"hx_{k}"] = dd.filter(c10 | c9).height > 0
        pp = pr_by.get((sid,))
        o["recent_proc30"] = bool(pp is not None and pp.filter((pl.col("chartdate") < T.date()) & (pl.col("chartdate") >= (T - dt.timedelta(days=30)).date())).height)
        L = lab_by.get((sid,))
        for k in LABS:
            o[f"{k}_val"] = o[f"{k}_base"] = None
            o[f"{k}_state"] = "NOT_DONE"
            o[f"{k}_abn"] = None
            if L is None:
                continue
            g = L.filter(pl.col("lab") == k)
            cur = g.filter((pl.col("storetime") <= T) & (pl.col("charttime") >= T - dt.timedelta(hours=48))).sort("storetime")
            pend = g.filter((pl.col("charttime") <= T) & (pl.col("storetime") > T) & (pl.col("charttime") >= T - dt.timedelta(hours=48)))
            base = g.filter(pl.col("storetime") <= T - dt.timedelta(days=30))["valuenum"].drop_nulls()
            if base.len():
                o[f"{k}_base"] = float(base.median())
            if cur.height and cur["valuenum"].drop_nulls().len():
                last = cur.filter(pl.col("valuenum").is_not_null()).tail(1)
                o[f"{k}_val"] = float(last["valuenum"][0])
                up = last["ref_range_upper"][0]
                o[f"{k}_abn"] = (o[f"{k}_val"] > up) if up is not None else None
                o[f"{k}_state"] = "ABNORMAL" if o[f"{k}_abn"] else ("NORMAL" if o[f"{k}_abn"] is False else "RESULT")
            elif pend.height:
                o[f"{k}_state"] = "PENDING"
        rows.append(o)
    df = pl.DataFrame(rows, infer_schema_length=None)
    df.write_parquet(LP / "e3_events.parquet")
    summ = {"cta_events_dev2": ev.height, "patients": df["subject_id"].n_unique(), "labels": dict(df["pe_label"].value_counts().iter_rows()),
            "link_status": dict(df["link"].value_counts().iter_rows()), "bidirectional_check_linked": bidir,
            "hx_rates": {k: float(df[f"hx_{k}"].mean()) for k in ICD}, "hyp_pe_rate": float(df["hyp_pe"].mean()),
            "lab_state_counts": {k: dict(df[f"{k}_state"].value_counts().iter_rows()) for k in LABS},
            "label_rule": {"NEG": NEG.pattern, "POS": POS.pattern, "note": "자동 추출 — 사람 검증 없음"}, "elapsed_s": round(time.time() - T0, 1)}
    (OUT / "build_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    log(json.dumps({k: v for k, v in summ.items() if k not in ("label_rule",)}, ensure_ascii=False, default=str)[:1500])


if __name__ == "__main__":
    main()
