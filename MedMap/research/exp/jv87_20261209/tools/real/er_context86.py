"""Prepare private ER-REASON SCT inputs and labels; never run a model."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

SOURCE = Path(__import__("os").path.expanduser('~/medmap_ext_data/er-reason-1.1.0'))
H = Path(__file__).resolve().parents[2]
SALT = 'MEDMAP_ER_PATIENT_SPLIT_V1'
TEST_COLUMNS = ['encounterkey', 'One_Sentence_Extracted'] + [f'{p}_{i}' for i in range(1, 6) for p in ('differential', 'evidence')]
REASON_COLUMNS = ['encounterkey', 'differential', 'evidence', 'dxupdate', 'rationale', 'dxtrajectory']
PATIENT_COLUMNS = ['patientdurablekey', 'encounterkey']


def normalized(value):
    return ' '.join((value or '').split())


def direction_valid(value):
    try:
        number = Decimal(str(value).strip())
        return number.is_finite() and number == number.to_integral_value() and -2 <= number <= 2
    except (InvalidOperation, ValueError):
        return False


def trajectory_valid(value):
    try:
        trajectory = json.loads(value)
    except (TypeError, ValueError):
        return False
    return isinstance(trajectory, dict) and bool(trajectory) and all(
        isinstance(k, str) and bool(k.strip()) and type(v) is int and 1 <= v <= 5
        for k, v in trajectory.items()
    )


def annotate_labels(items):
    """Annotate duplicate logical keys without deleting either annotation."""
    grouped = {}
    for inp, label in items:
        key = (inp['encounterkey'], inp['current_evidence']['available_step'], normalized(inp['target_differential']))
        grouped.setdefault(key, []).append(label)
    for labels in grouped.values():
        duplicate = len(labels) > 1
        values = set()
        for label in labels:
            value = label.get('dxupdate')
            values.add(str(Decimal(str(value).strip()).normalize()) if direction_valid(value) else 'INVALID:' + normalized(value))
        conflict = duplicate and len(values) > 1
        for label in labels:
            valid = direction_valid(label.get('dxupdate'))
            label.update(duplicate_key=duplicate, conflicting_update=conflict,
                         direction_valid=valid, direction_evaluable=valid and not duplicate,
                         trajectory_valid=trajectory_valid(label.get('dxtrajectory')))


def split_of(patient_key):
    patient_key = (patient_key or '').strip()
    if not patient_key:
        return None
    value = int.from_bytes(hashlib.sha256((SALT + '|' + patient_key).encode()).digest()[:8], 'big')
    return 'development' if value < (1 << 63) else 'validation'


def patient_map(rows):
    result = {}
    for row in rows:
        enc, patient = row['encounterkey'].strip(), row['patientdurablekey'].strip()
        if not normalized(enc):
            continue
        if enc not in result:
            result[enc] = patient if normalized(patient) else None
        elif result[enc] != patient:
            result[enc] = None
    return result


def build_item(case, reason, patient, item_id):
    """Return a fixed status and private (input, label); unknown/ambiguous rows are excluded."""
    if case is None:
        return 'missing_case', None, None
    if not normalized(case.get('One_Sentence_Extracted')):
        return 'missing_case_summary', None, None
    ev = normalized(reason.get('evidence'))
    matches = [i for i in range(1, 6) if ev and normalized(case.get(f'evidence_{i}')) == ev]
    if len(matches) != 1:
        return ('ambiguous_evidence' if len(matches) > 1 else 'unmatched_evidence'), None, None
    diff = normalized(reason.get('differential'))
    if not diff or diff not in {normalized(case.get(f'differential_{i}')) for i in range(1, 6)}:
        return 'differential_mismatch', None, None
    if not patient:
        return 'patient_scope_unknown', None, None
    step = matches[0]
    inp = {'item_id': item_id, 'encounterkey': reason['encounterkey'].strip(), 'patientdurablekey': patient.strip(),
           'partition': split_of(patient), 'One_Sentence_Extracted': case['One_Sentence_Extracted'],
           'target_differential': reason['differential'],
           'prior_evidence': [{'available_step': i, 'text': case[f'evidence_{i}']} for i in range(1, step) if normalized(case.get(f'evidence_{i}'))],
           'current_evidence': {'available_step': step, 'text': case[f'evidence_{step}']},
           'order_semantics': 'SCT_ORDER_ONLY', 'actual_time': None, 'stage_truth': None}
    label = {'item_id': item_id, 'dxupdate': reason.get('dxupdate'), 'rationale': reason.get('rationale'),
             'dxtrajectory': reason.get('dxtrajectory')}
    return 'matched', inp, label


def read_projected(path, columns):
    csv.field_size_limit(32 * 1024 * 1024)
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not set(columns).issubset(reader.fieldnames or []):
            raise ValueError('SOURCE_SCHEMA_MISMATCH')
        for row in reader:
            yield {key: (row[key].strip() if key in ('encounterkey', 'patientdurablekey') else row[key]) for key in columns}


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            digest.update(chunk)
    return digest.hexdigest()


def private_file(path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', args.tag):
        parser.error('Invalid tag')
    os.umask(0o077)
    out_dir = H / 'local_protected' / ('er_context86_' + args.tag)
    aggregate_path = H / 'outputs' / 'real' / ('er_context86_' + args.tag + '.json')
    if aggregate_path.exists():
        raise FileExistsError('Aggregate exists')
    out_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    source_files = {name: SOURCE / name for name in ('sct_test.csv', 'sct_reasoning.csv', 'er_reason.csv')}
    hashes = {name: sha256_file(path) for name, path in source_files.items()}
    patients = patient_map(read_projected(source_files['er_reason.csv'], PATIENT_COLUMNS))
    cases = {}
    for case in read_projected(source_files['sct_test.csv'], TEST_COLUMNS):
        enc = case['encounterkey']
        if enc in cases:
            raise ValueError('DUPLICATE_SCT_ENCOUNTER')
        cases[enc] = case
    statuses = ('matched', 'missing_case', 'missing_case_summary', 'unmatched_evidence', 'ambiguous_evidence', 'differential_mismatch', 'patient_scope_unknown')
    counts = {status: 0 for status in statuses}
    counts.update({'total': 0, 'development': 0, 'validation': 0, 'duplicate_key': 0,
                   'conflicting_update': 0, 'direction_valid': 0, 'direction_evaluable': 0,
                   'trajectory_valid': 0})
    items = []
    for index, reason in enumerate(read_projected(source_files['sct_reasoning.csv'], REASON_COLUMNS)):
        status, inp, label = build_item(cases.get(reason['encounterkey']), reason, patients.get(reason['encounterkey']), index)
        counts['total'] += 1
        counts[status] += 1
        if inp is not None:
            counts[inp['partition']] += 1
            items.append((inp, label))
    annotate_labels(items)
    counts['unique_patients'] = len({inp['patientdurablekey'] for inp, _ in items})
    counts['unique_encounters'] = len({inp['encounterkey'] for inp, _ in items})
    counts['duplicate_keys'] = len({(inp['encounterkey'], inp['current_evidence']['available_step'], normalized(inp['target_differential']))
                                    for inp, label in items if label['duplicate_key']})
    counts['direction_evaluable_patients'] = len({inp['patientdurablekey'] for inp, label in items if label['direction_evaluable']})
    counts['direction_evaluable_encounters'] = len({inp['encounterkey'] for inp, label in items if label['direction_evaluable']})
    with private_file(out_dir / 'inputs.jsonl') as inputs, private_file(out_dir / 'labels.jsonl') as labels:
        for inp, label in items:
            for key in ('duplicate_key', 'conflicting_update', 'direction_valid', 'direction_evaluable', 'trajectory_valid'):
                counts[key] += int(label[key])
            inputs.write(json.dumps(inp, ensure_ascii=False) + '\n')
            labels.write(json.dumps(label, ensure_ascii=False) + '\n')
    if hashes != {name: sha256_file(path) for name, path in source_files.items()}:
        raise RuntimeError('SOURCE_CHANGED')
    with private_file(out_dir / 'source_hashes.json') as stream:
        json.dump(hashes, stream, sort_keys=True)
    aggregate = {'status': 'PREPARATION_COMPLETE', 'data_status': 'PREVIOUSLY_EXPOSED_DEVELOPMENT',
                 'time_status': 'SCT_ORDER_ONLY', 'counts': counts}
    with private_file(aggregate_path) as stream:
        json.dump(aggregate, stream, sort_keys=True, indent=2)
    print('PREPARATION_COMPLETE', flush=True)


if __name__ == '__main__':
    main()
