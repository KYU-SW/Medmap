"""폐색전증 비교군(A/B/C, 중첩) 시점별 CTA·D-dimer·트로포닌 T 상태 집계 — 봉인 체류 JSON → 공개 건수('<10' 가림).

A = ED 퇴실 진단 PE(사후) · B = ED 중 흉부 CTA · C = 의뢰 사유 PE 표현. 진단 코드는 묶음 이름으로만.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from mimic_paths import SEALED, cell

NODES = {"CONCEPT:ctpa_filling_defect": "CTA 충만 결손", "HP:0033106": "D-dimer 상승", "HP:0410174": "트로포닌 T 상승"}


def subgroup(tags: set) -> list:
    a, b, c = ("GROUP:A_ED_DX_PE" in tags), ("GROUP:B_CTA_IN_ED" in tags), ("GROUP:C_INDICATION_PE" in tags)
    out = []
    if a:
        out.append("A(PE 진단)")
    if b and not a:
        out.append("B-A(CTA, PE 진단 없음)")
    if c and not a:
        out.append("C-A(PE 의심 의뢰, PE 진단 없음)")
    if c and not a and not b:
        out.append("C-A-B(PE 의심 의뢰, CTA·PE 진단 없음)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", required=True, help="SEALED 아래 timeline_* 이름")
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    cnt, n = Counter(), Counter()
    for f in sorted((SEALED / a.timeline / "stays").glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        tags = set(r["cohort_diseases_posthoc"].split("|"))
        for g in subgroup(tags):
            n[g] += 1
            for k, T in zip(("T0", "T1", "T2"), r["T"]):
                latest = {}
                for x in r["records"]:
                    if x["node_id"] in NODES and x["recorded_at"] <= T:
                        if x["node_id"] not in latest or x["recorded_at"] >= latest[x["node_id"]]["recorded_at"]:
                            latest[x["node_id"]] = x
                for node in NODES:
                    cnt[(g, k, node, latest[node]["status"] if node in latest else "NOT_RECORDED")] += 1
            if any(x["node_id"] == "CONCEPT:ctpa_filling_defect" for x in r["future_records"]):
                cnt[(g, "after_ED", "CONCEPT:ctpa_filling_defect", "REPORT_AFTER_ED_OUT")] += 1
    out = {"timeline": a.timeline, "n_stays": {g: cell(v) for g, v in sorted(n.items())},
           "status": {f"{g}|{k}|{NODES[node]}|{st}": cell(v) for (g, k, node, st), v in sorted(cnt.items())}}
    p = Path(a.public_out)
    p.mkdir(parents=True, exist_ok=False)
    (p / "pe_groups_public.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE", p)


if __name__ == "__main__":
    main()
