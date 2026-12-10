"""BASE-18 트랙 6 — DiagBench 공개 사례(PMC·MTSamples) 최종 진단 → 복합질환 정답 구성(결정적 규칙, 2026-12-04).

최종 진단(diagnosis_results)을 연결어로 나누고 성분 관계를 분류한다(최종 진단은 평가 정답으로만 사용):
  연결어: ' secondary to | due to | caused by | induced by | complicating | complicated by | as a complication of | associated with | with | and | , | ; | vs | versus | or | rule out '
  CAUSE_COMPLICATION : secondary to · due to · caused by · induced by · complicating · complicated by · as a complication of (원인–합병증, 둘 다 질환일 때)
  DIFFERENTIAL       : vs · versus · or · rule out (감별 목록 — 복합질환 아님)
  SYNONYM            : 두 성분이 같은 질환 개념(CUI) 공유 또는 한쪽이 다른 쪽의 괄호 약어
  DISEASE_FEATURE    : 한 성분이 질환 개념 없이 소견(증상·징후)만 있음
  CONCURRENT         : 그 밖에 두 성분 모두 질환 개념(and · , · ; · with · associated with)
복합질환 사례 = 서로 다른 질환 성분이 ≥2 이고 관계가 CONCURRENT 또는 CAUSE_COMPLICATION. 감별 목록·동의어·질환-증상만 있으면 단일 질환.
출력: outputs/g/multidx_truth.json(집계) · outputs/g/multidx_truth_public.jsonl(공개 자료 사례별 — 공개 DiagBench 만이므로 저장)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base17_eval" / "tools"))
import d2_judge as J  # noqa: E402

OUT = HERE / "outputs" / "g"
CAUSE = r"secondary to|due to|caused by|causing|leading to|resulting in|induced by|complicating|complicated by|as a complication of"
FEATREL = r"manifesting as|presenting as|presenting with"
SAMEDIS = {"metastasis", "metastases", "metastatic", "involvement", "extension", "spread", "infiltration"}
DIFF = r"vs\.?|versus|or|rule out"
CONC = r"associated with|with|and"
SPLIT = re.compile(rf"\s+({FEATREL}|{CAUSE}|{DIFF}|{CONC})\s+|\s*([,;])\s*", re.I)


def components(txt):
    parts, rels, cur = [], [], ""
    pos = 0
    for m in SPLIT.finditer(txt):
        seg = txt[pos:m.start()].strip(" .")
        if seg:
            parts.append(seg)
            rels.append((m.group(1) or m.group(2) or "").lower().strip("."))
        pos = m.end()
    tail = txt[pos:].strip(" .")
    if tail:
        parts.append(tail)
    return parts, rels[:max(len(parts) - 1, 0)]


def classify(txt):
    parts, rels = components(txt)
    V = J.V()
    info = []
    for p in parts:
        dc = {c for cs, n, u in J.D1.extract(p, V) for c in cs if c in V["dis"] and not n}
        fc = {c for cs, n, u in J.D1.extract(p, V) for c in cs if c in V["find"] and not n}
        same = False
        if set(J.D1.TOK.findall(p.lower())) & SAMEDIS:                   # 전이·침범 표현: 그 단어를 빼고도 질환명이 남으면 질환(예: metastatic melanoma), 아니면 같은 질환의 진행
            rest = " ".join(t for t in J.D1.TOK.findall(p.lower()) if t not in SAMEDIS)
            same = not {c for cs, n, u in J.D1.extract(rest, V) for c in cs if c in V["dis"] and not n}
        info.append({"text": p, "dis": [] if same else sorted(dc), "find_only": (bool(fc) and not dc) or same})
    out = []
    # r2: 질환 성분끼리 연결(사이 소견 성분 건너뜀), 관계 = 뒤 질환 성분 바로 앞 연결어
    dis_idx = [i for i, x in enumerate(info) if x["dis"]]
    for i, r in enumerate(rels):
        if re.fullmatch(FEATREL, r):
            out.append({"rel": r, "kind": "DISEASE_FEATURE", "a": i, "b": i + 1})
    for a_i, b_i in zip(dis_idx, dis_idx[1:]):
        r = rels[b_i - 1]
        a, b = info[a_i], info[b_i]
        if any(re.fullmatch(FEATREL, x) for x in rels[a_i:b_i]):
            continue
        if re.fullmatch(DIFF, r):
            kind = "DIFFERENTIAL"
        elif (set(a["dis"]) & set(b["dis"])) or (J.abbrs(a["text"]) & {t.lower() for t in J.D1.TOK.findall(b["text"].lower())}):
            kind = "SYNONYM"
        elif a["find_only"] or b["find_only"] or not a["dis"] or not b["dis"]:
            kind = "DISEASE_FEATURE"
        elif re.fullmatch(CAUSE, r):
            kind = "CAUSE_COMPLICATION"
        else:
            kind = "CONCURRENT"
        out.append({"rel": r, "kind": kind, "a": a_i, "b": b_i})
    for i, r in enumerate(rels):
        if (info[i]["find_only"] or info[i + 1]["find_only"]) and not any(o["a"] == i and o["b"] == i + 1 for o in out):
            out.append({"rel": r, "kind": "DISEASE_FEATURE", "a": i, "b": i + 1})
    diseases = [i for i, x in enumerate(info) if x["dis"]]
    diff_any = any(o["kind"] == "DIFFERENTIAL" for o in out)
    linked = {o["a"] for o in out if o["kind"] in ("CONCURRENT", "CAUSE_COMPLICATION")} | {o["b"] for o in out if o["kind"] in ("CONCURRENT", "CAUSE_COMPLICATION")}
    multi = (not diff_any) and len(linked & set(diseases)) >= 2
    return {"components": info, "relations": out, "is_multi": multi, "has_differential": diff_any,
            "kinds": sorted({o["kind"] for o in out}), "disease_components": [info[i]["text"] for i in sorted(linked & set(diseases))] if multi else []}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for src in ("PMCOA", "MTSamples"):
        d = json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8"))
        for k, c in d.items():
            sp = "EVAL" if int(hashlib.sha256(f"B16D|{k}".encode()).hexdigest()[:8], 16) % 2 else "DEV"
            r = classify(c.get("diagnosis_results", ""))
            rows.append({"note_id": k, "src": src, "split": sp, "final": c.get("diagnosis_results", ""), **r})
    (OUT / "multidx_truth_public.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    kinds = Counter(k for r in rows for k in r["kinds"])
    res = {"n": len(rows), "multi": sum(r["is_multi"] for r in rows), "by_split": {s: {"n": sum(r["split"] == s for r in rows), "multi": sum(r["is_multi"] and r["split"] == s for r in rows)} for s in ("DEV", "EVAL")},
           "relation_kinds_cases": dict(kinds), "doc": __doc__.split("출력:")[0].strip()}
    (OUT / "multidx_truth.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print({k: v for k, v in res.items() if k != "doc"})


if __name__ == "__main__":
    main()
