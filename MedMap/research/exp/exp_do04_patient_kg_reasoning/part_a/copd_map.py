"""EXP-DO-04 담당 A: COPD 코드 투영(MAP-0 / MAP-1 / MAP-2). md04 는 project() 만 쓴다(INTERFACES.md §2).

변형
  MAP-0  03A-R1 LOCAL_TERM_CONFIRMED 그대로(엄격). R1 r1/copd_mapping.StandardMappingTable 을 import 해 같은 결과를 낸다(R1 코드 수정 없음).
  MAP-1  공식 자료에서 확인된 매핑 + 출처 검증된 질병군 포함 관계(knowledge/copd_icd9_mapping.json, tools/build_copd_icd9_mapping.py 로 생성).
         relation ∈ {EXACT, SUBTYPE_OF_COPD, CODE_INCLUDES_COPD_AS_INDEX_TERM} 이고 needs_extra_condition=False 일 때만 MM:COPD 로 투영.
         EXACT 가 아닌 투영은 mapping_status='GROUP_INCLUSION_SOURCE_VERIFIED' 로 표시한다(정확 일치로 바꾸지 않음).
  MAP-2  01A 연구자 정의 목록(ICD-10 J44*, ICD-9 4912*·496 — R1 _is_01a_copd). 민감도 분석 전용 — 주 분석 승격 금지.
         relation 은 표의 관계를 바꾸지 않고 그대로 돌려준다(RELATED 를 EXACT 로 바꾸지 않음).
반환: project(system, code, variant) -> (target | None, relation, evidence: dict)
import 시 파일 I/O 없음(표는 처음 호출할 때 읽는다). 이 모듈은 공식 원본(MRCONSO·RF2·다운로드)을 열지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
R1_ROOT = EXP / "exp_do03a_r1"
MAPPING_PATH = HERE / "knowledge" / "copd_icd9_mapping.json"
VARIANTS = ("MAP-0", "MAP-1", "MAP-2")
RELATIONS = ("EXACT", "SUBTYPE_OF_COPD", "CODE_INCLUDES_COPD_AS_INDEX_TERM", "BROADER_THAN_COPD", "RELATED_ONLY", "UNVERIFIED")
COPD_TARGET = "MM:COPD"
SENSITIVITY_LABEL = "민감도 전용(MAP-2) — 01A 연구자 정의 목록, 공식 매핑 아님. 주 분석에 쓰지 않는다"
_R1_LINK_TO_RELATION = {"EXACT_SAME_CONCEPT": "EXACT", "SUBTYPE_LOCAL_ISA": "SUBTYPE_OF_COPD", "BROADER_THAN_DISEASE": "BROADER_THAN_COPD",
                        "UNVERIFIED": "UNVERIFIED"}
RECORD_KINDS = ("COPD_DIAGNOSIS_RECORD", "COPD_SUSPECTED_RECORD", "COPD_RELATED_PHENOTYPE", "NOT_PROJECTED_CODE_PRESERVED")
TEMPORAL_ROLES = ("PAST_HISTORY", "CURRENT_ENCOUNTER_RECORD", "AFTER_AS_OF_EXCLUDED", "TIME_UNKNOWN")


def _r1():
    if str(R1_ROOT) not in sys.path:
        sys.path.insert(0, str(R1_ROOT))
    from r1 import copd_mapping as CM          # 읽기 전용 import(_paths 가 03A·02B·공통 계약 경로를 sys.path 에 넣음)
    return CM


@lru_cache(maxsize=1)
def r1_table():
    return _r1().StandardMappingTable()


@lru_cache(maxsize=1)
def mapping_table() -> dict:
    raw = MAPPING_PATH.read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    doc["_sha256"] = hashlib.sha256(raw).hexdigest()
    doc["_by_key"] = {(r["system"], r["code"]): r for r in doc["rows"]}
    doc["_pheno"] = {(r["system"], r["code"]): r for r in doc["phenotype_rows"]}
    return doc


def normalize(system: str, code: str) -> tuple[str, str, str]:
    """(체계, 점 표기, 점 없는 표기). ICD 진단 코드만 다룬다: 점이 없으면 앞 3자리 뒤에 점을 넣는다(ICD-9 시술 코드는 대상 아님)."""
    s = {"ICD9": "ICD9CM", "ICD-9-CM": "ICD9CM", "ICD10": "ICD10CM", "ICD-10-CM": "ICD10CM"}.get(system.upper(), system.upper())
    c = code.strip().upper()
    if s in ("ICD9CM", "ICD10CM"):
        nd = c.replace(".", "")
        dotted = nd if len(nd) <= 3 else nd[:3] + "." + nd[3:]
        return s, dotted, nd
    return s, c, c


def project(system: str, code: str, variant: str) -> tuple[str | None, str, dict]:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant} (허용 {VARIANTS})")
    s, dotted, nd = normalize(system, code)
    T = mapping_table()
    pheno = T["_pheno"].get((s, dotted))
    if pheno is not None:                       # 표현형(HPO): 어떤 변형에서도 질병 보유로 투영하지 않는다
        return None, pheno["relation_to_copd"], {"variant": variant, "relation": pheno["relation_to_copd"], "projected": False,
                                                 "record_kind": "COPD_RELATED_PHENOTYPE", "mapping_status": "RELATED_PHENOTYPE_NOT_DISEASE",
                                                 "reason": pheno["decision_reason"], "sensitivity_only": variant == "MAP-2",
                                                 "table_sha256": T["_sha256"]}
    row = T["_by_key"].get((s, dotted))
    if variant == "MAP-0":
        if s not in ("ICD9CM", "ICD10CM"):
            return None, "UNVERIFIED", {"variant": variant, "relation": "UNVERIFIED", "projected": False, "reason": "R1 표 대상 체계 아님"}
        m = r1_table().lookup(s, nd, "LOCAL_TERM_CONFIRMED")
        rel = _R1_LINK_TO_RELATION[m.link]
        return m.target, rel, {"variant": variant, "relation": rel, "projected": m.target is not None, "r1_link": m.link,
                               "r1_evidence": [list(x) for x in m.evidence], "r1_reason": m.reason, "r1_table_sha256": r1_table().sha256,
                               "mapping_status": "EXACT_MATCH" if m.target else "UNMAPPED", "sensitivity_only": False,
                               "source": "03A-R1 LOCAL_TERM_CONFIRMED(UMLS CUI 동일성·SNOMED IS_A)"}
    if row is None:
        rel = "UNVERIFIED"
        base = {"variant": variant, "relation": rel, "reason": "NOT_IN_PART_A_TABLE", "table_sha256": T["_sha256"], "evidence": []}
    else:
        rel = row["relation_to_copd"]
        base = {"variant": variant, "relation": rel, "needs_extra_condition": row["needs_extra_condition"], "extra_condition": row["extra_condition"],
                "copd_type": row["copd_type"], "decision_reason": row["decision_reason"], "evidence": row["evidence"],
                "exacerbation_in_code": row["record_semantics"]["exacerbation_in_code"],
                "exacerbation_temporal_rule": row["record_semantics"]["exacerbation_temporal_rule"], "table_sha256": T["_sha256"]}
    if variant == "MAP-1":
        proj = row is not None and row["map_variant_membership"]["MAP-1"]["projected"]
        status = "EXACT_MATCH" if (proj and rel == "EXACT") else ("GROUP_INCLUSION_SOURCE_VERIFIED" if proj else "NOT_PROJECTED")
        return (COPD_TARGET if proj else None), rel, {**base, "projected": proj, "mapping_status": status, "sensitivity_only": False}
    cm = _r1()
    proj = s in ("ICD9CM", "ICD10CM") and cm._is_01a_copd(s, nd)
    return (COPD_TARGET if proj else None), rel, {**base, "projected": proj, "sensitivity_only": True, "primary_analysis_allowed": False,
                                                  "label": SENSITIVITY_LABEL, "mapping_status": "RESEARCHER_DEFINED" if proj else "NOT_PROJECTED",
                                                  "projection_basis": "01A is_copd(R1 copd_mapping._is_01a_copd)"}


def record_status(system: str, code: str, variant: str, available_at: datetime | None, as_of: datetime, *,
                  same_encounter: bool = False, documented_as: str = "CODE_RECORDED") -> dict:
    """진단 기록 1건의 해석 필드. documented_as: CODE_RECORDED(코드 표 기록) / SUSPECTED(의사 의심 기록).
    - 표현형(HPO) → COPD_RELATED_PHENOTYPE(질병 보유 아님)
    - 투영 안 된 코드 → NOT_PROJECTED_CODE_PRESERVED(원 코드 보존, COPD 부재 아님)
    - 악화 동반 코드(491.21·J44.1 등)가 판단 시점 이전 기록이면 PAST_EXACERBATION_RECORD. 현재 악화 가설은 코드에서 만들지 않는다
      (current_exacerbation_hypothesis 는 항상 False — 가설은 별도 입력으로만)."""
    if as_of.tzinfo is None or (available_at is not None and available_at.tzinfo is None):
        raise ValueError("시각은 tz-aware")
    target, rel, ev = project(system, code, variant)
    if ev.get("record_kind") == "COPD_RELATED_PHENOTYPE":
        kind = "COPD_RELATED_PHENOTYPE"
    elif target is None:
        kind = "NOT_PROJECTED_CODE_PRESERVED"
    elif documented_as == "SUSPECTED":
        kind = "COPD_SUSPECTED_RECORD"
    elif documented_as == "CODE_RECORDED":
        kind = "COPD_DIAGNOSIS_RECORD"
    else:
        raise ValueError(f"unknown documented_as {documented_as}")
    if available_at is None:
        trole = "TIME_UNKNOWN"
    elif available_at > as_of:
        trole = "AFTER_AS_OF_EXCLUDED"
    else:
        trole = "CURRENT_ENCOUNTER_RECORD" if same_encounter else "PAST_HISTORY"
    exac = None
    if ev.get("exacerbation_in_code") and trole in ("PAST_HISTORY", "CURRENT_ENCOUNTER_RECORD"):
        exac = "PAST_EXACERBATION_RECORD"
    return {"copd_record_kind": kind, "temporal_role": trole, "exacerbation_record": exac, "current_exacerbation_hypothesis": False,
            "relation": rel, "target": target, "variant": variant, "sensitivity_only": ev.get("sensitivity_only", False)}


__all__ = ["VARIANTS", "RELATIONS", "COPD_TARGET", "SENSITIVITY_LABEL", "project", "record_status", "normalize", "mapping_table", "r1_table"]
