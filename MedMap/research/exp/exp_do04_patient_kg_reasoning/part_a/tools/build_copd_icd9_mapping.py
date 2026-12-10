"""EXP-DO-04 담당 A · A1: ICD-9-CM COPD 관련 코드 → COPD(MM:COPD, SNOMED CT 13645005) 매핑 표 재생성 스크립트.

출력: part_a/knowledge/copd_icd9_mapping.json (INTERFACES.md §2 형식)
입력(모두 비환자 용어 자료, 읽기 전용):
  로컬  UMLS 2026AA MRCONSO.RRF(LC_ALL=C grep 으로 필요한 줄만 — CUI·SAB·TTY·CODE·SUPPRESS 만 사용, 문자열(STR) 미사용·미기록)
        SNOMED CT INT RF2 20260901 Snapshot Concept·Relationship(IS_A 116680003, active=1)
        HPO hp.obo(HP:0006510 존재·xref 확인), R1 knowledge/copd_terminology_ids.json(MAP-0 대조용)
  공개  part_a/downloads/ (MANIFEST.md 에 URL·시각·sha256)
        CMS 2018 GEM(ICD-9-CM→ICD-10-CM, 플래그 원문), CMS ICD-9-CM v32 코드 설명, NCHS ICD-9-CM FY2012 Tabular·Index(RTF),
        NCHS ICD-10-CM FY2026 Tabular(XML), MONDO(2026-11-03)·DOID(2026-10-29) OBO
기록 원칙: UMLS·SNOMED 문자열은 기록하지 않는다(ID 만). ICD-9-CM·ICD-10-CM 제목·포함어(미국 정부 공개 저작물)는 기록한다.
다운로드 파일은 신뢰하지 않는 데이터 — 압축은 메모리에서 읽기만 하고 풀거나 실행하지 않는다.
실행(2분 이상 가능 → 백그라운드):
  nohup ~/ai_env/bin/python -I part_a/tools/build_copd_icd9_mapping.py > part_a/logs/build_copd_icd9_<시각>.log 2>&1 &
관계 판정 규칙은 문서 docs/COPD_ICD9_MAPPING.md §2 와 같고, 아래 classify() 가 정본이다.
"""
from __future__ import annotations

import collections
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PART_A = HERE.parent
EXP = PART_A.parents[1]
HOME = Path.home()
DATA = HOME / "medmap" / "data"
DL = PART_A / "downloads"
OUT = PART_A / "knowledge" / "copd_icd9_mapping.json"
SCT_DIR = DATA / "snomed" / "SnomedCT_InternationalRF2_PRODUCTION_20260901T120000Z" / "Snapshot" / "Terminology"
INPUTS = {
    "UMLS_MRCONSO": DATA / "umls" / "2026AA" / "META" / "MRCONSO.RRF",
    "SNOMED_CONCEPT": SCT_DIR / "sct2_Concept_Snapshot_INT_20260901.txt",
    "SNOMED_RELATIONSHIP": SCT_DIR / "sct2_Relationship_Snapshot_INT_20260901.txt",
    "HPO_OBO": DATA / "hpo" / "hp.obo",
    "R1_TERMINOLOGY_IDS": EXP / "exp_do03a_r1" / "knowledge" / "copd_terminology_ids.json",
    "CMS_GEM_2018": DL / "cms_gem_2018" / "2018-ICD-10-CM-General-Equivalence-Mappings.zip",
    "CMS_ICD9CM_V32": DL / "cms_icd9cm_v32_descriptions" / "ICD-9-CM-v32-master-descriptions.zip",
    "NCHS_ICD9CM_FY2012_TABULAR": DL / "nchs_icd9cm_fy2012_tabular" / "Dtab12.zip",
    "NCHS_ICD9CM_FY2012_INDEX": DL / "nchs_icd9cm_fy2012_index" / "Dindex12.zip",
    "NCHS_ICD10CM_FY2026": DL / "nchs_icd10cm_fy2026_tabular" / "icd10cm-table_and_index-2026.zip",
    "MONDO_OBO": DL / "mondo_obo" / "mondo.obo",
    "DOID_OBO": DL / "doid_obo" / "doid.obo",
}
COPD_SCT, ISA, COPD_CUI = "13645005", "116680003", "CUI_REDACTED"
COPD_TARGET = "MM:COPD"
RELATIONS = ("EXACT", "SUBTYPE_OF_COPD", "CODE_INCLUDES_COPD_AS_INDEX_TERM", "BROADER_THAN_COPD", "RELATED_ONLY", "UNVERIFIED")
MAP1_PROJECTING = ("EXACT", "SUBTYPE_OF_COPD", "CODE_INCLUDES_COPD_AS_INDEX_TERM")   # 단 needs_extra_condition=False 일 때만

# 대상 코드(ICD-9-CM 진단 코드, 점 표기). 대조군 포함.
ICD9_CODES = ["491", "491.0", "491.1", "491.2", "491.20", "491.21", "491.22", "491.8", "491.9",
              "492", "492.0", "492.8", "493.2", "493.20", "493.21", "493.22", "494", "494.0", "494.1", "496",
              "518.1", "518.2", "518.81", "518.83", "518.84", "518.89"]
