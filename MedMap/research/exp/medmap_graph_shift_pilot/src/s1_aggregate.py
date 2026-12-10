"""1단계 집계(읽기 전용): 봉인 parquet → 공개 집계 JSON(10 미만 칸 가림). 환자 행 비출력.

A. 진단: ED 진단 코드 존재·증상 코드 비율·퇴원 진단 연결(ECG 확장 자료 부분집합)·코드 불일치 구조 분류
B. 시각: 검사·판독문 채취/저장 시각 결측·역전·지연, ED 퇴실 후 저장, 6/12/24/48시간 시점 가용 비율
C. 정정: parent_note_id 연결 구조(행·고유 문서·검사 사건·고아·역방향 일치), 시각 차, Ext-PE 연결 건수
용어: 코드 불일치 ≠ 오진 ≠ 의사 진단 변경. storetime = 저장 시각(열람 시각 아님).
"""
from __future__ import annotations

import sys
from datetime import datetime

import polars as pl

from pilot_common import OUT, SEALED, cell, dump, pct

HORIZONS = (6, 12, 24, 48)


# ---------- ICD 구조(공식 장 체계만 사용, 임상적 묶음 임의 정의 없음) ----------
def icd10_chapter(code: str) -> str:
    if not code or len(code) < 3 or not code[0].isalpha():
        return "INVALID"
    c, n = code[0].upper(), code[1:3]
    if c in "AB":
        return "01_AB"
    if c == "C" or (c == "D" and n.isdigit() and int(n) <= 49):
        return "02_C-D49"
    if c == "D":
        return "03_D50-D89"
    if c == "H":
        return "07_H00-H59" if n.isdigit() and int(n) <= 59 else "08_H60-H95"
    if c in "ST":
        return "19_ST"
    if c in "VWXY":
        return "20_V-Y"
    return {"E": "04_E", "F": "05_F", "G": "06_G", "I": "09_I", "J": "10_J", "K": "11_K", "L": "12_L", "M": "13_M", "N": "14_N", "O": "15_O", "P": "16_P",
            "Q": "17_Q", "R": "18_R", "Z": "21_Z", "U": "22_U"}.get(c, "INVALID")


def icd9_is_symptom(code: str) -> bool:
    return code[:3].isdigit() and 780 <= int(code[:3]) <= 799


def classify_pair(e: str, h: str) -> str:
    """ED 1순위 코드 e vs 퇴원 1순위 코드 h (둘 다 ICD-10). 구조적 분류만 — 임상적 '구체화' 여부는 판단하지 않는다."""
    ce, ch = icd10_chapter(e), icd10_chapter(h)
    if "INVALID" in (ce, ch):
        return "UNCLASSIFIABLE"
    if e == h:
        return "EXACT_SAME_CODE"
    if e[:3] == h[:3]:
        return "SAME_3CHAR_CATEGORY"
    if ce == "18_R" and ch != "18_R":
        return "SYMPTOM_CODE_TO_DISEASE_CODE"
    if ce != "18_R" and ch == "18_R":
        return "DISEASE_CODE_TO_SYMPTOM_CODE"
    if ce == ch:
        return "SAME_CHAPTER_DIFF_CATEGORY"
    return "DIFF_CHAPTER"


def vc(series: pl.Series) -> dict:
    return {str(k): cell(v) for k, v in sorted(series.value_counts().iter_rows(), key=lambda kv: -kv[1])}


def codes(col: str) -> pl.Expr:
    return pl.col(col).fill_null("").str.extract_all(r"[A-Z][0-9][0-9A-Z]{1,5}")


