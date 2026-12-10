"""review_knowledge_b05.yaml 인용문 ↔ KDIGO 원문 로컬 추출본(base03 guidelines_text_local, ZIP 제외) 대조. BASE-03 verify_quotes 의 정규화·패턴 함수 재사용.
판정: 인용문이 해당 지침 전체 본문(줄바꿈·하이픈·합자 정규화)에 있으면 FOUND. 쪽 위치는 대조하지 않는다(위치는 장·절 표기)."""
from __future__ import annotations

import json
import sys

import yaml

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))   # python -I 는 스크립트 폴더를 넣지 않음
import b05paths  # noqa: F401
sys.path.insert(0, str(b05paths.EXP / "base03_renal_knowledge"))
import verify_quotes as VQ  # noqa: E402

FILES = {"KDIGO-AKI-2012": "KDIGO-2012-AKI-Guideline-English_2019upload.txt", "KDIGO-CKD-2024": "KDIGO-2024-CKD-Guideline.txt"}


def main():
    d = yaml.safe_load((b05paths.HERE / "knowledge" / "review_knowledge_b05.yaml").read_text(encoding="utf-8"))
    out = []
    for dis, items in d["compatible"].items():
        for it in items:
            s = it["source"]
            txt = (VQ.TXT / FILES[s["id"]]).read_text(encoding="utf-8")
            out.append({"id": it["id"], "source": s["id"], "quote": s["quote"], "found": VQ._found(__import__("re").compile(VQ._pattern(s["quote"])), txt)})
    (b05paths.HERE / "outputs" / "quote_verification_b05.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(sum(x["found"] for x in out), "/", len(out), [x["id"] for x in out if not x["found"]])


if __name__ == "__main__":
    main()
