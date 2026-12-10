"""BASE-13 ③ 의사 판단 정답 원천 가용성 집계(2026-12-03, 사용자 승인 76회차).

집계만 출력(환자 단위·원문 출력 없음). 10 미만 칸은 "<10".
- ER-REASON(UCSF, 로컬): 열 채움 수, SCT 판단 갱신 행, ED 감별·MDM 존재, ED 기록 + 최종 진단 쌍 수.
- MIMIC-IV 3.1(개발 분할 DEV2 = BASE-12C DEV − TEST2 환자만): 영상 판독 의뢰 사유(INDICATION) 속 의심 표현·질환,
  poe 주문 종류·시각, 퇴원 기록 '처음에는 ~로 생각' 류 서술 건수.
시험군(TEST·TEST2)·제외 환자는 읽은 즉시 버린다(필터 후 집계).
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
B12 = EXP / "base12_eval_design"
ER = Path("<WINDOWS_HOME>/Downloads/er-reason-1.1.0")
M = Path("<WINDOWS_HOME>/Downloads/mimic_raw")
OUT = HERE / "outputs" / "source_audit_b13.json"
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:7.1f}s] {msg}", flush=True)


def sc(n: int):
    """작은 칸 가림."""
    return n if n >= 10 or n == 0 else "<10"


def dev2_ids() -> set[int]:
    s = pl.read_parquet(B12 / "local_protected/split_b12c.parquet")
    t2 = set(pl.read_parquet(B12 / "local_protected/split_test2.parquet")["subject_id"])
    dev = s.filter(pl.col("split") == "DEV")["subject_id"].to_list()
    ids = {int(x) for x in dev if x not in t2}
    return ids


# ---------------- ER-REASON ----------------
def audit_er() -> dict:
    log("ER-REASON 읽기")
    er = pl.read_csv(ER / "er_reason.csv", infer_schema_length=0)
    res: dict = {"n_encounters": er.height, "n_patients": er["patientdurablekey"].n_unique(), "columns": er.columns}
    filled = {}
    for c in er.columns:
        if c.endswith("_Text") or c in ("primaryeddiagnosisname", "One_Sentence_Extracted"):
            col = er[c].fill_null("").str.strip_chars()
            filled[c] = sc(int((col.str.len_chars() > 0).sum()))
    res["filled_text_columns"] = filled
    res["time_like_columns"] = [c for c in er.columns if re.search(r"time|date|year|hour", c, re.I)]

    ed = er["ED_Provider_Notes_Text"].fill_null("")
    has_ed = ed.str.len_chars() > 0
    res["ed_note_has_mdm"] = sc(int((has_ed & ed.str.contains(r"(?i)medical decision making|\bMDM\b")).sum()))
    res["ed_note_has_differential_word"] = sc(int((has_ed & ed.str.contains(r"(?i)differential|ddx|\bvs\.?\b|rule out|r/o|concern for")).sum()))

    icd = pl.read_csv(ER / "icd10_codes.csv", infer_schema_length=0)
    res["icd10_rows"] = icd.height
    res["icd10_type_counts"] = {str(k): sc(v) for k, v in Counter(icd["type"].fill_null("NA").to_list()).most_common(10)}
    enc_icd = set(icd["encounterkey"].to_list())

    sct_t = pl.read_csv(ER / "sct_test.csv", infer_schema_length=0)
    sct_r = pl.read_csv(ER / "sct_reasoning.csv", infer_schema_length=0)
    sct_enc = set(sct_t["encounterkey"].to_list()) | set(sct_r["encounterkey"].to_list())
    res["sct_test"] = {"rows": sct_t.height, "columns": sct_t.columns,
                       "differential_filled": {c: sc(int((sct_t[c].fill_null("").str.len_chars() > 0).sum()))
                                               for c in sct_t.columns if c.startswith("differential_")}}
    res["sct_reasoning"] = {
        "rows": sct_r.height, "encounters": sct_r["encounterkey"].n_unique(),
        "dxupdate_counts": {str(k): sc(v) for k, v in Counter(sct_r["dxupdate"].fill_null("NA").to_list()).most_common()},
        "dxtrajectory_filled": sc(int((sct_r["dxtrajectory"].fill_null("").str.len_chars() > 0).sum())),
        "dxtrajectory_distinct_values": sct_r["dxtrajectory"].n_unique(),
        "evidence_steps_per_differential_median": float(
            sct_r.group_by(["encounterkey", "differential"]).len()["len"].median() or 0),
    }
    enc = er["encounterkey"]
    has_dc = er["Discharge_Summary_Text"].fill_null("").str.len_chars() > 0
    non_sct = ~enc.is_in(list(sct_enc))
    with_icd = enc.is_in(list(enc_icd))
    res["non_sct_encounters"] = sc(int(non_sct.sum()))
    res["non_sct_ed_note_and_final_icd"] = sc(int((non_sct & has_ed & with_icd).sum()))
    res["non_sct_ed_note_and_discharge"] = sc(int((non_sct & has_ed & has_dc).sum()))
    res["non_sct_ed_note_mdm_and_final_icd"] = sc(int((non_sct & has_ed & with_icd & ed.str.contains(r"(?i)medical decision making|\bMDM\b")).sum()))
    res["primaryeddiagnosisname_filled"] = sc(int((er["primaryeddiagnosisname"].fill_null("").str.len_chars() > 0).sum()))
    return res


# ---------------- MIMIC radiology ----------------
SUSP = re.compile(r"(?i)\br/o\b|rule out|ruling out|\beval(?:uat(?:e|ion))? (?:for|of)\b|assess for|concern for|\bc/f\b|suspect|question of|\?\s*[A-Za-z]")
DIS = {
    "PE": r"\bPE\b|pulmonary embol",
    "pneumonia": r"(?i)pneumonia|\bPNA\b",
    "ACS_MI": r"\bMI\b|\bACS\b|(?i:myocardial infarct)|\bN?STEMI\b",
    "HF_edema": r"\bCHF\b|(?i:heart failure|pulmonary edema)",
    "renal_AKI_obstruction": r"\bAKI\b|(?i:acute kidney|renal failure|hydroneph)",
    "DVT": r"\bDVT\b|(?i:deep vein)",
    "stroke_bleed": r"\bCVA\b|\bICH\b|(?i:stroke|hemorrhage)",
    "malignancy_mass": r"(?i)malignan|\bmass\b|tumou?r|cancer|metasta",
}
DIS_RE = {k: re.compile(v) for k, v in DIS.items()}
IND = re.compile(r"(?is)INDICATION:\s*(.{0,600}?)(?:\n\s*\n|TECHNIQUE:|COMPARISON:|FINDINGS:|EXAMINATION:|$)")


def audit_radiology(ids: set[int]) -> dict:
    log("MIMIC radiology 배치 읽기")
    c = Counter()
    dis_any = Counter()
    dis_susp = Counter()
    rd = pl.read_csv_batched(M / "mimic-iv-note_2.2/note/radiology.csv.gz",
                             columns=["subject_id", "hadm_id", "charttime", "storetime", "text"],
                             schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64}, batch_size=50000)
    seen_subj: set[int] = set()
    while True:
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            b = b.select(["subject_id", "hadm_id", "charttime", "storetime", "text"])  # 이름으로 선택(열 순서 함정 방지)
            c["all_reports"] += b.height
            b = b.filter(pl.col("subject_id").is_in(list(ids)))
            c["dev2_reports"] += b.height
            c["dev2_with_hadm"] += int(b["hadm_id"].is_not_null().sum())
            c["dev2_charttime_null"] += int(b["charttime"].is_null().sum())
            seen_subj.update(b["subject_id"].unique().to_list())
            for t in b["text"].fill_null("").to_list():
                m = IND.search(t)
                if not m:
                    continue
                ind = m.group(1)
                c["dev2_indication"] += 1
                s = bool(SUSP.search(ind))
                c["dev2_indication_suspicion"] += s
                hit = False
                for k, r in DIS_RE.items():
                    if r.search(ind):
                        dis_any[k] += 1
                        hit = True
                        if s:
                            dis_susp[k] += 1
                c["dev2_indication_any_target_disease"] += hit
        log(f"  radiology {c['all_reports']:,} 처리")
    return {"counts": {k: sc(v) for k, v in c.items()}, "dev2_patients_with_report": sc(len(seen_subj)),
            "indication_disease_mention": {k: sc(v) for k, v in dis_any.most_common()},
            "indication_disease_with_suspicion_phrase": {k: sc(v) for k, v in dis_susp.most_common()},
            "patterns": {"suspicion": SUSP.pattern, "disease": DIS}}


# ---------------- MIMIC poe ----------------
def audit_poe(ids: set[int]) -> dict:
    log("MIMIC poe 집계")
    lf = (pl.scan_csv(M / "mimiciv_3.1/hosp/poe.csv.gz",
                      schema_overrides={"subject_id": pl.Int64, "hadm_id": pl.Int64}, infer_schema_length=10000)
          .select(["subject_id", "hadm_id", "ordertime", "order_type", "order_subtype"])
          .filter(pl.col("subject_id").is_in(list(ids))))
    g = lf.group_by("order_type").agg(pl.len().alias("n"), pl.col("ordertime").is_null().sum().alias("ordertime_null"),
                                      pl.col("hadm_id").is_null().sum().alias("hadm_null")).collect(engine="streaming")
    rad_sub = (lf.filter(pl.col("order_type") == "Radiology").group_by("order_subtype").len()
               .sort("len", descending=True).head(15).collect(engine="streaming"))
    log("MIMIC poe_detail 집계")
    det = (pl.scan_csv(M / "mimiciv_3.1/hosp/poe_detail.csv.gz", schema_overrides={"subject_id": pl.Int64}, infer_schema_length=10000)
           .select(["subject_id", "field_name"]).filter(pl.col("subject_id").is_in(list(ids)))
           .group_by("field_name").len().sort("len", descending=True).collect(engine="streaming"))
    return {"order_type": {r["order_type"]: {"n": sc(r["n"]), "ordertime_null": sc(r["ordertime_null"]), "hadm_null": sc(r["hadm_null"])}
                           for r in g.sort("n", descending=True).iter_rows(named=True)},
            "radiology_order_subtype_top15": {str(r["order_subtype"]): sc(r["len"]) for r in rad_sub.iter_rows(named=True)},
            "poe_detail_field_names": {str(r["field_name"]): sc(r["len"]) for r in det.iter_rows(named=True)}}


# ---------------- MIMIC discharge ----------------
RETRO = re.compile(r"(?i)initially (?:thought|felt|concerned|suspected|treated|presumed)|initial concern for|was (?:initially )?thought to be|presumed|differential (?:diagnosis )?(?:included|includes|was)")


def audit_discharge(ids: set[int]) -> dict:
    log("MIMIC discharge 배치 읽기")
    c = Counter()
    rd = pl.read_csv_batched(M / "mimic-iv-note_2.2/note/discharge.csv.gz", columns=["subject_id", "charttime", "text"],
                             schema_overrides={"subject_id": pl.Int64}, batch_size=20000)
    while True:
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            b = b.select(["subject_id", "charttime", "text"]).filter(pl.col("subject_id").is_in(list(ids)))
            c["dev2_notes"] += b.height
            t = b["text"].fill_null("")
            c["dev2_retro_phrase"] += int(t.str.contains(RETRO.pattern).sum())
        log(f"  discharge dev2 {c['dev2_notes']:,}")
    return {"counts": {k: sc(v) for k, v in c.items()}, "pattern": RETRO.pattern,
            "note": "작성 시점(퇴원) ≠ 판단 시점 — 참고 집계만, 정답 사용 금지"}


def main():
    ids = dev2_ids()
    log(f"DEV2 환자 {len(ids):,}")
    out = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "dev2_patients": len(ids),
           "scope": "집계만 · MIMIC 은 DEV2(BASE-12C DEV − TEST2) 환자만 · 10 미만 '<10'"}
    for name, fn in [("er_reason", audit_er), ("mimic_radiology", lambda: audit_radiology(ids)),
                     ("mimic_poe", lambda: audit_poe(ids)), ("mimic_discharge", lambda: audit_discharge(ids))]:
        try:
            out[name] = fn() if name == "er_reason" else fn()
        except Exception as e:  # 한 원천 실패가 전체를 막지 않게 — 실패는 그대로 기록
            out[name] = {"ERROR": f"{type(e).__name__}: {e}"}
            log(f"ERROR {name}: {e}")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(OUT)
        log(f"저장 {name}")
    out["elapsed_s"] = round(time.time() - T0, 1)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    errs = [k for k, v in out.items() if isinstance(v, dict) and "ERROR" in v]
    log(f"완료 errors={errs}")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
