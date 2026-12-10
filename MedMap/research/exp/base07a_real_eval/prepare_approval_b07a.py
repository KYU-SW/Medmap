"""BASE-07A 승인 '초안'(관문은 초안을 읽지 않음). 승인 문구·확인 시각은 비워 둔다 — 사용자가 직접 governance/USER_APPROVAL_BASE-07A.json 으로 만든다.
데이터 이용·기관·연구윤리는 프로젝트 기록(exp/project_governance/PROJECT_DATA_GOVERNANCE.json, 사용자 생성)으로 확인(PROJECT_RECORD) — 실험마다 다시 묻지 않음."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_b07a as GB  # noqa: E402

G = GB.G
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "MIMIC-IV ED 성인 첫 방문(Ext-PE TEST·RENAL07 보류 제외) 신기능 개발 코호트: 가용성 v3, 독립 KDIGO·기존 논문 기준선 재구현과 MedMap(K_B06) 규칙 판정 일치도, "
                "BASE-05 검토·BASE-06 선택 동작(연구용 가설). 진단 정확도 정답 없음(NOT_EVALUABLE). 신규 모집·임상 적용 없음.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"], "allowed_timepoints": list(G.REQUESTED["timepoints"]),
     "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "differences_from_BASE-04-AVAIL": ["코호트: Ext-PE DEV 한정 → MIMIC-IV ED 성인 첫 방문 전체(Ext-PE TEST·RENAL07 보류 제외)", "edstays stay_id 추가(같은 시각 방문 중복 제거)",
                                        "diagnoses_icd: 투석 코드 + index 입원 AKI 코드(탐색용 일치도만)", "환자 단위 계산 결과를 봉인 폴더에 저장(공개는 가림 집계만)"],
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "PROJECT_RECORD", "project_record_sha256": GB.GP.sha(GB.GP.RECORD) if GB.GP.RECORD.is_file() else None},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG) if G.PREREG.is_file() else None}
out = G.GOV / "USER_APPROVAL_DRAFT_B07A.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
