"""BASE-19 S1 — 통합 의료 지식 저장소(개념 묶음 + 출처·종류 보존 관계) 생성 (2026-12-04).

원칙(계획 v2 8절·ADD):
  - 개념 묶음 cid = UMLS CUI 가 있으면 CUI, 없으면 '원본체계:코드'(HP:…, MONDO:…, EFO:…, Orphanet:…, DM:<DisMech 키>, OKG:<노드>).
    UMLS 에 없다고 삭제하지 않는다. 서로 다른 CUI 두 개를 하나로 합치지 않는다.
  - 비-UMLS 개념 → CUI 연결은 '공식 교차 참조'(HPO xref, OptimusKG xrefs·umls_cui, SNOMED/ICD/OMIM/Orphanet 코드의 MRCONSO 대응)가
    정확히 1개 CUI 를 가리킬 때만 EXACT. 여러 CUI → UNCERTAIN(각각 기록, 합치지 않음). 이름만 같은 경우 → NAME_SAME(불확실 연결, 합치지 않음).
  - 관계는 원 출처·관계 종류·방향·빈도·부정 여부·근거 유형을 그대로 저장. 문헌 공출현(HSDN·MEDLINE)은 LIT_COOCCUR(확률 아님).
  - UMLS 파생물이므로 재배포 금지 경로(~/medmap_ext_data/cache/b19_kb/)에만 저장, ZIP 제외.
출력: ~/medmap_ext_data/cache/b19_kb/kb.sqlite + build_summary.json(집계)
표: concept(cid,kind,name,tuis) · source_id(cid,sys,code) · term(norm,cid,str,sab,tty,abbr) · crel(c1,rel,c2,src,basis)
    · uhier(child,parent,sab) · urel(c1,rela,c2,sab) · edge(d,x,rtype,src,origin,freq_lo,freq_hi,freq_txt,neg,evid,onset,extra)
    · dm_raw(dkey,cid,json) · map_unresolved(sys,code,name,reason)
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
import yaml

DATA = Path.home() / "medmap" / "data"
META = DATA / "umls" / "2026AA" / "META"
REL = DATA / "umls" / "2026AA" / "relations"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_kb"
DB = OUT / "kb.sqlite"
TOK = re.compile(r"[a-z0-9]+")

TUI_KIND = {}
for t in "T047 T191 T046 T048 T019 T020 T037 T190 T049 T050".split():
    TUI_KIND[t] = "disease"
for t in "T184 T033 T034 T201".split():
    TUI_KIND[t] = "finding"
for t in "T059 T060".split():
    TUI_KIND[t] = "test"
for t in "T121 T200 T195 T129".split():
    TUI_KIND[t] = "drug"
for t in "T023 T029 T030 T022".split():
    TUI_KIND[t] = "anatomy"
KIND_PRI = ["disease", "finding", "test", "drug", "anatomy"]
CODE_SABS = {"SNOMEDCT_US", "ICD10CM", "ICD9CM", "MSH", "HPO", "OMIM", "ORPHANET", "RXNORM", "LNC", "MDR", "NCI", "DRUGBANK", "ICD10", "MEDLINEPLUS"}
ABBR_TTY = {"AB", "ACR", "AA", "AM", "OA"}
HIER_SAB = {"SNOMEDCT_US", "MSH", "HPO", "MDR", "ICD10CM", "NCI", "ICD9CM", "ORPHANET", "OMIM"}
RELA_KEEP = {
    "has_finding_site", "finding_site_of", "has_associated_morphology", "associated_morphology_of", "has_causative_agent", "causative_agent_of",
    "due_to", "cause_of", "has_manifestation", "manifestation_of", "associated_with", "has_associated_finding", "associated_finding_of",
    "may_treat", "may_be_treated_by", "may_prevent", "may_be_prevented_by", "may_diagnose", "may_be_diagnosed_by", "contraindicated_with_disease",
    "has_contraindicated_drug", "disease_has_finding", "is_finding_of_disease", "disease_may_have_finding", "may_be_finding_of_disease",
    "has_pathological_process", "pathological_process_of", "has_clinical_course", "clinical_course_of", "has_interpretation", "interpretation_of",
    "occurs_after", "occurs_before", "has_occurrence", "disease_has_associated_anatomic_site", "is_associated_anatomic_site_of",
    "has_focus", "focus_of", "has_component", "component_of", "interprets", "is_interpreted_by", "has_direct_morphology", "direct_morphology_of",
    "disease_has_abnormal_cell", "has_dose_form", "complicated_by", "complication_of", "disease_mapped_to_gene", "has_definitional_manifestation",
    "definitional_manifestation_of", "disease_excludes_finding", "disease_excludes_abnormal_cell", "induces", "induced_by",
}
HPO_FREQ = {"HP:0040280": (1.0, 1.0, "obligate"), "HP:0040281": (0.80, 0.99, "very frequent"), "HP:0040282": (0.30, 0.79, "frequent"),
            "HP:0040283": (0.05, 0.29, "occasional"), "HP:0040284": (0.01, 0.04, "very rare"), "HP:0040285": (0.0, 0.0, "excluded")}
DM_BAND = {"OBLIGATE": (1.0, 1.0), "VERY_FREQUENT": (0.80, 0.99), "FREQUENT": (0.30, 0.79), "OCCASIONAL": (0.05, 0.29), "VERY_RARE": (0.01, 0.04)}


def norm(s: str) -> str:
    return " ".join(TOK.findall(str(s).lower()))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def freq_of(txt):
    """빈도 문자열 → (하한, 상한, 원문). 'n/m'·'x%'·HPO 빈도 용어. 모르면 (None,None,원문)."""
    if not txt:
        return None, None, None
    t = str(txt).strip()
    if t in HPO_FREQ:
        a, b, _ = HPO_FREQ[t]
        return a, b, t
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", t)
    if m and int(m.group(2)) > 0:
        v = int(m.group(1)) / int(m.group(2))
        return v, v, t
    m = re.fullmatch(r"([\d.]+)\s*%", t)
    if m:
        v = float(m.group(1)) / 100
        return v, v, t
    return None, None, t


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript("""
    PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
    CREATE TABLE concept(cid TEXT PRIMARY KEY, kind TEXT, name TEXT, tuis TEXT);
    CREATE TABLE source_id(cid TEXT, sys TEXT, code TEXT);
    CREATE TABLE term(norm TEXT, cid TEXT, str TEXT, sab TEXT, tty TEXT, abbr INTEGER);
    CREATE TABLE crel(c1 TEXT, rel TEXT, c2 TEXT, src TEXT, basis TEXT);
    CREATE TABLE uhier(child TEXT, parent TEXT, sab TEXT);
    CREATE TABLE urel(c1 TEXT, rela TEXT, c2 TEXT, sab TEXT);
    CREATE TABLE edge(d TEXT, x TEXT, rtype TEXT, src TEXT, origin TEXT, freq_lo REAL, freq_hi REAL, freq_txt TEXT, neg INTEGER, evid TEXT, onset TEXT, extra TEXT);
    CREATE TABLE dm_raw(dkey TEXT, cid TEXT, json TEXT);
    CREATE TABLE map_unresolved(sys TEXT, code TEXT, name TEXT, reason TEXT);
    """)
    summ = {}

    # ---------- 1. UMLS 의미 유형 → 유지 CUI ----------
    log("MRSTY")
    sty = pl.read_csv(REL / "MRSTY.RRF", separator="|", has_header=False, quote_char=None, infer_schema=False).select(
        [pl.col("column_1").alias("CUI"), pl.col("column_2").alias("TUI")])
    sty = sty.filter(pl.col("TUI").is_in(list(TUI_KIND)))
    tuis = defaultdict(set)
    for c, t in sty.iter_rows():
        tuis[c].add(t)
    del sty
    kind = {c: next(k for k in KIND_PRI if any(TUI_KIND[t] == k for t in ts)) for c, ts in tuis.items()}
    keep = set(kind)
    summ["umls_kept_cuis"] = dict(Counter(kind.values()))
    log("kept CUIs", len(keep))

    # ---------- 2. MRCONSO(영어) → 이름·용어·코드 ----------
    log("MRCONSO")
    mc = pl.read_parquet(DATA / "umls" / "mrconso_eng.parquet", columns=["CUI", "ISPREF", "SAB", "TTY", "CODE", "STR", "SUPPRESS"])
    mc = mc.filter(pl.col("CUI").is_in(list(keep)) & (pl.col("SUPPRESS") == "N"))
    code2cui = defaultdict(set)  # (sab, code) → CUI
    pref = {}
    rows_t, rows_s = [], []
    for cui, ispref, sab, tty, code, s, _ in mc.iter_rows():
        n = norm(s)
        if n and len(n) <= 200:
            rows_t.append((n, cui, s[:200], sab, tty, 1 if tty in ABBR_TTY else 0))
        if sab in CODE_SABS and code and code != "NOCODE":
            rows_s.append((cui, sab, code))
            code2cui[(sab, code)].add(cui)
        if cui not in pref or (ispref == "Y" and tty in ("PT", "PN", "MH")):
            pref[cui] = s
        if len(rows_t) >= 500_000:
            con.executemany("INSERT INTO term VALUES(?,?,?,?,?,?)", rows_t)
            rows_t = []
    con.executemany("INSERT INTO term VALUES(?,?,?,?,?,?)", rows_t)
    con.executemany("INSERT INTO source_id VALUES(?,?,?)", list(set(rows_s)))
    con.executemany("INSERT INTO concept VALUES(?,?,?,?)", [(c, kind[c], pref.get(c, ""), ",".join(sorted(tuis[c]))) for c in keep])
    del mc, rows_s
    con.commit()
    log("terms done")

    def cui_by_code(sab, code):
        cs = code2cui.get((sab, code), set())
        return next(iter(cs)) if len(cs) == 1 else (None if not cs else "MULTI")

    extra_concepts = {}  # cid → (kind, name)
    extra_ids = []
    crel = []

    def ensure(cid, k, name):
        if cid not in keep and cid not in extra_concepts:
            extra_concepts[cid] = (k, name)

    # ---------- 3. UMLS 관계(MRREL 스트리밍) ----------
    log("MRREL stream")
    keep_df = pl.DataFrame({"CUI": sorted(keep)})
    lf = pl.scan_csv(REL / "MRREL.RRF", separator="|", has_header=False, quote_char=None, infer_schema=False,
                     new_columns=[f"c{i}" for i in range(17)])
    lf = lf.select([pl.col("c0").alias("CUI1"), pl.col("c3").alias("REL"), pl.col("c4").alias("CUI2"), pl.col("c7").alias("RELA"),
                    pl.col("c10").alias("SAB"), pl.col("c14").alias("SUP")])
    lf = lf.filter((pl.col("SUP") != "O") & (pl.col("CUI1") != pl.col("CUI2")) &
                   (((pl.col("REL") == "PAR") & pl.col("SAB").is_in(list(HIER_SAB))) | ((pl.col("REL") == "RO") & pl.col("RELA").is_in(list(RELA_KEEP)))))
    lf = lf.join(keep_df.lazy(), left_on="CUI1", right_on="CUI", how="semi").join(keep_df.lazy(), left_on="CUI2", right_on="CUI", how="semi")
    rel_pq = OUT / "mrrel_kept.parquet"
    lf.sink_parquet(rel_pq)
    rel = pl.read_parquet(rel_pq)
    h = rel.filter(pl.col("REL") == "PAR").select(["CUI1", "CUI2", "SAB"]).unique()
    con.executemany("INSERT INTO uhier VALUES(?,?,?)", h.iter_rows())   # REL=PAR: CUI2 가 CUI1 의 상위(UMLS 정의: 두 번째 개념의 첫 개념에 대한 관계)
    r = rel.filter(pl.col("REL") == "RO").select(["CUI1", "RELA", "CUI2", "SAB"]).unique()
    con.executemany("INSERT INTO urel VALUES(?,?,?,?)", r.iter_rows())
    summ["umls_hier_rows"] = h.height
    summ["umls_ro_rows"] = r.height
    summ["umls_ro_rela_top"] = dict(Counter(r["RELA"].to_list()).most_common(30))
    del rel, h, r
    con.commit()
    log("MRREL done")

    # ---------- 4. HPO ----------
    log("HPO")
    hp = {}
    cur = None
    for line in (DATA / "hpo" / "hp.obo").read_text(encoding="utf-8").splitlines():
        if line == "[Term]":
            cur = {"syn": [], "xref": [], "isa": []}
            continue
        if line.startswith("[") and line != "[Term]":
            cur = None
            continue
        if cur is None or ": " not in line:
            continue
        k, v = line.split(": ", 1)
        if k == "id":
            cur["id"] = v
            hp[v] = cur
        elif k == "name":
            cur["name"] = v
        elif k == "synonym":
            m = re.match(r'"(.*)" (\w+)(?: (\w+))?', v)
            if m:
                cur["syn"].append((m.group(1), m.group(2), m.group(3) or ""))
        elif k == "xref" and v.startswith("UMLS:"):
            cur["xref"].append(v.split()[0][5:])
        elif k == "is_a":
            cur["isa"].append(v.split()[0])
        elif k == "is_obsolete" and v == "true":
            cur["obsolete"] = True
    hp2cid = {}
    for hid, t in hp.items():
        if t.get("obsolete"):
            continue
        xs = {c for c in t["xref"] if c in keep} or ({cui_by_code("HPO", hid)} - {None, "MULTI"})
        if len(xs) == 1:
            cid = next(iter(xs))
            crel.append((hid, "EXACT", cid, "HPO", "xref"))
        else:
            cid = hid
            ensure(cid, "finding", t.get("name", ""))
            for c in xs:
                crel.append((hid, "UNCERTAIN", c, "HPO", "multi_xref"))
        hp2cid[hid] = cid
        extra_ids.append((cid, "HPO", hid))
        rows = [(norm(t.get("name", "")), cid, t.get("name", ""), "HPO_OBO", "PT", 0)]
        rows += [(norm(s), cid, s, "HPO_OBO", f"SY_{typ}", 1 if st == "abbreviation" else 0) for s, typ, st in t["syn"]]
        con.executemany("INSERT INTO term VALUES(?,?,?,?,?,?)", [r_ for r_ in rows if r_[0]])
    hp_hier = [(hp2cid[h_], hp2cid[p]) for h_, t in hp.items() if h_ in hp2cid for p in t["isa"] if p in hp2cid and hp2cid[h_] != hp2cid[p]]
    con.executemany("INSERT INTO uhier VALUES(?,?,'HPO_OBO')", list(set(hp_hier)))

    # phenotype.hpoa
    def dis_cid(dbid, name):
        sysn, code = dbid.split(":", 1)
        sab = {"OMIM": "OMIM", "ORPHA": "ORPHANET", "DECIPHER": None}.get(sysn)
        c = cui_by_code(sab, code) if sab else None
        if c and c != "MULTI":
            crel.append((dbid, "EXACT", c, "HPOA", f"{sab}_code"))
            extra_ids.append((c, sysn, dbid))
            return c
        ensure(dbid, "disease", name)
        extra_ids.append((dbid, sysn, dbid))
        if c == "MULTI":
            crel.append((dbid, "UNCERTAIN", "|".join(sorted(code2cui[(sab, code)])), "HPOA", f"{sab}_multi"))
        return dbid
    hp_rows = []
    dmap = {}
    with open(DATA / "hpo" / "phenotype.hpoa", encoding="utf-8") as f:
        hdr = None
        for line in f:
            if line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if hdr is None:
                hdr = p
                continue
            o = dict(zip(hdr, p))
            if o.get("aspect") != "P" or o["hpo_id"] not in hp2cid:
                continue
            if o["database_id"] not in dmap:
                dmap[o["database_id"]] = dis_cid(o["database_id"], o["disease_name"])
            lo, hi, ft = freq_of(o.get("frequency"))
            hp_rows.append((dmap[o["database_id"]], hp2cid[o["hpo_id"]], "PHENOTYPE", "HPO", "HPO", lo, hi, ft, 1 if o.get("qualifier") == "NOT" else 0,
                            o.get("evidence"), o.get("onset"), json.dumps({"db": o["database_id"], "hp": o["hpo_id"], "sex": o.get("sex"), "ref": o.get("reference")})))
    con.executemany("INSERT INTO edge VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", hp_rows)
    summ["hpo_terms"] = len(hp2cid)
    summ["hpo_terms_mapped_to_cui"] = sum(1 for k, v in hp2cid.items() if v != k)
    summ["hpoa_edges"] = len(hp_rows)
    summ["hpoa_diseases"] = len(dmap)
    summ["hpoa_diseases_mapped_to_cui"] = sum(1 for k, v in dmap.items() if v != k)
    log("HPO done")

    # ---------- 5. OptimusKG ----------
    log("OptimusKG")
    B = DATA / "optimuskg" / "gold"
    okg2cid = {}

    def okg_node(node_id, kind_, props):
        xs = list(props.get("xrefs") or [])
        cand = set()
        basis = []
        if props.get("umls_cui") and props["umls_cui"] in keep:
            cand.add(props["umls_cui"])
            basis.append("umls_cui")
        for x in xs:
            if x.startswith("UMLS:") and x[5:] in keep:
                cand.add(x[5:])
                basis.append("xref_umls")
        if not cand:
            for x in xs:
                for pre, sab in (("SCTID:", "SNOMEDCT_US"), ("ICD10CM:", "ICD10CM"), ("ICD9:", "ICD9CM"), ("OMIM:", "OMIM"), ("Orphanet:", "ORPHANET"),
                                 ("MESH:", "MSH"), ("HP:", "HPO")):
                    if x.startswith(pre):
                        code = x[len(pre):] if pre != "HP:" else x
                        c = cui_by_code(sab, code)
                        if c and c != "MULTI":
                            cand.add(c)
                            basis.append(f"xref_{sab}")
            for s in props.get("snomed_concept_ids") or []:
                c = cui_by_code("SNOMEDCT_US", str(s).split(".")[0])
                if c and c != "MULTI":
                    cand.add(c)
                    basis.append("snomed_ids")
        if node_id.startswith("HP_") and node_id.replace("_", ":") in hp2cid:
            return hp2cid[node_id.replace("_", ":")]
        if len(cand) == 1:
            c = next(iter(cand))
            crel.append((f"OKG:{node_id}", "EXACT", c, "OPTIMUSKG", ",".join(sorted(set(basis)))))
            extra_ids.append((c, "OKG", node_id))
            return c
        cid = node_id.replace("_", ":", 1)
        ensure(cid, kind_, props.get("name") or "")
        extra_ids.append((cid, "OKG", node_id))
        for c in cand:
            crel.append((cid, "UNCERTAIN", c, "OPTIMUSKG", "multi_xref"))
        return cid

    for nm, kd in (("disease", "disease"), ("phenotype", "finding"), ("drug", "drug"), ("exposure", "exposure")):
        t = pq.read_table(B / "nodes" / f"{nm}.parquet")
        trows = []
        for nid, props in zip(t.column("id").to_pylist(), t.column("properties").to_pylist()):
            props = props or {}
            cid = okg_node(nid, kd, props)
            okg2cid[nid] = cid
            names = [props.get("name")] + list(props.get("exact_synonyms") or []) + list(props.get("related_synonyms") or [])
            trows += [(norm(s), cid, s[:200], f"OKG_{nm}", "PT" if i == 0 else "SY", 0) for i, s in enumerate(names) if s and norm(s)]
        con.executemany("INSERT INTO term VALUES(?,?,?,?,?,?)", trows)
        summ[f"okg_{nm}_nodes"] = t.num_rows
        summ[f"okg_{nm}_mapped_to_cui"] = sum(1 for k in t.column("id").to_pylist() if okg2cid[k] in keep)
        del t
    ER = {"disease_phenotype": "PHENOTYPE", "drug_disease": None, "exposure_disease": "EXPOSURE", "disease_disease": "HIER"}
    for en, rt in ER.items():
        t = pq.read_table(B / "edges" / f"{en}.parquet")
        rows, hier = [], []
        for a, b_, rel_, props in zip(t.column("from").to_pylist(), t.column("to").to_pylist(), t.column("relation").to_pylist(), t.column("properties").to_pylist()):
            props = props or {}
            ca, cb = okg2cid.get(a), okg2cid.get(b_)
            if not ca or not cb:
                continue
            src = props.get("sources") or {}
            origin = ",".join((src.get("indirect") or []) + (src.get("direct") or []))
            if en == "disease_disease":
                hier.append((ca, cb, "OKG"))   # PARENT: from 의 상위가 to (OptimusKG 정의 — 확인용 표본 점검 필요)
                continue
            if en == "drug_disease":
                rows.append((cb, ca, {"INDICATION": "DRUG_INDICATION", "CONTRAINDICATION": "DRUG_CONTRA", "OFF_LABEL_USE": "DRUG_OFFLABEL"}.get(rel_, rel_),
                             "OPTIMUSKG", origin, None, None, None, 0, None, None,
                             json.dumps({"phase": props.get("highest_clinical_trial_phase"), "conflict": props.get("relation_conflict")})))
                continue
            if en == "exposure_disease":
                rows.append((cb, ca, rt, "OPTIMUSKG", origin, None, None, None, 0, None, None, None))
                continue
            fr = (props.get("frequency") or [None])[0]
            lo, hi, ft = freq_of(fr)
            rows.append((ca, cb, rt, "OPTIMUSKG", origin, lo, hi, ft, 1 if props.get("qualifier_not") else 0, ",".join(props.get("evidence_type") or []),
                         ",".join(props.get("onset") or []), json.dumps({"ref": (props.get("references") or [])[:3]})))
        con.executemany("INSERT INTO edge VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        if hier:
            con.executemany("INSERT INTO uhier VALUES(?,?,?)", hier)
        summ[f"okg_edges_{en}"] = len(rows) + len(hier)
        del t
    con.commit()
    log("OptimusKG done")

    # ---------- 6. DisMech ----------
    log("DisMech")
    term_dis = defaultdict(set)  # 질환 이름(정규화) → 질환 cid (이름 연결용, 질환 개념만)
    for n_, cid in con.execute("SELECT t.norm, t.cid FROM term t JOIN concept c ON c.cid=t.cid WHERE c.kind='disease'"):
        term_dis[n_].add(cid)
    for cid, (k_, nm_) in extra_concepts.items():
        if k_ == "disease" and nm_:
            term_dis[norm(nm_)].add(cid)
    DMD = DATA / "dismech" / "raw" / "dismech" / "kb" / "disorders"
    dm_rows, dm_edges = [], []
    dm_stat = Counter()
    for f in sorted(DMD.glob("*.yaml")):
        try:
            d = yaml.safe_load(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            dm_stat["yaml_error"] += 1
            continue
        if not isinstance(d, dict):
            continue
        dkey = f.stem
        mondo = ((d.get("disease_term") or {}).get("term") or {}).get("id") or ""
        cid = None
        if mondo:
            okg_id = mondo.replace(":", "_")
            if okg_id in okg2cid:
                cid = okg2cid[okg_id]
                dm_stat["via_mondo_okg"] += 1
        if cid is None:
            names = {d.get("name", ""), ((d.get("disease_term") or {}).get("term") or {}).get("label", ""), (d.get("disease_term") or {}).get("preferred_term", "")}
            hits = set()
            for n_ in names:
                hits |= term_dis.get(norm(n_), set()) if n_ else set()
            if len(hits) == 1:
                cid = next(iter(hits))
                crel.append((f"DM:{dkey}", "NAME_SAME", cid, "DISMECH", "exact_name_unique"))
                dm_stat["via_name_unique"] += 1
            else:
                cid = f"DM:{dkey}"
                ensure(cid, "disease", d.get("name", dkey))
                for h_ in hits:
                    crel.append((cid, "UNCERTAIN", h_, "DISMECH", "exact_name_multi"))
                dm_stat["own_id" + ("_multi_name" if hits else "")] += 1
        extra_ids.append((cid, "DISMECH", dkey))
        if mondo:
            extra_ids.append((cid, "MONDO", mondo))
        syn = [s if isinstance(s, str) else (s or {}).get("name", "") for s in d.get("synonyms") or []]
        con.executemany("INSERT INTO term VALUES(?,?,?,?,?,?)", [(norm(s), cid, s[:200], "DISMECH", "SY", 0) for s in [d.get("name", "")] + syn if s and norm(s)])
        keep_keys = ("name", "disease_term", "phenotypes", "pathophysiology", "diagnosis", "differential_diagnoses", "environmental", "progression",
                     "prevalence", "parents", "has_subtypes", "genetic", "biochemical", "histopathology", "imaging_findings", "stages", "infectious_agent",
                     "clinical_burden", "epidemiology", "definitions", "mechanistic_hypotheses", "treatments")
        slim = {k: d.get(k) for k in keep_keys if d.get(k) is not None}

        def strip_ev(x):
            if isinstance(x, dict):
                return {k: strip_ev(v) for k, v in x.items() if k not in ("evidence", "snippet", "explanation", "reference_title")}
            if isinstance(x, list):
                return [strip_ev(v) for v in x]
            return x
        dm_rows.append((dkey, cid, json.dumps(strip_ev(slim), ensure_ascii=False, default=str)))
        for p in d.get("phenotypes") or []:
            if not isinstance(p, dict):
                continue
            hid = (((p.get("phenotype_term") or {}).get("term")) or {}).get("id")
            x = hp2cid.get(hid) if hid else None
            band = p.get("frequency")
            lo, hi = DM_BAND.get(band, (None, None))
            if x is None:
                x = f"DMPH:{norm(p.get('name', ''))}"
                ensure(x, "finding", p.get("name", ""))
            n_ev = len(p.get("evidence") or [])
            dm_edges.append((cid, x, "PHENOTYPE", "DISMECH", "DISMECH", lo, hi, band, 0, f"n_evidence={n_ev}", None,
                             json.dumps({"dkey": dkey, "diagnostic": p.get("diagnostic"), "name": p.get("name"), "hp": hid,
                                         "sequelae": [s.get("target") for s in p.get("sequelae") or [] if isinstance(s, dict)]})))
        for t_ in d.get("diagnosis") or []:
            if isinstance(t_, dict) and t_.get("name"):
                dm_edges.append((cid, f"DMTEST:{norm(t_['name'])}", "DX_TEST", "DISMECH", "DISMECH", None, None, None, 0, None, None,
                                 json.dumps({k: v for k, v in t_.items() if k in ("name", "category", "notes", "finding", "result", "description")}, default=str)[:2000]))
                ensure(f"DMTEST:{norm(t_['name'])}", "test", t_["name"])
        for x_ in d.get("differential_diagnoses") or []:
            nm2 = x_.get("name") if isinstance(x_, dict) else x_
            if nm2:
                dm_edges.append((cid, f"NAME:{norm(nm2)}", "DIFFERENTIAL", "DISMECH", "DISMECH", None, None, None, 0, None, None, json.dumps({"name": nm2})))
        for e_ in d.get("environmental") or []:
            if isinstance(e_, dict) and e_.get("name"):
                dm_edges.append((cid, f"NAME:{norm(e_['name'])}", "RISK_ENV", "DISMECH", "DISMECH", None, None, None, 0, None, None,
                                 json.dumps({"name": e_["name"], "effects": [m.get("environmental_effect") for m in e_.get("influences_mechanisms") or [] if isinstance(m, dict)]})))
    con.executemany("INSERT INTO dm_raw VALUES(?,?,?)", dm_rows)
    con.executemany("INSERT INTO edge VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", dm_edges)
    summ["dismech"] = dict(dm_stat)
    summ["dismech_edges"] = dict(Counter(e[2] for e in dm_edges))
    con.commit()
    log("DisMech done")

    # ---------- 7. 문헌 공출현(HSDN·MEDLINE) — 확률 아님 ----------
    log("LIT")
    hs = pq.read_table(DATA / "hsdn" / "processed" / "hsdn_edges_mesh.parquet").to_pylist()
    rows = []
    for o in hs:
        d_ = o["disease_cui"] if o["disease_cui"] in keep else (cui_by_code("MSH", o["disease_mesh_id"]) or f"MSH:{o['disease_mesh_id']}")
        s_ = o["symptom_cui"] if o["symptom_cui"] in keep else (cui_by_code("MSH", o["symptom_mesh_id"]) or f"MSH:{o['symptom_mesh_id']}")
        if d_ == "MULTI" or s_ == "MULTI":
            continue
        ensure(d_, "disease", o["disease_mesh_term"])
        ensure(s_, "finding", o["symptom_mesh_term"])
        rows.append((d_, s_, "LIT_COOCCUR", "HSDN", "PubMed", None, None, None, 0, None, None,
                     json.dumps({"cooc": o["pubmed_cooccurrence"], "tfidf": o["tfidf_score"]})))
    do2mesh = {}
    for line in (DATA / "medline_disease_symptom" / "raw" / "DO-slim-to-mesh.tsv").read_text().splitlines()[1:]:
        p = line.split("\t")
        if len(p) >= 3:
            do2mesh[p[0]] = p[2]
    for line in (DATA / "medline_disease_symptom" / "raw" / "disease-symptom-cooccurrence.tsv").read_text().splitlines()[1:]:
        p = line.split("\t")
        if len(p) < 9 or p[0] not in do2mesh:
            continue
        d_ = cui_by_code("MSH", do2mesh[p[0]]) or f"MSH:{do2mesh[p[0]]}"
        s_ = cui_by_code("MSH", p[2]) or f"MSH:{p[2]}"
        if d_ == "MULTI" or s_ == "MULTI":
            continue
        ensure(d_, "disease", p[1])
        ensure(s_, "finding", p[3])
        rows.append((d_, s_, "LIT_COOCCUR", "MEDLINE_DOSYM", "PubMed", None, None, None, 0, None, None,
                     json.dumps({"cooc": int(p[4]), "enrichment": float(p[6]), "or": float(p[7]), "p": float(p[8])})))
    con.executemany("INSERT INTO edge VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    summ["lit_edges"] = dict(Counter(r_[3] for r_ in rows))

    # ---------- 8. 마무리 ----------
    con.executemany("INSERT OR IGNORE INTO concept VALUES(?,?,?,?)", [(c, k_, n_, "") for c, (k_, n_) in extra_concepts.items()])
    con.executemany("INSERT INTO source_id VALUES(?,?,?)", list(set(extra_ids)))
    con.executemany("INSERT INTO crel VALUES(?,?,?,?,?)", crel)
    log("index")
    con.executescript("""
    CREATE INDEX i_term ON term(norm); CREATE INDEX i_term_cid ON term(cid);
    CREATE INDEX i_sid ON source_id(sys, code); CREATE INDEX i_sid_c ON source_id(cid);
    CREATE INDEX i_uh_c ON uhier(child); CREATE INDEX i_uh_p ON uhier(parent);
    CREATE INDEX i_ur_1 ON urel(c1); CREATE INDEX i_ur_2 ON urel(c2);
    CREATE INDEX i_e_d ON edge(d); CREATE INDEX i_e_x ON edge(x); CREATE INDEX i_crel1 ON crel(c1); CREATE INDEX i_crel2 ON crel(c2);
    CREATE INDEX i_dm ON dm_raw(cid);
    """)
    con.commit()
    summ["concepts_total"] = con.execute("SELECT count(*) FROM concept").fetchone()[0]
    summ["concepts_by_kind"] = dict(con.execute("SELECT kind, count(*) FROM concept GROUP BY kind").fetchall())
    summ["non_umls_concepts"] = len(extra_concepts)
    summ["terms"] = con.execute("SELECT count(*) FROM term").fetchone()[0]
    summ["edges_by_type_src"] = {f"{a}|{b}": n for a, b, n in con.execute("SELECT rtype, src, count(*) FROM edge GROUP BY rtype, src")}
    summ["crel"] = {f"{a}|{b}": n for a, b, n in con.execute("SELECT rel, src, count(*) FROM crel GROUP BY rel, src")}
    con.close()
    (OUT / "build_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    log("DONE", json.dumps(summ, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    sys.exit(main())