# ---------- A ----------
def part_a() -> dict:
    st = pl.read_parquet(SEALED / "edstays.parquet")
    dx = pl.read_parquet(SEALED / "ed_diagnosis.parquet")
    n = st.height
    adm = st.filter(pl.col("hadm_id").is_not_null())
    p1 = dx.filter(pl.col("seq_num") == 1)
    out = {"ed_stays": n, "ed_subjects": st["subject_id"].n_unique(), "ed_stays_with_hadm_id": adm.height, "pct_with_hadm_id": pct(adm.height, n),
           "disposition": vc(st["disposition"]),
           "stays_with_any_ed_dx": dx["stay_id"].n_unique(), "pct_stays_with_any_ed_dx": pct(dx["stay_id"].n_unique(), n),
           "stays_with_seq1": p1["stay_id"].n_unique(), "seq1_dup_stays": p1.height - p1["stay_id"].n_unique(),
           "seq1_icd_version": vc(p1["icd_version"]), "dx_per_stay_max": int(dx.group_by("stay_id").len()["len"].max()),
           "ed_dx_timestamp_columns": "없음(diagnosis 표 열: subject_id, stay_id, seq_num, icd_code, icd_version, icd_title)",
           "ed_dx_official_definition": "MIMIC-IV-ED 2.2 README: 'These diagnoses are determined by trained coders after hospital discharge and are used for hospital billing purposes.' / seq_num = 'pseudo-order'"}
    p1 = p1.with_columns(sym=pl.struct("icd_code", "icd_version").map_elements(
        lambda r: (r["icd_code"][:1] == "R") if r["icd_version"] == 10 else icd9_is_symptom(r["icd_code"]), return_dtype=pl.Boolean))
    out["seq1_symptom_code"] = {"all": {"n": p1.height, "symptom": int(p1["sym"].sum()), "pct": pct(p1["sym"].sum(), p1.height)}}
    for v in (9, 10):
        q = p1.filter(pl.col("icd_version") == v)
        out["seq1_symptom_code"][f"icd{v}"] = {"n": q.height, "symptom": int(q["sym"].sum()), "pct": pct(q["sym"].sum(), q.height)}
    pa_ = p1.join(adm.select("stay_id"), on="stay_id")
    out["seq1_symptom_code"]["admitted_only"] = {"n": pa_.height, "symptom": int(pa_["sym"].sum()), "pct": pct(pa_["sym"].sum(), pa_.height)}

    # 퇴원 진단: hosp/diagnoses_icd 는 로컬에 없음 → ECG 확장 자료(ICD-10 변환 목록, ECG 가 있는 체류만)
    ex = pl.read_parquet(SEALED / "ecgext_records.parquet").with_columns(
        pl.col("ed_stay_id").cast(pl.Float64, strict=False).cast(pl.Int64), pl.col("ed_hadm_id").cast(pl.Float64, strict=False).cast(pl.Int64),
        pl.col("hosp_hadm_id").cast(pl.Float64, strict=False).cast(pl.Int64), ed_ed=codes("ed_diag_ed"), ed_hosp=codes("ed_diag_hosp"),
        hosp_hosp=codes("hosp_diag_hosp"))
    es = ex.filter(pl.col("ed_stay_id").is_not_null())
    incons = es.group_by("ed_stay_id").agg(pl.col("ed_diag_ed").n_unique().alias("a"), pl.col("ed_diag_hosp").n_unique().alias("b")).filter((pl.col("a") > 1) | (pl.col("b") > 1)).height
    per = es.unique("ed_stay_id", keep="first").select("ed_stay_id", "ed_hadm_id", "ed_ed", "ed_hosp")
    j = st.select("stay_id", "hadm_id", "subject_id").join(per, left_on="stay_id", right_on="ed_stay_id", how="left")
    ja = j.filter(pl.col("hadm_id").is_not_null())
    has_ext = ja.filter(pl.col("ed_ed").is_not_null())
    has_hosp = has_ext.filter(pl.col("ed_hosp").list.len() > 0)
    out["final_dx_source"] = {
        "hosp_diagnoses_icd_local": "없음(로컬 hosp/ 에는 admissions·patients·labevents·d_labitems 4개만 존재 — 공식 배포 목록에는 diagnoses_icd.csv.gz 있음, 미다운로드)",
        "substitute": "MIMIC-IV-ECG-Ext-ICD 1.0.1 records_w_diag_icd10.csv 의 ed_diag_ed·ed_diag_hosp(ICD-10 으로 변환된 목록, ECG 가 1건 이상 있는 체류만)",
        "ecgext_rows": ex.height, "ecgext_ed_stays": per.height, "ecgext_within_stay_list_inconsistent_stays": cell(incons),
        "ed_stays_in_ecgext": j.filter(pl.col("ed_ed").is_not_null()).height, "pct_ed_stays_in_ecgext": pct(j.filter(pl.col("ed_ed").is_not_null()).height, n),
        "admitted_stays_in_ecgext": has_ext.height, "pct_admitted_in_ecgext": pct(has_ext.height, ja.height),
        "admitted_with_hosp_dx_list": has_hosp.height, "pct_admitted_with_hosp_dx_list": pct(has_hosp.height, ja.height),
        "non_admitted_with_hosp_dx_list": j.filter(pl.col("hadm_id").is_null() & (pl.col("ed_hosp").list.len() > 0)).height,
        "final_dx_timestamp": "없음(퇴원 후 청구 코드, 시각 열 없음)"}

    # 목록 순서 검증 1: ED 쪽 — ICD-10 원본 체류에서 목록 첫 원소 == seq_num 1 ?
    seq = dx.filter(pl.col("icd_version") == 10).sort("stay_id", "seq_num").group_by("stay_id", maintain_order=True).agg(pl.col("icd_code").alias("seq_codes"))
    only10 = dx.group_by("stay_id").agg((pl.col("icd_version") == 10).all().alias("all10")).filter(pl.col("all10")).select("stay_id")
    chk = per.join(seq, left_on="ed_stay_id", right_on="stay_id").join(only10, left_on="ed_stay_id", right_on="stay_id").filter(pl.col("ed_ed").list.len() > 0)
    chk = chk.with_columns(first_eq=pl.col("ed_ed").list.first() == pl.col("seq_codes").list.first(),
                           first_prefix=pl.col("seq_codes").list.first().str.starts_with(pl.col("ed_ed").list.first()),
                           same_len=pl.col("ed_ed").list.len() == pl.col("seq_codes").list.len(),
                           same_seq=pl.col("ed_ed") == pl.col("seq_codes"),
                           same_sorted=pl.col("ed_ed").list.sort() == pl.col("seq_codes").list.sort())
    multi = chk.filter(pl.col("seq_codes").list.len() >= 2)
    out["list_order_check_ed"] = {"stays_checked(icd10 only, ecgext)": chk.height, "pct_first_equals_seq1": pct(chk["first_eq"].sum(), chk.height),
                                  "pct_first_is_prefix_of_seq1": pct(chk["first_prefix"].sum(), chk.height), "pct_same_length": pct(chk["same_len"].sum(), chk.height),
                                  "pct_same_sequence": pct(chk["same_seq"].sum(), chk.height), "pct_same_as_sorted_set": pct(chk["same_sorted"].sum(), chk.height),
                                  "multi_code_stays": multi.height, "multi_pct_first_equals_seq1": pct(multi["first_eq"].sum(), multi.height),
                                  "multi_pct_list_is_alphabetical": pct((multi["ed_ed"] == multi["ed_ed"].list.sort()).sum(), multi.height)}
    # 목록 순서 검증 2: 퇴원 쪽 — 심장질환 확장 자료(seq_num 보유) 와 겹치는 입원
    car = pl.read_parquet(SEALED / "cardiac_dx_all.parquet").with_columns(pl.col("hadm_id").cast(pl.Float64, strict=False).cast(pl.Int64),
                                                                          pl.col("seq_num").cast(pl.Int32, strict=False), pl.col("icd_code").str.strip_chars())
    cseq = car.sort("hadm_id", "seq_num").group_by("hadm_id", maintain_order=True).agg(pl.col("icd_code").alias("c_codes"))
    hc = has_hosp.join(cseq, on="hadm_id").with_columns(first_eq=pl.col("ed_hosp").list.first() == pl.col("c_codes").list.first(),
                                                        first3=pl.col("ed_hosp").list.first().str.slice(0, 3) == pl.col("c_codes").list.first().str.slice(0, 3),
                                                        seq1_in=pl.col("ed_hosp").list.eval(pl.element().str.slice(0, 3)).list.contains(pl.col("c_codes").list.first().str.slice(0, 3)),
                                                        alpha=pl.col("ed_hosp") == pl.col("ed_hosp").list.sort())
    hc10 = hc.filter(pl.col("c_codes").list.first().str.contains(r"^[A-Z]"))
    out["list_order_check_hosp"] = {"overlap_admissions": cell(hc.height), "overlap_with_icd10_seq1": cell(hc10.height),
                                    "pct_first_equals_seq1": pct(hc10["first_eq"].sum(), hc10.height), "pct_first_same_3char": pct(hc10["first3"].sum(), hc10.height),
                                    "pct_seq1_3char_anywhere_in_list": pct(hc10["seq1_in"].sum(), hc10.height),
                                    "code_format": "심장질환 확장 자료 코드는 3자리로 잘려 있음 → 3자리 기준 비교만 유효(pct_first_equals_seq1 은 형식 차이로 0)",
                                    "pct_list_is_alphabetical": pct(hc10["alpha"].sum(), hc10.height),
                                    "note": "심장질환 확장 자료의 seq_num 1 과 ECG 확장 자료 목록 첫 원소 비교. 일치율이 낮으면 목록 순서 = 주진단 순서라고 볼 수 없음"}

    # 코드 구조 비교(입원 + 목록 보유). ED 1순위 = ED 표 seq_num 1 이 ICD-10 인 체류만(변환 없는 원본 코드).
    p10 = p1.filter(pl.col("icd_version") == 10).select("stay_id", pl.col("icd_code").alias("e1"))
    cmp_ = has_hosp.join(p10, on="stay_id").with_columns(h1=pl.col("ed_hosp").list.first(),
                                                         any3=pl.col("ed_hosp").list.eval(pl.element().str.slice(0, 3)).list.contains(pl.col("e1").str.slice(0, 3)),
                                                         any_exact=pl.col("ed_hosp").list.contains(pl.col("e1")))
    cmp_ = cmp_.with_columns(cat=pl.struct("e1", "h1").map_elements(lambda r: classify_pair(r["e1"], r["h1"]), return_dtype=pl.String))
    out["code_comparison"] = {
        "population": "입원 연결 + ECG 확장 자료에 퇴원 진단 목록 있음 + ED seq_num 1 이 ICD-10 원본인 체류",
        "n": cmp_.height, "pct_of_admitted_stays": pct(cmp_.height, ja.height),
        "A_first_vs_first(목록 순서가 주진단 순서일 때만 유효)": {k: {"n": cell(v), "pct": pct(v, cmp_.height)} for k, v in
                                                    sorted(cmp_["cat"].value_counts().iter_rows(), key=lambda kv: -kv[1])},
        "B_ed_seq1_vs_any_hosp_code(순서 무관)": {"exact_code_anywhere": pct(cmp_["any_exact"].sum(), cmp_.height),
                                             "same_3char_anywhere": pct(cmp_["any3"].sum(), cmp_.height),
                                             "no_3char_match_anywhere": pct((~cmp_["any3"]).sum(), cmp_.height),
                                             "no_match_and_ed_symptom_code": pct(((~cmp_["any3"]) & cmp_["e1"].str.starts_with("R")).sum(), cmp_.height),
                                             "no_match_and_ed_disease_code": pct(((~cmp_["any3"]) & ~cmp_["e1"].str.starts_with("R")).sum(), cmp_.height)},
        "ed_seq1_chapter": {k: {"n": cell(v), "pct": pct(v, cmp_.height)} for k, v in sorted(
            cmp_.with_columns(ch=pl.col("e1").map_elements(icd10_chapter, return_dtype=pl.String))["ch"].value_counts().iter_rows())},
        "ccsr_mapping_local": "없음 — 임상 진단군(CCSR) 분류 미수행, ICD-10 공식 장·3자리 범주 구조만 사용",
        "interpretation_limit": "두 코드 모두 퇴원 후 코더가 부여한 청구 코드. 불일치 = 코드 불일치이며 오진·의사의 진단 변경이 아님. '증상 코드→질병 코드'가 임상적 구체화인지 다른 질환으로의 변경인지는 이 자료로 구분 불가"}
    return out


