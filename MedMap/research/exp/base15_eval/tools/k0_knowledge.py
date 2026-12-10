"""BASE-15 트랙 A — 기존 의료 지식(HSDN·DisMech·HPO·UMLS)을 DDXPlus 질환 × 증거 연결표로 실제 구성(EXP-01b 함수 재사용, 2026-12-04).

질환 연결(이름 유사 연결 금지):
  HSDN : (a) DDXPlus→UMLS CUI(STEP9) = HSDN disease_cui  (b) 그 CUI 의 UMLS MeSH 코드(SAB=MSH) = HSDN disease_mesh_id
  DisMech : STEP9 mondo_id = DisMech disease_term MONDO id  (또는 기존 EXP-01b 라벨 완전 일치)
증거 연결: STEP20 대응(ddxplus_adapter.build_mapping, used=True 의 HP) → HP 자신 + HPO 상위 2단계 → UMLS CUI(SAB=HPO).
관계: HSDN 공출현 ≥ 10(EXP-01b MIN_COOC, 문헌 연관 — 확률 아님) / DisMech 표현형 HP 가 증거 HP 와 같거나 증거 HP 의 하위(DisMech 가 더 구체).
없음 = '지식 없음'(반대 근거 아님).
출력: outputs/k0/kmap.json(질환 → 증거 → 출처 목록) · outputs/k0/coverage.json(집계)."""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
K01 = HERE.parent / "exp01b_graph_engine"
sys.path.insert(0, str(K01))
import ddxplus_adapter as DA  # noqa: E402
import knowledge_real_kg as KG  # noqa: E402

OUT = HERE / "outputs" / "k0"


def main():
    import pandas as pd
    import pyarrow.parquet as pq
    OUT.mkdir(parents=True, exist_ok=True)
    hpo = KG.load_hpo()
    cui2hp = KG.load_cui2hp()
    hp2cui = defaultdict(set)
    for c, hs in cui2hp.items():
        for h in hs:
            hp2cui[h].add(c)
    # UMLS CUI → MeSH 코드
    t = pq.read_table(KG.MRCONSO, columns=["CUI", "SAB", "CODE"], filters=[("SAB", "=", "MSH")])
    cui2msh = defaultdict(set)
    for c, code in zip(t.column("CUI").to_pylist(), t.column("CODE").to_pylist()):
        cui2msh[c].add(code)
    hs = pd.read_parquet(KG.HSDN)
    hs = hs[hs.pubmed_cooccurrence >= KG.MIN_COOC]
    # DisMech: MONDO id·라벨 → 파일
    dm_by_id, dm_by_lab = {}, {}
    for f in sorted(KG.DISMECH_DIR.glob("*.yaml")):
        lab = KG._dismech_disease_term(f)
        if lab:
            dm_by_id.setdefault(lab[0], f)
            dm_by_lab.setdefault(lab[1].strip().lower(), f)

    def dismech_hps(f):
        txt = f.read_text(encoding="utf-8")
        blk = txt.split("\nphenotypes:", 1)
        if len(blk) < 2:
            return set()
        body = re.split(r"\n[a-z_]+:\s*\n", blk[1], maxsplit=1)[0]
        return set(re.findall(r"id:\s*(HP:\d{7})", body))

    rows = list(csv.DictReader(open(KG.STEP9_MAP, encoding="utf-8")))
    dis = {}
    for r in rows:
        cui = r["umls_cui"]
        h_exact = hs[hs.disease_cui == cui]
        msh = cui2msh.get(cui, set())
        h_msh = hs[hs.disease_mesh_id.isin(msh)] if msh else hs.iloc[0:0]
        h = pd.concat([h_exact, h_msh]).drop_duplicates()
        f = dm_by_id.get(r["mondo_id"]) if r["mondo_id"] else None
        how_dm = "MONDO_ID" if f else None
        if f is None and r["umls_name"]:
            f = dm_by_lab.get(r["umls_name"].strip().lower())
            how_dm = "LABEL_EXACT" if f else None
        dis[r["ddxplus_disease"]] = {"cui": cui, "hsdn_how": ("EXACT_CUI" if len(h_exact) else ("MESH_VIA_UMLS" if len(h_msh) else None)),
                                     "hsdn_sym_cuis": set(h.symptom_cui), "dismech_how": how_dm, "dismech_hps": dismech_hps(f) if f else set(),
                                     "dismech_file": f.name if f else None}
    emap = DA.build_mapping()

    def anc(hp, depth=2):
        out, frontier = {hp}, {hp}
        for _ in range(depth):
            nxt = set()
            for x in frontier:
                nxt |= set(hpo.get(x, {}).get("is_a", []))
            out |= nxt
            frontier = nxt
        return out

    def desc_or_self(dm_hp, ev_hp):
        return ev_hp in anc(dm_hp, depth=4)

    kmap = {}
    ev_ok = {e: v for e, v in emap.items() if v.get("used") and v.get("hp_ids")}
    for d, info in dis.items():
        links = {}
        for e, v in ev_ok.items():
            src = []
            hps = set(v["hp_ids"])
            cuis = set().union(*[hp2cui.get(a, set()) for h in hps for a in anc(h)])
            if cuis & info["hsdn_sym_cuis"]:
                src.append("HSDN_LIT_COOC")
            if any(desc_or_self(dh, eh) for dh in info["dismech_hps"] for eh in hps):
                src.append("DISMECH_PHENOTYPE")
            if src:
                links[e] = src
        kmap[d] = links
    cov = {"diseases_total": len(dis), "evidences_mapped_to_HPO": len(ev_ok),
           "diseases_with_hsdn": sum(1 for v in dis.values() if v["hsdn_how"]), "diseases_with_dismech": sum(1 for v in dis.values() if v["dismech_how"]),
           "diseases_with_any_link": sum(1 for v in kmap.values() if v), "links_total": sum(len(v) for v in kmap.values()),
           "links_by_source": {s: sum(s in x for v in kmap.values() for x in v.values()) for s in ("HSDN_LIT_COOC", "DISMECH_PHENOTYPE")},
           "per_disease": {d: {"hsdn": dis[d]["hsdn_how"], "dismech": dis[d]["dismech_how"], "n_links": len(kmap[d])} for d in dis}}
    (OUT / "kmap.json").write_text(json.dumps(kmap, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "coverage.json").write_text(json.dumps(cov, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in cov.items() if k != "per_disease"}, ensure_ascii=False))
    print({d: v["n_links"] for d, v in cov["per_disease"].items()})


if __name__ == "__main__":
    main()
