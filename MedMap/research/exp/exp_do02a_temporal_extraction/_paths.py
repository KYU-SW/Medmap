"""EXP-DO-02A import 경로 설정(파일 I/O 없음 — sys.path 조작만).

재사용 대상(수정 없이 import)
  - exp_do02_common/contract.py          : ClinicalEvidence 등 공통 계약(코디네이터 소유)
  - exp01b_graph_engine/graph_engine.py   : EvidenceRecord · PatientRecord · Status
  - exp02_mimic_graph/mimic_adapter.py    : SEC_HEADER · report_sections · indication_section(판독문 섹션 분리, 순수 함수)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True        # 재사용 폴더(공통 계약·기존 엔진)에 캐시 파일을 만들지 않음(쓰기 범위 보호)
HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for _d in (HERE, EXP / "exp_do02_common", EXP / "exp01b_graph_engine", EXP / "exp02_mimic_graph"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