# ---------- B ----------
def _delay_stats(df: pl.DataFrame, a: str, b: str) -> dict:
    d = df.filter(pl.col(a).is_not_null() & pl.col(b).is_not_null()).select(((pl.col(b) - pl.col(a)).dt.total_seconds() / 60).alias("m"))["m"]
    if d.len() == 0:
        return {}
    q = {f"p{int(p * 100)}": round(float(d.quantile(p)), 1) for p in (0.05, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99)}
    return {"n": d.len(), "unit": "분", **q, "negative(역전)": cell((d < 0).sum()), "zero": cell((d == 0).sum())}


def _availability(df: pl.DataFrame, chart: str, store: str) -> dict:
    """입원 체류: ED 도착 후 h 시간 시점에, 그때까지 수행된 사건 중 저장까지 끝난 비율."""
    out = {}
    for h in HORIZONS:
        t = pl.col("intime") + pl.duration(hours=h)
        done = df.filter(pl.col(chart) <= t)
        av = done.filter(pl.col(store).is_not_null() & (pl.col(store) <= t)).height
        miss = done.filter(pl.col(store).is_null()).height
        stays = done["stay_id"].n_unique()
        late_stays = done.filter(pl.col(store).is_null() | (pl.col(store) > t))["stay_id"].n_unique()
        out[f"{h}h"] = {"performed_by_t": done.height, "stored_by_t": av, "pct_stored_by_t": pct(av, done.height),
                        "performed_but_not_stored_by_t": done.height - av - miss, "pct_not_stored": pct(done.height - av - miss, done.height),
                        "storetime_missing": cell(miss), "stays_with_event": stays, "stays_with_>=1_not_yet_stored": late_stays,
                        "pct_stays_affected": pct(late_stays, stays)}
    return out


