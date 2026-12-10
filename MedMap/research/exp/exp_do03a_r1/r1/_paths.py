"""EXP-DO-03A-R1 import 경로 설정(파일 I/O 없음 — sys.path 조작만). 재사용 폴더에 바이트코드 캐시를 만들지 않는다.

재사용(수정 없이 import, 읽기 전용)
  - exp_do03a_multidisease/md03a/*      : 질병 모듈 엔진·통합기(M1/M2/M3)·M0 기준선·판단층 KG
  - exp_do02b_ontology/ontology/*       : OntologyStore·build_patient_kg·to_m3_inputs·검증기
  - exp_do02_common/contract.py         : 기존 공통 계약(ClinicalEvidence) — R1 계약 v2 의 양방향 어댑터 대상
  - exp_do01b_coexistence/*             : relations.yaml(FREEZE)·coexistence_audit·provenance.py
  - exp_do01_overshadowing/*            : run_dev_pilot(real_cases·T0/T1·방문 선택)·asof_adapter
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # exp_do03a_r1
EXP = ROOT.parent                                    # exp/
WT = EXP.parent                                      # worktree 루트
D03A = EXP / "exp_do03a_multidisease"
D02B = EXP / "exp_do02b_ontology"
D02A = EXP / "exp_do02a_temporal_extraction"
D01B = EXP / "exp_do01b_coexistence"
D01A = EXP / "exp_do01_overshadowing"
GE_DIR = EXP / "exp01b_graph_engine"
COMMON = EXP / "exp_do02_common"
KNOWLEDGE = ROOT / "knowledge"
RG_DIR = WT / ".research-guardian" / "experiments" / "EXP-DO-03A-R1"
APPROVAL = ROOT / "governance" / "approvals" / "USER_APPROVAL_EXP-DO-03A-R1.json"
SEALED_ROOT = Path.home() / "medmap_exp_do03a_r1_sealed"

for _d in (D03A, D02B, COMMON, D01B, D01A, GE_DIR, ROOT):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))


def load_03a_scenarios():
    """03A 합성 시나리오 모듈을 파일 경로로 로드(다른 실험 폴더의 같은 이름 'scenarios' 모듈과 충돌 방지)."""
    import importlib.util
    name = "do03a_synthetic_scenarios"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, D03A / "scenarios" / "synthetic_scenarios.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
