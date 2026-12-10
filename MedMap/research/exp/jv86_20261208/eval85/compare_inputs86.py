"""새 실행의 합성 구조화 입력 B와 텍스트 변환 입력 A 비교. 사용법은 문서 참고."""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
H = Path(__file__).resolve().parents[1]
ASSETS = {
    "kb": Path(__import__("os").path.expanduser("~/medmap_ext_data/cache/b19_kb/kb.sqlite")),
    "lexicon": Path(__import__("os").path.expanduser("~/medmap_ext_data/cache/b19_kb/lexicon_v6.pkl")),
    "prior": Path(__import__("os").path.expanduser("~/medmap_ext_data/cache/b19_stats/prior.sqlite")),
}
for path in ASSETS.values():
    if not path.is_file():
        raise RuntimeError("Required local asset missing: " + str(path))
for p in (H, H / "tests", H / "tools", H / "eval85"):
    sys.path.insert(0, str(p))
import cases84 as G
import eval84 as E84
import input_summary86 as IS86
import policy_score86 as PS86
from eval_input_mode85 import to_text
from jv import pipeline as P

# Only code/config/knowledge trees used by this engine; no prior outputs or patient datasets.
ROOTS = [H / x for x in ("jv", "vcore", "knowledge", "tests")]
ROOTS += [H.parent / x for x in ("b19fp_engine_20261206", "base04_lab_interp", "base05_dx_review", "base08_cdss", "base09_general", "base10b_general", "base11_combo", "exp_do02a_temporal_extraction")]
EXCLUDE = {"outputs", "output", "logs", "data", "datasets", "results", "__pycache__", ".git", "local_protected", "sealed", "TEST", "TEST2"}
SUFFIXES = {".py", ".yaml", ".yml"}
def asset_hashes():
    result = {}
    for name, path in ASSETS.items():
        if not path.is_file():
            raise RuntimeError("Required local asset missing: " + str(path))
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        wal = Path(str(path) + "-wal")
        wal_digest = None
        if name in ("kb", "prior") and wal.exists():
            wal_hash = hashlib.sha256()
            with wal.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    wal_hash.update(chunk)
            wal_digest = wal_hash.hexdigest()
        result[name] = {"path": str(path), "sha256": digest.hexdigest(), "wal_sha256": wal_digest}
    return result


def fingerprint():
    paths = {Path(__file__).resolve(), (H / "eval85/eval_input_mode85.py").resolve(),
             *((H / "tools" / name).resolve() for name in ("eval84.py", "score85.py", "score86.py", "policy_score86.py", "input_summary86.py"))}
    for root in ROOTS:
        if not root.is_dir():
            raise RuntimeError("Missing dependency directory: " + str(root))
        for p in root.rglob("*"):
            if p.is_file() and not p.is_symlink() and not EXCLUDE.intersection(p.relative_to(root).parts) and p.suffix in SUFFIXES:
                paths.add(p.resolve())
    digest = hashlib.sha256()
    for p in sorted(paths):
        digest.update(str(p.relative_to(H.parent)).encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(p.read_bytes()).digest())
    return digest.hexdigest()