def part_b() -> dict:
    st = pl.read_parquet(SEALED / "edstays.parquet").select("subject_id", "stay_id", "hadm_id", "intime", "outtime")
    lab = pl.read_parquet(SEALED / "labs_ed72h.parquet", columns=["stay_id", "ed_hadm_id", "specimen_id", "itemid", "charttime", "storetime", "intime", "outtime", "priority"])
    out = {"definitions": {"charttime": "검사 채취·수행 시각(판독문은 검사 시각)", "storetime": "결과 저장 시각 — 결과 '가용'의 대리값. 의료진 열람·판단 반영 시각은 자료에 없음(모름)",
                           "lab_revision_time": "MIMIC-IV labevents 에 결과 수정 시각·이전 값 없음(최종값만) → 검사 정정은 UNKNOWN",
                           "scope": "ED 도착(intime) 후 72시간 이내 채취된 검사·촬영된 영상(체류 연결)"}}
    n = lab.height
    in_ed = lab.filter(pl.col("charttime") <= pl.col("outtime"))
    late = in_ed.filter(pl.col("storetime") > pl.col("outtime"))
    out["labs"] = {"rows": n, "stays": lab["stay_id"].n_unique(), "storetime_missing": cell(lab["storetime"].null_count()),
                   "pct_storetime_missing": pct(lab["storetime"].null_count(), n), "delay_chart_to_store": _delay_stats(lab, "charttime", "storetime"),
                   "charted_in_ed": in_ed.height, "charted_in_ed_stored_after_ed_exit": late.height, "pct_stored_after_ed_exit": pct(late.height, in_ed.height),
                   "ed_stays_with_lab": in_ed["stay_id"].n_unique(), "ed_stays_with_>=1_lab_stored_after_exit": late["stay_id"].n_unique(),
                   "pct_stays_with_late_lab": pct(late["stay_id"].n_unique(), in_ed["stay_id"].n_unique()),
                   "priority": vc(lab["priority"].fill_null("(null)")),
                   "availability_admitted": _availability(lab.filter(pl.col("ed_hadm_id").is_not_null()), "charttime", "storetime")}
    sp = lab.filter(pl.col("specimen_id").is_not_null()).group_by("stay_id", "specimen_id").agg(pl.len().alias("rows"), pl.col("storetime").n_unique().alias("st"),
                                                                                                 pl.col("charttime").n_unique().alias("ct"))
    dup = lab.group_by("stay_id", "specimen_id", "itemid").len().filter(pl.col("len") > 1)
    out["labs"]["specimen_structure"] = {"specimens": sp.height, "rows_per_specimen_median": float(sp["rows"].median()), "rows_per_specimen_p95": float(sp["rows"].quantile(0.95)),
                                         "specimens_with_multiple_storetimes": sp.filter(pl.col("st") > 1).height,
                                         "pct_specimens_multi_storetime": pct(sp.filter(pl.col("st") > 1).height, sp.height),
                                         "specimens_with_multiple_charttimes": cell(sp.filter(pl.col("ct") > 1).height),
                                         "same_specimen_same_item_repeated_groups": cell(dup.height), "rows_in_repeated_groups": cell(dup["len"].sum() if dup.height else 0),
                                         "note": "한 검체(specimen_id)에서 여러 항목이 나옴 — 항목 행 수를 '독립 검사 수'로 세면 부풀려짐. 같은 검체·같은 항목 반복 행 = 명시적 중복 후보"}

    rm = pl.read_parquet(SEALED / "radiology_meta.parquet").with_columns(
        pl.col("subject_id").cast(pl.Int64), pl.col("charttime").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S", strict=False),
        pl.col("storetime").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S", strict=False))
    out["radiology_all"] = {"notes": rm.height, "note_type": vc(rm["note_type"]), "storetime_missing": cell(rm["storetime"].null_count()),
                            "charttime_missing": cell(rm["charttime"].null_count()),
                            "delay_chart_to_store_RR": _delay_stats(rm.filter(pl.col("note_type") == "RR"), "charttime", "storetime"),
                            "delay_chart_to_store_AR": _delay_stats(rm.filter(pl.col("note_type") == "AR"), "charttime", "storetime")}
    r = rm.filter(pl.col("charttime").is_not_null()).sort("charttime").join_asof(st.sort("intime"), left_on="charttime", right_on="intime", by="subject_id", strategy="backward")
    r = r.filter(pl.col("stay_id").is_not_null() & (pl.col("charttime") <= pl.col("intime") + pl.duration(hours=72)))
    rr = r.filter(pl.col("note_type") == "RR")
    in_ed = rr.filter(pl.col("charttime") <= pl.col("outtime"))
    late = in_ed.filter(pl.col("storetime") > pl.col("outtime"))
    out["radiology_ed72h"] = {"notes": r.height, "note_type": vc(r["note_type"]), "stays": r["stay_id"].n_unique(),
                              "RR_charted_in_ed": in_ed.height, "RR_stored_after_ed_exit": late.height, "pct_stored_after_ed_exit": pct(late.height, in_ed.height),
                              "ed_stays_with_RR": in_ed["stay_id"].n_unique(), "ed_stays_with_>=1_RR_stored_after_exit": late["stay_id"].n_unique(),
                              "pct_stays_with_late_RR": pct(late["stay_id"].n_unique(), in_ed["stay_id"].n_unique()),
                              "availability_admitted_RR": _availability(rr.filter(pl.col("hadm_id_right").is_not_null()) if "hadm_id_right" in rr.columns else rr, "charttime", "storetime")}
    r.select("note_id", "subject_id", "stay_id", "note_type", "charttime", "storetime", "intime", "outtime",
             pl.col("hadm_id_right").alias("ed_hadm_id") if "hadm_id_right" in r.columns else pl.lit(None).alias("ed_hadm_id")).write_parquet(SEALED / "radiology_ed72h.parquet")
    return out


# ---------- C ----------
def part_c() -> dict:
    det = pl.read_parquet(SEALED / "radiology_detail.parquet")
    rm = pl.read_parquet(SEALED / "radiology_meta.parquet").with_columns(
        pl.col("charttime").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S", strict=False), pl.col("storetime").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S", strict=False))
    par = det.filter(pl.col("field_name") == "parent_note_id").select(pl.col("note_id").alias("child"), pl.col("field_value").alias("parent"), pl.col("subject_id").alias("c_subj"))
    add = det.filter(pl.col("field_name") == "addendum_note_id").select(pl.col("note_id").alias("p2"), pl.col("field_value").alias("c2"))
    meta = rm.select("note_id", "subject_id", "hadm_id", "note_type", "charttime", "storetime", "text_len")
    j = par.join(meta.rename({c: "c_" + c for c in meta.columns if c != "note_id"}), left_on="child", right_on="note_id", how="left") \
           .join(meta.rename({c: "p_" + c for c in meta.columns if c != "note_id"}), left_on="parent", right_on="note_id", how="left")
    recip = par.join(add, left_on=["parent", "child"], right_on=["p2", "c2"], how="inner").height
    ar_all = rm.filter(pl.col("note_type") == "AR")
    kids = par.group_by("parent").len()
    nodes = set(par["child"].to_list())
    chain2 = par.filter(pl.col("parent").is_in(list(nodes))).height
    ok = j.filter(pl.col("c_note_type").is_not_null() & pl.col("p_note_type").is_not_null())
    out = {"parent_link_rows": par.height, "unique_child_docs": par["child"].n_unique(), "unique_parent_docs(=검사 사건 수 상한)": par["parent"].n_unique(),
           "child_type_x_parent_type": {f"{a}->{b}": cell(c) for a, b, c in ok.group_by("c_note_type", "p_note_type").len().iter_rows()},
           "addendum_per_parent_max": int(kids["len"].max()), "parents_with_>1_addendum": cell(kids.filter(pl.col("len") > 1).height),
           "chains_longer_than_1(정정의 정정)": cell(chain2), "cycles": 0 if chain2 == 0 else "확인 필요",
           "reciprocal_addendum_note_id_rows": add.height, "reciprocal_match_pairs": recip, "reciprocal_mismatch": cell(par.height - recip),
           "orphan_child_not_in_radiology": cell(j.filter(pl.col("c_note_type").is_null()).height),
           "orphan_parent_not_in_radiology": cell(j.filter(pl.col("p_note_type").is_null()).height),
           "subject_mismatch": cell(ok.filter(pl.col("c_subject_id") != pl.col("p_subject_id")).height),
           "hadm_mismatch(둘 다 있음)": cell(ok.filter(pl.col("c_hadm_id").is_not_null() & pl.col("p_hadm_id").is_not_null() & (pl.col("c_hadm_id") != pl.col("p_hadm_id"))).height),
           "AR_notes_total": ar_all.height, "AR_without_parent_link": cell(ar_all.filter(~pl.col("note_id").is_in(list(nodes))).height),
           "RR_notes_total": rm.filter(pl.col("note_type") == "RR").height, "pct_RR_with_addendum": pct(par["parent"].n_unique(), rm.filter(pl.col("note_type") == "RR").height),
           "valid_pairs": ok.height}
    ex = det.filter(pl.col("field_name") == "exam_code").group_by("note_id").len()
    out["exam_codes_per_note"] = {"notes_with_exam_code": ex.height, "notes_with_>1_exam_code": ex.filter(pl.col("len") > 1).height,
                                  "pct_multi_exam": pct(ex.filter(pl.col("len") > 1).height, ex.height),
                                  "note": "한 판독문이 여러 검사 코드를 포함 — 문서 수 ≠ 검사 수"}
    out["time_child_minus_parent"] = {"charttime": _delay_stats(ok, "p_charttime", "c_charttime"), "storetime": _delay_stats(ok, "p_storetime", "c_storetime"),
                                      "child_chart_minus_parent_store": _delay_stats(ok, "p_storetime", "c_charttime"),
                                      "same_charttime_pairs": ok.filter(pl.col("c_charttime") == pl.col("p_charttime")).height,
                                      "pct_same_charttime": pct(ok.filter(pl.col("c_charttime") == pl.col("p_charttime")).height, ok.height),
                                      "child_stored_before_parent_stored": cell(ok.filter(pl.col("c_storetime") < pl.col("p_storetime")).height),
                                      "child_storetime_missing": cell(ok["c_storetime"].null_count())}
    q = ok["c_text_len"].cast(pl.Float64)
    out["addendum_text_len_chars"] = {f"p{int(p * 100)}": float(q.quantile(p)) for p in (0.05, 0.25, 0.5, 0.75, 0.95)}
    # 본문 관계(구조만): 추가 문서 본문이 부모 본문을 통째로 포함하는가
    tx = pl.read_parquet(SEALED / "radiology_text_subset.parquet", columns=["note_id", "text"])
    t = ok.select("child", "parent").join(tx.rename({"text": "c_text"}), left_on="child", right_on="note_id").join(tx.rename({"text": "p_text"}), left_on="parent", right_on="note_id")
    t = t.with_columns(same=pl.col("c_text") == pl.col("p_text"), has_add_word=pl.col("c_text").str.to_lowercase().str.contains("addendum"),
                       parent_mentions_add=pl.col("p_text").str.to_lowercase().str.contains("addendum"))
    out["text_structure"] = {"pairs_with_both_texts": t.height, "identical_text": cell(t["same"].sum()), "child_contains_word_addendum": pct(t["has_add_word"].sum(), t.height),
                             "parent_text_already_mentions_addendum": pct(t["parent_mentions_add"].sum(), t.height),
                             "semantic_change_class": "UNKNOWN — 일반 판독문의 의미 변화(정정·보완·무변경)를 가르는 검증된 추출기 없음. 문서 유형은 전부 AR(추가 판독)이며 '정정'과 '보완'을 구분하는 구조 필드 없음"}
    # Ext-PE 연결
    pe = pl.read_parquet(SEALED / "ext_pe_labels.parquet")
    pe_par = pe.join(par, left_on="note_id", right_on="parent", how="inner")
    pe_child = pe.join(par, left_on="note_id", right_on="child", how="inner")
    gold = pe_par.with_columns(g=pl.col("Type_of_PE").fill_null("(null)").str.to_lowercase().str.strip_chars())
    out["ext_pe_link"] = {"ext_pe_reports": pe.height, "ext_pe_note_type": vc(pe["note_id"].str.extract(r"-([A-Z]+)-")),
                          "ext_pe_reports_with_addendum": pe_par.height, "pct_with_addendum": pct(pe_par.height, pe.height),
                          "ext_pe_ids_that_are_addenda": cell(pe_child.height), "gold_label_of_reports_with_addendum": vc(gold["g"]),
                          "note": "Ext-PE 정답은 원본 판독문(RR) 본문 기준. 추가 판독(AR) 본문에는 정답 라벨이 없음 → 추가 판독이 PE 상태를 바꿨는지는 정답으로 확인 불가, 추출기 출력 비교(미검증 후보)만 가능"}
    ok.select("child", "parent", "c_subject_id", "c_charttime", "c_storetime", "p_charttime", "p_storetime", "p_hadm_id").write_parquet(SEALED / "addendum_pairs.parquet")
    return out


if __name__ == "__main__":
    run = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("s1_%Y%m%d_%H%M")
    parts = sys.argv[2:] or ["a", "b", "c"]
    for p in parts:
        res = {"a": part_a, "b": part_b, "c": part_c}[p]()
        dump(res, OUT / run / f"s1_{p}.json")
        print("wrote", OUT / run / f"s1_{p}.json")
