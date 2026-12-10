"""Metadata-only reconstruction of the 85th-round Ext-PE sample scope."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
EXP = PROJECT.parent
CSV = Path.home() / "medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"
NOTES = EXP / "verify_core_v03_20261206/local_protected/extpe_note_times.parquet"
POLICY = EXP / "base19_eval/tools/b19_guard.py"
POLICY_SHA256 = "139f25191d691f9df89511d307b60eb33ed69976eb74a8a5d9157556289d7baa"


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def potential_dev(subject_id):
    """Hash bucket only; NBI exclusion and authorization are not verified."""
    return hashlib.sha256(("EXTPE|" + str(int(subject_id))).encode()).hexdigest()[0] in "0123"


def summarize(ext_rows, note_ids, n=60):
    """Reconstruct sorted first distinct subjects; ambiguous metadata fails closed."""
    rows = list(ext_rows)
    notes = set(note_ids)
    ownership = {}
    invalid = None in notes
    for row in rows:
        note, subject = row.get("note_id"), row.get("subject_id")
        if not isinstance(note, str) or not note or subject is None:
            invalid = True
            continue
        ownership.setdefault(note, set()).add(str(subject))
    invalid |= any(len(subjects) != 1 for subjects in ownership.values())
    seen, selected = set(), []
    for row in sorted(rows, key=lambda r: hashlib.sha256(str(r.get("note_id")).encode()).hexdigest()):
        note, subject = row.get("note_id"), row.get("subject_id")
        if subject in seen or note not in notes:
            continue
        seen.add(subject)
        selected.append(subject)
        if len(selected) >= n:
            break
    counts = {"selected_count": len(selected), "potential_dev": 0, "outside_extpe_dev_rule": 0, "unknown": 0}
    for subject in selected:
        try:
            if invalid:
                raise ValueError("ambiguous selection metadata")
            bucket = "potential_dev" if potential_dev(subject) else "outside_extpe_dev_rule"
        except (TypeError, ValueError, OverflowError):
            bucket = "unknown"
        counts[bucket] += 1
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.tag):
        parser.error("tag must contain only letters, numbers, underscore, or hyphen")
    destination = PROJECT / "outputs/real" / f"extpe_scope86_{args.tag}.json"
    paths = {"extpe_csv": CSV, "note_times": NOTES, "source_policy": POLICY}
    before = {key: file_sha256(path) for key, path in paths.items()}
    if before["source_policy"] != POLICY_SHA256:
        raise RuntimeError("source policy hash mismatch; audit stopped")
    import polars as pl
    ext = pl.read_csv(CSV, columns=["note_id", "subject_id"], infer_schema_length=0)
    note_ids = pl.read_parquet(NOTES, columns=["note_id"])["note_id"].to_list()
    counts = summarize(ext.iter_rows(named=True), note_ids)
    after = {key: file_sha256(path) for key, path in paths.items()}
    if before != after:
        raise RuntimeError("input or policy changed while reading; audit stopped")
    result = {**counts, "input_sha256": before, "policy": "potential_dev is a hash bucket only; NBI exclusion and approval unverified"}
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
