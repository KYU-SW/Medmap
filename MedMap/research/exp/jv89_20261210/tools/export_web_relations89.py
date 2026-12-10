"""relations89.json → 웹용 축약판(medmap-web/src/generated/symptom_relations89.json). 생성물.
conditions: DDXPlus 질환별 증상(MAY_PRESENT)·위험 요인(RISK_FACTOR) 증거 코드 + 한국어 이름 + 판단 엔진 질환 대응.
by_concept: 개념 → [질환, 역할, 출처] (소견 → 역할 → 출처 탐색용). 확률·가중치 없음."""
import json, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
rel = json.loads((HERE / "outputs/relations89.json").read_text(encoding="utf-8"))
dst = Path(sys.argv[1])
conds, by = {}, defaultdict(list)
for r in rel["relations"]:
    if r["source"] == "DDXPlus":
        c = conds.setdefault(r["disease"][4:], {"ko": r["disease_label"], "mm": r["mm"], "match": r["match"], "symptoms": [], "antecedents": []})
        key = "symptoms" if r["role"] == "MAY_PRESENT" else "antecedents"
        if r["evidence"] not in c[key]:
            c[key].append(r["evidence"])
    if r["concept"].startswith("DDX_ATTR"):
        continue
    item = [r["disease_label"], r["role"], r["source"] + (f" {r['guideline']} {r['location']}" if r.get("guideline") else ""), r["mm"], r["match"]]
    if item not in by[r["concept"]]:
        by[r["concept"]].append(item)
out = {"schema": rel["schema"], "generated_by": "exp/jv89_20261210/tools/export_web_relations89.py", "note": rel["note"], "sources": rel["sources"],
       "conditions": conds, "by_concept": by}
dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print(dst, dst.stat().st_size, len(conds), len(by))
