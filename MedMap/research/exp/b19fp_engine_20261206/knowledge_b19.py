"""BASE-19 엔진 지식 조회 계층 (S1 저장소 → 추론용 관계, 2026-12-04).

모든 조회는 '개념 묶음(동의 개념 포함)' 단위: cid 와 crel(EXACT/NAME_SAME) 로 이어진 개념, 그리고 소견은 HPO/SNOMED 상하위 1단계까지
(일반화 일치는 'HIER' 로 표시해 정확 일치와 구분). 같은 (질환, 소견) 관계가 여러 출처에 있으면 origin(원 출처)이 같은 것은 1회만
(예: OptimusKG 표현형 중 원 출처가 HPO 인 것과 HPO 주석은 같은 근거).
관계 종류(rel_kind) — 서로 다른 의미로 보존:
  PHENO_FREQ    : 빈도 수치/범주가 있는 표현형(HPO %·n/m·범주, DisMech 범주) → 수치 가능도 공급원 후보
  PHENO         : 빈도 없는 표현형 관계(있다는 사실만)
  PHENO_NOT     : HPO NOT 주석(그 질환에서 그 소견이 없다고 명시) — 반대 근거(절대 배제 아님)
  UMLS_FINDING  : UMLS disease_has_finding / manifestation / may_have_finding (빈도 없음)
  UMLS_EXCLUDES : UMLS disease_excludes_finding — 반대 근거
  LIT           : HSDN·MEDLINE 문헌 공출현 — 약한 연관(지지 근거로 쓰지 않음, 후보 경로만)
  DX_TEST       : DisMech 진단 검사
  DIFFERENTIAL  : DisMech 감별
  DRUG_IND/CONTRA, EXPOSURE, RISK_ENV
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
HIER_SABS = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI", "HPO_OBO", "OKG")
FIND_RELA = {"disease_has_finding": "UMLS_FINDING", "has_manifestation": "UMLS_FINDING", "disease_may_have_finding": "UMLS_FINDING",
             "has_definitional_manifestation": "UMLS_FINDING", "disease_excludes_finding": "UMLS_EXCLUDES"}
# urel 방향: UMLS 정의상 REL/RELA 는 '두 번째 개념(c2)의 첫 개념(c1)에 대한 관계'. 표본 점검(빌드 요약)과 아래 두 방향 모두 조회해 이름으로 판정.
STRONG_BANDS = {"OBLIGATE", "VERY_FREQUENT", "HP:0040280", "HP:0040281"}


import os as _os
_FR_DET = _os.environ.get("B19FR_DETERM", "0") == "1"
_FP_HPO = _os.environ.get("B19FP_KB_ONLY_HPO", "0") == "1"   # b19fp: 지식 관계 HPO 출처만   # b19fr: 개수 제한 위치에서 안정 정렬


@lru_cache(maxsize=1)
def con():
    return sqlite3.connect(f"file:{KB}?mode=ro", uri=True, check_same_thread=False)


@lru_cache(maxsize=300_000)
def equiv(cid: str) -> frozenset:
    """동의 개념: 자신 + crel EXACT/NAME_SAME 로 이어진 개념(1단계) + 같은 cgroup."""
    c = con()
    out = {cid}
    for (x,) in c.execute("SELECT c2 FROM crel WHERE c1=? AND rel IN ('EXACT','NAME_SAME') UNION SELECT c1 FROM crel WHERE c2=? AND rel IN ('EXACT','NAME_SAME')", (cid, cid)):
        out.add(x)
    r = c.execute("SELECT gid FROM cgroup WHERE cid=?", (cid,)).fetchone()
    if r:
        for (x,) in c.execute("SELECT cid FROM cgroup WHERE gid=? AND conflict=0", (r[0],)):
            out.add(x)
    return frozenset(out)


@lru_cache(maxsize=300_000)
def exact_set(cid: str) -> frozenset:
    """공식 교차 참조(crel EXACT)로 직접 이어진 개념만(이름 일치 NAME_SAME·불확실 UNCERTAIN·같은 그룹 확장 제외). 79회차 중복 정리용."""
    c = con()
    out = {cid}
    for (x,) in c.execute("SELECT c2 FROM crel WHERE c1=? AND rel='EXACT' UNION SELECT c1 FROM crel WHERE c2=? AND rel='EXACT'", (cid, cid)):
        out.add(x)
    return frozenset(out)


def exact_same(a: str, b: str) -> bool:
    return a == b or b in exact_set(a) or a in exact_set(b)


@lru_cache(maxsize=300_000)
def parents(cid: str) -> frozenset:
    q = f"SELECT parent FROM uhier WHERE child=? AND sab IN ({','.join('?' * len(HIER_SABS))})"
    return frozenset(p for (p,) in con().execute(q, (cid, *HIER_SABS)))


@lru_cache(maxsize=300_000)
def children(cid: str) -> frozenset:
    q = f"SELECT child FROM uhier WHERE parent=? AND sab IN ({','.join('?' * len(HIER_SABS))})" + (" ORDER BY child LIMIT 300" if _FR_DET else " LIMIT 300")
    return frozenset(p for (p,) in con().execute(q, (cid, *HIER_SABS)))


@lru_cache(maxsize=300_000)
def finding_family(cid: str) -> tuple:
    """소견 cid → (정확 집합, 일반화 집합). 정확 = 동의 개념. 일반화 = 동의 개념들의 직접 상위·직접 하위(1단계)."""
    ex = set()
    for e in equiv(cid):
        ex |= equiv(e)
    gen = set()
    for e in ex:
        gen |= parents(e) | children(e)
    return frozenset(ex), frozenset(gen - ex)


@lru_cache(maxsize=1)
def name_of_all():
    return None


@lru_cache(maxsize=500_000)
def name(cid: str) -> str:
    r = con().execute("SELECT name FROM concept WHERE cid=?", (cid,)).fetchone()
    return (r[0] if r else "") or cid


@lru_cache(maxsize=500_000)
def kind(cid: str) -> str:
    r = con().execute("SELECT kind FROM concept WHERE cid=?", (cid,)).fetchone()
    return r[0] if r else ""


def _rel_kind(rtype, src, freq_lo, freq_txt, neg):
    if rtype == "PHENOTYPE":
        if neg:
            return "PHENO_NOT"
        if freq_lo is not None or (freq_txt and freq_txt in ("OBLIGATE", "VERY_FREQUENT", "FREQUENT", "OCCASIONAL", "VERY_RARE")):
            return "PHENO_FREQ"
        return "PHENO"
    if rtype == "LIT_COOCCUR":
        return "LIT"
    return {"DRUG_INDICATION": "DRUG_IND", "DRUG_CONTRA": "DRUG_CONTRA", "DRUG_OFFLABEL": "DRUG_IND"}.get(rtype, rtype)


@lru_cache(maxsize=100_000)
def disease_profile(dcid: str) -> dict:
    """질환 묶음 → {finding_cid: [rel, …]} 관계 목록(출처·빈도·원 출처). rel = dict(kind, src, origin, lo, hi, band, n_ev)."""
    c = con()
    ids = list(equiv(dcid))
    q = ",".join("?" * len(ids))
    prof = defaultdict(list)
    seen = set()
    for d, x, rtype, src, origin, lo, hi, ftxt, neg, evid, onset, extra in c.execute(f"SELECT * FROM edge WHERE d IN ({q})", ids):
        if _FP_HPO and src != "HPO":
            continue
        rk = _rel_kind(rtype, src, lo, ftxt, neg)
        o = "HPO" if (src == "HPO" or "HPO" in (origin or "")) and rk.startswith("PHENO") else src
        key = (x, rk, o)
        if key in seen:
            continue
        seen.add(key)
        prof[x].append({"kind": rk, "src": src, "origin": o, "lo": lo, "hi": hi, "band": ftxt, "evid": evid, "onset": onset})
    for c1, rela, c2, sab in ([] if _FP_HPO else c.execute(f"SELECT c1, rela, c2, sab FROM urel WHERE (c1 IN ({q}) OR c2 IN ({q})) AND rela IN ({','.join('?' * len(FIND_RELA))})",
                                       ids + ids + list(FIND_RELA))):
        other = c2 if c1 in ids else c1
        if kind(other) not in ("finding", "disease"):
            continue
        rk = FIND_RELA[rela]
        key = (other, rk, "UMLS")
        if key in seen:
            continue
        seen.add(key)
        prof[other].append({"kind": rk, "src": f"UMLS:{sab}", "origin": "UMLS", "lo": None, "hi": None, "band": None, "evid": rela, "onset": None})
    return dict(prof)


@lru_cache(maxsize=200_000)
def diseases_with_finding(fcid: str) -> tuple:
    """소견 → 그 소견(정확·일반화)을 관계로 갖는 질환 cid 목록 [(dcid, rel_kind, match)]. LIT 은 별도 표시."""
    c = con()
    ex, gen = finding_family(fcid)
    out = []
    for match, ids in (("EXACT", ex), ("HIER", gen)):
        ids = (sorted(ids) if _FR_DET else list(ids))[:400]
        if not ids:
            continue
        q = ",".join("?" * len(ids))
        for d, rtype, src, lo, ftxt, neg in c.execute(f"SELECT d, rtype, src, freq_lo, freq_txt, neg FROM edge WHERE x IN ({q}) AND rtype IN ('PHENOTYPE','LIT_COOCCUR')" + (" AND src='HPO'" if _FP_HPO else ""), ids):
            out.append((d, _rel_kind(rtype, src, lo, ftxt, neg), match))
        if _FP_HPO:
            continue
        for c1, rela, c2 in c.execute(f"SELECT c1, rela, c2 FROM urel WHERE (c1 IN ({q}) OR c2 IN ({q})) AND rela IN ('disease_has_finding','has_manifestation','disease_may_have_finding','manifestation_of','is_finding_of_disease','may_be_finding_of_disease')", ids + ids):
            d = c1 if c2 in ids else c2
            if kind(d) == "disease":
                out.append((d, "UMLS_FINDING", match))
    return tuple(out)


@lru_cache(maxsize=50_000)
def differentials(dcid: str) -> tuple:
    if _FP_HPO:
        return ()
    """DisMech 감별 이름 → 개념(통합 사전 이름 일치)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent / "extract"))
    import extractor_b19 as E
    lex, _ = E.lexicon()
    ids = list(equiv(dcid))
    q = ",".join("?" * len(ids))
    out = []
    for (extra,) in con().execute(f"SELECT extra FROM edge WHERE d IN ({q}) AND rtype='DIFFERENTIAL'", ids):
        nm = json.loads(extra).get("name", "")
        n = " ".join(re.findall(r"[a-z0-9]+", str(nm).lower()))
        for s in lex.get(n, ()):
            if s[1] == "disease":
                out.append(s[0])
                break
    return tuple(dict.fromkeys(out))


