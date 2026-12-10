"""BASE-03-AVAIL 승인 '초안' 생성(관문은 초안을 읽지 않음). 승인 항목은 비워 둔다 — 사용자가 검토 후 직접
governance/USER_APPROVAL_BASE-03-AVAIL.json 으로 저장하고 approved_by·user_statement·user_confirmed_at·data_use_conditions.confirmed_by_user·institution_irb 를 작성한다."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_avail as GA  # noqa: E402

G = GA.G
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "Ext-PE DEV 환자의 신기능 자료(크레아티닌 반복·기저치·eGFR 보고·UACR·요검사·전해질·투석 진단 코드) 가용성 집계와 AKI·CKD 기준 적용 가능 환자 수. 진단 성능 평가 아님. TEST 미사용.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"], "allowed_timepoints": list(G.REQUESTED["timepoints"]),
     "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "UNCONFIRMED", "evidence_ref": ""},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG) if G.PREREG.is_file() else None}
out = G.GOV / "USER_APPROVAL_DRAFT_AVAIL.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
