"""BASE-07B2 승인 '초안'(관문은 초안을 읽지 않음). 승인 문구·확인 시각은 비워 둔다 — 사용자가 직접 governance/USER_APPROVAL_BASE-07B2.json 으로 만든다.
데이터 이용·기관·연구윤리는 프로젝트 기록(exp/project_governance/PROJECT_DATA_GOVERNANCE.json, 사용자 생성)으로 확인(PROJECT_RECORD) — 실험마다 다시 묻지 않음."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_b07b2 as GB  # noqa: E402

G = GB.G
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "BASE-07A 개발 표본(2,000명·150명, 같은 선정 규칙) 재사용 — BASE-07B 결함 수정 전후 비교(CKD 기준 분리·보고 eGFR 분류·원인 분류 12종·해석 불가 근거·근거 추적·안전성 평가 가능 여부·소변량 후보). "
                "규칙 구현 일치도·동작 비교(진단 정확도 아님). 신규 모집·임상 적용 없음.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"], "allowed_timepoints": list(G.REQUESTED["timepoints"]),
     "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "differences_from_BASE-07A": ["새 코호트 없음 — BASE-07A 표본 재사용(검사 원자료는 표본 후보 8,000명만 메모리에)", "diagnoses_icd 읽지 않음",
                                   "가용성 v3 코호트 집계 없음", "BASE-07B 수정 모듈(보고 층) 추가 계산 — 엔진 무변경"],
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "PROJECT_RECORD", "project_record_sha256": GB.GP.sha(GB.GP.RECORD) if GB.GP.RECORD.is_file() else None},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG) if G.PREREG.is_file() else None}
out = G.GOV / "USER_APPROVAL_DRAFT_B07B2.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
