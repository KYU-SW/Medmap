"""로컬 공식 용어 원본에서 '모듈이 쓰는 ID 의 존재·활성 여부와 그 사이 IS_A' 만 추출(내용 복사 없음, ID 만).

입력(읽기 전용, 이미 설치된 로컬 자료):
  - SNOMED CT INT RF2 20260901 Snapshot: Concept(active), Relationship(typeId 116680003 IS_A, active=1)
  - HPO hp.obo hp/releases/2026-09-01: [Term] id·is_a·is_obsolete
  - UMLS 2026AA mrconso_eng.parquet(CUI·SAB·CODE·SUPPRESS 열만) + MRREL.RRF(grep -F 로 대상 CUI 행만, SAB=NCI REL=PAR)
출력: modules/official_ids_20261124.json — {system: {code: {...존재·활성·CUI}}, isa: [(system, child, parent)]}
  라이선스: SNOMED·UMLS 는 ID 와 존재 여부만 기록한다(용어 문자열·정의 미기록). HPO 이름도 기록하지 않는다(모듈 라벨은 직접 작성).
실행: nohup ~/ai_env/bin/python tools/extract_official_ids.py > logs/extract_official_ids_<시각>.log 2>&1 &
환자 데이터 읽지 않음. 대용량은 스트리밍(줄 단위), 메모리 상한 수백 MB.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from ontology.data_guard import install  # noqa: E402

install(block_official_raw=False)            # 환자 데이터 경로는 계속 차단

DATA = Path.home() / "medmap" / "data"
SCT = DATA / "snomed" / "SnomedCT_InternationalRF2_PRODUCTION_20260901T120000Z" / "Snapshot" / "Terminology"
HPO = DATA / "hpo" / "hp.obo"
MRCONSO_PQ = DATA / "umls" / "mrconso_eng.parquet"
MRREL = DATA / "umls" / "2026AA" / "relations" / "MRREL.RRF"
OUT = HERE / "modules" / "official_ids_20261124.json"

SNOMED_SEEDS = ["13645005", "195951007", "59282003", "706870000", "128053003", "363358000", "93880001", "254637007", "254632001",
                "254626006", "254634000", "448993007", "709044004", "87522002", "271737000", "66612000", "84114007", "233604007",
                "73211009", "22298006"]
HPO_SEEDS = ["HP:0002094", "HP:0012735", "HP:0100749", "HP:0033771", "HP:0002105", "HP:0001279", "HP:0012514", "HP:0012398",
             "HP:0012833", "HP:0002789", "HP:0001649", "HP:0012418", "HP:0033709", "HP:0002625", "HP:0002204", "HP:0100526",
             "HP:0030358", "HP:0030078", "HP:0030359", "HP:0030357", "HP:0001891", "HP:0001931", "HP:0001903", "HP:0012622",
             "HP:0001635", "HP:0002090", "HP:0000819", "HP:0001658", "HP:0006510", "HP:0010741", "HP:0002814"]
NCI_CUIS = {"CUI_REDACTED": "C4878", "CUI_REDACTED": "C2926", "CUI_REDACTED": "C3512", "CUI_REDACTED": "C3493", "CUI_REDACTED": "C4917",
            "CUI_REDACTED": "C135017", "CUI_REDACTED": "C7377"}
LNC = ["718-7", "2276-4", "2498-4", "2502-3", "2160-0", "98979-8", "48065-7", "48066-5", "30934-4", "33762-6", "21665-5", "2345-7",
       "4548-4"]
RXNORM = ["1364430", "1114195", "24947", "1433693", "24909", "1721560", "2555", "6809"]
HGNC = ["HGNC:3236", "HGNC:427"]
OTHER = {"NCI": ["C3199", "C50713", "C148633", "C80078", "C84484", "C2869", "C50577", "C3333", "C2985", "C27996"],
         "ICD10CM": ["J44.9", "J44.1", "I26", "N18.9", "D50.9", "I50.9", "E08-E13", "I21"]}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def snomed() -> tuple[dict, list]:
    seeds = set(SNOMED_SEEDS)
    out = {s: {"exists": False, "active": None} for s in seeds}
    with open(SCT / "sct2_Concept_Snapshot_INT_20260901.txt", encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.split("\t", 3)
            if p[0] in seeds:
                out[p[0]] = {"exists": True, "active": p[2] == "1"}
    isa = []
    with open(SCT / "sct2_Relationship_Snapshot_INT_20260901.txt", encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[2] == "1" and p[7] == "116680003" and p[4] in seeds and p[5] in seeds:
                isa.append(("SNOMEDCT", p[4], p[5]))
    log("snomed", sum(v["active"] for v in out.values() if v["active"]), "active,", len(isa), "isa among seeds")
    return out, sorted(set(isa))


def hpo() -> tuple[dict, list]:
    seeds = set(HPO_SEEDS)
    terms, cur = {}, None
    with open(HPO, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line == "[Term]":
                cur = {"id": None, "is_a": [], "obsolete": False}
            elif line.startswith("[") and line.endswith("]"):
                cur = None
            elif cur is not None and line.startswith("id: "):
                cur["id"] = line[4:]
                terms[cur["id"]] = cur
            elif cur is not None and line.startswith("is_a: "):
                cur["is_a"].append(line[6:].split(" ! ")[0])
            elif cur is not None and line.startswith("is_obsolete: true"):
                cur["obsolete"] = True
    out = {s: {"exists": s in terms, "active": (not terms[s]["obsolete"]) if s in terms else None} for s in seeds}
    isa = sorted({("HPO", s, p) for s in seeds if s in terms for p in terms[s]["is_a"] if p in seeds})
    log("hpo", len(terms), "terms;", len(isa), "isa among seeds")
    return out, isa


def umls_codes() -> dict:
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    want = {"LNC": LNC, "RXNORM": RXNORM, "HGNC": HGNC, "NCI": list(NCI_CUIS.values()) + OTHER["NCI"], "ICD10CM": OTHER["ICD10CM"]}
    t = pq.read_table(MRCONSO_PQ, columns=["CUI", "SAB", "CODE", "SUPPRESS"], filters=[("SAB", "in", list(want))])
    out = {}
    for sab, codes in want.items():
        m = t.filter(pc.and_(pc.equal(t["SAB"], sab), pc.is_in(t["CODE"], value_set=pa.array(codes))))
        found = {}
        for c, code, sup in zip(m["CUI"].to_pylist(), m["CODE"].to_pylist(), m["SUPPRESS"].to_pylist()):
            found.setdefault(code, {"exists": True, "cuis": set(), "unsuppressed": False})
            found[code]["cuis"].add(c)
            found[code]["unsuppressed"] |= (sup == "N")
        out[sab] = {code: ({**found[code], "cuis": sorted(found[code]["cuis"])} if code in found else {"exists": False}) for code in codes}
    log("umls codes", {k: sum(v["exists"] for v in d.values()) for k, d in out.items()})
    return out


def nci_isa() -> list:
    pats = []
    for c in NCI_CUIS:
        pats += ["-e", f"{c}|"]
    r = subprocess.run(["grep", "-F", *pats, str(MRREL)], capture_output=True, text=True, env={"LC_ALL": "C"}, check=False)
    isa = set()
    for line in r.stdout.splitlines():
        p = line.split("|")
        if len(p) > 10 and p[10] == "NCI" and p[3] == "PAR" and p[0] in NCI_CUIS and p[4] in NCI_CUIS:
            isa.add(("NCIT", NCI_CUIS[p[0]], NCI_CUIS[p[4]]))        # REL=PAR: CUI2 가 CUI1 의 상위
    log("nci isa among seeds", len(isa))
    return sorted(isa)


def main() -> None:
    t0 = time.time()
    sct, sct_isa = snomed()
    hp, hp_isa = hpo()
    um = umls_codes()
    nisa = nci_isa()
    doc = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "note": "ID·존재·활성 여부·seed 사이 IS_A 만. 용어 문자열 미기록(라이선스).",
           "sources": {"SNOMEDCT": "INT RF2 20260901", "HPO": "hp/releases/2026-09-01", "UMLS": "2026AA (NCI 2025_08D, LNC 2.82, RXNORM 20AA_260302F, HGNC 2025_04, ICD10CM 2026)"},
           "SNOMEDCT": sct, "HPO": hp, "UMLS": um, "isa": [list(x) for x in sct_isa + hp_isa + nisa]}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    log("wrote", OUT, f"{time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
