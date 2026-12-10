"""BASE-12E E1(환자 단위 DEV2-A/B 분할) · E2(T 시점 입력) · E3(정답) — DEV2 만. ai_env python.
입력 파일(local_protected/req_{A,B}.jsonl)은 T 이전 결과 저장 자료만. 정답 파일(local_protected/ref_{A,B}.parquet, ref_scr_{A,B}.jsonl)은 입원 전체 —
예측 단계는 정답 파일을 열지 않는다(감사 훅). 표본 상한: DEV2-A 6,000입원 · DEV2-B 3,000입원(해시 순, 실행 전 기록 — 결과와 무관한 실행 시간 제한)."""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import pandas as pd
import polars as pl

HERE = Path(__file__).resolve().parents[1]
B12C = HERE.parent / "base12_eval_design"
sys.path.insert(0, str(B12C / "tools"))
import split_guard_b12c as SG  # noqa: E402
import split_guard_test2 as T2  # noqa: E402

H = Path("<WINDOWS_HOME>/Downloads/mimic_raw/mimiciv_3.1")
LP = HERE / "local_protected"
LABMAP = {50912: "SCR", 52546: "SCR", 50852: "HBA1C", 50931: "GLU", 50924: "FERRITIN", 51222: "HB", 51003: "TNT", 50963: "NTPROBNP", 50889: "CRP"}
LABELS = ["급성 신손상", "만성 신장병", "제2형 당뇨병", "철결핍", "철결핍성 빈혈", "심부전", "급성 심근경색", "폐색전증", "폐렴", "COPD", "COPD 급성 악화", "폐암"]
KNOWN_LABEL = {"CKD": "만성 신장병", "HF": "심부전", "T2D": "제2형 당뇨병", "COPD": "COPD"}
ESRD = re.compile(r"^(N186|Z992|Z49|5856|V4511|V560|V561|V562|V568)")
CAP = {"A": 6000, "B": 3000}
UO_ITEMS = [226557, 226558, 226559, 226560, 226561, 226563, 226564, 226565, 226566, 226567, 226584, 226627, 226631, 226713, 227489]


def iso(t):
    return pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%S") + "+00:00"


def part_of(s):
    return "A" if hashlib.sha256(("B12E-DEV|" + s).encode()).hexdigest()[0] in "0123456789ab" else "B"


