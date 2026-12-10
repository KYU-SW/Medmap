"""EXP-DO-07 승인 '초안' 생성(관문은 초안을 읽지 않음). 계산 항목만 채우고, 승인 항목은 비워 둔다.
사용자가 검토 후 직접: governance/USER_APPROVAL_DRAFT_07.json → governance/USER_APPROVAL_EXP-DO-07.json 으로 저장하고 아래 항목을 작성한다.
  approved_by="user", user_statement=_user_statement_to_type 문구, user_confirmed_at=ISO 시각,
  data_use_conditions.confirmed_by_user=true, institution_irb = EXP-DO-04-R1 승인 파일의 값을 이 실험에 적용할지 사용자가 판단해 기재."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_07 as G7  # noqa: E402

G = G7.G
s3 = json.loads((G7.S3 / "governance/USER_APPROVAL_EXP-DO-04-R1_v5.json").read_text(encoding="utf-8"))
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "Ext-PE DEV 전체 코호트 규모·만성질환별 분포·영상 주문 어휘 감사(단계 1). 참조 라벨은 규모 집계에만, 성능 평가 없음.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"],
     "allowed_timepoints": list(G.REQUESTED["timepoints"]), "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "UNCONFIRMED", "evidence_ref": "", "_reference_EXP-DO-04-R1_value": s3["institution_irb"]},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG)}
out = G.GOV / "USER_APPROVAL_DRAFT_07.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
