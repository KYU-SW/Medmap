"""MedMap 프로젝트 단위 데이터·연구윤리 기록(2026-11-30, 사용자 지시 '연구 승인 체계 정정'). 실험마다 데이터 이용 조건·기관·IRB 확인을 반복하던 구조를 대신한다.

- 기록 파일: PROJECT_DATA_GOVERNANCE.json — **사용자가 초안(PROJECT_DATA_GOVERNANCE_DRAFT.json)에서 직접 만든다**(에이전트는 확인 항목을 채우지 않음)
- 실험 관문은 승인 파일의 institution_irb 에 {"status": "PROJECT_RECORD", "project_record_sha256": …} 를 적으면 이 기록으로 데이터 이용 조건(C05)·기관/연구윤리(C06)
  확인을 대신한다. 실험 범위(승인 문구·데이터셋·금지 목록·코드/사전 등록 해시·안전 시험·출력 격리)는 그대로 실험마다 확인한다.
- 재검토 조건(re_review_triggers)에 해당하는 실험은 이 기록을 재사용할 수 없다(예: 프로젝트 허용 목록 밖 데이터셋).
- 기록하지 않는 것: 받지 않은 IRB 승인·심의면제. 기관 자체 규정 미확인은 UNCONFIRMED 로 그대로 둔다.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORD = HERE / "PROJECT_DATA_GOVERNANCE.json"
DRAFT = HERE / "PROJECT_DATA_GOVERNANCE_DRAFT.json"
USER_STATEMENT = "나는 MedMap 프로젝트 데이터 이용·연구윤리 기록의 사실 항목을 직접 확인했다"


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(path: Path | None = None) -> dict | None:
    path = path or RECORD
    if not Path(path).is_file():
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_record(rec: dict | None, experiment_datasets: list, experiment_flags: dict | None = None) -> list:
    """프로젝트 기록 재사용 가능 여부 — 문제 목록(빈 목록 = 재사용 가능)."""
    if rec is None:
        return ["P01:no_project_record"]
    p = []
    if rec.get("confirmed_by_user") is not True or rec.get("user_statement") != USER_STATEMENT or not rec.get("confirmed_at"):
        p.append("P02:not_user_confirmed")
    acc = rec.get("data_access") or {}
    if acc.get("physionet_credentialed") is not True or acc.get("required_training_completed") is not True:
        p.append("P03:data_access_not_confirmed")
    allowed = rec.get("allowed_datasets") or []
    for d in experiment_datasets:
        if not any(d.startswith(a) for a in allowed):
            p.append(f"P04:dataset_outside_project:{d[:60]}")
    for k, v in (experiment_flags or {}).items():
        if v and k in (rec.get("re_review_triggers") or {}):
            p.append(f"P05:re_review_trigger:{k}")
    eth = rec.get("ethics") or {}
    if eth.get("irb_approval") not in ("NOT_OBTAINED", "OBTAINED") or eth.get("irb_exemption") not in ("NOT_OBTAINED", "OBTAINED"):
        p.append("P06:ethics_fields_invalid")
    if eth.get("blocking_requirement_identified") is not False:
        p.append("P07:blocking_requirement_or_unassessed")
    return p