def main():
    for f in ("req_A.jsonl", "req_B.jsonl", "ref_A.parquet", "ref_B.parquet"):
        if (LP / f).exists():
            raise SystemExit(f"이미 있음(덮어쓰지 않음): {f}")
    log = {}
    # ── E1 ──
    adm = pl.read_parquet(B12C / "local_protected/admissions_b12c.parquet")
    prev_aki, seen = [], defaultdict(bool)
    for s, cur in adm.select("subject_id", "current_dx").iter_rows():
        prev_aki.append(seen[s])
        if "AKI" in (cur or "").split(","):
            seen[s] = True
    adm = adm.with_columns(pl.Series("prior_aki", prev_aki))
    ad = pl.read_csv(H / "hosp/admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime", "edregtime"], schema_overrides={"subject_id": pl.Utf8, "hadm_id": pl.Utf8})
    pt = pl.read_csv(H / "hosp/patients.csv.gz", columns=["subject_id", "gender", "anchor_age", "anchor_year"], schema_overrides={"subject_id": pl.Utf8})
    pop = (adm.filter((pl.col("split") == "DEV") & ~pl.col("prior_aki") & (pl.col("prior_chronic").str.contains("CKD") | pl.col("prior_chronic").str.contains("HF")))
           .join(ad.drop("subject_id"), on="hadm_id").join(pt, on="subject_id").filter(pl.col("anchor_age") >= 18))
    pop = pop.filter(~pl.col("subject_id").is_in(list(T2._t2())))           # TEST2 제외(잠금 목록 기준)
    T2.assert_dev2_only(pop["subject_id"].unique().to_list())
    pop = pop.with_columns(pl.col("subject_id").map_elements(part_of, return_dtype=pl.Utf8).alias("part"),
                           pl.col("hadm_id").map_elements(lambda h: hashlib.sha256(("B12E-ADM|" + h).encode()).hexdigest(), return_dtype=pl.Utf8).alias("_k"))
    sel = pl.concat([pop.filter(pl.col("part") == p).sort("_k").head(CAP[p]) for p in ("A", "B")])
    sa, sb = set(sel.filter(pl.col("part") == "A")["subject_id"]), set(sel.filter(pl.col("part") == "B")["subject_id"])
    log["E1"] = {"dev2_eligible_admissions": pop.height, "dev2_eligible_subjects": pop["subject_id"].n_unique(),
                 "selected": {p: {"admissions": sel.filter(pl.col("part") == p).height, "subjects": len(x)} for p, x in (("A", sa), ("B", sb))},
                 "subject_overlap_A_B": len(sa & sb), "test2_overlap": sum(T2.is_test2(s) for s in sa | sb), "test_overlap": sum(SG.split_of(s) != "DEV" for s in sa | sb)}
    assert log["E1"]["subject_overlap_A_B"] == 0 and log["E1"]["test2_overlap"] == 0 and log["E1"]["test_overlap"] == 0
    # ── 기존 질환·투석(T 시점 가용) ──
    subs = set(sel["subject_id"])
    allad = ad.filter(pl.col("subject_id").is_in(list(subs))).sort(["subject_id", "admittime"])
    dx = pl.read_csv(H / "hosp/diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code"], schema_overrides={"hadm_id": pl.Utf8, "icd_code": pl.Utf8}).filter(pl.col("hadm_id").is_in(allad["hadm_id"].to_list()))
    esrd_h = set(dx.filter(pl.col("icd_code").str.contains(ESRD.pattern))["hadm_id"])
    dz_by_h = dict(zip(adm["hadm_id"], adm["current_dx"]))
    hist = defaultdict(list)
    for s, h, at, dt, er in allad.iter_rows():
        hist[s].append((pd.Timestamp(at), pd.Timestamp(dt), h))
    poe = pl.read_csv(H / "hosp/poe.csv.gz", columns=["subject_id", "ordertime", "order_type"], schema_overrides={"subject_id": pl.Utf8}).filter(
        (pl.col("order_type") == "Hemodialysis") & pl.col("subject_id").is_in(list(subs)))
    hd = defaultdict(list)
    for s, t, _ in poe.iter_rows():
        hd[s].append(pd.Timestamp(t))
    meta = {}
    for s, h, at, dt, er, g, aa, ay, pc, cur, part in sel.select("subject_id", "hadm_id", "admittime", "dischtime", "edregtime", "gender", "anchor_age", "anchor_year",
                                                              "prior_chronic", "current_dx", "part").iter_rows():
        t0 = pd.Timestamp(at)
        T = min(t0 + timedelta(hours=24), pd.Timestamp(dt))
        es = pd.Timestamp(er) if er and pd.Timestamp(er) < t0 else t0
        prior = [(a2, d2, h2) for a2, d2, h2 in hist[s] if d2 < t0]               # 현재 입원 시작 전에 퇴원한 입원만
        kc = sorted({c for _, _, h2 in prior for c in (dz_by_h.get(h2) or "").split(",") if c in KNOWN_LABEL})
        dial_dx = any(h2 in esrd_h for _, _, h2 in prior)
        dial_poe = any(t <= T for t in hd.get(s, []))
        meta[h] = dict(s=s, T=T, es=es, t0=t0, dt=pd.Timestamp(dt), g=g, age=int(min(aa + (T.year - ay), 120)), part=part, kc=kc, dial_dx=dial_dx, dial_poe=dial_poe,
                       icd_aki="AKI" in (cur or "").split(","))
    # ── 검사 1회 스캔: 입력(≤T) 과 정답용 SCr(입원 전 365일 ~ 퇴원) 분리 ──
    win = defaultdict(list)
    for h, m in meta.items():
        win[int(m["s"])].append(h)
    labs_in, scr_ref = defaultdict(list), defaultdict(list)
    for ch in pd.read_csv(H / "hosp/labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper"], chunksize=2_000_000):
        ch = ch[ch.itemid.isin(LABMAP.keys()) & ch.subject_id.isin(win.keys()) & ch.valuenum.notna()]
        if ch.empty:
            continue
        ct, st = pd.to_datetime(ch.charttime), pd.to_datetime(ch.storetime)
        for s, it, c, sto, v, u, lo, hi in zip(ch.subject_id, ch.itemid, ct, st, ch.valuenum, ch.valueuom, ch.ref_range_lower, ch.ref_range_upper):
            for h in win[s]:
                m = meta[h]
                if LABMAP[it] == "SCR" and v > 0 and m["t0"] - timedelta(days=365) <= c <= m["dt"]:
                    scr_ref[h].append((c, float(v)))                                   # 정답 전용(입원 전체)
                if pd.isna(sto) or sto > m["T"] or c > m["T"] or c < m["T"] - timedelta(days=730):
                    continue
                if v <= 0:
                    continue                                                           # 무효 값(입력에서 제외)
                x = {"test": LABMAP[it], "value": float(v), "unit": u if isinstance(u, str) and u.strip() else None, "collected_at": iso(c), "available_at": iso(sto)}
                if not (pd.isna(lo) or pd.isna(hi)):
                    x["ref"] = [float(lo), float(hi)]
                if x["test"] == "TNT":
                    x["method"] = "cTnT(MIMIC 51003 — 고감도 여부 미확인)"
                labs_in[h].append(x)
    # ── 소변량(정답 보조, ICU) ──
    oe = pl.read_csv(H / "icu/outputevents.csv.gz", columns=["hadm_id", "itemid", "charttime", "value"], schema_overrides={"hadm_id": pl.Utf8, "value": pl.Float64}).filter(
        pl.col("itemid").is_in(UO_ITEMS) & pl.col("hadm_id").is_in(list(meta)))
    uo = defaultdict(list)
    for h, it, t, v in oe.iter_rows():
        if v is not None and v >= 0:
            uo[h].append((pd.Timestamp(t), float(v)))
    om = pl.read_csv(H / "hosp/omr.csv.gz", columns=["subject_id", "chartdate", "result_name", "result_value"], schema_overrides={"subject_id": pl.Utf8, "result_value": pl.Utf8}).filter(
        pl.col("result_name").str.contains("Weight") & pl.col("subject_id").is_in(list(subs)))
    wt = defaultdict(list)
    for s, d, n, v in om.iter_rows():
        try:
            kg = float(v) * (0.453592 if "Lbs" in n else 1.0)
        except (TypeError, ValueError):
            continue
        wt[s].append((pd.Timestamp(d), kg))
    # ── 쓰기 ──
    refrows = []
    for p in ("A", "B"):
        with open(LP / f"req_{p}.jsonl", "w", encoding="utf-8") as f, open(LP / f"ref_scr_{p}.jsonl", "w", encoding="utf-8") as g:
            for h, m in meta.items():
                if m["part"] != p:
                    continue
                req = {"patient_id": f"S{m['s']}", "as_of": iso(m["T"]), "encounter_start": iso(m["es"]), "demographics": {"age": m["age"], "sex": "M" if m["g"] == "M" else "F"},
                       "labs": sorted(labs_in.get(h, []), key=lambda x: (x["collected_at"], x["test"], x["value"])),
                       "working_diagnoses": [{"label": v, "entered_at": iso(m["T"])} for v in LABELS],
                       "known_conditions": [{"label": KNOWN_LABEL[c]} for c in m["kc"]]}
                aux = {"dialysis_dx_prior": m["dial_dx"], "dialysis_order_le_T": m["dial_poe"], "admit": iso(m["t0"])}
                f.write(json.dumps({"hadm_id": h, "subject_id": m["s"], "part": p, "req": req, "aux": aux}, ensure_ascii=False) + "\n")
                w = [kg for d, kg in wt.get(m["s"], []) if d <= m["t0"]]
                g.write(json.dumps({"hadm_id": h, "admit": iso(m["t0"]), "T": iso(m["T"]), "disch": iso(m["dt"]),
                                    "scr": sorted((iso(c), v) for c, v in scr_ref.get(h, [])), "uo": sorted((iso(t), v) for t, v in uo.get(h, [])),
                                    "weight_kg": round(w[-1], 1) if w else None}) + "\n")
                refrows.append((h, m["s"], p, m["icd_aki"], "CKD" in m["kc"], "HF" in m["kc"], m["dial_dx"] or m["dial_poe"], m["dial_dx"]))
    pl.DataFrame(refrows, schema=["hadm_id", "subject_id", "part", "icd_aki", "known_ckd", "known_hf", "dialysis_flag", "dialysis_dx_prior"], orient="row").write_parquet(LP / "ref_meta.parquet")
    log["E2"] = {p: {"admissions": sum(1 for m in meta.values() if m["part"] == p), "with_scr_input": sum(1 for h, m in meta.items() if m["part"] == p and any(x["test"] == "SCR" for x in labs_in.get(h, []))),
                     "known_ckd": sum(1 for m in meta.values() if m["part"] == p and "CKD" in m["kc"]), "known_hf": sum(1 for m in meta.values() if m["part"] == p and "HF" in m["kc"]),
                     "dialysis_flag": sum(1 for m in meta.values() if m["part"] == p and (m["dial_dx"] or m["dial_poe"])),
                     "dialysis_order_le_T_only": sum(1 for m in meta.values() if m["part"] == p and m["dial_poe"] and not m["dial_dx"])} for p in ("A", "B")}
    (HERE / "outputs/e1_e2_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(log, ensure_ascii=False))


if __name__ == "__main__":
    main()
