"""BASE-07B-2 확보 프로그램(추론·채점과 분리) — 보호 환자를 입력 생성 단계부터 제외.

1. 원본 public_data.xlsx md5 확인(공시값).
2. stay_id → Demo icustays → subject_id. RENAL07 보류 해시 환자(BASE-07B 감사 3명)는 입력·정답·대응표 어디에도 넣지 않는다(추론·전처리·집계·방법 선택 미사용).
   제외는 EXCLUSION_REGISTRY.json 에 덧붙임(삭제·덮어쓰기 금지). 기존 BASE-07B 분할·기록은 그대로 보존.
3. 입력(inputs/inputs.csv): case_key(불투명)·hour_index·urineoutput·creat·weight·rrt_status 만. 정답(labels/labels.csv)·대응표(labels/key_map.csv) 분리.
실행: ~/ai_env/bin/python -I acquire_b07b2.py"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07b2spaths as P  # noqa: E402

EXPECTED_MD5 = "a3a957b4d27910ead33ad425093fa694"
INPUT_COLS = ("urineoutput", "creat", "weight", "rrt_status")
REGISTRY = P.HERE / "EXCLUSION_REGISTRY.json"


def renal07_holdout(sid: str) -> bool:
    return hashlib.sha256(("RENAL07|" + sid).encode()).hexdigest()[0] in "cdef"


def case_key(stay_id: int) -> str:
    return "K" + hashlib.sha256(f"B07B2-PYAKI|{stay_id}".encode()).hexdigest()[:10]       # BASE-07B 와 다른 키 공간(이전 예측과 섞이지 않게)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def require_unique_subjects(stay_to_subject: dict):
    """같은 환자의 다른 체류가 서로 다른 키로 들어가면(환자 단위 중복) 차단 — 체류가 아니라 환자 단위 분할·군집."""
    seen = {}
    for st, sub in stay_to_subject.items():
        if sub in seen:
            raise SystemExit(f"DUPLICATE_PATIENT:{len(seen)}")
        seen[sub] = st


def append_registry(entries):
    reg = json.loads(REGISTRY.read_text()) if REGISTRY.exists() else {"note": "독립 평가 영구 제외 기록(덧붙이기만 — 삭제·수정 금지)", "entries": []}
    have = {(e["dataset"], e["subject_hash"]) for e in reg["entries"]}
    for e in entries:
        if (e["dataset"], e["subject_hash"]) not in have:
            reg["entries"].append(e)
    REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=1))
    return reg


def main():
    import pandas as pd
    raw = P.RAW_XLSX
    if hashlib.md5(raw.read_bytes()).hexdigest() != EXPECTED_MD5:
        raise SystemExit("RAW_MD5_MISMATCH")
    with gzip.open(P.DEMO_ICU, "rt") as f:
        icu = {int(r["stay_id"]): r["subject_id"] for r in csv.DictReader(f)}
    d = pd.read_excel(raw)
    stays = sorted(d["stay_id"].unique())
    protected = {s for s in stays if renal07_holdout(icu[int(s)])}
    now = datetime.now(timezone.utc).isoformat()
    append_registry([{"dataset": "pyAKI public_data.xlsx(MIMIC-IV Demo 2.2)", "subject_hash": hashlib.sha256(("B07B2-EXCL|" + icu[int(s)]).encode()).hexdigest()[:16],
                      "reason": "RENAL07 보류 해시 소속(BASE-07 독립 평가 보류 집합) + Demo 공개·lab-gap 개발 사용으로 검사값 노출 — 독립 평가 영구 제외",
                      "first_recorded": "BASE-07B 2026-11-30(채점 단계 제외)", "this_record": now, "scope": "입력 생성부터 제외(추론·전처리·집계·방법 선택 미사용)"}
                     for s in sorted(protected)])
    require_unique_subjects({int(s): icu[int(s)] for s in stays})
    d = d[~d["stay_id"].isin(protected)].sort_values(["stay_id", "charttime"]).reset_index(drop=True)
    label_cols = [c for c in d.columns if c.startswith(("human_", "machine_")) or c.endswith(("_vote", "_comment"))]
    if [c for c in d.columns if c not in ("stay_id", "charttime", *INPUT_COLS, *label_cols)]:
        raise SystemExit("UNCLASSIFIED_COLUMN")
    d["case_key"] = d["stay_id"].map(case_key)
    d["hour_index"] = ((d["charttime"] - d.groupby("stay_id")["charttime"].transform("min")).dt.total_seconds() // 3600).astype(int)
    for p in (P.INPUTS, P.LABELS):
        p.mkdir(parents=True, exist_ok=True)
    os.chmod(P.LABELS, 0o700)
    fi, fl, fm = P.INPUTS / "inputs.csv", P.LABELS / "labels.csv", P.LABELS / "key_map.csv"
    d[["case_key", "hour_index", *INPUT_COLS]].to_csv(fi, index=False)
    d[["case_key", "hour_index", *label_cols]].to_csv(fl, index=False)
    d[["case_key", "stay_id"]].drop_duplicates().to_csv(fm, index=False)
    man = {"raw_md5": EXPECTED_MD5, "raw_sha256": sha(raw), "n_stays_total": len(stays), "n_stays_protected_excluded": len(protected),
           "n_stays_inputs": int(d.stay_id.nunique()), "n_rows_inputs": int(len(d)), "input_cols": list(INPUT_COLS),
           "outputs": {"inputs/inputs.csv": sha(fi), "labels/labels.csv": sha(fl), "labels/key_map.csv": sha(fm)}, "created_utc": now}
    (P.DATA2 / "acquire_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1))
    (P.OUT / "acquire_public_b07b2.json").write_text(json.dumps({k: man[k] for k in ("n_stays_total", "n_stays_protected_excluded", "n_stays_inputs", "n_rows_inputs")}
                                                                | {"inputs_sha256": man["outputs"]["inputs/inputs.csv"]}, ensure_ascii=False, indent=1))
    print("ACQUIRE_OK", man["n_stays_inputs"], man["n_rows_inputs"], "excluded", len(protected))


if __name__ == "__main__":
    main()