ICD9_HEADERS = {"491", "491.2", "492", "493.2", "494"}                    # 하위 코드가 있는 범주·항목(청구 불가 머리 코드)
ICD10_CODES = ["J44", "J44.0", "J44.1", "J44.8", "J44.81", "J44.89", "J44.9"]
ICD10_HEADERS = {"J44", "J44.8"}
TAB_ORDER = ["490", "491", "491.0", "491.1", "491.2", "491.20", "491.21", "491.22", "491.8", "491.9", "492", "492.0", "492.8", "493",
             "493.0", "493.1", "493.2", "493.8", "493.81", "493.82", "493.9", "494", "494.0", "494.1", "495", "496", "500"]
TAB_ORDER_518 = ["518", "518.0", "518.1", "518.2", "518.3", "518.4", "518.5", "518.51", "518.52", "518.53", "518.6", "518.7", "518.8",
                 "518.81", "518.82", "518.83", "518.84", "518.89", "519"]

# ICD-9-CM 공식 원문 근거(빌드 시 원문에 실제로 있는지 공백 무시 비교로 확인 — 없으면 중단).
#   route: NOS   = COPD(유형 미지정) 자체가 이 코드의 공식 포함어·색인 목적지
#          STATE = COPD 의 상태(악화·비대상성)가 이 코드의 공식 포함어(다른 질병 수식 없음)
#          WITH_OTHER = 'COPD specified (as)(with) X' 경로의 목적지 — 이 코드는 X 단독(COPD 언급 없음)도 포함
TAB_496_EXCL_HEAD = "chronic obstructive lung disease [COPD] specified (as) (with):"
OFFICIAL_ROUTES = {
    "496": ("NOS", [("TABULAR", "496", "obstructive pulmonary disease [COPD] NOS"),
                    ("INDEX", "COPD", "obstructive (chronic) (COPD) 496")]),
    "491.21": ("STATE", [("TABULAR", "491.21", "Acute exacerbation of chronic obstructive pulmonary disease [COPD]"),
                         ("TABULAR", "491.21", "Decompensated chronic obstructive pulmonary disease [COPD]"),
                         ("TABULAR", "496", "decompensated (491.21)"),
                         ("INDEX", "COPD", "exacerbation NEC 491.21"), ("INDEX", "COPD", "decompensated 491.21")]),
    "491.20": ("WITH_OTHER", [("TABULAR", "496", "bronchitis (491.20-491.22)"), ("TABULAR", "496", "with emphysema (491.20-491.22)"),
                              ("INDEX", "COPD", "bronchitis (chronic) 491.20")]),
    "491.22": ("WITH_OTHER", [("TABULAR", "496", "bronchitis (491.20-491.22)"), ("INDEX", "COPD", "acute bronchitis 491.22")]),
    "491.2": ("WITH_OTHER", [("TABULAR", "496", "bronchitis (491.20-491.22)")]),
    "492": ("WITH_OTHER", [("TABULAR", "496", "emphysema (492.0-492.8)")]),
    "492.0": ("WITH_OTHER", [("TABULAR", "496", "emphysema (492.0-492.8)")]),
    "492.8": ("WITH_OTHER", [("TABULAR", "496", "emphysema (492.0-492.8)"), ("INDEX", "COPD", "emphysema NEC 492.8")]),
    "493.2": ("WITH_OTHER", [("TABULAR", "496", "asthma (493.2)"), ("TABULAR", "493.2", "Asthma with chronic obstructive pulmonary disease [COPD]"),
                             ("INDEX", "COPD", "asthma (chronic) (obstructive) 493.2")]),
    "494": ("WITH_OTHER", [("TABULAR", "496", "bronchiectasis (494.0-494.1)")]),
    "494.0": ("WITH_OTHER", [("TABULAR", "496", "bronchiectasis (494.0-494.1)"), ("INDEX", "COPD", "bronchiectasis 494.0")]),
    "494.1": ("WITH_OTHER", [("TABULAR", "496", "bronchiectasis (494.0-494.1)"), ("INDEX", "COPD", "with acute exacerbation 494.1")]),
}
for _c in ("493.20", "493.21", "493.22"):
    OFFICIAL_ROUTES[_c] = OFFICIAL_ROUTES["493.2"]
