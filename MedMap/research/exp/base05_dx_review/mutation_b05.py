"""변이 시험 실행: 변이마다 시험 묶음을 새 프로세스로 실행해 실패(검출) 여부와 실패 시험 이름을 기록 → outputs/mutation_b05.json."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mut_b05 as M  # noqa: E402


def run(m):
    env = dict(os.environ, B05_MUTATION=m or "", MEDMAP_UNITTEST_NEVER_REALDATA="1")
    if not m:
        env.pop("B05_MUTATION")
    p = subprocess.run([sys.executable, "-I", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_base05.py"], cwd=HERE, env=env,
                       capture_output=True, text=True, timeout=900)
    failed = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", p.stderr, re.M)))
    tail = p.stderr.strip().splitlines()[-1] if p.stderr.strip() else ""
    return {"returncode": p.returncode, "failed_tests": failed, "summary": tail}


def main():
    base = run(None)
    out = {"baseline": base, "mutations": {}}
    for m in M.MUTATIONS:
        r = run(m)
        out["mutations"][m] = {"description": M.DESCR[m], "detected": r["returncode"] != 0, **r}
        print(m, r["returncode"] != 0, r["failed_tests"][:4], flush=True)
    out["detected"] = sum(x["detected"] for x in out["mutations"].values())
    out["total"] = len(out["mutations"])
    (HERE / "outputs" / "mutation_b05.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("baseline", base["summary"], "detected", out["detected"], "/", out["total"])


if __name__ == "__main__":
    main()
