"""BASE-02 매핑표. 기존 표는 읽기만(TRACK B mm2_* JSON, 04A lab_concepts.yaml) — 원본 SHA 를 기록한다.

엔진 개념 대응은 최소·보수적으로만 둔다(EXACT 는 개념 정의와 원천 의미가 같다고 연구자가 판단한 경우 — 임상 검수 전, UNVALIDATED):
  DDXPlus E_66(유의한 숨참·호흡곤란) → MM:CC_DYSPNEA (02B 정의: Dyspnea, HPO HP:0002094)
  DDXPlus E_201(기침)                → MM:CC_COUGH
  DDXPlus E_45(객혈)                 → MM:CC_HEMOPTYSIS
그 밖의 DDXPlus 문항은 'DDXPLUS:E_xx' 표준 코드 연결(STANDARD_ONLY) — 엔진이 이해하지 못한다.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache

import b02paths as _paths

DDXPLUS_TO_ENGINE = {"E_66": ("MM:CC_DYSPNEA", "Symptom"), "E_201": ("MM:CC_COUGH", "Symptom"), "E_45": ("MM:CC_HEMOPTYSIS", "Symptom")}
ENGINE_BASIS = "BASE-02 DDXPLUS_TO_ENGINE(연구자 판단, 02B 개념 정의 대조, 임상 검수 전)"

# DDXPlus 문항 종류(개념 종류 결정용). 목록 밖은 Symptom 기본값(provenance 에 '미검토 기본값' 표시).
DDX_FAMILY = {"E_25", "E_26", "E_28", "E_29", "E_86", "E_87", "E_165"}
DDX_LIFESTYLE = {"E_61", "E_62", "E_78", "E_79", "E_191"}
DDX_MEDICATION = {"E_10", "E_15", "E_149", "E_184"}
DDX_HISTORY = {"E_8", "E_69", "E_71", "E_104", "E_105", "E_106", "E_107", "E_113", "E_123", "E_124", "E_197"}

# 신체검사(의사 입력) 코드 → 엔진 개념. 그 외는 보존만.
EXAM_TO_ENGINE = {"UNILATERAL_LEG_SWELLING": ("MM:UNILATERAL_LEG_PAIN_OR_SWELLING", "Sign")}

FAMILY_WORDS = re.compile(r"엄마|어머니|아빠|아버지|부모|아들|딸|남편|아내|와이프|형|누나|언니|오빠|동생|할머니|할아버지|손주|손녀|손자|가족|부인")


def _sha(p) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@lru_cache(None)
def track_b_symptom_map() -> tuple[dict, str]:
    p = _paths.TRACK_B_MAPPINGS / "mm2_symptom_ddxplus.json"
    return json.loads(p.read_text(encoding="utf-8"))["symptoms"], _sha(p)


@lru_cache(None)
def track_b_history_map() -> tuple[dict, str]:
    p = _paths.TRACK_B_MAPPINGS / "mm2_history_profile_ddxplus.json"
    return json.loads(p.read_text(encoding="utf-8"))["history"], _sha(p)


@lru_cache(None)
def lab_concepts() -> tuple[dict, str]:
    """04A lab_concepts.yaml: 개념 → LOINC 목록·UCUM. 반환 ({개념: {...}}, sha)."""
    import yaml
    p = _paths.LAB_CONCEPTS_YAML
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    body = d.get("lab_concepts") or d.get("concepts") or d
    return {k: v for k, v in body.items() if isinstance(v, dict)}, _sha(p)


def lab_concept_of(test_code: str) -> tuple[str | None, str]:
    """검사 코드 → 04A 검사 개념. 'LOINC:2160-0' 또는 개념 이름('CREATININE'). 없으면 (None, 사유)."""
    lc, _sha_ = lab_concepts()
    code = (test_code or "").strip()
    if code.upper() in lc:
        return code.upper(), "LAB_CONCEPT_NAME"
    if code.upper().startswith("LOINC:"):
        loinc = code.split(":", 1)[1]
        hits = [k for k, v in lc.items() if loinc in (v.get("loinc") or [])]
        if len(hits) == 1:
            return hits[0], "LOINC_IN_04A_LAB_CONCEPTS"
        return None, "LOINC_NOT_IN_04A" if not hits else "LOINC_AMBIGUOUS"
    return None, "TEST_CODE_UNRECOGNIZED"


def ddx_concept_type(eid: str) -> tuple[str, str]:
    if eid in DDXPLUS_TO_ENGINE:
        return DDXPLUS_TO_ENGINE[eid][1], "ENGINE_TABLE"
    if eid in DDX_FAMILY:
        return "FamilyHistory", "BASE02_LIST"
    if eid in DDX_LIFESTYLE:
        return "LifestyleFactor", "BASE02_LIST"
    if eid in DDX_MEDICATION:
        return "Medication", "BASE02_LIST"
    if eid in DDX_HISTORY:
        return "MedicalHistory", "BASE02_LIST"
    return "Symptom", "DEFAULT_SYMPTOM_UNREVIEWED"
