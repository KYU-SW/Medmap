"""87회차: 응급실 체류 → 판단 엔진 입력(case). 보유 자료 전체 사용(docs/PREREG_REAL87.md 고정 규칙).
판단 = 응급실 진단(seq 1) · 단계 WORKING · 판단 시각 = 응급실 퇴실(outtime). 관측은 판단 시각까지 '이용 가능'했던 것만(available_at ≤ outtime), 그 뒤는 버림.
입력 구성(mode):
  FULL    : 첫 평가(활력·주호소) + 응급실 활력 추이(극값) + 검사 전체(관심 항목) + 심전도 기계 판독 + 흉부 영상 판독 범주 + 과거력(이전 입원 진단) + 최근 수술
  LIMITED : 85회차와 같은 수준 — D-dimer·NT-proBNP·크레아티닌·백혈구 + CTPA 결과만
환자 원문(주호소·판독문)은 이 스크립트와 extract_*.py 만 읽는다. 반환 case 는 코드·값·시각만(원문 없음 — 주호소는 해석된 코드만)."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H)); sys.path.insert(0, str(H / "tools/real"))
os.environ.setdefault("MEDMAP_SPEECH_NLU", "0")   # 주호소는 영어 — 한국어 증상 모듈 보충 안 함
import realcases as RC  # noqa: E402
from speech import lexicon87 as L, parse87 as SP  # noqa: E402

ED = Path.home() / "medmap_ext_data/mimic4/mimic-iv-ed-2.2/ed"
HOSP = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp"
LP = H / "local_protected"
DZ_EN = {"MM:PE": "pulmonary embolism", "MM:HEART_FAILURE": "heart failure", "MM:PNEUMONIA": "pneumonia", "MM:MYOCARDIAL_INFARCTION": "acute myocardial infarction",
         "MM:COPD_EXACERBATION": "copd exacerbation"}
LAB_MAP = {  # MIMIC 추출 이름 → (엔진 b09_test, 비고)
    "TROPONIN_T": ("TROPONIN_T_HS", "ASSAY_CONVENTIONAL_TNT(검사실 참고 상한으로만 해석 — UDMI4 99 백분위 상한 기준)"),
    "TROPONIN_I": ("TROPONIN_I_HS", "ASSAY_UNSPECIFIED_TNI(검사실 참고 상한으로만 해석)"),
    "NTPROBNP": ("NTPROBNP", None), "DDIMER": ("DDIMER", None), "CRP": ("CRP", None), "WBC": ("WBC", None), "CREATININE": ("CREATININE", None),
    "GLUCOSE": ("GLUCOSE", None), "HEMOGLOBIN": ("HEMOGLOBIN", None), "HBA1C": ("HBA1C", None), "FERRITIN": ("FERRITIN", None), "LACTATE": ("LACTATE", None),
    "PCO2": ("PCO2", None), "PO2": ("PO2", None), "CK": ("CK", None), "LDH": ("LDH", None)}
CC_EXCLUDE = {"MM:HX_VTE", "MM:HX_COPD_DIAGNOSED", "MM:HX_RECURRENT_LRTI", "MM:CKD", "MM:HEART_FAILURE_SIGNS", "MM:HF_SYMPTOMS_SIGNS_DOCUMENTED",
              "MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED", "MM:INFECTION_OR_INFLAMMATION_DOCUMENTED", "MM:HYPERGLYCEMIC_CRISIS", "MM:SEPTIC_SHOCK_VASOPRESSORS"}
LIMITED_LABS = {"DDIMER", "NTPROBNP", "CREATININE", "WBC"}
UNIT_FIX = {"ng/ml": "ng/mL", "pg/ml": "pg/mL", "mg/l": "mg/L", "mg/dl": "mg/dL", "k/ul": "10*3/uL", "g/dl": "g/dL", "mmol/l": "mmol/L", "%": "%",
            "ng/ml feu": "ng/mL FEU", "ng/ml ddu": "ng/mL DDU", "iu/l": "IU/L", "mm hg": "mmHg", "ug/l": "ug/L"}
HX = {  # 이전 입원 진단 → 관찰 코드 (ICD10 접두, ICD9 접두, 기간 제한 일수 또는 None)
    "MM:HX_VTE": (("I26", "I801", "I802", "I803", "I824", "Z8671"), ("4151", "4534", "V1251"), None),
    "MM:HX_COPD_DIAGNOSED": (("J43", "J44"), ("491", "492", "496"), None),
    "MM:CKD": (("N18",), ("585",), None),
    "MM:OBESITY": (("E66",), ("2780",), None),
    "FIND:ACTIVE_MALIGNANCY": (tuple(f"C{i:02d}" for i in range(0, 97)), tuple(str(i) for i in range(140, 209)), 180),
    "MM:HX_LOWER_LIMB_FRACTURE": (("S72", "S82", "S92"), ("820", "821", "822", "823", "824", "825", "826", "827"), 90),
    "MM:IMMUNOCOMPROMISED": (("D80", "D81", "D82", "D83", "D84", "B20", "Z94", "D70"), ("279", "042", "V42", "2880"), None),
}
HX_DISEASE = {"MM:HEART_FAILURE": (("I50",), ("428",)), "MM:T2D": (("E11",), ("250",))}


def _t(x):
    return datetime.fromisoformat(str(x).replace("T", " ")) if x else None


def _iso(d):
    return d.isoformat() if isinstance(d, datetime) else RC.iso(d)


class Store:
    """코호트 단위 자료(한 번만 읽고 체류별로 자름)."""

    def __init__(self):
        self.co = pl.read_parquet(LP / "cohort87.parquet")
        subj = self.co["subject_id"].unique().to_list()
        self.tri = {r["stay_id"]: r for r in pl.read_csv(ED / "triage.csv.gz", infer_schema_length=0).filter(pl.col("subject_id").is_in(subj)).iter_rows(named=True)}
        vs = pl.read_csv(ED / "vitalsign.csv.gz", infer_schema_length=0).filter(pl.col("subject_id").is_in(subj))
        self.vs = {k: g for k, g in vs.group_by("stay_id", maintain_order=True)}
        labs = pl.read_parquet(LP / "labs87.parquet").with_columns(pl.col("subject_id").cast(pl.Utf8))
        self.labs = {k[0]: g for k, g in labs.group_by("subject_id")}
        ecg = pl.read_parquet(LP / "ecg87.parquet")
        self.ecg = {k[0]: g for k, g in ecg.group_by("subject_id")}
        rad = pl.read_parquet(LP / "rad87.parquet").with_columns(pl.col("subject_id").cast(pl.Utf8))
        self.rad = {k[0]: g for k, g in rad.group_by("subject_id")}
        adm = pl.read_csv(HOSP / "admissions.csv.gz", infer_schema_length=0, columns=["subject_id", "hadm_id", "admittime", "dischtime"]).filter(pl.col("subject_id").is_in(subj))
        dx = pl.read_csv(HOSP / "diagnoses_icd.csv.gz", infer_schema_length=0).filter(pl.col("subject_id").is_in(subj))
        pr = pl.read_csv(HOSP / "procedures_icd.csv.gz", infer_schema_length=0).filter(pl.col("subject_id").is_in(subj))
        self.adm = {k[0]: g for k, g in adm.group_by("subject_id")}
        self.dx = {k[0]: g for k, g in dx.group_by("subject_id")}
        self.pr = {k[0]: g for k, g in pr.group_by("subject_id")}
        from vcore import kbx  # noqa: F401  (B19 사전 로드)
        self.labmeta = {}
        ext = pl.read_csv(Path.home() / "medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv", columns=["note_id", "Type_of_PE"], infer_schema_length=0)
        self.extpe = {r["note_id"]: (r["Type_of_PE"] or "").strip().lower() for r in ext.iter_rows(named=True)}


def ctpa_category(rule, ext):
    """CTPA 범주: Ext-PE 사람 라벨이 있으면 우선(Acute → 분절 이상, 규칙이 단독 아분절이면 아분절 · Subsegmental → 단독 아분절 · Equivocal → 비진단 ·
    Chronic → 급성 근거 아님(None) · Negative → 규칙이 NORMAL 일 때만 정상(Negative 는 판독 제한 포함 — 86회차 확인), 아니면 비진단). 라벨 없으면 규칙 결과."""
    if ext:
        if ext == "acute":
            return ("ISOLATED_SUBSEGMENTAL_DEFECT" if rule == "ISOLATED_SUBSEGMENTAL_DEFECT" else "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"), "EXTPE_LABEL"
        if ext == "subsegmental":
            return "ISOLATED_SUBSEGMENTAL_DEFECT", "EXTPE_LABEL"
        if ext == "equivocal":
            return "NON_DIAGNOSTIC", "EXTPE_LABEL"
        if ext == "chronic":
            return None, "EXTPE_LABEL_CHRONIC"
        if ext == "negative":
            return ("NORMAL" if rule == "NORMAL" else "NON_DIAGNOSTIC"), "EXTPE_LABEL+RULE"
    return rule, "RULE"


def _f2c(f):
    try:
        v = float(f)
    except (TypeError, ValueError):
        return None
    return round((v - 32) * 5 / 9, 1) if v > 50 else v


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def vital_obs(oid, name, vital, value, at, unit, value2=None):
    o = {"oid": oid, "obs_type": "lab" if vital in ("HR", "RR") else "vital", "name": name, "vital": vital, "value": value, "unit": unit,
         "observed_at": _iso(at), "available_at": _iso(at), "subject": "PATIENT", "origin": "REAL_RECORD", "source": {"record_id": oid}}
    if vital in ("HR", "RR"):
        o["b09_test"] = vital
    if value2 is not None:
        o["value2"] = value2
    return o


def build(S: Store, row: dict, mode: str = "FULL") -> tuple[dict, dict]:
    sid, subj = row["stay_id"], row["subject_id"]
    tin, tout = _t(row["intime"]), _t(row["outtime"])
    at = _iso(tout)
    obs, info = [], {"n": {}, "flags": []}

    def add(o, kind):
        obs.append(o)
        info["n"][kind] = info["n"].get(kind, 0) + 1

    full = mode == "FULL"
    # 1) 첫 평가(triage) — 활력·주호소(해석된 코드만)
    tr = S.tri.get(sid)
    if full and tr:
        for k, vit, unit in (("heartrate", "HR", "/min"), ("resprate", "RR", "/min"), ("o2sat", "SPO2", "%")):
            v = _num(tr.get(k))
            lo, hi = L.VITALS[vit]["range"]
            if v is not None and lo <= v <= hi:
                add(vital_obs(f"TRI:{vit}", vit, vit, v, tin, unit), "triage_vital")
        tc = _f2c(tr.get("temperature"))
        if tc is not None and 30 <= tc <= 43:
            add(vital_obs("TRI:TEMP", "TEMP", "TEMP", tc, tin, "Cel"), "triage_vital")
        sbp, dbp = _num(tr.get("sbp")), _num(tr.get("dbp"))
        if sbp is not None and 30 <= sbp <= 260:
            add(vital_obs("TRI:BP", "BP", "BP", sbp, tin, "mmHg", dbp), "triage_vital")
        cc = tr.get("chiefcomplaint")
        if cc:
            p = SP.parse(str(cc), at=_iso(tin))
            for o in p["observations"]:
                if (o.get("obs_type") in ("symptom_finding",) and (o.get("b09_code") or o.get("finding_code")) and o.get("temporality") != "PAST"
                        and (o.get("b09_code") or "") not in CC_EXCLUDE):   # 87회차 심사: 주호소의 진단명·병력(CHF·COPD·PE 등)은 입력하지 않음(판단 순환)
                    o = {k: v for k, v in o.items() if k != "source"}
                    o.update(oid=f"CC:{o.get('b09_code') or o.get('finding_code')}", observed_at=_iso(tin), available_at=_iso(tin), origin="REAL_RECORD",
                             subject="PATIENT", source={"record_id": "triage_chiefcomplaint"})
                    add(o, "chief_complaint")
    # 2) 응급실 활력 추이(극값, 판단 시각 이전)
    vs = S.vs.get((sid,))
    if full and vs is not None:
        vs = vs.with_columns(pl.col("charttime").str.to_datetime(strict=False)).filter(pl.col("charttime") <= tout)
        for col, vit, unit, pick in (("heartrate", "HR", "/min", "max"), ("resprate", "RR", "/min", "max"), ("o2sat", "SPO2", "%", "min"), ("sbp", "BP", "mmHg", "min")):
            x = vs.with_columns(pl.col(col).cast(pl.Float64, strict=False).alias("_v")).filter(pl.col("_v").is_not_null())
            lo, hi = L.VITALS[vit]["range"]
            x = x.filter((pl.col("_v") >= lo) & (pl.col("_v") <= hi))
            if x.height:
                r = x.sort("_v", descending=(pick == "max")).row(0, named=True)
                add(vital_obs(f"VS:{vit}:{pick}", f"{vit} {pick}", vit, r["_v"], r["charttime"], unit, _num(r.get("dbp")) if vit == "BP" else None), "ed_vitals")
        t = vs.with_columns(pl.col("temperature").map_elements(_f2c, return_dtype=pl.Float64).alias("_c")).filter(pl.col("_c").is_not_null() & (pl.col("_c") >= 30) & (pl.col("_c") <= 43))
        if t.height:
            r = t.sort("_c", descending=True).row(0, named=True)
            add(vital_obs("VS:TEMP:max", "TEMP max", "TEMP", r["_c"], r["charttime"], "Cel"), "ed_vitals")
    # 3) 검사(응급실 도착 6시간 전 ~ 판단 시각, 결과 저장 시각 ≤ 판단 시각) — 검사별 가장 최근 값(트로포닌은 첫·최고값 둘 다)
    lb = S.labs.get(subj)
    if lb is not None:
        lb = lb.with_columns(pl.col("charttime").str.to_datetime(strict=False).alias("_ct"), pl.col("storetime").str.to_datetime(strict=False).alias("_st"))
        lb = lb.filter((pl.col("_ct") >= tin - timedelta(hours=6)) & (pl.col("_st") <= tout) & pl.col("_st").is_not_null())
        from real87.extract_labs87 import ITEMS
        lb = lb.with_columns(pl.col("itemid").map_elements(lambda i: ITEMS.get(int(i)), return_dtype=pl.Utf8).alias("_n"))
        for name, g in lb.group_by("_n"):
            name = name[0]
            if not full and name not in LIMITED_LABS:
                continue
            short, note = LAB_MAP.get(name, (None, None))
            if not short:
                continue
            g = g.with_columns(pl.col("valuenum").cast(pl.Float64, strict=False).alias("_v"),
                               pl.col("value").cast(pl.Utf8).str.extract(r"^\s*[<]\s*=?\s*([0-9.]+)", 1).cast(pl.Float64, strict=False).alias("_lt")).sort("_ct")
            # 87회차 심사: '<0.01' 처럼 검출 한계 미만 결과는 valuenum 이 비어 버려지던 문제 → 한계값으로 두고 below_limit 표시
            g = g.with_columns(pl.when(pl.col("_v").is_null() & pl.col("_lt").is_not_null()).then(pl.col("_lt")).otherwise(pl.col("_v")).alias("_v"),
                               (pl.col("valuenum").is_null() & pl.col("_lt").is_not_null()).alias("_below"))
            picks = [g.row(g.height - 1, named=True)]
            if name.startswith("TROPONIN"):
                gv = g.filter(pl.col("_v").is_not_null())
                if gv.height:
                    picks = list(gv.iter_rows(named=True))[:6]   # 연속 측정 전부(최대 6)
            for i, r in enumerate(picks):
                u = UNIT_FIX.get(str(r.get("valueuom") or "").strip().lower(), r.get("valueuom"))
                ref = (_num(r.get("ref_range_lower")), _num(r.get("ref_range_upper")))
                o = RC.lab_obs(f"LAB:{short}:{i}", short, name, r["_v"], u, r["_ct"], r["_st"], ref=ref if ref[1] is not None else None)
                o["origin"] = "REAL_RECORD"
                if note:
                    o["assay_note"] = note
                if r.get("_below"):
                    o["below_limit"] = True
                if r.get("flag"):
                    o["lab_flag"] = r["flag"]
                add(o, "lab")
    # 4) 심전도 기계 판독(도착 1시간 전 ~ 판단 시각)
    ec = S.ecg.get(subj)
    if full and ec is not None:
        ec = ec.with_columns(pl.col("ecg_time").str.to_datetime(strict=False)).filter((pl.col("ecg_time") >= tin - timedelta(hours=1)) & (pl.col("ecg_time") <= tout))
        if ec.height:
            t0 = ec["ecg_time"].min()
            for col, code in (("ischemic_st", "MM:NEW_ISCHAEMIC_ECG_CHANGES"), ("q_wave", "MM:NEW_PATHOLOGICAL_Q_WAVES")):
                if not bool(ec[col].any()):
                    continue   # 87회차 심사: 기계 판독에 문구가 없다고 '없음'으로 넣지 않음(정상 심전도 NSTEMI 반박 오류 방지) — 미상으로 둠
                o = RC.code_obs(f"ECG:{code}", code, None, t0, t0)
                o.update(polarity="PRESENT", ecg_source="ECG_MACHINE_STATEMENT(새 변화 여부 미상)")
                o.pop("value", None)
                add(o, "ecg")
            if bool(ec["tachycardia"].any()):
                add({"oid": "ECG:TACHY", "obs_type": "symptom_finding", "finding_code": "FIND:TACHYCARDIA", "cid": SP.cid_of("FIND:TACHYCARDIA"), "name": "tachycardia",
                     "polarity": "PRESENT", "observed_at": _iso(t0), "available_at": _iso(t0), "origin": "REAL_RECORD", "subject": "PATIENT"}, "ecg")
    # 5) 흉부 영상 판독 범주(촬영 6시간 전 ~, 판독 저장 ≤ 판단 시각)
    rd = S.rad.get(subj)
    if rd is not None:
        rd = rd.with_columns(pl.col("charttime").str.to_datetime(strict=False).alias("_ct"), pl.col("storetime").str.to_datetime(strict=False).alias("_st"))
        rd = rd.filter((pl.col("_ct") >= tin - timedelta(hours=6)) & (pl.col("_st") <= tout) & pl.col("_st").is_not_null()).sort("_st")
        for r in rd.iter_rows(named=True):
            if r["modality"] == "CTPA":
                cat, src = ctpa_category(r.get("ctpa"), S.extpe.get(r["note_id"]))
                if cat:
                    add(RC.code_obs(f"RAD:{r['note_id'][-6:]}:CTPA", "OBS:CTPA_RESULT", cat, r["_ct"], r["_st"]) | {"cid": SP.cid_of("OBS:CTPA_RESULT"), "label_source": src}, "ctpa")
            if not full:
                continue
            if r.get("infiltrate"):
                add(RC.code_obs(f"RAD:{r['note_id'][-6:]}:INF", "OBS:CHEST_IMAGING_PNEUMONIA", r["infiltrate"], r["_ct"], r["_st"]) | {"imaging_note": "NEWNESS_UNKNOWN"}, "imaging")
            if r.get("congestion"):
                o = RC.code_obs(f"RAD:{r['note_id'][-6:]}:CONG", "MM:OBJECTIVE_CONGESTION", None, r["_ct"], r["_st"])
                o.update(polarity=r["congestion"]); o.pop("value", None)
                add(o, "imaging")
            if r.get("mass") == "PRESENT":
                o = RC.code_obs(f"RAD:{r['note_id'][-6:]}:MASS", "MM:LUNG_MASS_OR_NODULE_ON_IMAGING", None, r["_ct"], r["_st"]); o.pop("value", None)
                add(o, "imaging")
    # 6) 과거력(이 체류 이전에 퇴원한 입원의 진단) · 7) 최근 수술(4주 이내 입원 시술)
    if full:
        ad = S.adm.get(subj)
        dx = S.dx.get(subj)
        if ad is not None and dx is not None:
            ad = ad.with_columns(pl.col("dischtime").str.to_datetime(strict=False)).filter(pl.col("dischtime") < tin)
            prior = dx.join(ad.select("hadm_id", "dischtime"), on="hadm_id")
            for r in prior.iter_rows(named=True):
                c, v = str(r["icd_code"]).replace(".", "").upper(), str(r["icd_version"])
                for code, (p10, p9, days) in HX.items():
                    if (v == "10" and c.startswith(p10)) or (v == "9" and c.startswith(p9)):
                        if days is None or (tin - r["dischtime"]).days <= days:
                            o = {"oid": f"HX:{code}", "obs_type": "symptom_finding", "name": code, "polarity": "PRESENT", "temporality": "PAST",
                                 "observed_at": _iso(r["dischtime"]), "available_at": _iso(r["dischtime"]), "origin": "REAL_RECORD", "subject": "PATIENT"}
                            o["b09_code" if code.startswith("MM:") else "finding_code"] = code
                            if SP.cid_of(code):
                                o["cid"] = SP.cid_of(code)
                            if not any(x["oid"] == o["oid"] for x in obs):
                                add(o, "history")
                for dcode, (p10, p9) in HX_DISEASE.items():
                    if (v == "10" and c.startswith(p10)) or (v == "9" and c.startswith(p9)):
                        oid = f"HXD:{dcode}"
                        if not any(x["oid"] == oid for x in obs):
                            add({"oid": oid, "obs_type": "disease", "name": dcode, "disease_code": dcode, "cid": SP.cid_of(dcode), "polarity": "PRESENT", "temporality": "PAST",
                                 "dx_status": "CONFIRMED", "observed_at": _iso(r["dischtime"]), "available_at": _iso(r["dischtime"]), "origin": "REAL_RECORD", "subject": "PATIENT"}, "history")
        pr = S.pr.get(subj)
        if pr is not None:
            day0 = tin.replace(hour=0, minute=0, second=0, microsecond=0)   # 87회차 심사: 날짜만 있는 시술은 도착 전날까지만(당일 시술 = 미래일 수 있음)
            pr = pr.with_columns(pl.col("chartdate").str.to_datetime(strict=False)).filter((pl.col("chartdate") < day0) & (pl.col("chartdate") >= day0 - timedelta(days=28)))
            if row.get("hadm_id"):
                pr = pr.filter(pl.col("hadm_id") != row["hadm_id"])
            if pr.height:
                add({"oid": "HX:RECENT_PROC", "obs_type": "symptom_finding", "finding_code": "FIND:RECENT_SURGERY_OR_IMMOBILISATION", "name": "recent procedure (inpatient ICD procedure ≤ 28 days)",
                     "polarity": "PRESENT", "observed_at": _iso(pr["chartdate"].max()), "available_at": _iso(pr["chartdate"].max()), "origin": "REAL_RECORD", "subject": "PATIENT"}, "history")
    # 파생: ESC HF 2021 Table 6 항목(주호소 호흡곤란 등)이 있으면 심부전 증상·징후(발화 경로와 같은 규칙)
    hf = [o for o in obs if o.get("polarity") == "PRESENT" and L.HF_TABLE6.get(o.get("b09_code") or o.get("finding_code"))]
    if full and hf:
        add({"oid": "DERIVED:HF_TABLE6", "obs_type": "symptom_finding", "b09_code": "MM:HF_SYMPTOMS_SIGNS_DOCUMENTED", "name": "heart failure symptoms/signs", "polarity": "PRESENT",
             "observed_at": hf[0]["observed_at"], "available_at": hf[0]["available_at"], "origin": "REAL_RECORD", "subject": "PATIENT",
             "derived": {"from": [o["oid"] for o in hf], "source": L.HF_TABLE6_SOURCE}}, "derived")
    dz = row["ed_dz"]
    case = {"case_id": f"R87:{sid}", "timezone": "UTC", "timezone_basis": "NOMINAL_SINGLE_CLOCK(MIMIC naive — 순서·간격만)",
            "judgment": {"disease_text": DZ_EN[dz], "disease_code": dz, "disease_cid": SP.cid_of(dz), "stage": "WORKING", "at": at, "reasons": []},
            "observations": obs}
    return case, info
