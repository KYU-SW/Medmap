"""보유 실제 자료 활용 가능 범위 집계(건수·존재 여부만, safe_run 경유). 출력 outputs/real/inventory.json
공식 설명이 아닌 '로컬 파일에 실제로 있는 열'과 그 채움 건수만 센다."""
import gzip
import json
import re
from pathlib import Path

import polars as pl
import pyarrow as pa
import pyarrow.csv as pc
import pyarrow.compute as C

A = Path(__file__).resolve().parents[2]
D = Path(__import__("os").path.expanduser("~/medmap_ext_data"))
out = {}


def nn(df, c):
    return int(df[c].is_not_null().sum() - (df[c].cast(pl.Utf8) == "").sum()) if c in df.columns else None


def cnt_re(series, rx):
    return int(series.cast(pl.Utf8).str.contains(rx).fill_null(False).sum())


# eICU
dg = pl.read_csv(D / "eicu_crd_2.0/diagnosis.csv.gz", infer_schema_length=0)
out["eicu"] = {"diagnosis_rows": dg.height, "diagnosis_stays": dg["patientunitstayid"].n_unique(), "diagnosisoffset_filled": nn(dg, "diagnosisoffset"),
               "dx_t2d": cnt_re(dg["diagnosisstring"], r"(?i)diabetes mellitus\|type II"), "dx_pe": cnt_re(dg["diagnosisstring"], r"(?i)pulmonary embolism"),
               "dx_iron_def": cnt_re(dg["diagnosisstring"], r"(?i)iron deficiency"), "activeupondischarge_filled": nn(dg, "activeupondischarge")}
rd = pc.open_csv(pa.input_stream(str(D / "eicu_crd_2.0/lab.csv.gz"), compression="gzip"), read_options=pc.ReadOptions(block_size=1 << 26),
                 convert_options=pc.ConvertOptions(include_columns=["labname", "labresultoffset", "labresultrevisedoffset"],
                                                    column_types={"labname": pa.string(), "labresultoffset": pa.float64(), "labresultrevisedoffset": pa.float64()}))
lab = {"rows": 0, "revised_filled": 0, "hba1c": 0, "glucose": 0, "ferritin": 0, "ddimer": 0}
for b in rd:
    lab["rows"] += b.num_rows
    lab["revised_filled"] += int(C.sum(C.is_valid(b.column("labresultrevisedoffset"))).as_py() or 0)
    nm = C.utf8_lower(b.column("labname"))
    for k, rx in (("hba1c", "a1c"), ("glucose", "glucose"), ("ferritin", "ferritin"), ("ddimer", "d-dimer|d dimer")):
        lab[k] += int(C.sum(C.match_substring_regex(nm, rx)).as_py() or 0)
out["eicu"]["lab"] = lab
# MC-MED (개발 분할만 세지 않고 전체 건수 — 시험 분할 내용은 보지 않음, 행 수만)
v = pl.read_csv(D / "mc-med/visits.csv", columns=["CSN", "Dx_name", "Dispo_time", "Arrival_time", "Triage_SBP"], infer_schema_length=0)
out["mcmed"] = {"visits": v.height, "dx_name_filled": nn(v, "Dx_name"), "dispo_time_filled": nn(v, "Dispo_time"),
                "dx_pe": cnt_re(v["Dx_name"], r"(?i)pulmonary embol"), "dx_diabetes": cnt_re(v["Dx_name"], r"(?i)diabet"), "dx_iron_def": cnt_re(v["Dx_name"], r"(?i)iron deficiency"),
                "triage_sbp_filled": nn(v, "Triage_SBP")}
lb = pl.read_csv(D / "mc-med/labs.csv", columns=["Order_time", "Result_time", "Component_name", "Component_units", "Component_nml_high"], infer_schema_length=0)
out["mcmed"]["labs"] = {"rows": lb.height, "order_time_filled": nn(lb, "Order_time"), "result_time_filled": nn(lb, "Result_time"), "units_filled": nn(lb, "Component_units"),
                        "ref_high_filled": nn(lb, "Component_nml_high"), "ddimer": cnt_re(lb["Component_name"], r"(?i)d-?dimer"), "hba1c": cnt_re(lb["Component_name"], r"(?i)a1c"),
                        "ferritin": cnt_re(lb["Component_name"], r"(?i)ferritin"), "glucose": cnt_re(lb["Component_name"], r"(?i)glucose")}
rads = pl.read_csv(D / "mc-med/rads.csv", columns=["Order_time", "Result_time", "Study"], infer_schema_length=0)
out["mcmed"]["rads"] = {"rows": rads.height, "result_time_filled": nn(rads, "Result_time"), "cta_chest": cnt_re(rads["Study"], r"(?i)(cta|angio).*(chest|pulm)|(chest|pulm).*(cta|angio)")}
out["mcmed"]["splits"] = {f: sum(1 for _ in open(D / f"mc-med/split_chrono_{f}.csv")) - 1 for f in ("train", "val", "test")}
# ER-REASON
er = pl.read_csv(D / "er-reason-1.1.0/er_reason.csv", columns=["encounterkey", "ED_Provider_Notes_Text", "HP_Note_Text", "Rule_Out", "Decision_Factors", "ArrivalYearKey"], infer_schema_length=0)
sr = pl.read_csv(D / "er-reason-1.1.0/sct_reasoning.csv", infer_schema_length=0)
st = pl.read_csv(D / "er-reason-1.1.0/sct_test.csv", infer_schema_length=0)
out["er_reason"] = {"encounters": er.height, "ed_provider_note_filled": nn(er, "ED_Provider_Notes_Text"), "hp_note_filled": nn(er, "HP_Note_Text"),
                    "rule_out_filled": nn(er, "Rule_Out"), "decision_factors_filled": nn(er, "Decision_Factors"), "arrival_year_only": True,
                    "sct_reasoning_rows": sr.height, "sct_reasoning_encounters": sr["encounterkey"].n_unique(), "sct_evidence_filled": nn(sr, "evidence"),
                    "sct_test_rows": st.height, "sct_test_pairs_filled": int(sum(nn(st, f"evidence_{i}") or 0 for i in range(1, 6)))}
# DiagBench MIMIC-IV
db = json.load(open(D / "diagbench_raw/DiagBench_MIMICIV.json"))
out["diagbench_mimiciv"] = {"cases": len(db), "with_timeline": sum(1 for x in db.values() if x.get("stepwise_diagnostic_reasoning_timeline_list")), "has_timestamps": False}
# MIMIC-IV 진단 코드(입원 단위 — 시각 없음)
di = pl.read_csv(D / "mimic4/mimiciv_3.1/hosp/diagnoses_icd.csv.gz", columns=["subject_id", "icd_code", "icd_version"], infer_schema_length=0)
out["mimic4"] = {"diagnoses_rows": di.height, "t2d_icd10_E11": cnt_re(di["icd_code"], r"^E11"), "pe_icd10_I26": cnt_re(di["icd_code"], r"^I26"),
                 "ida_icd10_D50": cnt_re(di["icd_code"], r"^D50"), "diagnosis_time": "입원 단위(시각 없음)"}
(A / "outputs/real/inventory.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("ok")