@lru_cache(maxsize=50_000)
def drug_indications(drug_cid: str) -> tuple:
    if _FP_HPO:
        return ()
    ids = list(equiv(drug_cid))
    q = ",".join("?" * len(ids))
    return tuple(d for (d,) in con().execute(f"SELECT DISTINCT d FROM edge WHERE x IN ({q}) AND rtype='DRUG_INDICATION'", ids))


@lru_cache(maxsize=50_000)
def dx_tests(dcid: str) -> tuple:
    ids = list(equiv(dcid))
    q = ",".join("?" * len(ids))
    def _nm(x, e):   # b19fq: 지식 DB extra 의 깨진 JSON(잘린 문자열) 은 검사 개념 ID 로 표시(정상 행 동작 동일)
        try:
            return json.loads(e or "{}").get("name", x)
        except ValueError:
            return x
    return tuple(_nm(x, e) for x, e in con().execute(f"SELECT x, extra FROM edge WHERE d IN ({q}) AND rtype='DX_TEST'", ids))


@lru_cache(maxsize=50_000)
def mechanism_graph(dcid: str):
    """DisMech 병태생리: 노드(이름 → GO 집합) + 방향 간선(상류 → 하류) + 표현형 이름 → HP cid. 없으면 None."""
    ids = list(equiv(dcid))
    q = ",".join("?" * len(ids))
    r = con().execute(f"SELECT json FROM dm_raw WHERE cid IN ({q}) LIMIT 1", ids).fetchone()
    if not r:
        return None
    d = json.loads(r[0])
    nodes, edges = {}, []
    for n in d.get("pathophysiology") or []:
        if not isinstance(n, dict) or not n.get("name"):
            continue
        nm = n["name"].strip().lower()
        nodes[nm] = {(b.get("term") or {}).get("id") for b in n.get("biological_processes") or [] if isinstance(b, dict)}
        for t in n.get("downstream") or []:
            if isinstance(t, dict) and t.get("target"):
                edges.append((nm, t["target"].strip().lower()))
    pheno = {}
    for p in d.get("phenotypes") or []:
        if isinstance(p, dict) and p.get("name"):
            hp = ((p.get("phenotype_term") or {}).get("term") or {}).get("id")
            pheno[p["name"].strip().lower()] = {"hp": hp, "band": p.get("frequency"),
                                                "sequelae": [s.get("target", "").strip().lower() for s in p.get("sequelae") or [] if isinstance(s, dict)]}
    return {"nodes": nodes, "edges": edges, "pheno": pheno}
