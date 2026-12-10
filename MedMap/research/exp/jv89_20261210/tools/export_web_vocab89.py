"""vocab89.json → 웹용 축약판(medmap-web/src/generated/symptom_vocab89.json). 생성물."""
import json, sys
from pathlib import Path
src = Path(__file__).resolve().parents[1] / "outputs/vocab89.json"
dst = Path(sys.argv[1])
v = json.loads(src.read_text(encoding="utf-8"))
keep = ("kind", "ko", "engine", "interp", "hpo", "ddx", "implies", "change")
out = {"schema": v["schema"], "generated_by": "exp/jv89_20261210/tools/export_web_vocab89.py", "note": v["note"], "sources": v["sources"],
       "concepts": {k: {f: c[f] for f in keep if c.get(f)} for k, c in v["concepts"].items()}, "alias": v["alias"]}
dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
print(dst, dst.stat().st_size, len(out["concepts"]), len(out["alias"]))
