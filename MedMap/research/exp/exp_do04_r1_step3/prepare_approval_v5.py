"""승인 파일 초안 생성(사용자 실행용). 계산 가능한 항목(해시·범위·금지 목록)만 채우고, 사용자만 판단·서명할 항목은 비워 둔다.
출력: governance/USER_APPROVAL_DRAFT_v5.json — 관문은 이 파일을 읽지 않는다. 사용자가 검토·작성 후 직접 USER_APPROVAL_EXP-DO-04-R1_v5.json 으로 저장한다.
사용자만 채울 항목: approved_by("user"), user_statement(STATEMENT 문구), user_confirmed_at, data_use_conditions.confirmed_by_user(true),
institution_irb.status·evidence_ref(기관 확인 결과 — 확인 안 됐으면 UNCONFIRMED 로 두면 관문이 거부한다)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import governance_v5 as G  # noqa: E402

d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT,
     "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"],
     "allowed_timepoints": list(G.REQUESTED["timepoints"]), "allowed_outputs": list(G.REQUESTED["outputs"]),
     "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "UNCONFIRMED", "evidence_ref": ""},
     "frozen_sha256": G.sha(G.FROZEN), "prereg_sha256": G.sha(G.PREREG),
     "_user_statement_to_type": G.STATEMENT}
out = G.GOV / "USER_APPROVAL_DRAFT_v5.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님 — 사용자 작성 항목 5개 비어 있음)")
