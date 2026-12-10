"""원천 테이블 → 추출기 v3(FINAL PHASE A). v2(extract_v2.py)는 보존, 이 파일이 v2 결함을 고친 새 판이다.

v2 대비 수정
  B 트로포닌: 'TROPONIN' → TROPONIN_I_HS 고정 제거. 이름·LOINC 로 확인 가능한 종류만(lab_concepts_v3). 단위·기준 없음은 사유로 보존.
  C 산소포화도: fluid=Blood 를 동맥혈로 보지 않는다. 같은 specimen_id 의 검체 종류 행이 ART 일 때만 SAO2. 정맥 → SVO2, 미확인 → 값 보존·규칙 미연결.
  D 흉막성 흉통·주호소: 키워드 일치만으로 PRESENT 처리하지 않는다. 02A 문맥 판정(context_cc) — 부정·과거·의심·가족·조건부·평가 요청 구분.
  E 검색 범위: 항목마다 실제로 검색한 데이터셋·테이블·필드·개념·조건·시간 범위·검색 지원 여부를 scope 로 돌려준다(가용성 v3 가 사용).
  A 연결: 행 형식·출처 이름·시각 표기를 01A 로더와 같게 만들어(merge_v3 가 같은 사건을 같은 키로 알아봄) 실제 경로에서 01A 행과 병합한다.
값·단위·기준을 만들지 않는다. 문맥 판정 결과에 원문 문자열은 넣지 않는다(실데이터 원문이 출력·로그로 새지 않게).
"""
from __future__ import annotations

import re
import sys as _sys

import _paths  # noqa: F401
if str(_paths.D01A) not in _sys.path:
    _sys.path.insert(0, str(_paths.D01A))
import run_dev_pilot as P01  # noqa: E402
from md04.patient import Event  # noqa: E402

from . import context_cc as CX  # noqa: E402
from . import lab_concepts_v3 as LC  # noqa: E402
from .extract_v2 import DOC_UNIT, VITAL_COL, basis_of, ts  # noqa: E402
from .spec import ITEMS, LAB_RX  # noqa: E402

VERSION = "extract_v3-2026-11-27"
PLEURITIC_RX = re.compile(r"pleuritic(?:\s+chest)?(?:\s+pain)?", re.I)
CC_RX_NORM = {c: re.compile(rx.pattern, re.I) for c, rx in P01.CC_RX.items()}       # 01A 정규식 그대로(정규화 텍스트에 적용)
SRC = {"TRIAGE_VITAL": "ED_TRIAGE_ASSUMED_AT_ARRIVAL", "CC": "ED_TRIAGE_CHIEFCOMPLAINT", "VITAL": "ED_VITALSIGN", "LAB": "LABEVENTS", "HX": "PRIOR_DX_CODE"}
LAB_ITEMS = ("DDIMER", "BNP", "NTPROBNP", "TROPONIN", "CRP", "CREATININE", "EGFR", "SAO2")
D_ED, D_HOSP = "MIMIC-IV-ED 2.2", "MIMIC-IV 3.1 hosp"
# 항목별 사전 정의 검색 범위(판단 시점 구조화 원천). implemented=False 면 검색하지 않음 → SOURCE_ABSENT 불가.
SCOPE_DEF = {
    "COPD_DX": dict(tables=[(D_HOSP, "diagnoses_icd", "icd_code,icd_version"), (D_HOSP, "admissions", "hadm_id,dischtime")], implemented=True,
                    not_searched=[(D_ED, "diagnosis", "icd_code (이전 ED 방문) — v3 미검색, 01A 기록 병합으로만")], window="이전 입원 dischtime < ED 도착"),
    "PHYSICIAN_COPD_EXAC_HYPOTHESIS": dict(tables=[], implemented=False, not_searched=[("MIMIC-IV-Note", "discharge", "퇴원 후 작성 — 판단 시점 사용 불가")],
                                           window=None, structural="공식 스키마에 판단 시점 이전 구조화 위치 없음"),
    "PRETEST_PROBABILITY": dict(tables=[], implemented=False, not_searched=[], window=None, structural="공식 스키마에 Wells/Geneva 구조화 위치 없음"),
    "HX_SURGERY_IMMOBILIZATION": dict(tables=[], implemented=False, not_searched=[(D_HOSP, "diagnoses_icd/procedures_icd/poe", "출처 있는 코드 목록 미확보")],
                                      window=None),
}
for _c in ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_LEG_PAIN_OR_SWELLING", "PLEURITIC_CHEST_PAIN"):
    SCOPE_DEF[_c] = dict(tables=[(D_ED, "triage", "chiefcomplaint")], implemented=True, window="ED 도착(분류 시각 가정)",
                         not_searched=[("MIMIC-IV-Note", "discharge", "퇴원 후 작성 — 판단 시점 사용 불가")] if _c == "PLEURITIC_CHEST_PAIN" else [])
