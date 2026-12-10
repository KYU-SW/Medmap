"""BASE-17 트랙 A — DisMech 선별 임상 지식 색인(질환 → 표현형(HPO·빈도 범주·시간성) · 진단 검사 · 감별진단 · 진행 단계), 2026-12-04.

출처: ~/medmap/data/dismech/raw/dismech/kb/disorders/*.yaml (기존 로컬 자산 재사용). 질환 연결 = 질환 이름·disease_term 라벨·동의어의
UMLS 문자열 완전 일치(d1 사전 v2) — 이름 유사도 연결 없음. 빈도 범주는 DisMech 값 그대로(OBLIGATE/VERY_FREQUENT/FREQUENT/OCCASIONAL/VERY_RARE) — 확률로 바꾸지 않음.
캐시: ~/medmap_ext_data/cache/b17_dismech_kb.pkl (UMLS CUI 포함 — ZIP 제외)
"""
from __future__ import annotations

import pickle
import sys
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import d2_judge as J  # noqa: E402

DM = Path.home() / "medmap" / "data" / "dismech" / "raw" / "dismech" / "kb" / "disorders"
CACHE = Path.home() / "medmap_ext_data" / "cache" / "b17_dismech_kb.pkl"


def names_of(d):
    out = {d.get("name", "")}
    dt = d.get("disease_term") or {}
    out.add((dt.get("term") or {}).get("label", ""))
    out.add(dt.get("preferred_term", ""))
    for s in d.get("synonyms") or []:
        out.add(s if isinstance(s, str) else (s or {}).get("name", ""))
    return {x for x in out if x}


def build():
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    V = J.V()
    kb, cui2dis = {}, defaultdict(set)
    for f in sorted(DM.glob("*.yaml")):
        try:
            d = yaml.safe_load(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(d, dict):
            continue
        key = f.stem
        cuis = set()
        for n in names_of(d):
            cs = V["lex"].get(tuple(J.D1.TOK.findall(n.lower())))
            if cs:
                cuis |= {c for c in cs if c in V["dis"]}
        ph = []
        for p in d.get("phenotypes") or []:
            t = ((p or {}).get("phenotype_term") or {})
            hp = (t.get("term") or {}).get("id")
            if hp:
                ph.append({"hp": hp, "freq": p.get("frequency"), "temporality": t.get("temporality"), "name": p.get("name")})
        kb[key] = {"names": sorted(names_of(d)), "cuis": sorted(cuis), "phenotypes": ph,
                   "tests": [x.get("name") for x in d.get("diagnosis") or [] if isinstance(x, dict) and x.get("name")],
                   "differentials": [x.get("name") if isinstance(x, dict) else x for x in d.get("differential_diagnoses") or []],
                   "progression": [x.get("phase") for x in d.get("progression") or [] if isinstance(x, dict)],
                   "n_mechanism_nodes": len(d.get("pathophysiology") or [])}
        for c in cuis:
            cui2dis[c].add(key)
    out = {"kb": kb, "cui2dis": dict(cui2dis)}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(out))
    return out


if __name__ == "__main__":
    K = build()
    kb = K["kb"]
    print("diseases", len(kb), "with CUI", sum(bool(v["cuis"]) for v in kb.values()), "with tests", sum(bool(v["tests"]) for v in kb.values()),
          "with differentials", sum(bool(v["differentials"]) for v in kb.values()), "phenotypes w/ freq", sum(1 for v in kb.values() for p in v["phenotypes"] if p["freq"]))
