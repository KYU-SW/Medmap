"""BASE-18 — MIMIC-III 추출 정확도 확인용 사용자 로컬 판정 시트(무작위 120 기록, 세션에서 열지 않음, 외부 업로드 금지, 2026-12-04).
열: sheet_id · ap_segment(평가·계획 구역 1,500자) · extracted(질환 개념별 상태, 개념 이름 병기) · 판정 칸(상태 맞음/틀림/부분, 놓친 질환).
일반 사용자 판정 = 추출 정확도 확인용이며 의료 전문가의 판단 적절성 평가가 아님(구분).
출력: local_protected/mimic3_label_sheet_b18.csv"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import m3_stream_extract as M  # noqa: E402


def main():
    parts = pd.concat([pd.read_parquet(f, columns=["row_id", "concepts"]) for f in sorted(M.PART.glob("part_*.parquet"))])
    pick = set(random.Random(20261205).sample(sorted(parts.row_id), 120))
    X = M.lex()
    names = {}
    mc = pd.read_parquet(Path.home() / "medmap" / "data" / "umls" / "mrconso_eng.parquet", columns=["CUI", "ISPREF", "STR"])
    rows = []
    for k, ch in M.stream():
        ch = ch[ch.ROW_ID.astype(int).isin(pick)]
        for r in ch.itertuples():
            t = r.TEXT if isinstance(r.TEXT, str) else ""
            m = M.AP.search(t)
            has, con, fnd = M.extract(t, X)
            rows.append({"row_id": int(r.ROW_ID), "ap_segment": t[m.end(): m.end() + 1500] if m else "", "con": con})
        if len(rows) >= len(pick):
            break
    cuis = {c for r in rows for c in r["con"]}
    sub = mc[mc.CUI.isin(cuis)].drop_duplicates("CUI")
    names = dict(zip(sub.CUI, sub.STR))
    out = [{"sheet_id": f"S{i:03d}", "ap_segment": r["ap_segment"], "extracted": json.dumps({names.get(c, c): s for c, s in r["con"].items()}, ensure_ascii=False),
            "상태 판정(맞음/틀림/부분)": "", "놓친 질환": "", "메모": ""} for i, r in enumerate(rows)]
    f = HERE / "local_protected" / "mimic3_label_sheet_b18.csv"
    pd.DataFrame(out).to_csv(f, index=False, encoding="utf-8-sig")
    print("sheet rows", len(out), "->", f)


if __name__ == "__main__":
    main()
