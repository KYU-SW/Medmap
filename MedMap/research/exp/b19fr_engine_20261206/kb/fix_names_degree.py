"""BASE-19 S1-c — 개념 표시 이름 정리(우선순위 MTH PN > SNOMEDCT_US PT/FN > MSH MH > NCI PT > HPO_OBO PT > 기존) + 개념별 지식 차수(degree) 표.
degree = 그 개념(그룹 포함)이 질환 또는 소견으로 등장하는 지식 관계 수(edge) + UMLS 임상 관계 수(urel). 다의어 판별의 보조 사전값으로만 쓴다(순위 점수에 쓰지 않음)."""
import sqlite3, json
from pathlib import Path
DB = Path.home()/"medmap_ext_data/cache/b19_kb/kb.sqlite"
con = sqlite3.connect(DB)
pri = {("MTH","PN"):0,("SNOMEDCT_US","PT"):1,("SNOMEDCT_US","FN"):2,("MSH","MH"):3,("NCI","PT"):4,("HPO_OBO","PT"):5,("MEDLINEPLUS","PT"):6}
best = {}
for cid, s, sab, tty in con.execute("SELECT cid, str, sab, tty FROM term"):
    p = pri.get((sab, tty))
    if p is not None and (cid not in best or p < best[cid][0]):
        best[cid] = (p, s)
con.executemany("UPDATE concept SET name=? WHERE cid=?", [(s, c) for c, (p, s) in best.items()])
con.execute("DROP TABLE IF EXISTS degree")
con.execute("CREATE TABLE degree(cid TEXT PRIMARY KEY, n_edge INTEGER, n_urel INTEGER)")
con.execute("""INSERT INTO degree SELECT cid, sum(ne), sum(nu) FROM (
  SELECT d AS cid, count(*) AS ne, 0 AS nu FROM edge GROUP BY d UNION ALL
  SELECT x, count(*), 0 FROM edge GROUP BY x UNION ALL
  SELECT c1, 0, count(*) FROM urel GROUP BY c1) GROUP BY cid""")
con.commit()
print(json.dumps({"renamed": len(best), "degree_rows": con.execute("select count(*) from degree").fetchone()[0]}))
