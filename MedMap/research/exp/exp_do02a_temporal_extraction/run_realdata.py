"""EXP-DO-02A 실데이터 실행기 — 현재 실행 금지(승인 대기). 3중 게이트를 모두 통과해야만 원자료를 연다.

게이트(모두 필요, 하나라도 없으면 거부하고 원자료를 열지 않음)
  G1 명시 플래그 --i-confirm-real-data-access
  G2 Research Guardian: .research-guardian/experiments/EXP-DO-02A/manifest.yaml 의 review_status 가 RUN 이고 protocol.lock.json 존재
  G3 실제 사용자 승인 증적: approvals/USER_APPROVAL_EXP-DO-02A.json
       {approved_by:"user", user_confirmed_at:<ISO>, scope_sha256, protocol_sha256, token_sha256}
     + 환경변수 MEDMAP_DO02A_APPROVAL_TOKEN 의 sha256 == token_sha256 (사용자가 직접 설정)
     + scope 파일·PROTOCOL_REALDATA_DRAFT.md 의 현재 SHA 가 승인 당시 값과 같아야 함(승인 후 변경 금지)
  추가: data_guard 가 설치된 프로세스(테스트)에서는 무조건 거부. 출력은 ~/medmap_exp_do02a_sealed/ 아래만.
기존 승인 자동 적용 금지: 01A/01B 승인은 이 실험에 쓰지 않는다.

실행 시 증적(run_manifest.json): 실행·관련 소스·지식(개념 사전)·프로토콜·manifest SHA, 온톨로지 버전, 명령, 환경,
  시작·종료, 승인 상태, 범위(scope SHA), 독립 검증 상태(NOT_DONE).
범위 파일(scope JSON): {"dataset": ..., "documents": [{"source_id", "patient_key", "decision_time", "reference_role"?,
  "same_encounter_as_decision"?}]} — 표본 추출(sampling.py) 결과에서 로컬로 만든다.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXP_ID = "EXP-DO-02A"
MANIFEST = REPO / ".research-guardian" / "experiments" / EXP_ID / "manifest.yaml"
LOCK = REPO / ".research-guardian" / "experiments" / EXP_ID / "protocol.lock.json"
APPROVAL = HERE / "approvals" / f"USER_APPROVAL_{EXP_ID}.json"
PROTOCOL = HERE / "PROTOCOL_REALDATA_DRAFT.md"
SEALED_OUT = Path.home() / "medmap_exp_do02a_sealed"
DL = Path("<WINDOWS_HOME>/Downloads")
SOURCES = {
    "mimic_radiology": (DL / "mimic_raw/mimic-iv-note_2.2/note/radiology.csv.gz", "RADIOLOGY_REPORT"),
    "mimic_discharge": (DL / "mimic_raw/mimic-iv-note_2.2/note/discharge.csv.gz", "DISCHARGE_SUMMARY"),
}


class GateRefused(PermissionError):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def check_gates(flag: bool, scope_path: Path | None, *, manifest: Path = MANIFEST, lock: Path = LOCK,
                approval: Path = APPROVAL, protocol: Path = PROTOCOL, env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    sys.path.insert(0, str(HERE))
    import data_guard
    if data_guard.installed():
        raise GateRefused("GUARD_ACTIVE: real-data runner cannot run inside a guarded (test) process")
    if not flag:
        raise GateRefused("G1_NO_FLAG: --i-confirm-real-data-access is required")
    if not manifest.exists():
        raise GateRefused("G2_NO_MANIFEST")
    m = re.search(r"^\s*review_status:\s*['\"]?([A-Z_]+)", manifest.read_text(encoding="utf-8"), re.M)
    if not m or m.group(1) != "RUN":
        raise GateRefused(f"G2_NOT_RUN: review_status={m.group(1) if m else None}")
    if not lock.exists():
        raise GateRefused("G2_NO_PROTOCOL_LOCK")
    if not approval.exists():
        raise GateRefused("G3_NO_USER_APPROVAL_FILE")
    ap = json.loads(approval.read_text(encoding="utf-8"))
    if str(ap.get("approved_by", "")).strip().lower() != "user" or not ap.get("user_confirmed_at"):
        raise GateRefused("G3_APPROVAL_NOT_BY_USER")
    tok = env.get("MEDMAP_DO02A_APPROVAL_TOKEN")
    if not tok or hashlib.sha256(tok.encode()).hexdigest() != ap.get("token_sha256"):
        raise GateRefused("G3_TOKEN_MISMATCH")
    if scope_path is None or not scope_path.exists():
        raise GateRefused("G3_NO_SCOPE_FILE")
    if sha256_file(scope_path) != ap.get("scope_sha256"):
        raise GateRefused("G3_SCOPE_CHANGED_AFTER_APPROVAL")
    if not protocol.exists() or sha256_file(protocol) != ap.get("protocol_sha256"):
        raise GateRefused("G3_PROTOCOL_CHANGED_AFTER_APPROVAL")
    return {"approval": {k: ap[k] for k in ("approved_by", "user_confirmed_at")}, "manifest_sha256": sha256_file(manifest),
            "lock_sha256": sha256_file(lock), "scope_sha256": ap["scope_sha256"], "protocol_sha256": ap["protocol_sha256"]}


def _ts(s):
    if not s:
        return None
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)      # MIMIC 가명 시각 — 비교용 UTC 부착(01A 와 동일)


def run(scope: dict, out_dir: Path, gate_info: dict, argv: list) -> Path:
    sys.path.insert(0, str(HERE))
    import concepts as C
    import extractor as X
    import time_policy as TP
    out_dir.resolve().relative_to(SEALED_OUT)            # 봉인 폴더 밖이면 ValueError
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o700)
    import sampling as S
    src, stype = SOURCES[scope["dataset"]]
    for d in scope["documents"]:                          # 범위 재검증: 분할 일치 + Ext-PE TEST 제외
        if S.split_of(d["patient_key"]) != d.get("split"):
            raise GateRefused("SCOPE_SPLIT_MISMATCH")
        if d.get("in_extpe") and S.is_extpe_test(str(d.get("subject_id", ""))):
            raise GateRefused("SCOPE_CONTAINS_EXTPE_TEST")
        if d.get("reference_role") is None and d.get("is_index_ctpa"):
            raise GateRefused("SCOPE_INDEX_CTPA_WITHOUT_REFERENCE_ROLE")
    want = {d["source_id"]: d for d in scope["documents"]}
    start = datetime.now(timezone.utc)
    csv.field_size_limit(10**9)
    n_docs = n_ev = 0
    errors = []
    with gzip.open(src, "rt", encoding="utf-8", newline="") as f, \
            open(out_dir / "evidence.jsonl", "w", encoding="utf-8") as w:
        for r in csv.DictReader(f):
            d = want.get(r["note_id"])
            if d is None:
                continue
            try:
                doc = TP.DocumentMeta(r["note_id"], stype, d["patient_key"], encounter_key=r.get("hadm_id") or None,
                                      charted_at=_ts(r["charttime"]), stored_at=_ts(r["storetime"]),
                                      performed_at=_ts(r["charttime"]) if stype == "RADIOLOGY_REPORT" else None,
                                      reference_role=d.get("reference_role"),
                                      same_encounter_as_decision=d.get("same_encounter_as_decision"))
                evs = X.extract_document(doc, r["text"], _ts(d["decision_time"]), emit_not_mentioned=True)
            except Exception as exc:                      # 문서 단위 실패는 기록하고 계속
                errors.append({"source_id": r["note_id"], "error": type(exc).__name__})
                continue
            n_docs += 1
            for e in evs:
                n_ev += 1
                w.write(json.dumps({k: (v.value if hasattr(v, "value") else v.isoformat() if isinstance(v, datetime) else v)
                                    for k, v in e.__dict__.items()}, ensure_ascii=False, default=str) + "\n")
    end = datetime.now(timezone.utc)
    srcs = {p.name: sha256_file(p) for p in sorted(HERE.glob("*.py"))}
    manifest = {"experiment": EXP_ID, "command": [sys.executable, *argv], "python": sys.version, "platform": platform.platform(),
                "started_at": start.isoformat(), "ended_at": end.isoformat(), "source_file": str(src), "source_type": stype,
                "code_sha256": srcs, "concept_dict_version": C.CONCEPT_DICT_VERSION, "ontology_version": C.ONTOLOGY_VERSION,
                "time_policy_version": TP.POLICY_VERSION, "extractor_version": X.EXTRACTOR_VERSION, **gate_info,
                "n_scope_docs": len(want), "n_docs_processed": n_docs, "n_evidence": n_ev, "n_errors": len(errors),
                "independent_verification": "NOT_DONE"}
    (out_dir / "errors.json").write_text(json.dumps(errors), encoding="utf-8")
    (out_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=1, default=str), encoding="utf-8")
    return out_dir


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = argparse.ArgumentParser()
    p.add_argument("--i-confirm-real-data-access", action="store_true")
    p.add_argument("--scope")
    p.add_argument("--out-dir", default=str(SEALED_OUT / "run"))
    a = p.parse_args(argv)
    try:
        info = check_gates(a.i_confirm_real_data_access, Path(a.scope) if a.scope else None)
    except GateRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    scope = json.loads(Path(a.scope).read_text(encoding="utf-8"))
    print(run(scope, Path(a.out_dir), info, argv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