for _c in ("HX_VTE", "HX_MALIGNANCY"):
    SCOPE_DEF[_c] = dict(tables=[(D_HOSP, "diagnoses_icd", "icd_code,icd_version"), (D_HOSP, "admissions", "dischtime")], implemented=True,
                         window="이전 입원 dischtime < ED 도착")
for _c, _col in (("HR", "heartrate"), ("RR", "resprate"), ("SPO2", "o2sat"), ("SBP", "sbp"), ("DBP", "dbp"), ("TEMP", "temperature")):
    SCOPE_DEF[_c] = dict(tables=[(D_ED, "triage", _col), (D_ED, "vitalsign", f"{_col},charttime")], implemented=True, window="ED 도착 ≤ charttime ≤ T1")
for _c in LAB_ITEMS:
    SCOPE_DEF[_c] = dict(tables=[(D_HOSP, "d_labitems", "itemid,label,fluid"), (D_HOSP, "labevents", "valuenum,valueuom,ref_range_*,flag,comments,storetime"
                                                                                        + (",specimen_id,value" if _c == "SAO2" else ""))],
                         implemented=True, window="ED 도착 ≤ charttime ≤ T1" + (" (eGFR 은 이전 입원 포함 ≤ T1)" if _c == "EGFR" else ""))
assert set(SCOPE_DEF) == set(ITEMS), set(ITEMS) ^ set(SCOPE_DEF)


def scope_of(item: str, tables: dict) -> dict:
    d = SCOPE_DEF[item]
    tabs = [dict(dataset=a, table=b, fields=c, loaded=(b in tables)) for a, b, c in d["tables"]]
    return dict(item=item, concept=ITEMS[item]["literal"], searched=tabs, not_searched=d.get("not_searched", []), window=d.get("window"),
                search_implemented=d["implemented"], complete=bool(d["implemented"] and tabs and all(t["loaded"] for t in tabs)),
                structural=d.get("structural"), extractor=VERSION)


def _lab_item(label, fluid, loinc, specimen):
    """→ (항목, 세부 개념, 근거). 항목은 spec ITEMS 키."""
    tc, why = LC.troponin_concept(label, loinc)
    if tc:
        return "TROPONIN", tc, why
    oc, why = LC.o2sat_concept(label, specimen)
    if oc:
        if (fluid or "").strip().lower() != "blood":
            return None, None, ""
        return "SAO2", oc, why
    lab = (label or "").strip().lower()
    for c, rx in LAB_RX.items():
        if c in ("TROPONIN", "SAO2"):
            continue
        if rx.search(lab):
            return c, c, "LABEL_PATTERN(UNVERIFIED)"
    return None, None, ""


