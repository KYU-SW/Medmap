"""Allowlisted review snapshot: changed code and public aggregates only."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT.parent / "jv85_20261207"
PRODUCT = Path.home() / "medmap_product_jv86/cdss-jv86"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", choices=("r1", "r2"), default="r1")
    args = parser.parse_args()
    destination = ROOT / "outputs" / ("medmap86_review_" + args.tag + ".zip")
    if destination.exists():
        raise RuntimeError("Refusing overwrite")
    entries = {}
    for directory in ("jv", "vcore", "tools", "tests", "eval85"):
        for path in (ROOT / directory).rglob("*.py"):
            relative = path.relative_to(ROOT)
            prior = BASE / relative
            if not path.is_symlink() and (not prior.exists() or path.read_bytes() != prior.read_bytes()):
                entries["research/" + relative.as_posix()] = path
    paths = [ROOT / name for name in ("REPORT.md", "REPRODUCE.md")]
    paths += list((ROOT / "docs").glob("*.md")) + [ROOT / "docs/ER_DIRECTION86_PROTOCOL.json"]
    public_names = ["profile86_r1.json", "bench_exhaustive86_r1.json", "compare_backends86_r1.json",
                    "compare_backends86_r2.json", "compare_updates86_r1.json", "mutation_scoring86_r1.json",
                    "input_comparison86_r2/summary.json", "input_comparison86_r2/manifest.json",
                    "real/er_context86_20261209_r1.json", "real/er_direction86_20261209_r1.json",
                    "real/er_direction86_audit_r1.json", "real/extpe_scope86_20261209_r1.json"]
    paths += [ROOT / "outputs" / name for name in public_names]
    for path in paths:
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("Expected allowlisted public artifact unavailable")
        entries["research/" + path.relative_to(ROOT).as_posix()] = path
    for relative in ("medmap/api.py", "integration/medmap_integration/api_jv85.py",
                     "medmap-web/src/verify/VerifyApp.jsx", "tests/test_error_privacy86.py"):
        entries["product/" + relative] = PRODUCT / relative
    for name in ("product_smoke86_r1.json", "web_smoke86_r1.json", "web_flow86_r1.json"):
        entries["product/verification/" + name] = PRODUCT.parent / "runtime" / name
    regression = ROOT.parent / "jv86_regression_20261209_r1/outputs"
    for name in ("regression86_r1.json", "test_followup.json", "test_properties.json"):
        entries["synthetic_regression/" + name] = regression / name
    manifest = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in entries.items()}
    note = ("Review snapshot, not a complete clinical implementation or standalone distribution.\n"
            "Only changed/new research Python files versus jv85, selected product files, docs and public aggregates.\n"
            "Original code and licensed shared knowledge assets are required locally; see REPRODUCE.md.\n"
            "No patient records, identifiers, model vocabularies/checkpoints, private logs or sealed data.\n"
            "Do not interpret synthetic checks or SCT pilot metrics as overall clinical accuracy.\n")
    with destination.open("xb") as stream, zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in sorted(entries.items()):
            if path.is_symlink():
                raise RuntimeError("Symlink forbidden")
            archive.writestr(name, path.read_bytes())
        archive.writestr("MANIFEST.sha256.json", json.dumps(manifest, sort_keys=True, indent=2))
        archive.writestr("README.txt", note)
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(entries) | {"MANIFEST.sha256.json", "README.txt"}
        assert all(hashlib.sha256(archive.read(name)).hexdigest() == value for name, value in manifest.items())
    print(json.dumps({"sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "files": len(entries), "bytes": destination.stat().st_size}))


if __name__ == "__main__":
    main()
