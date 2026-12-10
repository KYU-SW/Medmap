"""EXP-DO-03A import 경로 설정(파일 I/O 없음 — sys.path 조작만).

재사용(수정 없이 import, 읽기 전용)
  - exp_do02_common/contract.py            : ClinicalEvidence 등 공통 계약(코디네이터 소유, 수정 금지)
  - exp_do02b_ontology/ontology/*          : 스키마(57 개념 종류·41 관계), OntologyStore, build_patient_kg, query, validators, m3m4_adapter
  - exp_do01b_coexistence/*                : relations.yaml(46관계, FREEZE), coexistence_audit(M3), baseline_m1(M4 PCT), knowledge_loader
  - exp_do01_overshadowing/*               : asof_adapter(AsOfInput·Hypothesis), do01_baselines.baseline_a(M0a)
  - exp01b_graph_engine/graph_engine.py    : MedGraph·EvidenceRecord·eval_disease(union-find 묶음), assess_working_dx
재사용 폴더에 바이트코드 캐시를 만들지 않는다(쓰기 범위 보호).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # exp_do03a_multidisease
EXP = ROOT.parent                                    # exp/
D02B = EXP / "exp_do02b_ontology"
D01B = EXP / "exp_do01b_coexistence"
D01A = EXP / "exp_do01_overshadowing"
GE_DIR = EXP / "exp01b_graph_engine"
COMMON = EXP / "exp_do02_common"
MODULE_DIR = ROOT / "disease_modules"

for _d in (D02B, COMMON, D01B, D01A, GE_DIR):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
