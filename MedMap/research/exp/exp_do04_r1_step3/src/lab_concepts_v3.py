"""검사 개념 판정 v3(FINAL PHASE A-B·C). 원천 검사 이름(d_labitems label)·선택적 LOINC·같은 검체(specimen_id)의 검체 종류 행만 근거로 쓴다.

트로포닌: 일반 'troponin' 이름만으로 I/T·고감도를 고르지 않는다(v2 결함: TROPONIN → TROPONIN_I_HS 고정).
  TROPONIN_I_HS / TROPONIN_T_HS : 04A lab_concepts.yaml 에 있는 개념(LAB_REF + require_method) — 이름에 고감도 표지와 I/T 가 모두 있거나 그 LOINC 일 때만
  TROPONIN_I / TROPONIN_T       : 종류는 알지만 고감도 여부 모름 → 04A 사양에 없는 개념(해석 없음, 보존만)
  TROPONIN_UNSPECIFIED          : 종류 모름 → 보존만
  LOINC 는 04A 사양에 적힌 것만 사용(89579-7, 67151-1). 다른 LOINC 는 이름 판정으로.
산소포화도: 검사실 'oxygen saturation' 은 검체 종류가 확인될 때만 동맥혈(SAO2)·정맥혈(SVO2).
  fluid=Blood 는 동맥혈 근거가 아니다(v2 결함). 검체 종류는 같은 specimen_id 의 'specimen type' 행 값이 ART/VEN/MIX/CENTRAL VENOUS 일 때만.
  그 외 → O2SAT_BLOOD_SPECIMEN_UNKNOWN(값 보존, 동맥·정맥 전용 규칙 미연결). 맥박산소측정(SpO2)은 ED 활력 테이블에서 따로 온다.
  'specimen type' 이름·값 표기는 실데이터 대조 전 가정(UNVERIFIED_LABEL_PATTERN) — PHASE C 에서 d_labitems·value 분포로 확인 필요.
"""
from __future__ import annotations

import re

HS_RX = re.compile(r"high[- ]?sens|\bhs[- ]?c?tn|\bhs[- ]?troponin|\bhstn|\bhs-?ctn", re.I)
TNI_RX = re.compile(r"troponin[- ]?i\b|\bc?tn[- ]?i\b", re.I)
TNT_RX = re.compile(r"troponin[- ]?t\b|\bc?tn[- ]?t\b", re.I)
TROP_ANY = re.compile(r"troponin|\bc?tn[it]\b|\bhs-?c?tn", re.I)
LOINC_TROP = {"89579-7": "TROPONIN_I_HS", "67151-1": "TROPONIN_T_HS"}    # 04A lab_concepts.yaml 그대로
O2SAT_LAB_RX = re.compile(r"^\s*oxygen saturation\s*$", re.I)
SPECIMEN_TYPE_RX = re.compile(r"^\s*specimen type\s*$", re.I)
SPECIMEN_VALUE = {"ART": "ARTERIAL", "VEN": "VENOUS", "MIX": "MIXED_VENOUS", "CENTRAL VENOUS": "CENTRAL_VENOUS"}
O2SAT_CONCEPT = {"ARTERIAL": "SAO2", "VENOUS": "SVO2", "MIXED_VENOUS": "SVO2", "CENTRAL_VENOUS": "SVO2"}
TROPONIN_CONCEPTS = ("TROPONIN_I_HS", "TROPONIN_T_HS", "TROPONIN_I", "TROPONIN_T", "TROPONIN_UNSPECIFIED")


def troponin_concept(label: str | None, loinc: str | None = None) -> tuple[str | None, str]:
    """(개념, 근거). 트로포닌 검사가 아니면 (None, '')."""
    lab = label or ""
    if loinc and loinc in LOINC_TROP:
        return LOINC_TROP[loinc], f"LOINC:{loinc}"
    if not TROP_ANY.search(lab):
        return None, ""
    hs = bool(HS_RX.search(lab))
    i, t = bool(TNI_RX.search(lab)), bool(TNT_RX.search(lab))
    if i and t:
        return "TROPONIN_UNSPECIFIED", "LABEL_BOTH_I_AND_T"
    kind = "I" if i else "T" if t else None
    if kind is None:
        return "TROPONIN_UNSPECIFIED", "LABEL_TYPE_UNKNOWN" + (":HS_MARK" if hs else "")
    return (f"TROPONIN_{kind}_HS", "LABEL_HS_AND_TYPE") if hs else (f"TROPONIN_{kind}", "LABEL_TYPE_ONLY_HS_UNKNOWN")


def specimen_of(value: str | None) -> str:
    v = (value or "").strip().upper().rstrip(".").strip()
    return SPECIMEN_VALUE.get(v, "UNKNOWN")


def specimen_index(labevents: list, items: dict) -> dict:
    """specimen_id → 검체 종류(같은 specimen_id 에 'specimen type' 행이 둘 이상이고 값이 다르면 CONFLICT)."""
    out = {}
    for r in labevents:
        lab = items.get(r.get("itemid"), {})
        if not SPECIMEN_TYPE_RX.match(lab.get("label") or ""):
            continue
        sid = r.get("specimen_id")
        if not sid:
            continue
        s = specimen_of(r.get("value"))
        out[sid] = s if out.get(sid) in (None, s) else "CONFLICT"
    return out


def o2sat_concept(label: str | None, specimen: str | None) -> tuple[str | None, str]:
    if not O2SAT_LAB_RX.match(label or ""):
        return None, ""
    sp = specimen or "UNCHECKED"
    c = O2SAT_CONCEPT.get(sp)
    return (c, f"SPECIMEN:{sp}") if c else ("O2SAT_BLOOD_SPECIMEN_UNKNOWN", f"SPECIMEN:{sp}")
