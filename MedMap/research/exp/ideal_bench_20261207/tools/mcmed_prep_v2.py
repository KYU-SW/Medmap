"""[v2, 82회차 결함 수정: 판정 불가 결과를 정상으로 두지 않음 · 수치·단위·참고범위 보존 · 전체 진단 코드 정답 추가] MC-MED 실제 관측 숨김 벤치 — 자료 준비(제한 자료: safe_run 으로만 실행, 사례 파일은 local_protected).

입력 정확성 등급 B(구조화 필드 직접 변환): visits(나이·성별·트리아지 활력·중증도·주호소 CC·ED 진단 ICD10) + labs(검사 결과 값·정상 범위·결과 시각).
- 정답(평가 전용) = ED 진단 Dx_ICD10 첫 코드의 앞 3자리(상위 30 군, 학습 분할 빈도). 응급실 퇴실 시 진단 = 초기 의료진 판단 아님.
- 초기 입력(T0 = 트리아지) = 나이 구간·성별·트리아지 활력 범주·중증도·CC(상위 60, 나머지 OTHER). 미래 정보(검사·영상·처분) 없음.
- 질문 후보 = 상위 40 검사 항목 중 그 방문에서 실제로 결과가 있는 것(실제 응답 존재). 응답 = 결과 시각 기준 첫 결과의 L/N/H
  (값·정상 범위가 숫자면 비교, 아니면 Component_abnormal 표시 유무 → A/N). 결과 없는 검사는 '미확인'(음성 아님) — 후보에서 제외.
- 실제 결과 순서(Result_time 순위)는 Track C 비교군(의료진 실제 확인 순서)용으로 보관.
분할: 공식 split_chrono_train → STATS(환자 해시 70%, 확률표) · LTRAIN(30%, 학습 모델) / split_chrono_val → DEV_R·EVAL_R(환자 해시 50:50). split_chrono_test 봉인(읽지 않음).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import polars as pl

D = Path(__import__("os").path.expanduser("~/medmap_ext_data/mc-med"))
HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected" / "mcmed"
OUT = HERE / "outputs" / "mcmed"
NDX, NLAB, NCC = 30, 40, 60


def h(x, salt):
    return int(hashlib.sha256(f"{salt}|{x}".encode()).hexdigest()[:8], 16)


def main():
    LP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {}
    ids = {}
    for f in ("train", "val"):
        s = pl.read_csv(D / f"split_chrono_{f}.csv", has_header=False, infer_schema_length=0)
        ids[f] = set(s[:, 0].to_list())
    v = pl.read_csv(D / "visits.csv", infer_schema_length=0,
                    columns=["MRN", "CSN", "Age", "Gender", "Triage_Temp", "Triage_HR", "Triage_RR", "Triage_SpO2", "Triage_SBP", "Triage_acuity", "CC",
                             "Dx_ICD10", "Arrival_time"])
    rep["visits"] = v.height
    # 분할 식별자가 MRN 인지 CSN 인지 확인(집계만)
    mrn, csn = set(v["MRN"].to_list()), set(v["CSN"].to_list())
    rep["split_id_overlap"] = {f: {"MRN": len(ids[f] & mrn), "CSN": len(ids[f] & csn), "n": len(ids[f])} for f in ids}
    key = "MRN" if rep["split_id_overlap"]["train"]["MRN"] >= rep["split_id_overlap"]["train"]["CSN"] else "CSN"
    rep["split_key"] = key
    v = v.with_columns(pl.when(pl.col(key).is_in(list(ids["train"]))).then(pl.lit("train"))
                       .when(pl.col(key).is_in(list(ids["val"]))).then(pl.lit("val")).otherwise(pl.lit("other")).alias("split0"))
    v = v.filter(pl.col("split0") != "other")
    v = v.with_columns(pl.col("Dx_ICD10").str.split(",").list.first().str.strip_chars().str.slice(0, 3).alias("dx3"),
                       pl.col("Dx_ICD10").str.split(",").list.eval(pl.element().str.strip_chars().str.slice(0, 3)).list.unique().list.sort().list.join("|").alias("dx3_all"))
    v = v.filter(pl.col("dx3").is_not_null() & (pl.col("dx3").str.len_chars() == 3))
    tr = v.filter(pl.col("split0") == "train")
    topdx = tr.group_by("dx3").len().sort(["len", "dx3"], descending=[True, False]).head(NDX)["dx3"].to_list()
    topcc = tr.with_columns(pl.col("CC").str.to_lowercase().str.strip_chars()).group_by("CC").len().sort(["len", "CC"], descending=[True, False]).head(NCC)["CC"].to_list()
    rep["dx_share_top30_train"] = float(tr.filter(pl.col("dx3").is_in(topdx)).height / tr.height)
    v = v.filter(pl.col("dx3").is_in(topdx))

    def num(c):
        return pl.col(c).cast(pl.Float64, strict=False)
    v = v.with_columns([
        pl.when(num("Age") < 30).then(pl.lit("a<30")).when(num("Age") < 50).then(pl.lit("a30")).when(num("Age") < 70).then(pl.lit("a50")).when(num("Age").is_not_null()).then(pl.lit("a70")).otherwise(pl.lit("a?")).alias("f_age"),
        pl.col("Gender").fill_null("?").alias("f_sex"),
        pl.when(num("Triage_HR") > 100).then(pl.lit("hr_hi")).when(num("Triage_HR").is_not_null()).then(pl.lit("hr_n")).otherwise(pl.lit("hr?")).alias("f_hr"),
        pl.when(num("Triage_RR") > 20).then(pl.lit("rr_hi")).when(num("Triage_RR").is_not_null()).then(pl.lit("rr_n")).otherwise(pl.lit("rr?")).alias("f_rr"),
        pl.when(num("Triage_SpO2") < 94).then(pl.lit("o2_lo")).when(num("Triage_SpO2").is_not_null()).then(pl.lit("o2_n")).otherwise(pl.lit("o2?")).alias("f_o2"),
        pl.when(num("Triage_Temp") >= 100.4).then(pl.lit("t_hi")).when(num("Triage_Temp").is_not_null()).then(pl.lit("t_n")).otherwise(pl.lit("t?")).alias("f_temp"),
        pl.when(num("Triage_SBP") < 90).then(pl.lit("bp_lo")).when(num("Triage_SBP") > 160).then(pl.lit("bp_hi")).when(num("Triage_SBP").is_not_null()).then(pl.lit("bp_n")).otherwise(pl.lit("bp?")).alias("f_sbp"),
        pl.col("Triage_acuity").fill_null("?").alias("f_acu"),
        pl.col("CC").str.to_lowercase().str.strip_chars().alias("_cc"),
    ])
    v = v.with_columns(pl.when(pl.col("_cc").is_in(topcc)).then(pl.col("_cc")).otherwise(pl.lit("OTHER")).alias("f_cc"))
    # 환자 단위 하위 분할
    # 환자(MRN) 단위: 공식 분할은 방문(CSN) 단위 → 학습 쪽(train)에 나온 환자의 val 방문은 제외(환자 독립성)
    train_mrn = set(v.filter(pl.col("split0") == "train")["MRN"].to_list())
    n_before = v.filter(pl.col("split0") == "val").height
    v = v.filter(~((pl.col("split0") == "val") & pl.col("MRN").is_in(list(train_mrn))))
    rep["val_visits_removed_patient_in_train"] = n_before - v.filter(pl.col("split0") == "val").height
    v = v.with_columns(pl.col("MRN").map_elements(lambda x: h(x, "MCMED_SUB") % 100, return_dtype=pl.Int64).alias("_hb"))
    v = v.with_columns(pl.when(pl.col("split0") == "train").then(pl.when(pl.col("_hb") < 70).then(pl.lit("STATS")).otherwise(pl.lit("LTRAIN")))
                       .otherwise(pl.when(pl.col("_hb") < 50).then(pl.lit("DEV_R")).otherwise(pl.lit("EVAL_R"))).alias("split"))
    keep_csn = set(v["CSN"].to_list())
    # 검사
    lb = pl.read_csv(D / "labs.csv", infer_schema_length=0,
                     columns=["CSN", "Result_time", "Component_name", "Component_value", "Component_abnormal", "Component_nml_low", "Component_nml_high"])
    rep["lab_rows"] = lb.height
    lb = lb.filter(pl.col("CSN").is_in(list(keep_csn)) & pl.col("Result_time").is_not_null() & pl.col("Component_name").is_not_null())
    csn_split = v.select(["CSN", "split"])
    lbt = lb.join(csn_split, on="CSN").filter(pl.col("split") == "STATS")
    toplab = lbt.select(["CSN", "Component_name"]).unique().group_by("Component_name").len().sort(["len", "Component_name"], descending=[True, False]).head(NLAB)["Component_name"].to_list()
    lb = lb.filter(pl.col("Component_name").is_in(toplab))
    lb = lb.with_columns(pl.col("Result_time").str.to_datetime(strict=False, time_zone="UTC").alias("_rt"))
    rep["lab_result_time_unparsed"] = int(lb["_rt"].null_count())
    lb = lb.filter(pl.col("_rt").is_not_null()).sort(["CSN", "Component_name", "_rt"])
    first = lb.group_by(["CSN", "Component_name"], maintain_order=True).first()
    val, lo, hi = (pl.col(c).cast(pl.Float64, strict=False) for c in ("Component_value", "Component_nml_low", "Component_nml_high"))
    first = first.with_columns(
        pl.when(val.is_not_null() & lo.is_not_null() & (val < lo)).then(pl.lit("L"))
        .when(val.is_not_null() & hi.is_not_null() & (val > hi)).then(pl.lit("H"))
        .when(val.is_not_null() & (lo.is_not_null() | hi.is_not_null())).then(pl.lit("N"))
        .when(pl.col("Component_abnormal").is_not_null() & (pl.col("Component_abnormal").str.strip_chars() != "")).then(pl.lit("A"))
        .when(val.is_not_null()).then(pl.lit("NOREF"))      # 수치는 있으나 참고범위 없음 — 정상 여부 미확인
        .otherwise(pl.lit("UNK")).alias("ans"))             # 수치·참고범위·이상 표시 모두 없음 — 정상 여부 미확인(v1 은 여기서 N)
    # 방문 내 실제 결과 순서(동시 결과는 같은 순위, 항목 이름순으로 고정)
    first = first.sort(["CSN", "_rt", "Component_name"]).with_columns(pl.col("_rt").rank("dense").over("CSN").alias("rorder"))
    rep["multi_dx_share"] = float(v.filter(pl.col("dx3_all").str.contains("|", literal=True)).height / max(1, v.height))
    rep["answer_dist"] = {r["ans"]: r["len"] for r in first.group_by("ans").len().to_dicts()}
    first.select(["CSN", "Component_name", "ans", "rorder", "Component_value", "Component_nml_low", "Component_nml_high"]).write_parquet(LP / "lab_answers_v2.parquet")
    v.with_columns(pl.col("MRN").map_elements(lambda x: h(x, "MCMED_PID"), return_dtype=pl.Int64).alias("pid")).select(["CSN", "pid", "split", "dx3", "dx3_all", "f_age", "f_sex", "f_hr", "f_rr", "f_o2", "f_temp", "f_sbp", "f_acu", "f_cc"]).write_parquet(LP / "cases_v2.parquet")
    nl = first.group_by("CSN").len()
    vv = v.join(nl, on="CSN", how="left").with_columns(pl.col("len").fill_null(0))
    rep["cases_by_split"] = {r["split"]: r["len"] for r in vv.group_by("split").len().to_dicts()}
    rep["cases_ge4labs_by_split"] = {r["split"]: r["len"] for r in vv.filter(pl.col("len") >= 4).group_by("split").len().to_dicts()}
    rep["n_dx"], rep["n_lab"], rep["n_cc"] = len(topdx), len(toplab), len(topcc)
    (OUT / "prep_report_v2.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    (LP / "vocab_v2.json").write_text(json.dumps({"dx": topdx, "lab": toplab, "cc": topcc}, ensure_ascii=False))


if __name__ == "__main__":
    main()