# COPD 아님을 공식 원문이 직접 보여 주는 대조(관련만): ICD-10-CM J44 Excludes2 + GEM 대상, ICD-9-CM 492.8 Excludes
RELATED_ONLY_OFFICIAL = {
    "491.0": [("ICD10CM_J44_EXCLUDES2", "J44", "chronic simple and mucopurulent bronchitis (J41.-)"), ("GEM_TARGET", "491.0", "J410")],
    "491.1": [("ICD10CM_J44_EXCLUDES2", "J44", "chronic simple and mucopurulent bronchitis (J41.-)"), ("GEM_TARGET", "491.1", "J411")],
    "491.8": [("ICD10CM_J44_EXCLUDES2", "J44", "chronic tracheobronchitis (J42)"), ("GEM_TARGET", "491.8", "J418")],
    "491.9": [("ICD10CM_J44_EXCLUDES2", "J44", "chronic bronchitis NOS (J42)"), ("GEM_TARGET", "491.9", "J42")],
    "491": [("ICD10CM_J44_EXCLUDES2", "J44", "chronic bronchitis NOS (J42)")],
    "518.1": [("TABULAR", "492.8", "interstitial (518.1)")],
    "518.2": [("TABULAR", "492.8", "compensatory (518.2)")],
}
COPD_TYPE = {
    "496": "COPD_UNSPECIFIED", "491.21": "OBSTRUCTIVE_CHRONIC_BRONCHITIS_WITH_EXACERBATION(공식 포함어: COPD 급성 악화·비대상성 COPD)",
    "491.20": "OBSTRUCTIVE_CHRONIC_BRONCHITIS", "491.22": "OBSTRUCTIVE_CHRONIC_BRONCHITIS_WITH_ACUTE_BRONCHITIS", "491.2": "OBSTRUCTIVE_CHRONIC_BRONCHITIS(머리 코드)",
    "492": "EMPHYSEMA(머리 코드)", "492.0": "EMPHYSEMATOUS_BLEB", "492.8": "OTHER_EMPHYSEMA", "493.2": "CHRONIC_OBSTRUCTIVE_ASTHMA(머리 코드)",
    "493.20": "CHRONIC_OBSTRUCTIVE_ASTHMA", "493.21": "CHRONIC_OBSTRUCTIVE_ASTHMA_WITH_STATUS_ASTHMATICUS", "493.22": "CHRONIC_OBSTRUCTIVE_ASTHMA_WITH_EXACERBATION",
    "494": "BRONCHIECTASIS(머리 코드)", "494.0": "BRONCHIECTASIS", "494.1": "BRONCHIECTASIS_WITH_EXACERBATION",
    "J44.0": "COPD_WITH_ACUTE_LOWER_RESPIRATORY_INFECTION", "J44.1": "COPD_WITH_EXACERBATION", "J44.9": "COPD_UNSPECIFIED",
    "J44.89": "OTHER_SPECIFIED_COPD", "J44.8": "OTHER_SPECIFIED_COPD(머리 코드)", "J44": "OTHER_COPD(범주)", "J44.81": "BRONCHIOLITIS_OBLITERANS",
}
EXACERBATION_IN_CODE = {"491.21", "493.22", "494.1", "J44.1"}       # 코드 제목이 '악화 동반'을 말함(판단 시점 이전 기록이면 과거 악화 기록)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def nows(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def nodot(c: str) -> str:
    return c.replace(".", "")


