"""EXP-DO-03A-R1 PART A: COPD 질병 개념·공식 매핑을 로컬 표준 용어 원본에서 'ID 로만' 확인한다.

입력(읽기 전용, 이미 설치된 로컬 용어 자료 — 환자 데이터 아님):
  - UMLS 2026AA mrconso_eng.parquet(CUI·SAB·CODE·TTY·SUPPRESS 열만 — STR 열은 읽지 않음)
  - SNOMED CT INT RF2 20260901 Snapshot: Concept(active), Relationship(IS_A 116680003, active=1),
    Refset/Map ExtendedMap(ICD-10 complex map 447562003 — mapRule·mapAdvice 문자열은 기록하지 않음, 규칙이 무조건(TRUE/OTHERWISE TRUE)인지만)
대상 코드(01A 코호트 정의 is_copd 와 같은 범위): ICD-10-CM J44*, ICD-9-CM 491.2*·496 + 비교용 HPO HP:0006510(02A 매핑).
출력: knowledge/copd_terminology_ids.json — ID·존재·활성·CUI·IS_A 경로(ID)·공식 맵 대상 코드만. 용어 문자열·정의 미기록(UMLS·SNOMED 재배포 금지).
MONDO: 로컬 원본이 없으면 'NOT_AVAILABLE_LOCALLY'(미검증)로 기록한다.
실행: nohup ~/ai_env/bin/python -I tools/extract_copd_terminology_ids.py > logs/terminology_<시각>.log 2>&1 &
"""
from __future__ import annotations

import collections
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = Path.home() / "medmap" / "data"
SCT = DATA / "snomed" / "SnomedCT_InternationalRF2_PRODUCTION_20260901T120000Z" / "Snapshot"
MRCONSO_PQ = DATA / "umls" / "mrconso_eng.parquet"
OUT = HERE / "knowledge" / "copd_terminology_ids.json"
COPD_SCT = "13645005"
ISA = "116680003"
ICD10_MAP_REFSET = "447562003"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def in_scope_icd(sab: str, code: str) -> bool:
    """점(.) 위치까지 비교한다. ICD-9-CM 에는 시술 코드(예 49.12, 49.6)가 함께 있어 점을 지우면 진단 코드 491.2x·496 과 충돌한다
    (첫 실행에서 발견해 수정). MIMIC diagnoses_icd 는 진단 코드만 담는다."""
    if sab == "ICD10CM":
        return code.startswith("J44")
    if sab == "ICD9CM":
        return code.startswith("491.2") or code == "496"
    return False


def umls() -> dict:
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    t = pq.read_table(MRCONSO_PQ, columns=["CUI", "SAB", "TTY", "CODE", "SUPPRESS"])
    sabs = set(pc.unique(t["SAB"]).to_pylist())
    log("umls rows", t.num_rows, "sabs", len(sabs))
    sub = t.filter(pc.is_in(t["SAB"], value_set=__import__("pyarrow").array(["ICD10CM", "ICD9CM", "SNOMEDCT_US", "HPO"])))
    rows = sub.to_pylist()
    icd = collections.defaultdict(lambda: {"cuis": set(), "ttys": set(), "suppress": set()})
    for r in rows:
        if r["SAB"] in ("ICD10CM", "ICD9CM") and in_scope_icd(r["SAB"], r["CODE"]):
            k = (r["SAB"], r["CODE"])
            icd[k]["cuis"].add(r["CUI"])
            icd[k]["ttys"].add(r["TTY"])
            icd[k]["suppress"].add(r["SUPPRESS"])
    cuis = {c for v in icd.values() for c in v["cuis"]}
    sct_by_cui, cui_of_sct, hpo = collections.defaultdict(set), collections.defaultdict(set), {}
    for r in rows:
        if r["SAB"] == "SNOMEDCT_US" and (r["CUI"] in cuis or r["CODE"] == COPD_SCT):
            if r["SUPPRESS"] == "N":
                sct_by_cui[r["CUI"]].add(r["CODE"])
            cui_of_sct[r["CODE"]].add(r["CUI"])
        if r["SAB"] == "HPO" and r["CODE"] == "HP:0006510":
            hpo.setdefault("cuis", set()).add(r["CUI"])
    return {"sabs_has_mondo": "MONDO" in sabs, "icd": icd, "sct_by_cui": sct_by_cui, "cui_of_sct": cui_of_sct, "hpo": hpo}


