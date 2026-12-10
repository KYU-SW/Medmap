"""04B 실제 자료 적용 안전 시험 10종 실행 + 증거 기록(79회차). 시험은 실제 제한 자료를 열지 않는다.
증거: outputs/temporal_safety/safety_tests.json {n_tests, n_pass, tests{이름: PASS/FAIL/ERROR}, code_hash(guard.CODE_FILES), at}.
run_real.preflight 는 이 증거의 code_hash 가 현재 코드와 같고 10/10 PASS 일 때만 통과."""
import json, subprocess, sys, time
from pathlib import Path
ENG = Path(__file__).resolve().parents[2] / "base19_engine"
sys.path.insert(0, str(ENG))
from temporal_b19 import guard
r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_temporal_b19_safety.py", "-v"], cwd=str(ENG), capture_output=True, text=True, timeout=1800)
res = {}
for line in r.stderr.splitlines():
    if line.startswith("test_") and " ... " in line:
        name, st = line.split(" (")[0], line.rsplit(" ... ", 1)[1].strip()
        res[name] = {"ok": "PASS", "FAIL": "FAIL", "ERROR": "ERROR"}.get(st, st)
ev = {"n_tests": len(res), "n_pass": sum(v == "PASS" for v in res.values()), "tests": res, "code_hash": guard.code_hash(),
      "unittest_rc": r.returncode, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
out = guard.SAFETY_EVIDENCE
out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    out.rename(out.with_name(f"safety_tests_prev_{time.strftime('%Y%m%d_%H%M%S')}.json"))
out.write_text(json.dumps(ev, indent=1, ensure_ascii=False))
print(json.dumps({k: ev[k] for k in ("n_tests", "n_pass", "unittest_rc")}), json.dumps(res))
