"""info_items_b06.yaml 인용문 ↔ KDIGO 원문 로컬 추출본 대조(BASE-03 verify_quotes 정규화 재사용). quote 없는 항목은 위치만(NO_QUOTE)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b06paths  # noqa: E402
import yaml  # noqa: E402

sys.path.insert(0, str(b06paths.EXP / "base03_renal_knowledge"))
import verify_quotes as VQ  # noqa: E402

FILES = {"KDIGO-AKI-2012": "KDIGO-2012-AKI-Guideline-English_2019upload.txt", "KDIGO-CKD-2024": "KDIGO-2024-CKD-Guideline.txt"}


def main():
    d = yaml.safe_load((b06paths.HERE / "knowledge" / "info_items_b06.yaml").read_text(encoding="utf-8"))
    out = []
    for iid, it in d["items"].items():
        s = it.get("source") or {}
        q = s.get("quote")
        if not q:
            out.append({"item": iid, "source": s.get("id"), "location": s.get("location"), "status": "NO_QUOTE(위치만)"})
            continue
        txt = (VQ.TXT / FILES[s["id"]]).read_text(encoding="utf-8")
        out.append({"item": iid, "source": s["id"], "location": s.get("location"), "quote": q,
                    "status": "FOUND" if VQ._found(re.compile(VQ._pattern(q)), txt) else "NOT_FOUND"})
    (b06paths.HERE / "outputs" / "quote_verification_b06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: sum(1 for x in out if x["status"].startswith(k)) for k in ("FOUND", "NOT_FOUND", "NO_QUOTE")}, [x["item"] for x in out if x["status"] == "NOT_FOUND"])


if __name__ == "__main__":
    main()
