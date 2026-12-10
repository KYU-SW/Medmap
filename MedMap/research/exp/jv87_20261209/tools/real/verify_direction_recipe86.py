import contextlib
import hashlib
import io
import json
import math
import os
import random
import stat
import sys
import warnings
from collections import Counter
from decimal import Decimal
from pathlib import Path


def require(condition):
    if not condition:
        raise ValueError('AUDIT_INVARIANT')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def near(a, b):
    return math.isclose(a, b, rel_tol=0, abs_tol=1e-12)


def mode_is(path, expected):
    mode = path.lstat().st_mode
    return not stat.S_ISLNK(mode) and stat.S_IMODE(mode) == expected


def direction(label):
    val = Decimal(str(label['dxupdate']))
    require(val.is_finite() and val == val.to_integral_value() and -2 <= val <= 2)
    return int(val > 0) - int(val < 0)


def audit(root):
    for variable in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ[variable] = '1'
    sys.path.insert(0, str(root))
    import joblib
    import numpy as np
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
    from jv.text_direction86 import features

    prep = root / 'local_protected/er_context86_20261209_r1'
    run = root / 'local_protected/er_direction86_20261209_r1'
    result_path = root / 'outputs/real/er_direction86_20261209_r1.json'
    provenance_path = run / 'provenance.json'
    sources = {
        'inputs': prep / 'inputs.jsonl',
        'labels': prep / 'labels.jsonl',
        'source_preparation': prep / 'source_hashes.json',
        'protocol': root / 'docs/ER_DIRECTION86_PROTOCOL.json',
        'code': root / 'tools/real/er_direction86.py',
        'helper': root / 'jv/text_direction86.py',
    }
    model_names = ('current_only', 'full_context')
    artifacts = {name: run / name for name in ('current_only.joblib', 'full_context.joblib', 'predictions.json')}
    provenance = read_json(provenance_path)
    result = read_json(result_path)
    protocol = read_json(sources['protocol'])
    snapshot = {path: digest(path) for path in (*sources.values(), *artifacts.values(), provenance_path, result_path)}
    source_ok = all(snapshot[path] == provenance['file_hashes'][key] for key, path in sources.items())
    artifact_ok = all(snapshot[path] == provenance['artifact_hashes'][key] for key, path in artifacts.items())
    frozen_ok = all(snapshot[sources[key]] == protocol['file_sha256'][key] for key in ('inputs', 'labels', 'source_preparation'))
    config_ok = hashlib.sha256(json.dumps(result['config'], sort_keys=True).encode()).hexdigest() == provenance['config_sha256']
    command_ok = provenance['argv'][:3] == ['--tag', '20261209_r1', '--protocol'] and len(provenance['argv']) == 4 and Path(provenance['argv'][3]).resolve() == sources['protocol']
    files = (*artifacts.values(), sources['inputs'], sources['labels'], sources['source_preparation'], provenance_path, run / 'warnings.json', result_path)
    mode_ok = all(mode_is(path, 0o700) for path in (prep, run)) and all(mode_is(path, 0o600) for path in files)
    require(source_ok and artifact_ok and frozen_ok and config_ok and command_ok and mode_ok)
    require(result['status'] == 'COMPLETE' and result['data_status'] == 'PREVIOUSLY_EXPOSED_DEVELOPMENT')
    require(result['summary_scope'] == protocol['summary_scope'] == 'DATASET_PROVIDED_VIGNETTE_REAL_TIME_UNVERIFIED')

    rows, labels = read_jsonl(sources['inputs']), read_jsonl(sources['labels'])
    input_ids = [row['item_id'] for row in rows]
    require(len(set(input_ids)) == len(rows) == 745)
    require(input_ids == [label['item_id'] for label in labels])
    require(len({row['patientdurablekey'] for row in rows}) == protocol['counts']['patients'] == 192)
    require(len({row['encounterkey'] for row in rows}) == protocol['counts']['encounters'] == 193)
    partitions = {name: [] for name in ('development', 'validation')}
    for row, label in zip(rows, labels, strict=True):
        require(label['direction_evaluable'] is True and label['direction_valid'] is True and label['duplicate_key'] is False)
        partitions[row['partition']].append((row, direction(label)))
    patient_sets = {name: {row['patientdurablekey'] for row, _ in subset} for name, subset in partitions.items()}
    overlap = len(patient_sets['development'] & patient_sets['validation'])
    require(overlap == result['patient_overlap'] == 0)
    require([(len(partitions[name]), len(patient_sets[name])) for name in partitions] == [(393, 100), (352, 92)])
    require(len(partitions['development']) == protocol['counts']['development_rows'] and len(partitions['validation']) == protocol['counts']['validation_rows'])
    require(protocol['counts']['rows'] == len(rows))
    for name, subset in partitions.items():
        summary = result['cohort'][name]
        support = Counter(y for _, y in subset)
        require(summary == {'n_total': len(subset), 'n_included': len(subset), 'n_excluded': 0, 'n_patients': len(patient_sets[name]), 'label_support': {str(k): support[k] for k in (-1, 0, 1)}})

    validation = partitions['validation']
    pred_rows = read_json(artifacts['predictions.json'])
    require([row['item_id'] for row in pred_rows] == [row['item_id'] for row, _ in validation])
    truth = [value for _, value in validation]
    require([row['gold'] for row in pred_rows] == truth)
    train_support = Counter(value for _, value in partitions['development'])
    classes = (-1, 0, 1)
    majority = min(classes, key=lambda cls: (-train_support[cls], cls))
    require(all(row['majority'] == majority for row in pred_rows))
    macro, replay_mismatches = {}, {}
    for name in ('majority', *model_names):
        predictions = [row[name] for row in pred_rows]
        require(all(type(v) is int and v in classes for v in predictions))
        matrix = confusion_matrix(truth, predictions, labels=classes)
        macro[name] = float(f1_score(truth, predictions, labels=classes, average='macro', zero_division=0))
        recomputed = {
            'macro_f1': macro[name],
            'accuracy': float(accuracy_score(truth, predictions)),
            'balanced_accuracy': float(balanced_accuracy_score(truth, predictions)),
            'confusion_matrix': matrix.tolist(),
            'polar_inversion_negative_to_positive': int(matrix[0, 2]),
            'polar_inversion_positive_to_negative': int(matrix[2, 0]),
            'neutral_as_change': int(matrix[1, 0] + matrix[1, 2]),
            'all_nonmatching': int(matrix.sum() - matrix.trace()),
            'n_predictions': len(predictions),
            'n_expected': len(truth),
            'coverage': len(predictions) / len(truth),
        }
        reported = result['metrics'][name]
        require(set(recomputed) == set(reported))
        require(all(near(value, reported[key]) if isinstance(value, float) else value == reported[key] for key, value in recomputed.items()))
        if name in model_names:
            model = joblib.load(artifacts[name + '.joblib'])
            classifier = model.named_steps['classifier']
            require(list(classifier.classes_) == list(classes))
            require([int(x) for x in classifier.n_iter_] == result['n_iter'][name])
            require(all(classifier.get_params()[key] == result['config'][key] for key in ('C', 'class_weight', 'solver', 'max_iter', 'random_state')))
            require(model.named_steps['tfidf'].sublinear_tf == result['config']['sublinear_tf'])
            reloaded = model.predict([features(row, name == 'full_context') for row, _ in validation])
            require(len(reloaded) == len(predictions))
            replay_mismatches[name] = int((reloaded != predictions).sum())
    require(not any(replay_mismatches.values()))

    order = sorted(patient_sets['validation'])
    indices = {key: i for i, key in enumerate(order)}
    blocks = np.zeros((len(order), 2, 3, 3), dtype=np.int64)
    for (row, actual), predicted in zip(validation, pred_rows, strict=True):
        for model_idx, name in enumerate(model_names):
            blocks[indices[row['patientdurablekey']], model_idx, actual + 1, predicted[name] + 1] += 1
    require(result['config']['bootstrap_samples'] == 1000 and result['config']['bootstrap_seed'] == 20261209)
    rng = random.Random(20261209)
    samples = []
    for _ in range(1000):
        matrices = blocks[[rng.randrange(len(order)) for _ in order]].sum(axis=0)
        denominator = matrices.sum(axis=1) + matrices.sum(axis=2)
        numerator = 2 * matrices.diagonal(axis1=1, axis2=2)
        scores = np.divide(numerator, denominator, out=np.zeros((2, 3)), where=denominator > 0).mean(axis=1)
        samples.append(float(scores[1] - scores[0]))
    interval = [float(q) for q in np.quantile(samples, [0.025, 0.975])]
    delta = macro['full_context'] - macro['current_only']
    original_ci = result['paired_patient_bootstrap']
    require(near(delta, result['delta_macro_f1']) and original_ci['samples'] == 1000)
    require(near(interval[0], original_ci['low']) and near(interval[1], original_ci['high']))
    require(all(digest(path) == original for path, original in snapshot.items()))
    return {
        'status': 'PASS',
        'scope': 'SCT_DIRECTION_ARTIFACT_AUDIT',
        'counts': {'rows': len(rows), 'development_rows': len(partitions['development']), 'development_patients': len(patient_sets['development']), 'validation_rows': len(validation), 'validation_patients': len(order), 'predictions': len(pred_rows), 'patient_overlap': overlap},
        'checks': {'source_sha_matches': source_ok, 'artifact_sha_matches': artifact_ok, 'frozen_sha_matches': frozen_ok, 'config_sha_matches': config_ok, 'recorded_command_matches': command_ok, 'permissions_match': mode_ok, 'row_order_and_gold_match': True, 'public_metrics_match': True, 'bootstrap_matches': True},
        'checkpoint_replay_mismatches': replay_mismatches,
        'macro_f1': macro,
        'delta_full_minus_current': delta,
        'paired_patient_ci95': interval,
        'bootstrap_samples': len(samples),
    }


try:
    root = Path.cwd()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter('ignore')
        verified = audit(root)
    payload = json.dumps(verified, allow_nan=False, sort_keys=True, indent=2) + '\n'
    path = root / 'outputs/real/er_direction86_audit_r1.json'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        stream.write(payload)
except Exception as error:
    print(json.dumps({'status': 'FAILED', 'error_type': type(error).__name__}))
    raise SystemExit(1) from None
print('PASS')
