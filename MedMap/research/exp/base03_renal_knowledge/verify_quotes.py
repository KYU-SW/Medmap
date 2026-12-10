"""지식 인용 ↔ 원문 자동 대조(BASE-03). 원문 텍스트는 로컬 전용(guidelines_text_local/ — PyMuPDF 로 PDF 에서 추출, ZIP·외부 반출 금지).
각 인용을 위치(location)에 적힌 PDF 쪽(pdf N, 'pdf N–M' 은 범위)에서 찾는다. 공백·줄바꿈 무시, 합자(ﬁ·ﬂ) 정규화, 추출 글꼴 기호(≥→X·$, <→o) 허용.
출력: outputs/quote_verification.json(공개 가능 — 원문 전문 없음, 인용·쪽·결과만)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
TXT = HERE / "guidelines_text_local"
FILES = {"KDIGO-AKI-2012": "KDIGO-2012-AKI-Guideline-English_2019upload.txt", "KDIGO-CKD-2024": "KDIGO-2024-CKD-Guideline.txt"}


def _pages(path: Path) -> dict:
    out, cur, buf = {}, None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"=====PAGE (\d+)=====", line)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = int(m.group(1)), []
        else:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("–", "-").replace("—", "-"))


def _pattern(q: str) -> str:
    out = []
    for ch in _norm(q):
        out.append({"≥": "[X$≥]", "<": "[o<]", "μ": "[lμµ]"}.get(ch, re.escape(ch)))
    return "".join(out)


def _found(pat, text: str) -> bool:
    """원문 그대로 또는 줄끝 하이픈 연결('accord-\ning' → 'according')을 푼 본문에서 찾는다."""
    return bool(pat.search(_norm(text)) or pat.search(_norm(re.sub(r"-\n", "", text))))


def _pdf_pages(loc: str) -> list:
    m = re.search(r"pdf (\d+)(?:[–-](\d+))?", loc)
    if not m:
        return []
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return list(range(a, b + 1))


def verify(doc_path=None) -> dict:
    if not all((TXT / f).exists() for f in FILES.values()):
        return {"status": "TEXT_NOT_AVAILABLE", "not_found": []}
    pages = {k: _pages(TXT / f) for k, f in FILES.items()}
    d = yaml.safe_load(Path(doc_path or (HERE / "knowledge" / "renal_modules_v2.yaml")).read_text(encoding="utf-8"))
    rows, nf = [], []
    blocks = [m for m in d["modules"]] + list(d.get("extends", []))
    for m in blocks:
        for it in m.get("knowledge", []):
            s = it["source"]
            if not s.get("quote") or s["id"] not in FILES:
                continue
            pp = _pdf_pages(s["location"])
            pat = re.compile(_pattern(s["quote"]))
            hit = [p for p in pp if _found(pat, pages[s["id"]].get(p, ""))]
            anywhere = [p for p, t in pages[s["id"]].items() if _found(pat, t)] if not hit else []
            st = "FOUND_ON_STATED_PAGE" if hit else ("FOUND_OTHER_PAGE" if anywhere else "NOT_FOUND")
            rows.append({"knowledge_id": it["id"], "source": s["id"], "location": s["location"], "quote": s["quote"], "status": st, "pages_found": hit or anywhere[:5]})
            if st != "FOUND_ON_STATED_PAGE":
                nf.append((it["id"], st, anywhere[:5]))
    rep = {"status": "OK" if not nf else "MISMATCH", "n_quotes": len(rows), "not_found": nf, "rows": rows,
           "method": "공백 제거·합자 정규화·기호 변형 허용 정규식, 명시 PDF 쪽 안에서 검색"}
    return rep


if __name__ == "__main__":
    r = verify()
    (HERE / "outputs" / "quote_verification.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(r["status"], r["n_quotes"], r["not_found"])
