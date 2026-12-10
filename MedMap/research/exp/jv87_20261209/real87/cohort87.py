"""87회차 실제 자료 평가 — 코호트(MIMIC-IV-ED 2.2 + hosp 3.1). 허용 환자(b19_guard.mimic4_allowed: DEV2·EXTPE_DEV·DEMO)만. 봉인 환자 행은 읽은 뒤 즉시 버림.
의사 판단 = 응급실 진단(ed/diagnosis seq_num=1) · 최종 정답 = 같은 입원의 퇴원 진단(hosp diagnoses_icd, 전체 순위).
환자 단위 결과 → local_protected/cohort87.parquet(세션 비열람). 화면 출력 = 집계 숫자만."""
import json, sys
from pathlib import Path
import polars as pl
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H.parent / "base19_eval/tools"))
import b19_guard as G

ED = Path.home() / "medmap_ext_data/mimic4/mimic-iv-ed-2.2/ed"
HOSP = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp"
DZ = {  # (ICD10 접두, ICD9 접두) — 접두 일치
    "MM:PE": (("I26",), ("4151",)),
    "MM:HEART_FAILURE": (("I50", "I110", "I130", "I132"), ("428", "40201", "40211", "40291", "40401", "40403", "40411", "40413", "40491", "40493")),
    "MM:PNEUMONIA": (("J12", "J13", "J14", "J15", "J16", "J17", "J18"), ("480", "481", "482", "483", "484", "485", "486")),
    "MM:MYOCARDIAL_INFARCTION": (("I21", "I22"), ("410",)),
    "MM:COPD_EXACERBATION": (("J441", "J440"), ("49121", "49122")),
}


def label_wo_nbi(s):
    """b19_guard.mimic4_label 과 같은 순서에서 SEALED_NBI 단계만 뺀 라벨(NBI 가 다른 봉인보다 먼저 반환돼 겹침이 가려지는 문제 — UNSEAL 정정 참조)."""
    s = int(s)
    if s in G._extpe():
        return "EXTPE_DEV" if G._h("EXTPE|", s) in "0123" else "SEALED_EXTPE_TEST"
    if s in G._demo():
        return "DEMO"
    rows = G._b12c_rows().get(s)
    if (rows and "TEST" in rows) or G._h("RENAL07|", s) in "cdef":
        return "TEST"
    if s in G._test2() or (rows is None and G._h("B12E-TEST2|", s) in "01234567"):
        return "TEST2"
    return "DEV2"


def allowed87(s):
    """허용 = 기존 허용(DEV2·EXTPE_DEV·DEMO) + SEALED_NBI 중 NBI 를 뺀 라벨이 허용인 환자(사용자 결정 = NBI 봉인만 해제, docs/UNSEAL_NBI_87.md).
    SEALED_EXTPE_TEST·TEST·TEST2 는 NBI 와 겹쳐도 제외."""
    return G.mimic4_allowed(int(s)) or (G.mimic4_label(int(s)) == "SEALED_NBI" and label_wo_nbi(s) in ("DEV2", "EXTPE_DEV", "DEMO"))


DZ_SENS = {  # 민감도 정의(심사 지적): 급성 심부전만 · 폐렴 확장(흡인성·인플루엔자 폐렴) · MI 410.x2(후속 에피소드) 제외 · PE·COPD 같음
    "MM:PE": (("I26",), ("4151",)),
    "MM:HEART_FAILURE": (("I5021", "I5023", "I5031", "I5033", "I5041", "I5043", "I509", "I501", "I110", "I130", "I132"), ("42821", "42823", "42831", "42833", "42841", "42843", "4280", "4281", "4289", "40201", "40211", "40291", "40401", "40403", "40411", "40413", "40491", "40493")),
    "MM:PNEUMONIA": (("J12", "J13", "J14", "J15", "J16", "J17", "J18", "J690", "J100", "J110"), ("480", "481", "482", "483", "484", "485", "486", "5070", "4870")),
    "MM:MYOCARDIAL_INFARCTION": (("I21", "I22"), tuple(f"410{a}{b}" for a in "0123456789" for b in "01")),
    "MM:COPD_EXACERBATION": (("J441", "J440"), ("49121", "49122")),
}


def dz_of_sens(code, ver):
    code = str(code).replace(".", "").upper()
    for d, (p10, p9) in DZ_SENS.items():
        if (str(ver) == "10" and code.startswith(p10)) or (str(ver) == "9" and code.startswith(p9)):
            return d
    return None


def dz_of(code, ver):
    code = str(code).replace(".", "").upper()
    for d, (p10, p9) in DZ.items():
        if (str(ver) == "10" and code.startswith(p10)) or (str(ver) == "9" and code.startswith(p9)):
            return d
    return None


