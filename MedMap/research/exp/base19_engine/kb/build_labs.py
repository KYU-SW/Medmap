"""BASE-19 S1-d — 검사 항목 공통 개념(lab concept) + 검사 이름·약어 사전 (2026-12-04).

배경: ALT·AST·CRP·WBC 등은 UMLS 에서 효소·단백질·세포(분석물) 의미 유형이라 일반 용어 사전(질환·소견·검사 절차)에 없다.
방법:
  1) 자료별 검사 항목 이름 목록(환자 정보 아님): MIMIC-IV d_labitems(label·fluid·category) · eICU lab.labname(고유값) · MC-MED labs.Component_name(고유값, TRAIN 행만 읽지 않고 이름 열만 — 이름 목록은 환자 정보 아님)
  2) 이름 정규화 → UMLS 측정·분석물 개념(T059 검사절차·T201 임상속성·T034 검사결과·T116 단백질·T126 효소·T123 생리활성물질·T196 원소·T197 무기물·T109 유기물·T025 세포·T127 비타민·T121 약물) 정확 일치.
     여러 개면 측정 유형(T059·T201·T034) 우선, 그래도 여러 개면 UNCERTAIN 으로 첫 후보 + 후보 목록 보존. 없으면 자체 ID LAB:<정규화 이름>.
  3) 검사 개념의 UMLS 용어(약어 포함) + 자료 원래 이름 → lab_term 사전. 추출기는 '검사 이름 + 수치'일 때만 이 사전을 쓴다.
출력(kb.sqlite): lab_concept(lid,name,cui,basis,cands) · lab_name(dataset,code,name,fluid,category,lid) · lab_term(norm,lid,src,abbr)
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl

DATA = Path.home() / "medmap" / "data"
DB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
TOK = re.compile(r"[a-z0-9]+")
MEAS = {"T059", "T201", "T034"}
ANALYTE = {"T116", "T126", "T123", "T196", "T197", "T109", "T025", "T127", "T121"}
STRIP = re.compile(r"\b(?:serum|plasma|blood|whole blood|total|level|levels|measurement|concentration|count|quantitative|qualitative|automated|manual|lab|test)\b")


def norm(s):
    return " ".join(TOK.findall(str(s).lower()))


PAREN = re.compile(r"\(([^)]*)\)")


def variants(nm: str) -> list:
    """이름 변형(순서 = 우선순위): 전체 · 괄호 제거 · 수식어 제거 · 괄호 안 내용 · 괄호 제거+수식어 제거 · ',' 앞부분."""
    raw = str(nm)
    outside = PAREN.sub(" ", raw)
    inside = [x for x in PAREN.findall(raw)]
    v = [norm(raw), norm(outside), " ".join(TOK.findall(STRIP.sub(" ", norm(raw)))), *[norm(x) for x in inside],
         " ".join(TOK.findall(STRIP.sub(" ", norm(outside)))), norm(raw.split(",")[0])]
    seen, out = set(), []
    for x in v:
        if x and x not in seen and not x.isdigit():
            seen.add(x)
            out.append(x)
    return out


def main():
    con = sqlite3.connect(DB)
    for t in ("lab_concept", "lab_name", "lab_term"):
        con.execute(f"DROP TABLE IF EXISTS {t}")
    con.executescript("""CREATE TABLE lab_concept(lid TEXT PRIMARY KEY, name TEXT, cui TEXT, basis TEXT, cands TEXT);
    CREATE TABLE lab_name(dataset TEXT, code TEXT, name TEXT, fluid TEXT, category TEXT, lid TEXT);
    CREATE TABLE lab_term(norm TEXT, lid TEXT, src TEXT, abbr INTEGER);""")
    names = []
    d = pl.read_csv(Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mimic_raw/mimiciv_3.1/hosp/d_labitems.csv.gz")), infer_schema=False)
    for itemid, label, fluid, cat in d.select(["itemid", "label", "fluid", "category"]).iter_rows():
        names.append(("MIMIC4", itemid, label or "", fluid or "", cat or ""))
    e = pl.scan_csv(Path.home() / "medmap_ext_data/eicu_crd_2.0/lab.csv.gz", infer_schema=False).select("labname").unique().collect()
    for (n,) in e.iter_rows():
        names.append(("EICU", n, n or "", "", ""))
    m = pl.scan_csv(Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med/labs.csv")), infer_schema=False).select("Component_name").unique().collect()
    for (n,) in m.iter_rows():
        names.append(("MCMED", n, n or "", "", ""))
    want = set()
    for _, _, n, _, _ in names:
        want |= set(variants(n))
    want.discard("")
    # UMLS: 측정·분석물 의미 유형 CUI
    sty = pl.read_csv(DATA / "umls/2026AA/relations/MRSTY.RRF", separator="|", has_header=False, quote_char=None, infer_schema=False).select(
        [pl.col("column_1").alias("CUI"), pl.col("column_2").alias("TUI")]).filter(pl.col("TUI").is_in(list(MEAS | ANALYTE)))
    tuis = defaultdict(set)
    for c, t in sty.iter_rows():
        tuis[c].add(t)
    del sty
    mc = pl.read_parquet(DATA / "umls/mrconso_eng.parquet", columns=["CUI", "STR", "TTY", "SAB", "SUPPRESS"]).filter(
        pl.col("CUI").is_in(list(tuis)) & (pl.col("SUPPRESS") == "N"))
    by_norm = defaultdict(set)
    cui_terms = defaultdict(set)
    for cui, s, tty, sab, _ in mc.iter_rows():
        n = norm(s)
        if n in want:
            by_norm[n].add(cui)
        if len(n.split()) <= 5:
            cui_terms[cui].add((n, tty in ("AB", "ACR")))
    del mc
    lid_of = {}
    concepts = {}
    st = Counter()
    rows_name = []
    for ds, code, nm, fluid, cat in names:
        vs = variants(nm)
        a = vs[0] if vs else norm(nm)
        b = vs[1] if len(vs) > 1 else a
        cands, used = set(), ""
        for i, x in enumerate(vs):
            if by_norm.get(x):
                cands, used = by_norm[x], f"v{i}"
                break
        meas = {c for c in cands if tuis[c] & MEAS}
        pick = meas or cands
        if len(pick) == 1:
            cui = next(iter(pick))
            lid, basis = cui, f"umls_exact_unique_{used}"
        elif pick:
            cui = sorted(pick)[0]
            lid, basis = cui, f"umls_exact_multi_{used}"
        else:
            cui, lid, basis = None, f"LAB:{b or a}", "own_id"
        fl_other = re.search(r"\b(?:urine|ur|ascites|ascitic|pleural|csf|cerebrospinal|joint|synovial|body fluid|stool|fecal|peritoneal|bal|sputum|other body fluid)\b",
                             f"{fluid} {nm}".lower())
        if fl_other and "blood" not in fluid.lower():
            lid = f"{lid}@{norm(fl_other.group(0))}"
            basis += "|fluid_split"
        st[f"{ds}:{basis.split('_v')[0]}"] += 1
        if lid not in concepts:
            concepts[lid] = (nm, cui, basis, json.dumps(sorted(pick)[:8]))
        rows_name.append((ds, code, nm, fluid, cat, lid))
        lid_of[(ds, code)] = lid
    con.executemany("INSERT INTO lab_concept VALUES(?,?,?,?,?)", [(k, *v) for k, v in concepts.items()])
    con.executemany("INSERT INTO lab_name VALUES(?,?,?,?,?,?)", rows_name)
    terms = set()
    for ds, code, nm, fluid, cat, lid in rows_name:
        for x in variants(nm):
            if x and not x.isdigit():
                terms.add((x, lid, f"{ds}_NAME", 1 if len(x) <= 5 else 0))
        c = concepts[lid][1]
        for n, ab in cui_terms.get(c, ()):
            if n and not n.isdigit() and len(n) >= 2:
                terms.add((n, lid, "UMLS", 1 if ab else 0))
    con.executemany("INSERT INTO lab_term VALUES(?,?,?,?)", sorted(terms))
    con.execute("CREATE INDEX IF NOT EXISTS i_lt ON lab_term(norm)")
    con.execute("CREATE INDEX IF NOT EXISTS i_ln ON lab_name(dataset, code)")
    con.commit()
    summ = {"names": len(names), "map": dict(st), "lab_concepts": len(concepts), "lab_terms": len(terms)}
    (DB.parent / "labs_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1))
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
