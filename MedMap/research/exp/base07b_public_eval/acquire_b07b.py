"""BASE-07B 확보 프로그램(추론·채점과 분리). pyAKI 공개 자료(ODbL 1.0) → 입력/정답 분리.

- 입력(inputs/pyaki_inputs.csv): case_key(불투명 키), hour_index(체류 내 0부터), urineoutput, creat, weight, rrt_status 만.
  stay_id·charttime 원값·정답·의견 열은 넣지 않는다(파일명·ID·메타데이터 정답 암시 차단). 시각은 체류 첫 행 기준 경과 시간만.
- 정답(labels/pyaki_labels.csv): case_key, hour_index + human_*·machine_*·*_vote·*_comment 전체. 채점 프로그램만 읽는다.
- 대응표(labels/key_map.csv): case_key ↔ stay_id(환자 중복 감사·채점 전용).
- manifest(SPLIT/acquire_manifest.json): 원 파일 md5·sha256, 출력 sha256, 열 목록.
실행: ~/ai_env/bin/python -I acquire_b07b.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07bpaths as P  # noqa: E402

INPUT_COLS = ("urineoutput", "creat", "weight", "rrt_status")
EXPECTED_MD5 = "a3a957b4d27910ead33ad425093fa694"      # datastore.uni-muenster.de/records/4wp8d-tzy85 공시 값


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def case_key(stay_id: int) -> str:
    return "K" + hashlib.sha256(f"B07B-PYAKI|{stay_id}".encode()).hexdigest()[:10]


def split(raw: Path = P.RAW_PYAKI, out: Path = P.SPLIT) -> dict:
    import pandas as pd
    md5 = hashlib.md5(raw.read_bytes()).hexdigest()
    if md5 != EXPECTED_MD5:
        raise SystemExit(f"원 파일 md5 불일치: {md5}")
    d = pd.read_excel(raw).sort_values(["stay_id", "charttime"]).reset_index(drop=True)
    label_cols = [c for c in d.columns if c.startswith(("human_", "machine_")) or c.endswith(("_vote", "_comment"))]
    unknown = [c for c in d.columns if c not in ("stay_id", "charttime", *INPUT_COLS, *label_cols)]
    if unknown:
        raise SystemExit(f"분류되지 않은 열(정답 여부 확인 필요): {unknown}")
    d["case_key"] = d["stay_id"].map(case_key)
    d["hour_index"] = ((d["charttime"] - d.groupby("stay_id")["charttime"].transform("min")).dt.total_seconds() // 3600).astype(int)
    (out / "inputs").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    os.chmod(out / "labels", 0o700)
    fi, fl, fm = out / "inputs" / "pyaki_inputs.csv", out / "labels" / "pyaki_labels.csv", out / "labels" / "key_map.csv"
    d[["case_key", "hour_index", *INPUT_COLS]].to_csv(fi, index=False)
    d[["case_key", "hour_index", *label_cols]].to_csv(fl, index=False)
    d[["case_key", "stay_id"]].drop_duplicates().to_csv(fm, index=False)
    man = {"source": "https://datastore.uni-muenster.de/records/4wp8d-tzy85 (public_data.xlsx, ODbL 1.0, 2024-01-23)",
           "raw_md5": md5, "raw_sha256": sha256(raw), "n_rows": int(len(d)), "n_stays": int(d.stay_id.nunique()),
           "input_cols": list(INPUT_COLS), "label_cols": label_cols,
           "outputs": {str(p.relative_to(out)): sha256(p) for p in (fi, fl, fm)},
           "time_note": "charttime 은 원 자료에서 '임의 날짜'(MIMIC 날짜 이동) — 체류 첫 행 기준 경과 시간(hour_index)만 입력으로 넘김. 결과 가용 시각 정보 없음."}
    (out / "acquire_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1))
    return man


if __name__ == "__main__":
    m = split()
    print(json.dumps({k: m[k] for k in ("n_rows", "n_stays", "raw_md5")}, ensure_ascii=False))