# ── UMLS ─────────────────────────────────────────────────────────────────────────────────
def grep_lines(path: Path, args: list[str]) -> list[str]:
    r = subprocess.run(["grep", *args, str(path)], capture_output=True, text=True, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    if r.returncode not in (0, 1):
        raise RuntimeError(f"grep 실패 {r.returncode}: {r.stderr[:200]}")
    return r.stdout.splitlines()


def umls() -> dict:
    """반환: code_rows[(SAB, CODE)] = [(CUI, TTY, SUPPRESS)], cui→SNOMED(SUPPRESS=N), COPD SNOMED 의 CUI, HPO HP:0006510 CUI."""
    pat = [r"-E", "-e", r"\|(ICD9CM|MTHICD9)\|[A-Z]+\|(49[0-6](\.[0-9]+)?|518(\.[0-9]+)?)\|", "-e", r"\|ICD10CM\|[A-Z]+\|J44(\.[0-9]+)?\|"]
    code_rows = collections.defaultdict(list)
    for line in grep_lines(INPUTS["UMLS_MRCONSO"], pat):
        p = line.split("|")
        code_rows[(p[11], p[13])].append((p[0], p[12], p[16]))
    cuis = sorted({r[0] for v in code_rows.values() for r in v})
    fpat = ["-F"] + [x for c in cuis for x in ("-e", f"{c}|")] + ["-e", f"|{COPD_SCT}|", "-e", "|HP:0006510|"]
    sct_by_cui, copd_cuis, hpo_cuis = collections.defaultdict(set), set(), set()
    for line in grep_lines(INPUTS["UMLS_MRCONSO"], fpat):
        p = line.split("|")
        if len(p) < 17:
            continue
        if p[11] == "SNOMEDCT_US" and p[13] == COPD_SCT:
            copd_cuis.add(p[0])
        if p[11] == "SNOMEDCT_US" and p[0] in cuis and p[16] == "N":
            sct_by_cui[p[0]].add(p[13])
        if p[11] == "HPO" and p[13] == "HP:0006510":
            hpo_cuis.add(p[0])
    log("umls code keys", len(code_rows), "cuis", len(cuis))
    return {"code_rows": code_rows, "sct_by_cui": sct_by_cui, "copd_cuis": sorted(copd_cuis), "hpo_cuis": sorted(hpo_cuis)}


# ── SNOMED ───────────────────────────────────────────────────────────────────────────────
def snomed(cands: set) -> dict:
    active = {}
    with open(INPUTS["SNOMED_CONCEPT"], encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.split("\t", 3)
            if p[0] in cands:
                active[p[0]] = p[2] == "1"
    parents = collections.defaultdict(set)
    with open(INPUTS["SNOMED_RELATIONSHIP"], encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[2] == "1" and p[7] == ISA:
                parents[p[4]].add(p[5])

    def path_to_copd(c):
        if c == COPD_SCT:
            return [c]
        prev, seen, fr = {}, {c}, [c]
        while fr:
            nxt = []
            for x in fr:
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
            fr = nxt
        return None
    anc, fr = set(), [COPD_SCT]
    while fr:
        nxt = []
        for x in fr:
            for pa in parents.get(x, ()):
                if pa not in anc:
                    anc.add(pa)
                    nxt.append(pa)
        fr = nxt
    return {c: {"active": active.get(c), "path_to_copd": path_to_copd(c), "ancestor_of_copd": c in anc,
                "active_isa_parents": sorted(parents.get(c, ()))} for c in sorted(cands)}


# ── 공개 다운로드 자료 ──────────────────────────────────────────────────────────────────────
def load_rtf_module():
    spec = importlib.util.spec_from_file_location("part_a_rtf_text", HERE / "rtf_text.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def zip_text(p: Path, name: str | None = None, enc: str = "latin-1") -> str:
    z = zipfile.ZipFile(p)
    return z.read(name or z.namelist()[0]).decode(enc)


def tabular_regions(text: str) -> dict:
    out = {}
    for order in (TAB_ORDER, TAB_ORDER_518):
        pos = 0
        starts = []
        for c in order:
            m = re.compile(r"(?m)^" + re.escape(c) + r"\t").search(text, pos)
            if m is None:
                raise RuntimeError(f"Tabular 에서 코드 {c} 머리 줄을 찾지 못함")
            starts.append((c, m.start()))
            pos = m.end()
        for (c, s), (_c2, e) in zip(starts, starts[1:]):
            lines = [ln.strip() for ln in text[s:e].split("\n") if ln.strip()]
            out[c] = {"header": lines[0].split("\t", 1)[1].strip() if "\t" in lines[0] else lines[0], "lines": lines[1:]}
    for c in ("493.20", "493.21", "493.22"):
        out[c] = out["493.2"]
    return out


def index_copd_block(text: str) -> list[str]:
    s = text.index("obstructive (chronic) (COPD) 496")
    e = text.index("diffuse (with fibrosis) 496", s)
    main = text.rfind("\nDisease, diseased", 0, s)
    if main < 0:
        raise RuntimeError("Index 주 항목 'Disease, diseased' 확인 실패")
    return [ln.strip() for ln in text[s:e + len("diffuse (with fibrosis) 496")].split("\n") if ln.strip()]


def gem_rows(text: str) -> dict:
    out = collections.defaultdict(list)
    for line in text.splitlines():
        p = line.split()
        if len(p) == 3:
            f = p[2]
            out[p[0]].append({"icd10cm": p[1], "flags_raw": f, "approximate": f[0] == "1", "no_map": f[1] == "1", "combination": f[2] == "1",
                              "scenario": int(f[3]), "choice_list": int(f[4])})
    return out


def icd10_tabular(zp: Path) -> dict:
    root = ET.fromstring(zipfile.ZipFile(zp).read("icd10cm-tabular-2026.xml"))
    out = {}
    for d in root.iter("diag"):
        n = d.findtext("name")
        if n in ICD10_CODES:
            out[n] = {"title": d.findtext("desc"),
                      **{t: [x.text for e in d.findall(t) for x in e.findall("note")] for t in ("inclusionTerm", "includes", "excludes1", "excludes2", "codeAlso")}}
    return out


def obo_terms(p: Path) -> dict:
    terms, cur = {}, None
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line == "[Term]":
                cur = {"xref": [], "is_a": [], "obsolete": False}
            elif line.startswith("[") and line.endswith("]"):
                cur = None
            elif cur is not None and line.startswith("id: "):
                cur["id"] = line[4:]
                terms[cur["id"]] = cur
            elif cur is not None and line.startswith("xref: "):
                cur["xref"].append(line[6:])
            elif cur is not None and line.startswith("is_a: "):
                cur["is_a"].append(line[6:].split()[0])
            elif cur is not None and line == "is_obsolete: true":
                cur["obsolete"] = True
    return terms


def obo_version(p: Path) -> str:
    with open(p, encoding="utf-8") as f:
        for _ in range(5):
            line = f.readline()
            if line.startswith("data-version:"):
                return line.split(":", 1)[1].strip()
    return "UNKNOWN"


def descends(terms: dict, tid: str, root: str) -> bool:
    seen, fr = set(), [tid]
    while fr:
        nxt = []
        for x in fr:
            if x == root:
                return True
            for pa in terms.get(x, {}).get("is_a", ()):
                if pa not in seen:
                    seen.add(pa)
                    nxt.append(pa)
        fr = nxt
    return False


def ontology_xrefs(terms: dict, prefix: str, code: str, root: str) -> list:
    out = []
    for t in terms.values():
        if t.get("obsolete"):
            continue
        for x in t["xref"]:
            head = x.split(" ", 1)[0]
            if head == f"{prefix}:{code}":
                src = re.findall(r'source="([^"]+)"', x)
                out.append({"term": t["id"], "xref": head, "xref_sources": src, "descends_from_copd": descends(terms, t["id"], root)})
    return out


# ── 분류 ─────────────────────────────────────────────────────────────────────────────────
def umls_facts(system_sabs: tuple, code: str, U: dict, S: dict) -> dict:
    rows = [(sab, r) for sab in system_sabs for r in U["code_rows"].get((sab, code), [])]
    own = sorted({r[0] for sab, r in rows if sab in ("ICD9CM", "ICD10CM") and r[1] in ("PT", "HT")})
    ets = sorted({r[0] for sab, r in rows if r[1] == "ET"} - set(own))
    links = []
    for role, cl in (("OWN_PT_HT", own), ("ENTRY_TERM", ets)):
        for cui in cl:
            for sc in sorted(U["sct_by_cui"].get(cui, ())):
                s = S[sc]
                links.append({"role": role, "cui": cui, "snomed": sc, "snomed_active": s["active"], "path_to_copd": s["path_to_copd"],
                              "snomed_is_ancestor_of_copd": s["ancestor_of_copd"]})
    return {"sab_tty": sorted({f"{sab}/{r[1]}" for sab, r in rows}), "own_cuis": own, "entry_term_cuis": ets,
            "own_cui_is_copd_cui": bool(set(own) & set(U["copd_cuis"])), "entry_term_cui_is_copd_cui": sorted(set(ets) & set(U["copd_cuis"])),
            "snomed_links": links}


def classify(system: str, code: str, uf: dict, routes_ok: dict, related_ok: dict, i10: dict) -> tuple:
    """반환 (relation, needs_extra_condition, extra_condition, decision_reason). 규칙 순서가 우선순위."""
    header = code in (ICD9_HEADERS if system == "ICD9CM" else ICD10_HEADERS)
    own_sub = [x for x in uf["snomed_links"] if x["role"] == "OWN_PT_HT" and x["snomed_active"] and x["path_to_copd"] and len(x["path_to_copd"]) > 1]
    own_anc = [x for x in uf["snomed_links"] if x["role"] == "OWN_PT_HT" and x["snomed_is_ancestor_of_copd"]]
    hdr = "머리 코드(하위 코드마다 의미가 다름) — 이 코드 자체로 투영하지 않음"
    if uf["own_cui_is_copd_cui"]:
        return "EXACT", header, (hdr if header else None), "R1: 코드 PT CUI = SNOMED 13645005 CUI(UMLS 동일 개념)"
    if system == "ICD10CM":
        t = (i10.get(code) or {}).get("title") or ""
        if own_sub:
            return "SUBTYPE_OF_COPD", header, (hdr if header else None), "R3: 코드 PT CUI → 활성 SNOMED 개념이 13645005 로 가는 활성 IS_A 경로 보유"
        if "chronic obstructive pulmonary disease" in t.lower():
            return ("SUBTYPE_OF_COPD", header, (hdr if header else None),
                    "R2b: ICD-10-CM 2026 공식 제목이 COPD 를 직접 명시(기타·명시된 COPD) — 공식 분류상 COPD 의 한 형태")
        return ("UNVERIFIED", True, "COPD 명시 기록 또는 전문가 확인",
                "R7: 공식 제목이 COPD 를 명시하지 않고(J44.8 하위 분류일 뿐) SNOMED 연결 개념이 13645005 하위가 아님")
    route = routes_ok.get(code)
    if route == "NOS" or route == "STATE":
        return ("CODE_INCLUDES_COPD_AS_INDEX_TERM", header, (hdr if header else None),
                "R2a: ICD-9-CM 공식 포함어·색인이 COPD 자체(유형 미지정 또는 악화·비대상성 상태, 다른 질병 수식 없음)를 이 코드로 보냄")
    if own_sub and route == "WITH_OTHER":
        return ("SUBTYPE_OF_COPD", True, hdr if header else "COPD 명시 기록 필요",
                "R3: 코드 HT CUI → SNOMED IS_A 경로로 COPD 하위. 단 ICD-9-CM 은 'COPD specified as X' 목적지로만 둠")
    if route == "WITH_OTHER":
        return ("CODE_INCLUDES_COPD_AS_INDEX_TERM", True,
                "COPD 명시 기록(동반 질병 X 와 함께) 또는 전문가 판정 — 이 코드는 X 단독(COPD 언급 없음)도 포함",
                "R4: ICD-9-CM 496 Excludes·Index 의 'COPD specified (as)(with) X' 목적지. 코드만으로 COPD 동반과 X 단독을 구분할 수 없음")
    if own_sub:
        return ("RELATED_ONLY", True, "출처 불일치 — 전문가 확인",
                "R5: SNOMED IS_A 상 COPD 하위이나 ICD-9-CM 은 이 코드를 COPD 장(490-496) 밖에 두고 COPD 목적지로 쓰지 않음(출처 불일치 → 투영 안 함)")
    if code in related_ok:
        return "RELATED_ONLY", True, "해당 없음(COPD 아님을 공식 자료가 직접 구분)", "R6: 공식 자료(ICD-10-CM J44 Excludes2·GEM·ICD-9-CM Excludes)가 COPD 와 구분"
    if own_anc:
        return "BROADER_THAN_COPD", True, "하위 승격 금지", "R6b: 코드 개념이 SNOMED 상 13645005 의 상위"
    return "UNVERIFIED", True, "COPD 관계 근거 없음", "R7: COPD 와의 관계를 보여 주는 공식·로컬 근거를 찾지 못함(대조군)"


def is_01a_copd(system: str, code_nodot: str) -> bool:
    """R1 copd_mapping._is_01a_copd 와 같은 정의(01A 연구자 코드 목록). copd_map.py 는 R1 함수를 직접 import 해 같음을 테스트한다."""
    return (system == "ICD10CM" and code_nodot.startswith("J44")) or (system == "ICD9CM" and (code_nodot.startswith("4912") or code_nodot == "496"))


def main() -> int:
    t0 = time.time()
    for k, p in INPUTS.items():
        if not p.exists():
            raise FileNotFoundError(f"{k}: {p}")
    log("sha256 inputs")
    in_meta = {k: {"path": __import__("os").path.expanduser("~/") + str(p.relative_to(HOME)), "sha256": sha256(p), "bytes": p.stat().st_size} for k, p in INPUTS.items()}
    U = umls()
    cands = {COPD_SCT} | {c for s in U["sct_by_cui"].values() for c in s}
    S = snomed(cands)
    log("snomed done", len(S))
    rtf = load_rtf_module()
    tab_text = rtf.rtf_to_text(zip_text(INPUTS["NCHS_ICD9CM_FY2012_TABULAR"]))
    idx_text = rtf.rtf_to_text(zip_text(INPUTS["NCHS_ICD9CM_FY2012_INDEX"]))
    TAB = tabular_regions(tab_text)
    IDX = index_copd_block(idx_text)
    section_ok = "CHRONIC OBSTRUCTIVE PULMONARY DISEASE AND ALLIED CONDITIONS (490-496)" in tab_text
    if not section_ok:
        raise RuntimeError("Tabular 장 제목 확인 실패")
    cms_long = {}
    for line in zip_text(INPUTS["CMS_ICD9CM_V32"], "CMS32_DESC_LONG_DX.txt").splitlines():
        p = line.split(" ", 1)
        if len(p) == 2:
            cms_long[p[0].strip()] = p[1].strip()
    GEM = gem_rows(zip_text(INPUTS["CMS_GEM_2018"], "2018_I9gem.txt"))
    GEM10 = gem_rows(zip_text(INPUTS["CMS_GEM_2018"], "2018_I10gem.txt"))
    I10 = icd10_tabular(INPUTS["NCHS_ICD10CM_FY2026"])
    mondo, doid = obo_terms(INPUTS["MONDO_OBO"]), obo_terms(INPUTS["DOID_OBO"])
    log("public sources parsed")

    def text_found(kind, where, phrase):
        if kind == "TABULAR":
            hay = " ".join([TAB[where]["header"]] + TAB[where]["lines"])
        elif kind == "INDEX":
            hay = " ".join(IDX)
        elif kind == "ICD10CM_J44_EXCLUDES2":
            hay = " ".join(I10[where]["excludes2"])
        elif kind == "GEM_TARGET":
            return any(r["icd10cm"] == phrase for r in GEM.get(nodot(where), []))
        else:
            raise ValueError(kind)
        return nows(phrase) in nows(hay)

    def ev(kind, where, phrase):
        src = {"TABULAR": ("NCHS ICD-9-CM Tabular List", "FY2012(최종 정기 개정, Dtab12)"),
               "INDEX": ("NCHS ICD-9-CM Index to Diseases", "FY2012(Dindex12) — 'Disease, diseased' 주 항목 lung 하위 COPD 블록"),
               "ICD10CM_J44_EXCLUDES2": ("NCHS ICD-10-CM Tabular", "FY2026"), "GEM_TARGET": ("CMS GEM ICD-9-CM→ICD-10-CM", "2018")}[kind]
        return {"source": src[0], "version": src[1], "id": f"{where}", "quote": phrase,
                "how_checked": "공개 원문에서 공백 무시 문자열 일치 확인(빌드 스크립트 자동 검증)"}

    routes_ok, route_ev = {}, {}
    for code, (route, checks) in OFFICIAL_ROUTES.items():
        miss = [c for c in checks if not text_found(*c)]
        if miss:
            raise RuntimeError(f"{code}: 공식 원문 확인 실패 {miss}")
        routes_ok[code] = route
        route_ev[code] = [ev(*c) for c in checks]
    related_ok, related_ev = {}, {}
    for code, checks in RELATED_ONLY_OFFICIAL.items():
        miss = [c for c in checks if not text_found(*c)]
        if miss:
            raise RuntimeError(f"{code}: 관련만 근거 확인 실패 {miss}")
        related_ok[code] = True
        related_ev[code] = [ev(*c) for c in checks]

    R1 = json.loads(INPUTS["R1_TERMINOLOGY_IDS"].read_text(encoding="utf-8"))
    rows = []
    for system, codes in (("ICD9CM", ICD9_CODES), ("ICD10CM", ICD10_CODES)):
        for code in codes:
            sabs = ("ICD9CM", "MTHICD9") if system == "ICD9CM" else ("ICD10CM",)
            uf = umls_facts(sabs, code, U, S)
            relation, extra, extra_cond, reason = classify(system, code, uf, routes_ok, related_ok, I10)
            evidence = []
            if system == "ICD9CM":
                title = cms_long.get(nodot(code)) or TAB[code]["header"]
                title_src = "CMS ICD-9-CM v32 long description" if nodot(code) in cms_long else "NCHS ICD-9-CM FY2012 Tabular 머리 줄"
                version = "ICD-9-CM (CMS v32 = FY2015 코드 집합; Tabular FY2012)"
                evidence += route_ev.get(code, []) + related_ev.get(code, [])
                tab = {"header": TAB[code]["header"], "inclusion_and_notes": TAB[code]["lines"]}
            else:
                title, title_src, version = I10[code]["title"], "NCHS ICD-10-CM FY2026 Tabular", "ICD-10-CM FY2026"
                evidence.append({"source": "NCHS ICD-10-CM Tabular", "version": "FY2026", "id": code, "quote": title,
                                 "how_checked": "공식 XML 의 desc 원문"})
                tab = I10[code]
            if uf["own_cui_is_copd_cui"]:
                evidence.append({"source": "UMLS Metathesaurus", "version": "2026AA", "id": COPD_CUI,
                                 "how_checked": "MRCONSO: 코드 PT CUI = SNOMED 13645005 의 CUI(ID 비교)"})
            for c in uf["entry_term_cui_is_copd_cui"]:
                evidence.append({"source": "UMLS Metathesaurus (MTHICD9 entry term)", "version": "MTHICD9_2014", "id": c,
                                 "how_checked": "MRCONSO: 이 코드의 entry term CUI = SNOMED 13645005 의 CUI(ID 비교, 문자열 미기록)"})
            for x in uf["snomed_links"]:
                if x["path_to_copd"] and len(x["path_to_copd"]) > 1:
                    evidence.append({"source": "SNOMED CT International", "version": "RF2 20260901 Snapshot", "id": ">".join(x["path_to_copd"]),
                                     "how_checked": f"UMLS CUI {x['cui']}({x['role']}) → SNOMED {x['snomed']} → 활성 IS_A(116680003) 경로(ID)"})
            gem = GEM.get(nodot(code), []) if system == "ICD9CM" else []
            if gem:
                evidence.append({"source": "CMS GEM ICD-9-CM→ICD-10-CM", "version": "2018", "id": ",".join(f"{r['icd10cm']}[{r['flags_raw']}]" for r in gem),
                                 "how_checked": "2018_I9gem.txt 원문 행(플래그 그대로). 여러 단계 연결이므로 투영 근거로 쓰지 않음"})
            mx = ontology_xrefs(mondo, "ICD9" if system == "ICD9CM" else "ICD10CM", code, "MONDO:0005002")
            dx = ontology_xrefs(doid, "ICD9CM" if system == "ICD9CM" else "ICD10CM", code, "DOID:3083")
            for x in mx + dx:
                evidence.append({"source": "MONDO" if x["term"].startswith("MONDO") else "Disease Ontology",
                                 "version": obo_version(INPUTS["MONDO_OBO"] if x["term"].startswith("MONDO") else INPUTS["DOID_OBO"]),
                                 "id": f"{x['term']} xref {x['xref']}", "xref_sources": x["xref_sources"],
                                 "how_checked": f"OBO xref 원문 + is_a 상위 추적: COPD 하위={x['descends_from_copd']}"})
            r1k = f"{system}:{code}"
            r1row = R1["icd_codes"].get(r1k)
            projected1 = relation in MAP1_PROJECTING and not extra
            in_01a = is_01a_copd(system, nodot(code))
            rows.append({
                "system": system, "code": code, "code_nodot": nodot(code), "official_title": title, "official_title_source": title_src,
                "code_system_version": version, "is_header_code": code in (ICD9_HEADERS | ICD10_HEADERS),
                "relation_to_copd": relation, "decision_reason": reason, "copd_type": COPD_TYPE.get(code),
                "needs_extra_condition": bool(extra), "extra_condition": extra_cond,
                "record_semantics": {
                    "code_record_kind": "DIAGNOSIS_CODE_RECORD(청구·진단 코드 기록 — 임상 확진·의사 의심과 다름)",
                    "exacerbation_in_code": code in EXACERBATION_IN_CODE,
                    "exacerbation_temporal_rule": ("판단 시점 이전 기록이면 PAST_EXACERBATION_RECORD(과거 악화 기록). 현재 악화 가설(CURRENT_EXACERBATION_HYPOTHESIS)로 쓰지 않는다"
                                                   if code in EXACERBATION_IN_CODE else None)},
                "evidence": evidence,
                "umls_facts": uf, "official_text": tab,
                "gem_forward": gem, "gem_backward_targets": sorted({k for k, v in GEM10.items() for r in v if r["icd10cm"] == nodot(code)}) if system == "ICD9CM" else [],
                "map_variant_membership": {
                    "MAP-0": {"in_r1_table": r1row is not None, "note": "copd_map.project() 가 R1 StandardMappingTable(LOCAL_TERM_CONFIRMED)로 계산(이 값은 참고용 스냅숏 아님)"},
                    "MAP-1": {"projected": projected1, "target": COPD_TARGET if projected1 else None, "relation": relation},
                    "MAP-2": {"projected": in_01a, "target": COPD_TARGET if in_01a else None, "sensitivity_only": True,
                              "basis": "01A 연구자 정의 목록(ICD-10 J44*, ICD-9 4912*·496) — 공식 매핑 아님"}},
            })
    hpo_ok = any(line.strip() == "id: HP:0006510" for line in open(INPUTS["HPO_OBO"], encoding="utf-8"))
    doc = {
        "schema": "part_a/copd_icd9_mapping/1.0", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "tool": "part_a/tools/build_copd_icd9_mapping.py", "tool_sha256": sha256(Path(__file__)),
        "rtf_helper_sha256": sha256(HERE / "rtf_text.py"), "inputs": in_meta,
        "license_note": "UMLS·SNOMED 용어 문자열 미기록(ID 만). ICD-9-CM·ICD-10-CM 제목·포함어는 미국 정부 공개 저작물. MONDO(CC BY 4.0)·DOID(CC0) 는 ID 만.",
        "copd_target": {"concept": COPD_TARGET, "snomed": COPD_SCT, "snomed_cuis": U["copd_cuis"], "mondo": "MONDO:0005002", "doid": "DOID:3083",
                        "mondo_icd9_xrefs": [x for x in mondo.get("MONDO:0005002", {}).get("xref", []) if x.startswith("ICD9")],
                        "doid_icd9_xrefs": [x for x in doid.get("DOID:3083", {}).get("xref", []) if x.startswith("ICD9")]},
        "chapter_row": {"system": "ICD9CM", "code": "490-496", "official_title": "CHRONIC OBSTRUCTIVE PULMONARY DISEASE AND ALLIED CONDITIONS (490-496)",
                        "relation_to_copd": "BROADER_THAN_COPD", "needs_extra_condition": True,
                        "decision_reason": "장 제목. 천식(493)·기관지확장증(494)·외인성 알레르기 폐포염(495) 포함 — 장 소속만으로 COPD 라 하지 않음",
                        "evidence": [{"source": "NCHS ICD-9-CM Tabular List", "version": "FY2012", "id": "490-496", "how_checked": "장 제목 원문"},
                                     {"source": "MONDO", "version": obo_version(INPUTS["MONDO_OBO"]), "id": "MONDO:0005002 xref ICD9:490-496",
                                      "how_checked": "xref 원문(source=EFO) — 범위 xref"}],
                        "map_variant_membership": {"MAP-0": {"projected": False}, "MAP-1": {"projected": False}, "MAP-2": {"projected": False}}},
        "phenotype_rows": [{"system": "HPO", "code": "HP:0006510", "exists_in_local_hpo": hpo_ok, "umls_cuis": U["hpo_cuis"],
                            "same_cui_as_copd_snomed": bool(set(U["hpo_cuis"]) & set(U["copd_cuis"])), "relation_to_copd": "RELATED_ONLY",
                            "record_kind": "COPD_RELATED_PHENOTYPE", "needs_extra_condition": True,
                            "decision_reason": "표현형 체계 — CUI 가 같아도 질병 보유 기록으로 쓰지 않는다(02A RELATED 유지, RELATED→EXACT 금지)",
                            "map_variant_membership": {"MAP-0": {"projected": False}, "MAP-1": {"projected": False}, "MAP-2": {"projected": False}}}],
        "relation_vocabulary": list(RELATIONS), "map1_projecting_relations": list(MAP1_PROJECTING),
        "map1_rule": "relation ∈ {EXACT, SUBTYPE_OF_COPD, CODE_INCLUDES_COPD_AS_INDEX_TERM} 이고 needs_extra_condition=False 일 때만 MM:COPD 로 투영",
        "rows": rows, "elapsed_s": round(time.time() - t0, 1)}
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False), encoding="utf-8")
    json.loads(tmp.read_text(encoding="utf-8"))
    tmp.replace(OUT)
    log("written", OUT, "rows", len(rows), "elapsed", doc["elapsed_s"])
    for r in rows:
        log(f"{r['system']}:{r['code']:7s} {r['relation_to_copd']:34s} extra={r['needs_extra_condition']!s:5s} MAP1={r['map_variant_membership']['MAP-1']['projected']!s:5s} MAP2={r['map_variant_membership']['MAP-2']['projected']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
