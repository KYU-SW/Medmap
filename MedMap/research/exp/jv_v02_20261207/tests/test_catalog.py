"""공통 검사 카탈로그 = BASE-10B 카탈로그 대조: vcore.instances.lab_catalog()(이 프로세스) vs registry_b09.catalog_b09()(별도 프로세스 — BASE-10B 경로 import 충돌 회피).
개념 집합·단위별 변환 계수·판 번호가 같아야 함. 실행: ~/ai_env/bin/python -I tests/test_catalog.py → 종료 코드 = 실패 수."""
import json
import subprocess
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import instances as INS  # noqa: E402

v = INS.lab_catalog()
mine = INS._CAT["cat"]
code = ("import sys,json; sys.path.insert(0,'%s'); import b09paths, registry_b09 as R; c=R.catalog_b09(); "
        "print(json.dumps({'version':c['version'],'units':{k:{u:(s.get('factor') if isinstance(s,dict) else s) for u,s in (x.get('units') or {}).items()} for k,x in c['concepts'].items()}}, default=str))") % (H.parent / "base10b_general")
r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600, cwd=str(H.parent / "base10b_general"))
fails = 0
if r.returncode != 0:
    print("FAIL registry_b09 실행 실패", r.stderr[-400:])
    sys.exit(1)
theirs = json.loads(r.stdout.strip().splitlines()[-1])
m_units = {k: {u: (s.get("factor") if isinstance(s, dict) else s) for u, s in (x.get("units") or {}).items()} for k, x in mine["concepts"].items()}
for name, ok in [("판 번호 같음", theirs["version"] == v), ("개념 집합 같음", set(theirs["units"]) == set(m_units)),
                 ("단위·변환 계수 같음", json.loads(json.dumps(m_units, default=str)) == theirs["units"])]:
    print("PASS" if ok else "FAIL", name)
    fails += not ok
sys.exit(fails)