def main():
    st = pl.read_csv(ED / "edstays.csv.gz", infer_schema_length=0)
    st = st.filter(pl.col("subject_id").map_elements(allowed87, return_dtype=pl.Boolean))
    dx = pl.read_csv(ED / "diagnosis.csv.gz", infer_schema_length=0, columns=["stay_id", "seq_num", "icd_code", "icd_version"])
    dx = dx.join(st.select("stay_id"), on="stay_id")
    dx = dx.with_columns(pl.struct(["icd_code", "icd_version"]).map_elements(lambda r: dz_of(r["icd_code"], r["icd_version"]), return_dtype=pl.Utf8).alias("dz"))
    first = dx.filter(pl.col("seq_num") == "1").select("stay_id", pl.col("dz").alias("ed_dz"))
    any_ed = dx.filter(pl.col("dz").is_not_null()).group_by("stay_id").agg(pl.col("dz").unique().alias("ed_dz_all"))
    c = st.join(first, on="stay_id", how="left").join(any_ed, on="stay_id", how="left").filter(pl.col("ed_dz").is_not_null())
    hd = pl.read_csv(HOSP / "diagnoses_icd.csv.gz", infer_schema_length=0, columns=["hadm_id", "icd_code", "icd_version"])
    hd = hd.join(c.select("hadm_id").drop_nulls(), on="hadm_id")
    hd = hd.with_columns(pl.struct(["icd_code", "icd_version"]).map_elements(lambda r: dz_of(r["icd_code"], r["icd_version"]), return_dtype=pl.Utf8).alias("dz"))
    hd = hd.with_columns(pl.struct(["icd_code", "icd_version"]).map_elements(lambda r: dz_of_sens(r["icd_code"], r["icd_version"]), return_dtype=pl.Utf8).alias("dz_s"))
    fin = hd.filter(pl.col("dz").is_not_null()).group_by("hadm_id").agg(pl.col("dz").unique().alias("final_dz"))
    fin_s = hd.filter(pl.col("dz_s").is_not_null()).group_by("hadm_id").agg(pl.col("dz_s").unique().alias("final_dz_sens"))
    ndx = hd.group_by("hadm_id").agg(pl.len().alias("n_dx_rows"))   # 퇴원 진단 행 수 — 0(행 없음) = 정답 없음
    c = c.join(fin, on="hadm_id", how="left").join(fin_s, on="hadm_id", how="left").join(ndx, on="hadm_id", how="left")
    c = c.with_columns(pl.col("subject_id").map_elements(lambda s: G.mimic4_label(int(s)), return_dtype=pl.Utf8).alias("split_label"),
                       pl.col("subject_id").map_elements(label_wo_nbi, return_dtype=pl.Utf8).alias("label_wo_nbi"),
                       (pl.col("subject_id").cast(pl.Int64).hash(seed=87) % 3 == 0).alias("eval87"))   # 환자 단위: 1/3 평가, 2/3 개발(polars 해시 — 값 parquet 에 고정)
    out = H / "local_protected/cohort87.parquet"
    prev = H / "local_protected/cohort87_v1_with_sealed_overlap.parquet"
    if out.exists() and not prev.exists():
        out.rename(prev)   # v1(봉인 겹침 포함) 보존
    if prev.exists():   # 분할 배정은 v1 값 유지(개발 분할 결과를 이미 봤으므로 배정을 바꾸지 않음)
        old = pl.read_parquet(prev, columns=["stay_id", "eval87"]).rename({"eval87": "eval87_v1"})
        c = c.join(old, on="stay_id", how="left")
        assert c.filter(pl.col("eval87_v1").is_not_null() & (pl.col("eval87_v1") != pl.col("eval87"))).height == 0, "분할 배정 불일치"
        c = c.drop("eval87_v1")
    c.write_parquet(out)
    rows = []
    for d in DZ:
        x = c.filter(pl.col("ed_dz") == d)
        adm = x.filter(pl.col("hadm_id").is_not_null())
        conf = adm.filter(pl.col("final_dz").list.contains(d).fill_null(False))
        rows.append({"ed_dx": d, "stays": x.height, "patients": x["subject_id"].n_unique(), "admitted": adm.height,
                     "discharge_same": conf.height, "discharge_not_same": adm.height - conf.height,
                     "eval87_stays": x.filter(pl.col("eval87")).height})
    rep = {"allowed_stays": st.height, "cohort_stays": c.height, "by_ed_dx": rows}
    (H / "outputs/real87").mkdir(parents=True, exist_ok=True)
    (H / "outputs/real87/cohort87_counts.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
