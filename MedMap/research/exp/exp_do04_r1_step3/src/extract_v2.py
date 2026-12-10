"""원천 테이블 → (01A 형식 행, 추가 원 검사·활력 사건, 항목별 감사). 01A 로더 규칙(주호소 정규식·검사 범주·과거력 판정)은 run_dev_pilot 에서 import.

mode="01a": 01A 로더가 추출하는 항목만(BNP 와 NT-proBNP 를 한 개념, 트로포닌 하나) — R1-B0~B3 의 기존 입력 재현
mode="v2" : 01A 항목 + 이완기 혈압·흉막성 흉통·NT-proBNP 분리·CRP·크레아티닌·eGFR(이전 입원 포함)·동맥혈 산소포화도 원 사건, D-dimer 메타데이터 보존
값·단위·기준을 만들지 않는다: 원천 행에 있는 문자열만 옮긴다. FEU/DDU 는 valueuom·comments 에 그 문자열이 있을 때만 basis 로 기록.
ED 활력 단위는 MIMIC-IV-ED 공식 문서 단위(행에 단위 열 없음)를 출처 'DOC_UNIT' 로 기록.
테이블 행은 문자열 dict(CSV 와 같은 형식). 시각은 ISO 문자열(시간대 없는 MIMIC 시각은 UTC 로 해석 — 01A 와 같은 규칙).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import _paths  # noqa: F401
import sys as _sys
if str(_paths.D01A) not in _sys.path:
    _sys.path.insert(0, str(_paths.D01A))
import run_dev_pilot as P01  # noqa: E402
from md04.patient import Event

from .spec import ITEMS, LAB_RX

PLEURITIC_RX = re.compile(r"\bpleuritic\b", re.I)
DOC_UNIT = {"heartrate": "bpm", "resprate": "insp/min", "o2sat": "%", "sbp": "mmHg", "dbp": "mmHg", "temperature": "degF"}
VITAL_COL = {"HR": "heartrate", "RR": "resprate", "SPO2": "o2sat", "SBP": "sbp", "TEMP": "temperature"}
LAB01A = {"DDIMER", "BNP", "TROPONIN"}
EXTRA_LABS = ("NTPROBNP", "CRP", "CREATININE", "EGFR", "SAO2")


def ts(v):
    if v in (None, ""):
        return None
    d = datetime.fromisoformat(str(v).replace(" ", "T"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def lab_concept(label, mode):
    lab = (label or "").strip().lower()
    if mode == "01a":
        for c, keys in P01.LAB_LABELS.items():
            if any(k in lab for k in keys) and not (c == "BNP" and lab not in ("bnp", "ntprobnp", "nt-probnp")):
                return c
        return None
    for c, rx in LAB_RX.items():
        if rx.search(lab):
            return c
    return None


def basis_of(r) -> str | None:
    s = f"{r.get('valueuom') or ''} {r.get('comments') or ''}".upper()
    has_feu, has_ddu = "FEU" in s, "DDU" in s
    return "FEU" if has_feu and not has_ddu else "DDU" if has_ddu and not has_feu else None


def extract(tables: dict, case_key: str, subject: str, stay: str, intime, t_end, mode: str = "v2"):
    rows, extra, audit = [], [], {k: {"source_rows": [], "extracted": []} for k in ITEMS}
    n = [0]

    def add(concept, **k):
        n[0] += 1
        rows.append(dict(case_key=case_key, row_id=f"{concept}:{n[0]}", concept=concept, **k))
        return rows[-1]["row_id"]
    item_of = {"HR": "HR", "RR": "RR", "SPO2": "SPO2", "SBP": "SBP", "TEMP": "TEMP"}
    tri = [r for r in tables.get("triage", []) if r.get("stay_id") == stay]
    vit = [r for r in tables.get("vitalsign", []) if r.get("stay_id") == stay]
    for r in tri:
        for c, col in VITAL_COL.items():
            if r.get(col) not in (None, ""):
                audit[item_of[c]]["source_rows"].append(("triage", intime))
                audit[item_of[c]]["extracted"].append(add(c, performed_at=intime.isoformat(), available_at=intime.isoformat(), value=r[col],
                                                          unit=DOC_UNIT[col], source="ED_TRIAGE"))
        if r.get("dbp") not in (None, ""):
            audit["DBP"]["source_rows"].append(("triage", intime))
            if mode == "v2":
                extra.append(Event(f"{case_key}:tri:dbp", case_key, "RAW:DBP", "PRESENT", kind="VITAL", observed_at=intime, available_at=intime,
                                   value=float(r["dbp"]), unit="mm[Hg]", provenance=(("lab_concept", "DBP"), ("unit_source", "DOC_UNIT"))))
                audit["DBP"]["extracted"].append("tri:dbp")
        cc = r.get("chiefcomplaint") or ""
        for c, rx in P01.CC_RX.items():
            if rx.search(cc):
                if c in audit:
                    audit[c]["source_rows"].append(("triage", intime))
                    audit[c]["extracted"].append(add(c, performed_at=intime.isoformat(), available_at=intime.isoformat(), value_category="PRESENT", source="ED_TRIAGE"))
                else:
                    add(c, performed_at=intime.isoformat(), available_at=intime.isoformat(), value_category="PRESENT", source="ED_TRIAGE")
        if PLEURITIC_RX.search(cc):
            audit["PLEURITIC_CHEST_PAIN"]["source_rows"].append(("triage", intime))
            if mode == "v2":
                extra.append(Event(f"{case_key}:tri:pleuritic", case_key, "MM:PLEURITIC_CHEST_PAIN", "PRESENT", observed_at=intime, available_at=intime,
                                   source_doc="ED_TRIAGE"))
                audit["PLEURITIC_CHEST_PAIN"]["extracted"].append("tri:pleuritic")
    for r in vit:
        t = ts(r.get("charttime"))
        for c, col in VITAL_COL.items():
            if r.get(col) not in (None, ""):
                audit[item_of[c]]["source_rows"].append(("vitalsign", t))
                if t is not None and intime <= t <= t_end:
                    audit[item_of[c]]["extracted"].append(add(c, performed_at=t.isoformat(), available_at=t.isoformat(), value=r[col], unit=DOC_UNIT[col],
                                                              source="ED_VITALSIGN"))
        if r.get("dbp") not in (None, ""):
            audit["DBP"]["source_rows"].append(("vitalsign", t))
            if mode == "v2" and t is not None:
                extra.append(Event(f"{case_key}:vit:dbp:{r.get('charttime')}", case_key, "RAW:DBP", "PRESENT", kind="VITAL", observed_at=t, available_at=t,
                                   value=float(r["dbp"]), unit="mm[Hg]", provenance=(("lab_concept", "DBP"), ("unit_source", "DOC_UNIT"))))
                audit["DBP"]["extracted"].append(f"vit:dbp:{r.get('charttime')}")
    items = {r["itemid"]: r for r in tables.get("d_labitems", [])}
    for r in tables.get("labevents", []):
        if r.get("subject_id") != subject:
            continue
        lab = items.get(r.get("itemid"), {})
        c01 = lab_concept(lab.get("label"), "01a")
        cv2 = lab_concept(lab.get("label"), "v2")
        if cv2 == "SAO2" and (lab.get("fluid") or "").lower() != "blood":
            cv2 = None
        ct, st = ts(r.get("charttime")), ts(r.get("storetime"))
        item = cv2 or c01
        if item is None:
            continue
        audit[item]["source_rows"].append(("labevents", st))
        current = ct is not None and intime <= ct <= t_end
        if c01 in LAB01A and current:
            rid = add(c01, performed_at=r["charttime"], available_at=r.get("storetime") or None, value=r.get("valuenum") or None, unit=r.get("valueuom") or None,
                      value_category=P01.lab_category((r.get("flag") or "").strip().lower(), r.get("valuenum"), r.get("ref_range_lower"),
                                                      r.get("ref_range_upper"), r.get("storetime")), source="LABEVENTS")
            if mode == "01a" or cv2 == c01 or cv2 is None:
                audit[item]["extracted"].append(rid)
        if mode != "v2":
            continue
        keep_hist = cv2 == "EGFR"
        if cv2 in EXTRA_LABS + ("DDIMER", "BNP", "TROPONIN") and (current or (keep_hist and ct is not None and ct <= t_end)):
            prov = [("lab_concept", cv2 if cv2 not in ("TROPONIN",) else "TROPONIN_I_HS"), ("source_itemid", r.get("itemid")), ("source_label", lab.get("label"))]
            if r.get("ref_range_upper") not in (None, ""):
                prov += [("ref_source", "LABEVENTS_REF_RANGE"), ("ref_kind", "LAB_NORMAL_RANGE"), ("ref_unit", r.get("valueuom") or "")]
            b = basis_of(r) if cv2 == "DDIMER" else None
            if b:
                prov += [("basis", b)]
            v = r.get("valuenum")
            extra.append(Event(f"{case_key}:lab:{r.get('itemid')}:{r.get('charttime')}", case_key, f"RAW:{cv2}",
                               "PRESENT" if v not in (None, "") else ("PENDING" if not r.get("storetime") else "UNINTERPRETABLE"), kind="LAB",
                               observed_at=ct, available_at=st, value=float(v) if v not in (None, "") else None, unit=r.get("valueuom") or None,
                               ref_high=float(r["ref_range_upper"]) if r.get("ref_range_upper") not in (None, "") else None,
                               ref_low=float(r["ref_range_lower"]) if r.get("ref_range_lower") not in (None, "") else None,
                               provenance=tuple(sorted(prov))))
            if cv2 not in LAB01A or cv2 != c01:
                audit[item]["extracted"].append(extra[-1].event_id)
    adm = {r["hadm_id"]: r for r in tables.get("admissions", []) if r.get("subject_id") == subject}
    copd = []
    if str(_paths.EXP / "exp_do03a_r1") not in _sys.path:
        _sys.path.insert(0, str(_paths.EXP / "exp_do03a_r1"))
    from r1.copd_mapping import DiagnosisRecord
    for r in tables.get("diagnoses_icd", []):
        if r.get("subject_id") != subject or r.get("hadm_id") not in adm:
            continue
        d = ts(adm[r["hadm_id"]].get("dischtime"))
        sysn = "ICD10CM" if r.get("icd_version") == "10" else "ICD9CM"
        code = P01.norm(r["icd_code"])
        if P01.is_copd(code, r.get("icd_version")):
            audit["COPD_DX"]["source_rows"].append(("diagnoses_icd", d))
            if d is not None and d < intime:
                copd.append(DiagnosisRecord(case_key, f"{case_key}:dx:{r['hadm_id']}:{code}", sysn, code, d, "HOSP_DIAGNOSES_ICD", f"enc:{r['hadm_id']}"))
                audit["COPD_DX"]["extracted"].append(copd[-1].source_record_key)
        for c, pred in P01.HX_PRED.items():
            try:
                hit = pred(code, r.get("icd_version"))
            except TypeError:
                hit = pred(code)
            if hit:
                if c in audit:
                    audit[c]["source_rows"].append(("diagnoses_icd", d))
                if d is not None and d < intime:
                    rid = add(c, performed_at=d.isoformat(), available_at=d.isoformat(), value_category="PRESENT", source="PRIOR_DX_CODE")
                    if c in audit:
                        audit[c]["extracted"].append(rid)
    return rows, extra, copd, audit
