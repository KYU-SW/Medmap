"""ICD-9-CM COPD 매핑 04A 보완. 04 part_a 표(copd_icd9_mapping.json)·copd_map 은 수정하지 않고 감싼다.

04A 내부 식별자(04 이름과 혼동 방지):
  M4A-MAP0 = 04 'MAP-0'(03A-R1 LOCAL_TERM_CONFIRMED)   M4A-MAP1 = 04 'MAP-1'(공식 포함어·색인)
  M4A-MAP2 = M4A-MAP1 + 04A 추가 근거(아래 ADDED)        RSCH-SENS = 04 'MAP-2'(01A 연구자 정의 목록, 민감도 전용)
04A 추가 근거(ICD-10-CM FY2026 Tabular, 이번 세션 원문 확인):
  J44 'Other chronic obstructive pulmonary disease' includes: 'chronic obstructive bronchitis', 'chronic bronchitis with airway obstruction',
  'chronic bronchitis with emphysema', 'chronic emphysematous bronchitis'. J44.1 excludes2: 'COPD with acute bronchitis (J44.0)'.
  ICD-9-CM 491.2x 제목 'Obstructive chronic bronchitis …' 와 포함어(MTHICD9 ET: bronchitis with chronic airway obstruction / with emphysema /
  emphysematous) 가 J44 포함어와 같은 질병 개념 → 공식 분류 체계(ICD-10-CM)가 이 개념을 COPD 범주에 넣는다는 근거.
  성격: '두 공식 분류의 용어 일치'를 연구자가 대조한 것(공식 ICD-9↔SNOMED/ICD-10 맵 아님, GEM 연쇄 아님) → GROUP_INCLUSION, EXACT 아님.
미해결 유지: 492.x(폐기종) — ICD-10-CM 이 J43 으로 J44 밖에 둠(J44 excludes2 'emphysema without chronic bronchitis (J43.-)'),
  SNOMED 는 IS_A COPD 이지만 분류 체계 간 불일치 → 추가 임상 조건 필요. 493.2x·494·518.x 변화 없음.
"""
from __future__ import annotations

import importlib.util
import sys

from .loader import D04

ADDED = {
    "491.20": {"relation": "COPD_GROUP_INCLUSION", "basis": "ICD10CM26 J44 includes 'chronic obstructive bronchitis'/'chronic bronchitis with airway obstruction' ≡ ICD-9-CM 491.2 제목·포함어", "exacerbation_in_code": False},
    "491.22": {"relation": "COPD_GROUP_INCLUSION", "basis": "위와 같음 + ICD10CM26 J44.1 excludes2 'COPD with acute bronchitis (J44.0)'", "exacerbation_in_code": False,
               "note": "급성 기관지염 동반 — 현재 감염 상태를 판단 시점 사실로 쓰지 않음(과거 코드 기록)"},
}
UNRESOLVED = {"492", "492.0", "492.8"}
VARIANTS = ("M4A-MAP0", "M4A-MAP1", "M4A-MAP2", "RSCH-SENS")
_TO04 = {"M4A-MAP0": "MAP-0", "M4A-MAP1": "MAP-1", "RSCH-SENS": "MAP-2"}


def _cm():
    name = "do04_part_a_copd_map"
    if name not in sys.modules:
        p = D04 / "part_a" / "copd_map.py"
        sys.path.insert(0, str(p.parent))
        spec = importlib.util.spec_from_file_location(name, p)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def project(system: str, code: str, variant: str):
    if variant not in VARIANTS:
        raise ValueError(variant)
    if variant in _TO04:
        t, rel, ev = _cm().project(system, code, _TO04[variant])
        return t, rel, dict(ev, variant_04a=variant)
    t, rel, ev = _cm().project(system, code, "MAP-1")
    if t is None and system.upper().replace("-", "").startswith("ICD9") and code in ADDED:
        a = ADDED[code]
        return "MM:COPD", a["relation"], {"variant_04a": variant, "projected": True, "mapping_status": "GROUP_INCLUSION_04A",
                                          "basis": a["basis"], "exact": False, "source": "ICD10CM26", "record_kind": "DIAGNOSIS_CODE_RECORD"}
    return t, rel, dict(ev, variant_04a=variant, unresolved_04a=code in UNRESOLVED)
