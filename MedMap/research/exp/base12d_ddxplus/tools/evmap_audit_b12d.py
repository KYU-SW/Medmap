"""BASE-12D 증거 연결 감사표: DDXPlus 223개 증거 × MedMap 관찰 어휘(대응표 v1). 규칙 사용 여부까지.
출력: outputs/evidence_map_audit_b12d.csv · .md (정답 라벨 미사용 — 문항·대응표·규칙 파일만 읽음)."""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b12dpaths  # noqa: E402,F401
import suspicion_b12d as B  # noqa: E402

EXT = Path(os.environ.get("B11_EXTERNAL", str(Path.home() / "medmap_b11_external")))
B10A_KEYS = {"E_66", "E_64", "E_45", "E_201", "E_14", "E_109", "E_123", "E_31", "E_79", "E_191", "E_159", "E_77"}


def main():
    ev = json.loads((EXT / "data" / "release_evidences.json").read_text(encoding="utf-8"))
    m = B.evidence_map()
    k = B.merged()["diseases"]
    used_by = {}
    for dz, d in k.items():
        for rl in d.get("supporting") or []:
            for lit in B._lits(rl):
                used_by.setdefault(lit, set()).add(f"{dz}:{rl['id']}")
    rows = []
    for e in sorted(ev, key=lambda x: int(x.split("_")[1])):
        q = ev[e]
        if e in m["binary"]:
            codes = list(m["binary"][e]["codes"])
            why = m["binary"][e].get("why", "문항 의미 = 코드 라벨")
        elif e in m["multi"]:
            codes = [f"{c}⇐{len(v)}값" for c, v in m["multi"][e].items()]
            why = "다중 선택 값 → 부위 코드"
        else:
            codes, why = [], m["not_mapped_reason"]
        plain = [c.split("⇐")[0] for c in codes]
        cat = ("B10A(기존 12)" if e in B10A_KEYS else "EXISTING(기존 코드)" if any(c.startswith("MM:") for c in plain)
               else "NEW(새 어휘)" if plain else "NOT_MAPPED")
        rules = sorted({r for c in plain for r in used_by.get(c, ())})
        rows.append({"evidence": e, "type": q["data_type"], "antecedent": q.get("is_antecedent"), "question_en": q["question_en"], "category": cat,
                     "codes": "; ".join(codes), "rules_using": "; ".join(rules), "why": why})
    out = HERE / "outputs"
    out.mkdir(exist_ok=True)
    with open(out / "evidence_map_audit_b12d.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    c = Counter(r["category"] for r in rows)
    n_rule = sum(1 for r in rows if r["rules_using"])
    lines = ["# BASE-12D 증거 연결 감사(대응표 v1)", "", f"증거 {len(rows)}개 — " + " · ".join(f"{k} {v}" for k, v in sorted(c.items())) +
             f" · 규칙이 실제로 읽는 증거 {n_rule}", "", "| 증거 | 형 | 문항 | 분류 | 코드 | 쓰는 규칙 | 근거 |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['evidence']} | {r['type']} | {r['question_en'][:80]} | {r['category']} | {r['codes']} | {r['rules_using']} | {r['why'][:60]} |")
    (out / "evidence_map_audit_b12d.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(dict(c), "rule_used", n_rule)


if __name__ == "__main__":
    main()
