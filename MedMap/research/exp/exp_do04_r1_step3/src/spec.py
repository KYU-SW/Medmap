"""의료정보 항목 명세(STEP 3). 원천 위치는 MIMIC-IV 3.1 hosp·MIMIC-IV-ED 2.2 공식 스키마(physionet.org, 2026-11-27 확인)와 01A 로더 코드 기준.
실제 로컬 파일의 내용·항목 이름(d_labitems label) 일치는 PHASE C(승인 후)에서만 확인 — 그 전 상태는 SOURCE_UNCHECKED.
extract_01a = 01A 로더(run_dev_pilot)가 현재 추출하는가. extract_v2 = 이번 추출기 v2 가 추출하는가.
lab_patterns 는 d_labitems label 소문자 정규식(실데이터 label 과 대조 전 — UNVERIFIED_LABEL_PATTERN)."""
from __future__ import annotations

import re

ITEMS = {
    # 우선순위 A
    "COPD_DX": dict(p="A", src=[("hosp.diagnoses_icd", "icd_code,icd_version (이전 입원)"), ("ed.diagnosis", "icd_code (이전 ED 방문)")], time="admissions.dischtime / edstays.outtime",
                    extract_01a=True, extract_v2=True, literal="dx:MM:COPD", note="진단 기록 ≠ 현재 악화"),
    "PHYSICIAN_COPD_EXAC_HYPOTHESIS": dict(p="A", src=[], time=None, extract_01a=False, extract_v2=False, literal="hyp:MM:COPD_EXACERBATION",
                                           note="판단 시점 이전 구조화 위치 없음(ed.diagnosis 는 ED 퇴실 시, discharge 노트는 퇴원 후). H2 = NOT_AVAILABLE 예정, 원문 확인 필요"),
    "CC_DYSPNEA": dict(p="A", src=[("ed.triage", "chiefcomplaint")], time="edstays.intime", extract_01a=True, extract_v2=True, literal="MM:CC_DYSPNEA"),
    "CC_CHEST_PAIN": dict(p="A", src=[("ed.triage", "chiefcomplaint")], time="edstays.intime", extract_01a=True, extract_v2=True, literal="MM:CC_CHEST_PAIN"),
    "PLEURITIC_CHEST_PAIN": dict(p="A", src=[("ed.triage", "chiefcomplaint(드묾)"), ("note.discharge", "HPI — 퇴원 후 작성, 판단 시점 사용 불가")], time="edstays.intime",
                                 extract_01a=False, extract_v2=True, literal="MM:PLEURITIC_CHEST_PAIN"),
    "CC_HEMOPTYSIS": dict(p="A", src=[("ed.triage", "chiefcomplaint")], time="edstays.intime", extract_01a=True, extract_v2=True, literal="MM:CC_HEMOPTYSIS"),
    "CC_LEG_PAIN_OR_SWELLING": dict(p="A", src=[("ed.triage", "chiefcomplaint")], time="edstays.intime", extract_01a=True, extract_v2=True,
                                    literal="MM:CC_LEG_PAIN_OR_SWELLING", note="일측성 여부는 주호소 문구로 확인 불가"),
    "HX_VTE": dict(p="A", src=[("hosp.diagnoses_icd", "이전 입원 VTE 코드")], time="admissions.dischtime", extract_01a=True, extract_v2=True, literal="MM:HX_VTE"),
    "HX_MALIGNANCY": dict(p="A", src=[("hosp.diagnoses_icd", "이전 입원 악성종양 코드")], time="admissions.dischtime", extract_01a=True, extract_v2=True, literal="MM:HX_MALIGNANCY",
                          note="'활성' 악성종양 여부는 코드로 확인 불가"),
    "HX_SURGERY_IMMOBILIZATION": dict(p="A", src=[("hosp.diagnoses_icd", "이전 입원 코드"), ("hosp.poe", "수술·처치 주문(후보)")], time="admissions.dischtime",
                                      extract_01a=False, extract_v2=False, literal="MM:HX_RECENT_SURGERY_OR_FRACTURE",
                                      note="01A HX_PRED 에 판정 함수 없음(VTE·AF·악성종양만). 출처 있는 코드 목록 미확보 — 추출기 미구현"),
    "HR": dict(p="A", src=[("ed.vitalsign", "heartrate"), ("ed.triage", "heartrate")], time="charttime / intime", extract_01a=True, extract_v2=True, literal="MM:HR"),
    "RR": dict(p="A", src=[("ed.vitalsign", "resprate"), ("ed.triage", "resprate")], time="charttime / intime", extract_01a=True, extract_v2=True, literal="MM:RR"),
    "SPO2": dict(p="A", src=[("ed.vitalsign", "o2sat"), ("ed.triage", "o2sat")], time="charttime / intime", extract_01a=True, extract_v2=True, literal="MM:SPO2"),
    "SBP": dict(p="A", src=[("ed.vitalsign", "sbp")], time="charttime", extract_01a=True, extract_v2=True, literal="UNMAPPED:SBP"),
    "DBP": dict(p="A", src=[("ed.vitalsign", "dbp")], time="charttime", extract_01a=False, extract_v2=True, literal="RAW:DBP"),
    "DDIMER": dict(p="A", src=[("hosp.labevents", "valuenum,valueuom,ref_range_lower/upper,flag,comments,storetime")], time="storetime",
                   extract_01a=True, extract_v2=True, literal="MM:DDIMER_RESULT_NEGATIVE", lab=r"d-?dimer",
                   metadata=("valueuom", "basis(FEU/DDU)", "method", "VTE_EXCLUSION_CUTOFF", "ref_unit", "pretest_probability"),
                   note="labevents 스키마에 검사 방법·VTE 배제 기준 필드 없음. FEU/DDU 는 valueuom·comments 문자열에 명시된 경우만"),
    "PRETEST_PROBABILITY": dict(p="A", src=[], time=None, extract_01a=False, extract_v2=False, literal="MM:PRETEST_NON_HIGH_DOCUMENTED",
                                note="Wells/Geneva 구조화 위치 없음. 판단 시점 이전 의사 기록 원문 필요"),
    # 우선순위 B
    "BNP": dict(p="B", src=[("hosp.labevents", "")], time="storetime", extract_01a=True, extract_v2=True, literal="LAB:BNP_ABOVE_LAB_REFERENCE", lab=r"^bnp$",
                note="01A 는 BNP 와 NT-proBNP 를 한 개념으로 합침"),
    "NTPROBNP": dict(p="B", src=[("hosp.labevents", "")], time="storetime", extract_01a=False, extract_v2=True, literal="LAB:NTPROBNP_ABOVE_LAB_REFERENCE", lab=r"nt-?pro-?bnp"),
    "TROPONIN": dict(p="B", src=[("hosp.labevents", "")], time="storetime", extract_01a=True, extract_v2=True, literal="LAB:TROPONIN_ABOVE_ASSAY_REFERENCE",
                     lab=r"troponin", metadata=("method(hs/일반, T/I)",), note="labs_v3 는 검사 방법 필수"),
    "CRP": dict(p="B", src=[("hosp.labevents", "")], time="storetime", extract_01a=False, extract_v2=True, literal="rome_crp_ge_10", lab=r"c-?reactive protein"),
    "SAO2": dict(p="B", src=[("hosp.labevents", "혈액가스(fluid=Blood)")], time="storetime", extract_01a=False, extract_v2=True, literal="rome_sao2_lt_92",
                 lab=r"^oxygen saturation$", note="SpO2 로 대체하지 않음"),
    "TEMP": dict(p="B", src=[("ed.vitalsign", "temperature")], time="charttime", extract_01a=True, extract_v2=True, literal="UNMAPPED:TEMP", note="단위 °F(공식 문서)"),
    "CREATININE": dict(p="B", src=[("hosp.labevents", "")], time="storetime", extract_01a=False, extract_v2=True, literal="RAW:CREATININE", lab=r"^creatinine$"),
    "EGFR": dict(p="B", src=[("hosp.labevents", "이전 입원 포함")], time="storetime", extract_01a=False, extract_v2=True, literal="egfr_persistent_lt_60_ge_3mo",
                 lab=r"estimated gfr|egfr", metadata=("unit(UCUM mL/min/{1.73_m2})", "equation(MDRD/CKD-EPI)"),
                 note="실데이터 valueuom 문자열이 labs 사양 UCUM 과 다르면 단위 불일치 — 별칭 표 없음(추정 금지)"),
}
STATUSES = ("SOURCE_ABSENT", "SOURCE_UNCHECKED", "EXTRACTION_MISSING", "MAPPING_MISSING", "TIME_UNCERTAIN", "METADATA_MISSING", "RULE_MISSING", "AVAILABLE",
            "NOT_APPLICABLE")
LAB_RX = {k: re.compile(v["lab"], re.I) for k, v in ITEMS.items() if v.get("lab")}