def extract(tables: dict, case_key: str, subject: str, stay: str, intime, t_end):
    """반환 (rows(01A 형식), extra(md04 Event), copd(DiagnosisRecord), audit, scope, ctx_log)."""
    rows, extra, ctx_log = [], [], []
    audit = {k: {"source_rows": [], "extracted": [], "issues": []} for k in ITEMS}
    scope = {k: scope_of(k, tables) for k in ITEMS}
    n = [0]

    def add(concept, **k):
        n[0] += 1
        rows.append(dict(case_key=case_key, row_id=f"v3:{concept}:{n[0]}", concept=concept, **k))
        return rows[-1]["row_id"]
    tri = [r for r in tables.get("triage", []) if r.get("stay_id") == stay]
    vit = [r for r in tables.get("vitalsign", []) if r.get("stay_id") == stay]
    it_iso = intime.isoformat()
    for r in tri:
        for c, col in list(VITAL_COL.items()) + [("DBP", "dbp")]:
            if r.get(col) in (None, ""):
                continue
            audit[c]["source_rows"].append(("triage", intime))
            if c == "DBP":
                extra.append(Event(f"{case_key}:tri:dbp", case_key, "RAW:DBP", "PRESENT", kind="VITAL", observed_at=intime, available_at=intime,
                                   value=float(r["dbp"]), unit="mm[Hg]", provenance=(("lab_concept", "DBP"), ("source_row_key", "triage:dbp"),
                                                                                    ("unit_source", "DOC_UNIT"))))
                audit["DBP"]["extracted"].append(extra[-1].event_id)
            else:
                audit[c]["extracted"].append(add(c, performed_at=it_iso, available_at=it_iso, value=r[col], unit=DOC_UNIT[col], source=SRC["TRIAGE_VITAL"]))
        cc = r.get("chiefcomplaint") or ""
        for c, rx in CC_RX_NORM.items():
            found = CX.assess(cc, rx, c)
            if not found:
                continue
            if c in audit:
                audit[c]["source_rows"].append(("triage", intime))
            a = CX.summarize(found)
            ctx_log.append((c, a, sorted({q for f in found for q in f["cues"]})))
            if a == "PRESENT":
                rid = add(c, available_at=it_iso, value_category="PRESENT", source=SRC["CC"])
            else:
                pre, st = CX.TO_EVENT[a]
                extra.append(Event(f"{case_key}:tri:cc:{c}", case_key, f"{pre}MM:{c}", st, observed_at=intime, available_at=intime, source_doc="ED_TRIAGE",
                                   provenance=(("context_assertion", a), ("extractor", VERSION), ("source_row_key", "triage:chiefcomplaint"))))
                rid = extra[-1].event_id
            if c in audit:
                audit[c]["extracted"].append(rid)
                if a != "PRESENT":
                    audit[c]["issues"].append(f"CONTEXT:{a}")
        found = CX.assess(cc, PLEURITIC_RX, "PLEURITIC_CHEST_PAIN")
        if found:
            a = CX.summarize(found)
            ctx_log.append(("PLEURITIC_CHEST_PAIN", a, sorted({q for f in found for q in f["cues"]})))
            audit["PLEURITIC_CHEST_PAIN"]["source_rows"].append(("triage", intime))
            pre, st = CX.TO_EVENT[a]
            extra.append(Event(f"{case_key}:tri:pleuritic", case_key, f"{pre}MM:PLEURITIC_CHEST_PAIN", st, observed_at=intime, available_at=intime,
                               source_doc="ED_TRIAGE", provenance=(("context_assertion", a), ("extractor", VERSION), ("source_row_key", "triage:chiefcomplaint"))))
            audit["PLEURITIC_CHEST_PAIN"]["extracted"].append(extra[-1].event_id)
            if a != "PRESENT":
                audit["PLEURITIC_CHEST_PAIN"]["issues"].append(f"CONTEXT:{a}")
    for r in vit:
        t = ts(r.get("charttime"))
        inwin = t is not None and intime <= t <= t_end
        for c, col in list(VITAL_COL.items()) + [("DBP", "dbp")]:
            if r.get(col) in (None, ""):
                continue
            audit[c]["source_rows"].append(("vitalsign", t))
            if not inwin:
                continue
            if c == "DBP":
                extra.append(Event(f"{case_key}:vit:dbp:{r.get('charttime')}", case_key, "RAW:DBP", "PRESENT", kind="VITAL", observed_at=t, available_at=t,
                                   value=float(r["dbp"]), unit="mm[Hg]",
                                   provenance=(("lab_concept", "DBP"), ("source_row_key", f"vitalsign:{r.get('charttime')}:dbp"), ("unit_source", "DOC_UNIT"))))
                audit["DBP"]["extracted"].append(extra[-1].event_id)
            else:
                audit[c]["extracted"].append(add(c, performed_at=r["charttime"], available_at=r["charttime"], value=r[col], unit=DOC_UNIT[col], source=SRC["VITAL"]))
    items = {r["itemid"]: r for r in tables.get("d_labitems", [])}
    labs = [r for r in tables.get("labevents", []) if r.get("subject_id") == subject]
    spec_ix = LC.specimen_index(labs, items)
    for r in labs:
        lab = items.get(r.get("itemid"), {})
        item, concept, why = _lab_item(lab.get("label"), lab.get("fluid"), lab.get("loinc_code"), spec_ix.get(r.get("specimen_id")))
        if item is None:
            continue
        ct, st = ts(r.get("charttime")), ts(r.get("storetime"))
        audit[item]["source_rows"].append(("labevents", st))
        current = ct is not None and intime <= ct <= t_end
        hist = item == "EGFR" and ct is not None and ct <= t_end
        if not (current or hist):
            continue
        srk = f"labevents:{r.get('itemid')}:{r.get('charttime')}:{r.get('specimen_id') or ''}"
        c01 = {"DDIMER": "DDIMER", "BNP": "BNP", "TROPONIN": "TROPONIN"}.get(item)
        if item == "BNP" and (lab.get("label") or "").strip().lower() not in ("bnp", "ntprobnp", "nt-probnp"):
            c01 = None
        if c01 and current:                                 # 01A 와 같은 범주 행(01A 행과 같은 사건 — merge 에서 중복으로 인식)
            add(c01, performed_at=r["charttime"], available_at=r.get("storetime") or None, value=r.get("valuenum") or None, unit=r.get("valueuom") or None,
                value_category=P01.lab_category((r.get("flag") or "").strip().lower(), r.get("valuenum"), r.get("ref_range_lower"),
                                                r.get("ref_range_upper"), r.get("storetime")), source=SRC["LAB"], source_row_key=srk)
        prov = [("lab_concept", concept), ("concept_basis", why), ("source_itemid", r.get("itemid")), ("source_label", lab.get("label")),
                ("source_row_key", srk), ("extractor", VERSION)]
        if r.get("ref_range_upper") not in (None, ""):
            prov += [("ref_source", "LABEVENTS_REF_RANGE"), ("ref_kind", "LAB_NORMAL_RANGE"), ("ref_unit", r.get("valueuom") or "")]
        else:
            audit[item]["issues"].append("REFERENCE_UNKNOWN")
        if not r.get("valueuom"):
            audit[item]["issues"].append("UNIT_UNKNOWN")
        if item == "DDIMER":
            b = basis_of(r)
            if b:
                prov += [("basis", b)]
            else:
                audit[item]["issues"].append("BASIS_UNKNOWN")
        if item == "TROPONIN":
            audit[item]["issues"].append(f"TROPONIN_CONCEPT:{concept}")
            audit[item]["issues"].append("METHOD_UNKNOWN")           # labevents 에 검사 방법 필드 없음
        if item == "SAO2" and concept != "SAO2":
            audit[item]["issues"].append(f"SPECIMEN_NOT_ARTERIAL_OR_UNKNOWN:{concept}")
        v = r.get("valuenum")
        extra.append(Event(f"{case_key}:lab:{srk}", case_key, f"RAW:{concept if item in ('TROPONIN', 'SAO2') else item}",
                           "PRESENT" if v not in (None, "") else ("PENDING" if not r.get("storetime") else "UNINTERPRETABLE"), kind="LAB",
                           observed_at=ct, available_at=st, value=float(v) if v not in (None, "") else None, unit=r.get("valueuom") or None,
                           ref_high=float(r["ref_range_upper"]) if r.get("ref_range_upper") not in (None, "") else None,
                           ref_low=float(r["ref_range_lower"]) if r.get("ref_range_lower") not in (None, "") else None,
                           provenance=tuple(sorted(prov))))
        if item != "SAO2" or concept == "SAO2":
            audit[item]["extracted"].append(extra[-1].event_id)
    adm = {r["hadm_id"]: r for r in tables.get("admissions", []) if r.get("subject_id") == subject}
    copd = []
    if str(_paths.EXP / "exp_do03a_r1") not in _sys.path:
        _sys.path.insert(0, str(_paths.EXP / "exp_do03a_r1"))
    from r1.copd_mapping import DiagnosisRecord
    hx_first = {}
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
            if not hit:
                continue
            if c in audit:
                audit[c]["source_rows"].append(("diagnoses_icd", d))
            if d is not None and d < intime and (c not in hx_first or d < hx_first[c]):
                hx_first[c] = d                           # 01A prior_available 과 같은 규칙(가장 이른 이전 시각, 엄격 <)
    for c, d in sorted(hx_first.items()):
        rid = add(c, available_at=d.isoformat(), value_category="PRESENT", source=SRC["HX"])
        if c in audit:
            audit[c]["extracted"].append(rid)
    for k in audit:
        audit[k]["issues"] = sorted(set(audit[k]["issues"]))
    return rows, extra, copd, audit, scope, ctx_log
