"""EXP-DO-08 승인 '초안' 생성(관문은 초안을 읽지 않음). 계산 항목만 채우고 승인 항목은 비워 둔다.
사용자가 검토 후 직접 governance/USER_APPROVAL_EXP-DO-08.json 으로 저장하고 approved_by·user_statement·user_confirmed_at·
data_use_conditions.confirmed_by_user·institution_irb 를 작성한다(에이전트는 승인 파일을 쓰지 않는다)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_08 as G8  # noqa: E402

G = G8.G
s7 = json.loads((G8.HERE.parent / "exp_do07_timing_cohort/governance/USER_APPROVAL_EXP-DO-07.json").read_text(encoding="utf-8"))
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "Ext-PE DEV 환자 단위 교차검증 진단 성능 비교(CDSS·MedMap·FLAT·M_ADI·로지스틱·LightGBM)와 실패 원인 집계. TEST 미사용.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"],
     "allowed_timepoints": list(G.REQUESTED["timepoints"]), "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "UNCONFIRMED", "evidence_ref": "", "_reference_EXP-DO-07_value": s7["institution_irb"]},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG)}
out = G.GOV / "USER_APPROVAL_DRAFT_08.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
