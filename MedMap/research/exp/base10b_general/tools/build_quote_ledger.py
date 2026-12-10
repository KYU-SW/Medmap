"""인용 검증 장부 만들기(88회차, 공개 저장소용).

왜: 지식 묶음(YAML)의 모든 근거에는 지침 인용문(quote)이 붙어 있고, 엔진은 실행 중에 그 인용문이 지침 원문에 실제로 있는지 대조한다
(registry_b09.verify_quote). 지침 원문은 저작권 때문에 공개 저장소에 넣을 수 없으므로, 원문을 가진 PC 에서 한 번 대조해
"이 출처의 이 인용문은 원문에 있음"을 해시(SHA-256)로만 기록한다. 공개판 엔진은 원문이 없을 때 이 장부로 같은 판정을 한다.
장부에는 원문 글자가 들어가지 않는다(인용문 해시 + 원문 파일 해시만).

사용(원문 사본 sources_local/ 이 있는 PC):
  python tools/build_quote_ledger.py <exp 폴더> <출력 quote_ledger.json>
일반화: 특정 질환·파일 목록을 코드에 두지 않는다. exp 아래 모든 YAML 에서 {id, quote} 를 가진 항목을 찾아 대조한다
(질환·출처를 추가해도 이 도구를 다시 실행하면 된다)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import registry_b09 as R  # noqa: E402  (같은 정규화·출처 표를 쓴다)


def _walk(x):
    if isinstance(x, dict):
        if isinstance(x.get("id"), str) and isinstance(x.get("quote"), str):
            yield x["id"], x["quote"]
        for v in x.values():
            yield from _walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from _walk(v)


def main(exp: Path, out: Path) -> None:
    pairs = set()
    for f in sorted(exp.rglob("*.yaml")):
        if any(p in ("outputs", "logs", "local_protected") for p in f.parts):
            continue
        try:
            pairs |= set(_walk(yaml.safe_load(f.read_text(encoding="utf-8"))))
        except Exception:  # noqa: BLE001 — YAML 이 아니거나 깨진 파일은 건너뜀
            continue
    srcs = R.sources()
    ledger, stats = {}, {"VERIFIED": 0, "NOT_FOUND": 0, "NO_LOCAL_TEXT": 0, "UNKNOWN_SOURCE": 0, "NO_QUOTE": 0}
    for sid, q in sorted(pairs):
        st = R.verify_quote({"id": sid, "quote": q})
        stats[st] = stats.get(st, 0) + 1
        if st == "VERIFIED":
            ledger.setdefault(sid, []).append(hashlib.sha256(R._norm(q).encode("utf-8")).hexdigest())
    files = {x["sid"]: x for x in ({"sid": v["source"], "ok": v["ok"], "sha256": v["sha256"]} for v in R.verify_source_files())}
    doc = {"format": "medmap.quote-ledger.v1",
           "note": "지침 원문에서 인용문이 확인된 것만 기록(인용문 정규화 후 SHA-256). 원문 글자는 포함하지 않음.",
           "normalize": "registry_b09._norm",
           "quotes_verified": {k: sorted(set(v)) for k, v in sorted(ledger.items())},
           "original_files": {k: {"ok": v["ok"], "sha256": v["sha256"]} for k, v in sorted(files.items())},
           "stats": stats}
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
