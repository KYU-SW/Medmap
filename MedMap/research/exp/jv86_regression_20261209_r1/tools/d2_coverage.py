"""우도비(D2)가 양방향 구별에 실제로 추가 정보를 주는지 — 개발·보류 사례 전체의 (확인 정보 × 대안) 쌍에서 집계.
D2 통계가 적용된 쌍 수 · D3 가 D1 과 달라진 쌍 수(통계만의 구별 · 논리와 통계 충돌). 자체 개발 사례(합성) — 실제 환자 아님."""
import json
import sys
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
from jv import bidir as B, pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402
import cases84_holdout as GH  # noqa: E402

c = Counter()
ex = []
for item in G.full_cases() + GH.full_cases():
    o = P.run2(item["case"])
    alts = [a for a in o["_alts_full"] if a["role"] in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")]
    if not alts:
        continue
    an = B.analyze(item["case"], o["_ledger"], alts)
    for it in an["items"]:
        for p in it["pairs"]:
            c["pairs"] += 1
            c["pairs_symptom_key"] += int(it["key"].startswith("CID:"))
            s = p["D2"]["status"]
            c[f"D2_{s}"] += 1
            if p["D3"]["labels"] != p["D1"]["labels"]:
                c["D3_differs_from_D1"] += 1
                ex.append({"case": item["case"]["case_id"], "key": it["key"], "alt": p["alt"], "D1": p["D1"]["labels"], "D3": p["D3"]["labels"], "D2": p["D2"]})
            c["D1_knowledge_gap"] += int("KNOWLEDGE_GAP" in p["D1"]["labels"])
out = {"counts": dict(c), "examples": ex[:20], "note": "D2 = 실제 기록(MIMIC 퇴원 기록 HPI·ROS) 질환 쌍 비율 — 증상 키에만"}
(H / "outputs" / "d2_coverage.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, default=str)[:3000])
