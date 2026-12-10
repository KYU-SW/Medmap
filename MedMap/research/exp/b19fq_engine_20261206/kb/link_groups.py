"""BASE-19 S1-b — 비-UMLS 개념의 이름 연결(NAME_SAME, 불확실) + 개념 그룹(중복 계산 방지용) (2026-12-04).

규칙:
  - UMLS CUI 가 아닌 개념(HP:/MONDO:/EFO:/Orphanet:/OMIM:/DM:/MSH:… )의 이름·동의어(정규화)가 같은 종류(kind)의 UMLS 용어와
    정확히 같고, 그 용어가 가리키는 같은 종류 CUI 가 1개뿐이면 NAME_SAME(불확실 연결). 여러 개면 UNCERTAIN.
    합치지 않는다(원 개념 보존). 단, 근거를 셀 때 같은 그룹은 1회만 세도록 그룹 표를 만든다.
  - 그룹 = EXACT(공식 교차 참조) + NAME_SAME 로 이어진 연결 요소. 서로 다른 CUI 두 개가 한 그룹에 들어가면 그 그룹은 쪼개
    (CUI 별 그룹, 비-UMLS 개념은 group_conflict 표시) — 서로 다른 CUI 를 같은 질환으로 만들지 않는다.
출력: kb.sqlite 에 crel(NAME_SAME/UNCERTAIN, src='NAME_LINK') 추가 · cgroup(cid, gid, basis, conflict) 표 · link_summary.json
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

DB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
CUI = re.compile(r"^C\d{7}$")


def main():
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM crel WHERE src='NAME_LINK'")
    con.execute("DROP TABLE IF EXISTS cgroup")
    kind = dict(con.execute("SELECT cid, kind FROM concept"))
    # 비-UMLS 개념의 이름·동의어
    nonu = [c for c in kind if not CUI.match(c)]
    nonu_set = set(nonu)
    names = defaultdict(set)
    for n, cid in con.execute("SELECT norm, cid FROM term"):
        if cid in nonu_set:
            names[cid].add(n)
    for cid, nm in con.execute("SELECT cid, name FROM concept"):
        if cid in nonu_set and nm:
            names[cid].add(" ".join(re.findall(r"[a-z0-9]+", nm.lower())))
    want = set().union(*names.values()) if names else set()
    umls_by_norm = defaultdict(set)
    q = "SELECT norm, cid FROM term WHERE sab NOT LIKE 'OKG_%' AND sab NOT IN ('HPO_OBO','DISMECH')"
    for n, cid in con.execute(q):
        if n in want and CUI.match(cid):
            umls_by_norm[n].add(cid)
    rows = []
    st = Counter()
    for cid, ns in names.items():
        k = kind.get(cid)
        hits = set()
        for n in ns:
            hits |= {c for c in umls_by_norm.get(n, ()) if kind.get(c) == k}
        if len(hits) == 1:
            rows.append((cid, "NAME_SAME", next(iter(hits)), "NAME_LINK", "exact_norm_name_unique_same_kind"))
            st[f"{k}:NAME_SAME"] += 1
        elif hits:
            for h in sorted(hits)[:10]:
                rows.append((cid, "UNCERTAIN", h, "NAME_LINK", f"exact_norm_name_multi({len(hits)})"))
            st[f"{k}:UNCERTAIN"] += 1
        else:
            st[f"{k}:NO_UMLS_NAME"] += 1
    con.executemany("INSERT INTO crel VALUES(?,?,?,?,?)", rows)
    # 그룹: EXACT + NAME_SAME 연결 요소
    par = {}

    def find(x):
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            par[ra] = rb
    for a, rel, b in con.execute("SELECT c1, rel, c2 FROM crel WHERE rel IN ('EXACT','NAME_SAME')"):
        if a in kind and b in kind:
            union(a, b)
    comp = defaultdict(set)
    for x in list(par):
        comp[find(x)].add(x)
    grows = []
    gst = Counter()
    for root, mem in comp.items():
        cuis = sorted(m for m in mem if CUI.match(m))
        if len(cuis) <= 1:
            gid = cuis[0] if cuis else sorted(mem)[0]
            for m in mem:
                grows.append((m, gid, "EXACT_OR_NAME", 0))
            gst["groups_ok"] += 1
        else:  # 서로 다른 CUI 가 이어짐 → 합치지 않음
            for m in mem:
                grows.append((m, m if CUI.match(m) else f"CONFLICT:{m}", "SPLIT_MULTI_CUI", 1))
            gst["groups_conflict_split"] += 1
    con.execute("CREATE TABLE cgroup(cid TEXT PRIMARY KEY, gid TEXT, basis TEXT, conflict INTEGER)")
    con.executemany("INSERT OR REPLACE INTO cgroup VALUES(?,?,?,?)", grows)
    con.execute("CREATE INDEX i_cg_g ON cgroup(gid)")
    con.commit()
    summ = {"name_link": dict(st), "groups": dict(gst), "grouped_concepts": len(grows)}
    (DB.parent / "link_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
