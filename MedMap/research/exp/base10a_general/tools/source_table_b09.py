"""출처표: 질병 지식 묶음의 모든 인용 → outputs/source_table_b09.csv (질환·항목·출처 id·위치·짧은 인용·로컬 원문 대조 결과·출처 확인 방식)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401
import registry_b09 as R  # noqa: E402

rows = []
src = R.sources()
for p in R.packs():
    for where, s in R._all_sources(p):
        rows.append({"disease": p["disease"], "pack": p["_file"], "item": where, "source_id": s.get("id"), "source_title": src.get(s.get("id"), {}).get("title", "")[:120],
                     "verification_mode": src.get(s.get("id"), {}).get("verification", ""), "location": s.get("location", ""), "quote_short": (s.get("quote") or "")[:200],
                     "quote_check": R.verify_quote(s)})
with open(HERE / "outputs" / "source_table_b09.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(len(rows))