def snomed(cands: set) -> dict:
    active = {}
    with open(SCT / "Terminology" / "sct2_Concept_Snapshot_INT_20260901.txt", encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.split("\t", 3)
            if p[0] in cands:
                active[p[0]] = p[2] == "1"
    parents = collections.defaultdict(set)
    with open(SCT / "Terminology" / "sct2_Relationship_Snapshot_INT_20260901.txt", encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[2] == "1" and p[7] == ISA:
                parents[p[4]].add(p[5])
    log("snomed isa parents", len(parents))

    def path_to_copd(c: str):
        """BFS 상위 방향. 13645005 에 닿으면 경로(ID 목록), 아니면 None."""
        if c == COPD_SCT:
            return [c]
        prev, seen, frontier = {}, {c}, [c]
        while frontier:
            nxt = []
            for x in frontier:
                for pa in sorted(parents.get(x, ())):
                    if pa in seen:
                        continue
                    seen.add(pa)
                    prev[pa] = x
                    if pa == COPD_SCT:
                        out = [pa]
                        while out[-1] != c:
                            out.append(prev[out[-1]])
                        return list(reversed(out))
                    nxt.append(pa)
            frontier = nxt
        return None
    paths = {c: path_to_copd(c) for c in sorted(cands)}
    # COPD 의 상위(질병이 더 넓은 쪽) — '하위 승격 금지' 검사용
    anc = set()
    fr = [COPD_SCT]
    while fr:
        nxt = []
        for x in fr:
            for pa in parents.get(x, ()):
                if pa not in anc:
                    anc.add(pa)
                    nxt.append(pa)
        fr = nxt
    maps = []
    with open(SCT / "Refset" / "Map" / "der2_iisssccRefset_ExtendedMapSnapshot_INT_20260901.txt", encoding="utf-8") as f:
        hdr = next(f).rstrip("\n").split("\t")
        ix = {k: i for i, k in enumerate(hdr)}
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[ix["active"]] != "1" or p[ix["refsetId"]] != ICD10_MAP_REFSET:
                continue
            src, tgt = p[ix["referencedComponentId"]], p[ix["mapTarget"]]
            if src in cands or tgt.replace(".", "").startswith("J44"):
                rule = p[ix["mapRule"]]
                maps.append({"snomed": src, "icd10_who_target": tgt, "map_group": p[ix["mapGroup"]], "map_priority": p[ix["mapPriority"]],
                             "rule_unconditional": rule in ("TRUE", "OTHERWISE TRUE"),
                             "snomed_path_to_copd": path_to_copd(src)})
    return {"active": active, "paths": paths, "is_ancestor_of_copd": sorted(c for c in cands if c in anc), "icd10_who_maps": maps}


def main() -> int:
    t0 = time.time()
    u = umls()
    log("umls icd codes", len(u["icd"]))
    cands = {COPD_SCT} | {c for s in u["sct_by_cui"].values() for c in s}
    s = snomed(cands)
    copd_cuis = sorted(u["cui_of_sct"].get(COPD_SCT, ()))
    out_icd = {}
    for (sab, code), v in sorted(u["icd"].items()):
        links = []
        for cui in sorted(v["cuis"]):
            for sc in sorted(u["sct_by_cui"].get(cui, ())):
                links.append({"cui": cui, "snomed": sc, "snomed_active": s["active"].get(sc), "path_to_copd": s["paths"].get(sc),
                              "snomed_is_ancestor_of_copd": sc in s["is_ancestor_of_copd"]})
        out_icd[f"{sab}:{code}"] = {"system": sab, "code": code, "code_nodot": code.replace(".", ""), "cuis": sorted(v["cuis"]),
                                    "ttys": sorted(v["ttys"]), "suppress": sorted(v["suppress"]), "same_cui_as_copd_snomed": bool(set(v["cuis"]) & set(copd_cuis)),
                                    "snomed_links": links}
    doc = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": "tools/extract_copd_terminology_ids.py",
           "tool_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "sources": {"UMLS": "2026AA mrconso_eng.parquet (CUI,SAB,TTY,CODE,SUPPRESS)", "SNOMEDCT": "INT RF2 20260901 Snapshot",
                       "SNOMED_ICD10_MAP": f"ExtendedMap refset {ICD10_MAP_REFSET} (ICD-10 WHO 대상)"},
           "license_note": "ID·존재·활성·CUI·IS_A 경로·맵 대상 코드만 기록. 용어 문자열·정의·맵 규칙 문자열 미기록.",
           "copd_snomed": {"id": COPD_SCT, "active": s["active"].get(COPD_SCT), "cuis": copd_cuis},
           "hpo_HP_0006510": {"cuis": sorted(u["hpo"].get("cuis", ())), "same_cui_as_copd_snomed": bool(set(u["hpo"].get("cuis", ())) & set(copd_cuis))},
           "mondo": {"local_source": "NOT_AVAILABLE_LOCALLY", "umls_has_mondo_sab": u["sabs_has_mondo"],
                     "cited_id": "MONDO:0005002(02B 모듈의 DisMech 인용, 원본 미보유 — 미검증)"},
           "icd_codes": out_icd, "snomed_icd10_who_maps": s["icd10_who_maps"], "elapsed_s": round(time.time() - t0, 1)}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    log("written", OUT, "elapsed", doc["elapsed_s"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
