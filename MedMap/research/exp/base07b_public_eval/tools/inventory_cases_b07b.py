"""BASE-07B 공개 증례 자료 지원 질환 개수 집계(개수만 출력 — 원문·진단명 문장 미출력). MedCaseReasoning(MIT, PMC 증례 보고).
키워드 일치 = '진단명 문자열 언급'이지 임상 확인 진단이 아님. 정답 열(final_diagnosis) 개수 집계는 사전 노출로 기록(결과 로그 §노출).
실행: ~/ai_env/bin/python -I tools/inventory_cases_b07b.py <parquet_dir> <out_json>"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PAT = {
    "AKI": r"\bacute kidney injury\b|\bacute renal (?:failure|injury)\b|\bAKI\b",
    "CKD": r"\bchronic kidney disease\b|\bchronic renal (?:failure|insufficiency|disease)\b|\bCKD\b|\bend[- ]stage (?:renal|kidney) disease\b|\bESRD\b|\bESKD\b",
    "AKD": r"\bacute kidney disease\b|\bAKD\b",
    "COPD": r"\bchronic obstructive pulmonary disease\b|\bCOPD\b",
    "PE": r"\bpulmonary (?:thrombo)?embol(?:ism|i|us)\b|\bPTE\b",
    "T2D": r"\btype (?:2|ii) diabetes\b|\bT2DM?\b|\bnon[- ]insulin[- ]dependent diabetes\b",
}
RX = {k: re.compile(v, re.I) for k, v in PAT.items()}


def hits(t):
    t = t or ""
    return {k for k, r in RX.items() if r.search(t)}


def main(d: Path, out: Path):
    import pandas as pd
    res = {"source": "huggingface.co/datasets/zou-lab/MedCaseReasoning @469a5365 (MIT)", "patterns": PAT, "splits": {}}
    pm = {}
    for s in ("train", "val", "test"):
        df = pd.read_parquet(d / f"{s}.parquet", columns=["pmcid", "case_prompt", "final_diagnosis"])
        fd = df["final_diagnosis"].map(hits)
        cp = df["case_prompt"].map(hits)
        r = {"n_cases": int(len(df)), "n_unique_pmcid": int(df["pmcid"].nunique()),
             "final_dx_mentions": {k: int(fd.map(lambda x: k in x).sum()) for k in PAT},
             "final_dx_any_supported": int(fd.map(bool).sum()),
             "final_dx_two_or_more_supported": int(fd.map(lambda x: len(x) >= 2).sum()),
             "prompt_mentions": {k: int(cp.map(lambda x: k in x).sum()) for k in PAT},
             "prompt_two_or_more_supported(공존 언급)": int(cp.map(lambda x: len(x) >= 2).sum())}
        res["splits"][s] = r
        pm[s] = set(df["pmcid"].dropna().astype(str).str.lower())
    res["pmcid_overlap_between_splits"] = {"train_val": len(pm["train"] & pm["val"]), "train_test": len(pm["train"] & pm["test"]), "val_test": len(pm["val"] & pm["test"])}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res["splits"], ensure_ascii=False))
    print(res["pmcid_overlap_between_splits"])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
