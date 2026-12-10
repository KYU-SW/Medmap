"""BASE-02 import 경로. 기존 연구·제품·TRACK B 코드는 읽기 전용으로 import 한다(수정 없음)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
# 공개 저장소(GitHub)판: 같은 저장소의 MedMap/code 를 먼저 쓰고, 없으면 개발 PC 경로. 환경변수로 덮어쓸 수 있다.
_REPO_CODE = EXP.parents[1] / "code"                                   # MedMap/research/exp → MedMap/code
PRODUCT_ROOT = Path(os.environ.get("MEDMAP_PRODUCT_ROOT") or (_REPO_CODE if (_REPO_CODE / "medmap").is_dir() else Path.home() / "medmap"))   # 제품 저장소(medmap/ 패키지·DDXPlus 문항 데이터) — import·읽기만
_REPO_MAPPINGS = _REPO_CODE / "integration/medmap_integration/mappings"
TRACK_B_MAPPINGS = Path(os.environ.get("MEDMAP_TRACK_B_MAPPINGS") or (_REPO_MAPPINGS if _REPO_MAPPINGS.is_dir() else Path.home() / "medmap-worktrees/cdss-integration/integration/medmap_integration/mappings"))   # 읽기만
LAB_CONCEPTS_YAML = EXP / "exp_do04a_knowledge_extension/knowledge/lab_concepts.yaml"

for p in (EXP / "exp_do02_common", EXP / "exp_do03a_r1", EXP / "exp_do04_r1_step3", EXP / "exp_do06_utilization", EXP / "exp_do07_timing_cohort",
          EXP / "exp_do04_patient_kg_reasoning", EXP / "hybrid_reassessment_v1", HERE, PRODUCT_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
