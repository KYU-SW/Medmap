"""Run targeted scoring mutations in temporary copies; write aggregate only."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "mutation_scoring86_r1.json"
MUTATIONS = (
    ("source_missing_ignored", "score85.py",
     'if k in O and O[k].get("source") != src:',
     'if k in O and O[k].get("source") is not None and O[k].get("source") != src:'),
    ("missing_required_ignored", "score86.py",
     '    if missing:\n        result["case"] = "FAIL"',
     '    if False:\n        result["case"] = "FAIL"'),
    ("incomplete_gold_ignored", "score86.py",
     '        if incomplete or unverified:',
     '        if unverified:'),
)


def run_suite(root):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(root / "tests"),
         "-p", "test_scoring86.py", "-q"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, check=False,
    ).returncode


def main():
    if OUTPUT.exists():
        raise FileExistsError(str(OUTPUT))
    with tempfile.TemporaryDirectory(prefix="score86_mutation_") as temp:
        root = Path(temp)
        (root / "tools").mkdir()
        (root / "tests").mkdir()
        for name in ("score85.py", "score86.py"):
            shutil.copyfile(ROOT / "tools" / name, root / "tools" / name)
        shutil.copyfile(ROOT / "tests" / "test_scoring86.py", root / "tests" / "test_scoring86.py")
        if run_suite(root) != 0:
            print("baseline FAIL; mutations not run")
            return 1
        results = []
        for mutation_id, filename, original, replacement in MUTATIONS:
            target = root / "tools" / filename
            source = target.read_text(encoding="utf-8")
            if source.count(original) != 1:
                raise ValueError(f"mutation target mismatch: {mutation_id}")
            target.write_text(source.replace(original, replacement), encoding="utf-8")
            returncode = run_suite(root)
            target.write_text(source, encoding="utf-8")
            results.append({"mutation_id": mutation_id, "status": "PASS" if returncode != 0 else "FAIL"})
        result = {"baseline": "PASS", "total": len(results),
                  "detected": sum(item["status"] == "PASS" for item in results), "mutations": results}
        with OUTPUT.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(f"baseline PASS; mutations detected {result['detected']}/{result['total']}")
        return int(result["detected"] != result["total"])


if __name__ == "__main__":
    ast.parse(Path(__file__).read_text(encoding="utf-8"), feature_version=(3, 10))
    sys.exit(main())
