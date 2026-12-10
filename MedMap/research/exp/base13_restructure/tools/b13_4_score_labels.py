"""BASE-13 4단계 — 사용자 판정 시트 채점(판정 완료 후 실행). 원문은 읽지 않고 판정 열만 읽는다.

정밀도 = '1 실제 검사 목적·감별 대상' / (판정 1~3) — '4 판정 불가'는 분모에서 빼고 따로 보고(포함 시 값도 함께).
95% CI = Wilson. 자동 판정(SUSPECT) 과 사람 판정(1) 일치표 함께.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import polars as pl
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parents[1]
SHEET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    "<WINDOWS_HOME>/Downloads/MedMap_B13_label_LOCAL_ONLY_DO_NOT_SHARE/B13_indication_label_sheet.xlsx")


def wilson(k: int, n: int) -> list:
    if n == 0:
        return [None, None]
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


def main():
    ws = load_workbook(SHEET, read_only=True)["판정"]
    rows = [(r[0], r[1], (r[3] or "").strip()[:1]) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]]
    lab = pl.DataFrame(rows, schema=["sheet_id", "category", "human"], orient="row")
    auto = pl.read_parquet(HERE / "local_protected/auto_labels_b13_4.parquet")
    df = lab.join(auto.select(["sheet_id", "auto"]), on="sheet_id", how="left")
    out = {"sheet_rows": df.height, "unlabeled": int((df["human"] == "").sum()), "by_category": {}}
    for c in df["category"].unique().sort().to_list():
        d = df.filter(pl.col("category") == c)
        n = {k: int((d["human"] == k).sum()) for k in "1234"}
        den = n["1"] + n["2"] + n["3"]
        out["by_category"][c] = {
            "n": d.height, "label_counts": n,
            "precision_excl_undecidable": round(n["1"] / den, 3) if den else None, "ci95": wilson(n["1"], den),
            "precision_incl_undecidable": round(n["1"] / (den + n["4"]), 3) if den + n["4"] else None,
            "auto_vs_human": {f"{a}|{h}": int(v) for a, h, v in
                              d.group_by(["auto", "human"]).len().select(["auto", "human", "len"]).iter_rows()},
        }
    p = HERE / "outputs" / "label_precision_b13_4.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
