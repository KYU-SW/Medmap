"""기준선 A 용 PE·COPD 소규모 지식 그래프. 새 지식 작성 없음 — 기존 로컬 DisMech 사본(commit eaa5fe99, BSD-3-Clause)의
phenotypes 를 EXP-01b 와 같은 방식(knowledge_real_kg.evidence_class·_ev_summary 재사용, 수정 없음)으로 간선화한다.

- 노드: DX:PE(Pulmonary_Embolism.yaml), DX:COPD(Chronic_Obstructive_Pulmonary_Disease.yaml)
- 간선: phenotype HP → SUGGESTS → 질환 (빈도 EXCLUDED 제외, 질환 자체 개념 제외 규칙은 EXP-01b 와 동일하게 이름 일치만 검사)
- environmental → RISK_FACTOR_FOR, diagnosis → EVALUATES
- 구조적 사실(코드로 확인): DisMech COPD 항목에는 '급성 악화' 하위 항목·검사(diagnosis)·감별(differential)이 없다.
  → 그래프의 DX:COPD 는 '만성질환 보유'와 '현재 악화'를 구별하지 못한다(EXP_DO01_PREP_REPORT §4(c) 와 일치).
- HSDN·HPO IS_A 는 넣지 않는다(파일럿 범위 고정, 사전 등록). 넣는 변형은 별도 deviation 대상.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[1]
if str(EXP / "exp01b_graph_engine") not in sys.path:
    sys.path.insert(0, str(EXP / "exp01b_graph_engine"))

import knowledge_real_kg as K  # noqa: E402  (재사용: DISMECH_DIR, DISMECH_COMMIT, load_hpo, evidence_class, _ev_summary)
from graph_engine import MedGraph  # noqa: E402

DISEASES = {"DX:PE": ("Pulmonary_Embolism.yaml", "Pulmonary embolism"),
            "DX:COPD": ("Chronic_Obstructive_Pulmonary_Disease.yaml", "Chronic obstructive pulmonary disease")}
# 어댑터가 쓰는 HP 노드(간선이 없어도 노드로 두어 '그래프 밖'과 '연결 지식 없음'을 구분)
ADAPTER_HP = ("HP:0002789", "HP:0001649", "HP:0012418", "HP:0001945", "HP:0002094", "HP:0100749", "HP:0002105", "HP:0001279",
              "HP:0012735")


def build_graph() -> tuple[MedGraph, dict]:
    hpo = K.load_hpo()
    g = MedGraph(f"PE_COPD_DisMech_{K.DISMECH_COMMIT[:8]}")
    meta = {"dismech_commit": K.DISMECH_COMMIT, "license": "BSD-3-Clause (DisMech)", "edges": [], "excluded": []}

    def hp_node(hp):
        if hp in g.nodes:
            return True
        if hp not in hpo or hpo[hp].get("obsolete"):
            return False
        g.add_node(hp, "FINDING", hpo[hp].get("name", hp), "REAL", "HPO hp.obo (local)")
        return True

    for did, (fname, name) in DISEASES.items():
        d = yaml.safe_load((K.DISMECH_DIR / fname).read_text(encoding="utf-8"))
        g.add_node(did, "DISEASE", name, "REAL", f"DisMech {K.DISMECH_COMMIT[:8]} {fname}")
        merged: dict = {}
        for p in d.get("phenotypes") or []:
            t = ((p.get("phenotype_term") or {}).get("term") or {})
            hp = t.get("id")
            if not hp:
                continue
            if p.get("frequency") == "EXCLUDED":
                meta["excluded"].append((did, hp, "EXCLUDED_FREQUENCY"))
                continue
            if hpo.get(hp, {}).get("name", "").lower() == name.lower():
                meta["excluded"].append((did, hp, "SELF_CONCEPT"))
                continue
            m = merged.setdefault(hp, {"names": [], "ev": []})
            m["names"].append(p.get("name"))
            m["ev"] += p.get("evidence") or []
        for hp, m in sorted(merged.items()):
            if not hp_node(hp):
                continue
            cls, _ = K.evidence_class(m["ev"])
            pm, sup = K._ev_summary(m["ev"])
            src = f"DisMech {K.DISMECH_COMMIT[:8]} {fname} phenotypes['{'/'.join(m['names'])}'] refs={','.join(pm) or '없음'} (AI 큐레이션)"
            g.add_edge(hp, "SUGGESTS", did, "REAL", src, evidence_class=cls)
            meta["edges"].append((hp, "SUGGESTS", did, cls))
        for i, e in enumerate(d.get("environmental") or []):
            rid = f"RF:{fname[:-5]}:{i}"
            g.add_node(rid, "RISK_FACTOR", e["name"], "REAL", f"DisMech {K.DISMECH_COMMIT[:8]} {fname} environmental")
            g.add_edge(rid, "RISK_FACTOR_FOR", did, "REAL", f"DisMech {fname} environmental['{e['name']}']")
            meta["edges"].append((rid, "RISK_FACTOR_FOR", did, ""))
        for i, x in enumerate(d.get("diagnosis") or []):
            tid = f"TEST:{fname[:-5]}:{i}"
            g.add_node(tid, "TEST", x["name"], "REAL", f"DisMech {K.DISMECH_COMMIT[:8]} {fname} diagnosis")
            g.add_edge(tid, "EVALUATES", did, "REAL", f"DisMech {fname} diagnosis['{x['name']}']")
            meta["edges"].append((tid, "EVALUATES", did, ""))
        meta[f"{did}_has_exacerbation_subentry"] = any("exacerbat" in str(k).lower() for k in d.keys())
        meta[f"{did}_n_differentials"] = len(d.get("differential_diagnoses") or [])
    for hp in ADAPTER_HP:
        hp_node(hp)
    return g, meta
