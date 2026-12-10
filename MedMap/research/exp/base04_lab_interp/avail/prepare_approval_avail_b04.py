"""BASE-04-AVAIL 승인 '초안'(관문은 초안을 읽지 않음). 승인·확인 항목은 비워 둔다 — 이전 실험(EXP-DO-08·BASE-03-AVAIL)의 기관·IRB 값을 복사하지 않는다.
사용자가 직접 governance/USER_APPROVAL_BASE-04-AVAIL.json 으로 저장하면서 approved_by·user_statement·user_confirmed_at·data_use_conditions.confirmed_by_user·
institution_irb(이번 범위에 대해 직접 확인한 내용)를 작성한다."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_avail_b04 as GA  # noqa: E402

G = GA.G
d = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "", "user_statement": "", "user_confirmed_at": "",
     "_user_statement_to_type": G.STATEMENT,
     "purpose": "Ext-PE DEV 환자의 신기능 검사 자료 가용성 v2(A 기록~H 중증도 평가 가능, ED 24시간 판단 대 입원 전체 사후 평가 분리) + v1 지표 같은 행 재계산(전후 비교). 진단 성능 평가 아님. TEST 미사용.",
     "allowed_datasets": list(G.REQUESTED["datasets"]), "allowed_cohort": G.REQUESTED["cohort"], "allowed_timepoints": list(G.REQUESTED["timepoints"]),
     "allowed_outputs": list(G.REQUESTED["outputs"]), "not_allowed": list(G.FORBIDDEN_REQUIRED),
     "differences_from_BASE-03-AVAIL": ["labevents 읽는 열 추가: value·valueuom·ref_range_lower·ref_range_upper", "itemid 추가: Cl 50902·BUN 52647·UPCR 51099·요 알부민 51069·요 RBC 51493·요 WBC 51516·혈액가스 pH 50820·pCO2 50818·total CO2 50804",
                                        "patients(나이·성별) 추가", "edstays hadm_id·outtime, admissions dischtime 추가(입원 전체 사후 평가 틀)", "단위 문자열·정성 결과 용어 빈도(행 수, 가림 적용) 추가"],
     "data_use_conditions": {"confirmed_by_user": None, "doc_sha256": G.sha(G.DUC)},
     "institution_irb": {"status": "PROJECT_RECORD", "project_record_sha256": None,
                         "_note": "2026-11-30 승인 체계 정정: 기관·연구윤리·데이터 이용 조건은 프로젝트 기록(exp/project_governance/PROJECT_DATA_GOVERNANCE.json, 사용자 생성)으로 확인. sha 는 기록 생성 후 채움"},
     "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None, "prereg_sha256": G.sha(G.PREREG) if G.PREREG.is_file() else None}
out = G.GOV / "USER_APPROVAL_DRAFT_AVAIL_B04.json"
out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"DRAFT_WRITTEN {out.name} (승인 아님)")