def write_new(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    fd, temp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(temp, path)  # atomic and refuses overwrite
    finally:
        os.unlink(temp)


def evaluate(case, gold, mode):
    inp = copy.deepcopy(case) if mode == "B" else to_text(case)
    row = {"input_observations": len(inp.get("observations") or []), "input_records": len(inp.get("records") or []),
           "source_observations": len(case.get("observations") or [])}
    try:
        full = P.verify_full(inp, policy="T2")
        out, plan = full["run"], full["plan"]
        checks = E84.score_case(out, plan, gold)
        strict = PS86.score_policy(out, plan, gold, claim_errors=full["claim_errors"],
                                   contract_violations=full["contract_violations"])
        public = P.public_view(full)
        public_hash = hashlib.sha256(json.dumps(public, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
        ledger = out["_ledger"]
        row.update(status="ok", checks=checks, all_checks=bool(checks) and all(checks.values()), strict=strict,
                   public_output_sha256=public_hash,
                   usable=len(ledger["V_validated"]["usable"]),
                   observed=len(ledger["E_trace"]["observations"]))
    except Exception as exc:
        row.update(status="error", error=type(exc).__name__, checks={}, all_checks=False)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True, help="new unique output tag")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.tag):
        parser.error("invalid tag")
    cases = G.full_cases()
    if len(cases) != 18:
        raise RuntimeError("Expected 18 synthetic cases")
    fixture = hashlib.sha256(json.dumps(cases, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    ident = {"schema": "verify_full_v3", "source_hash": fingerprint(), "fixture_hash": fixture,
             "assets": asset_hashes(), "backend": os.environ.get("MEDMAP_EXHAUSTIVE_BACKEND", "reference"),
             "sufficient_backend": os.environ.get("MEDMAP_SUFFICIENT_BACKEND", "reference"),
             "policy": "T2", "n": len(cases),
             "runtime_flags": {key: os.environ.get(key) for key in ("B19_SENSE_CTX", "B19FP_KB_ONLY_HPO", "B19FR_DETERM", "B19_QUAL", "B19_SC_K")},
             "python_hash_seed": os.environ.get("PYTHONHASHSEED"),
             "python_hash_probe": hash("MEDMAP_REPRODUCIBILITY_PROBE")}
    directory = H / "outputs" / ("input_comparison86_" + args.tag)
    if args.resume:
        if not directory.is_dir() or json.loads((directory / "manifest.json").read_text()) != ident:
            raise RuntimeError("Resume refused: missing output or changed code/knowledge/fixture")
        if (directory / "summary.json").exists():
            raise RuntimeError("Already complete; refusing overwrite")
    else:
        directory.mkdir(parents=False, exist_ok=False)
        write_new(directory / "manifest.json", ident)
    rows = []
    for index, item in enumerate(cases):
        path = directory / ("case_%02d.json" % index)
        if path.exists():
            row = json.loads(path.read_text())
            if row.get("identity") != ident or row.get("index") != index or row.get("name") != item["name"]:
                raise RuntimeError("Invalid resume case: " + str(path))
        else:
            row = {"identity": ident, "index": index, "name": item["name"], "type": item["type"],
                   "B": evaluate(item["case"], item["gold"], "B"),
                   "A": evaluate(item["case"], item["gold"], "A")}
            write_new(path, row)
        rows.append(row)
        print(index + 1, item["name"], row["B"]["status"], row["A"]["status"], flush=True)
    summary = {"identity": ident, "note": "Legacy score_case partial diagnostic only; not overall clinical success. B synthetic gold input, not independent clinical validation. C/D unimplemented; medical knowledge sufficiency unverified. UPDATE not evaluated.", "modes": {}, "rows": rows}
    for mode in ("B", "A"):
        subset = [r[mode] for r in rows]
        summary["modes"][mode] = {"n_expected": len(cases), "n_attempted": len(subset),
            "n_success": sum(r["status"] == "ok" for r in subset), "n_errors": sum(r["status"] == "error" for r in subset),
            "all_checks_pass": sum(r["all_checks"] for r in subset), "all_checks_denominator": len(cases),
            "legacy_gold_summary": IS86.summarize(rows, cases, mode)}
    try:
        end_assets = asset_hashes()
        summary["asset_end_hashes"] = end_assets
        summary["source_end_hash"] = fingerprint()
        summary["valid"] = end_assets == ident["assets"] and summary["source_end_hash"] == ident["source_hash"]
    except OSError:
        summary["valid"] = False
        summary["asset_end_error"] = "asset read failure"
    except RuntimeError:
        summary["valid"] = False
        summary["asset_end_error"] = "asset missing"
    write_new(directory / "summary.json", summary)
    if not summary["valid"]:
        raise RuntimeError("Assets changed or became unavailable during run; result invalid")


if __name__ == "__main__":
    main()
