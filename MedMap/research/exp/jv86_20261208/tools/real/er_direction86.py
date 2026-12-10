"""Restricted SCT training/evaluation. Run only after independent review."""
import argparse
import hashlib
import json
import os
import re
import sys
import warnings
from collections import Counter
from decimal import Decimal
from pathlib import Path

for variable in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[variable] = '1'
H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H))
from jv import text_direction86 as T
import joblib
import numpy as np
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.pipeline import Pipeline

INPUT = H / 'local_protected' / 'er_context86_20261209_r1'
CONFIG = {'labels': [-1, 0, 1], 'C': 1, 'class_weight': 'balanced', 'solver': 'lbfgs', 'max_iter': 2000,
          'random_state': 86, 'sublinear_tf': True, 'bootstrap_samples': 1000, 'bootstrap_seed': 20261209}
FAILURE = {'stage': 'INITIALIZATION', 'path': None}
SUMMARY_SCOPE = 'DATASET_PROVIDED_VIGNETTE_REAL_TIME_UNVERIFIED'


def validate_protocol(protocol, hashes, inputs, labels):
    if protocol.get('summary_scope') != SUMMARY_SCOPE:
        raise ValueError('PROTOCOL_MISMATCH')
    expected_hashes = {key: hashes[key] for key in ('inputs', 'labels', 'source_preparation')}
    if protocol.get('file_sha256') != expected_hashes:
        raise ValueError('PROTOCOL_MISMATCH')
    counts = {'rows': len(inputs), 'development_rows': sum(x['partition'] == 'development' for x in inputs),
              'validation_rows': sum(x['partition'] == 'validation' for x in inputs),
              'patients': len({x['patientdurablekey'] for x in inputs}),
              'encounters': len({x['encounterkey'] for x in inputs})}
    if counts != {'rows': 745, 'development_rows': 393, 'validation_rows': 352, 'patients': 192, 'encounters': 193} or protocol.get('counts') != counts:
        raise ValueError('PROTOCOL_MISMATCH')
    for label in labels:
        if any(type(label.get(k)) is not bool for k in ('direction_valid', 'duplicate_key', 'conflicting_update', 'direction_evaluable', 'trajectory_valid')):
            raise ValueError('ELIGIBILITY_ERROR')
        try:
            value = Decimal(str(label['dxupdate']))
            valid = value.is_finite() and value == value.to_integral_value() and -2 <= value <= 2
        except (ValueError, ArithmeticError, KeyError):
            valid = False
        if label['direction_valid'] != valid or label['direction_evaluable'] != (valid and not label['duplicate_key']) or (label['conflicting_update'] and not label['duplicate_key']):
            raise ValueError('ELIGIBILITY_ERROR')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def private_write(path, obj):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2)


def jsonl(path):
    with path.open(encoding='utf-8') as f:
        return [json.loads(line) for line in f]


def metrics(y, predictions):
    if len(y) != len(predictions) or not y:
        raise ValueError('ALIGNMENT_ERROR')
    return {'macro_f1': float(f1_score(y, predictions, labels=list(T.LABELS), average='macro', zero_division=0)),
            'accuracy': float(accuracy_score(y, predictions)),
            'balanced_accuracy': float(balanced_accuracy_score(y, predictions)),
            'confusion_matrix': confusion_matrix(y, predictions, labels=list(T.LABELS)).tolist(),
            'polar_inversion_negative_to_positive': sum(a == -1 and b == 1 for a, b in zip(y, predictions)),
            'polar_inversion_positive_to_negative': sum(a == 1 and b == -1 for a, b in zip(y, predictions)),
            'neutral_as_change': sum(a == 0 and b != 0 for a, b in zip(y, predictions)),
            'all_nonmatching': sum(a != b for a, b in zip(y, predictions)),
            'n_predictions': len(predictions), 'n_expected': len(y), 'coverage': len(predictions) / len(y)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', required=True)
    parser.add_argument('--protocol', type=Path, default=H / 'docs' / 'ER_DIRECTION86_PROTOCOL.json')
    args = parser.parse_args()
    tag = args.tag
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', tag):
        parser.error('Invalid tag')
    os.umask(0o077)
    directory = H / 'local_protected' / ('er_direction86_' + tag)
    result_path = H / 'outputs' / 'real' / ('er_direction86_' + tag + '.json')
    if result_path.exists():
        raise FileExistsError('OUTPUT_EXISTS')
    directory.mkdir(mode=0o700, exist_ok=False)
    FAILURE.update(stage='PREFLIGHT', path=result_path)
    source_files = {'inputs': INPUT / 'inputs.jsonl', 'labels': INPUT / 'labels.jsonl',
                    'source_preparation': INPUT / 'source_hashes.json', 'protocol': args.protocol,
                    'code': Path(__file__).resolve(), 'helper': H / 'jv' / 'text_direction86.py'}
    start = {name: digest(path) for name, path in source_files.items()}
    config_hash = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()
    inp, lab = jsonl(source_files['inputs']), jsonl(source_files['labels'])
    protocol = json.loads(args.protocol.read_text(encoding='utf-8'))
    validate_protocol(protocol, start, inp, lab)
    ids = [x['item_id'] for x in inp]
    label_ids = [x['item_id'] for x in lab]
    if len(ids) != len(set(ids)) or ids != label_ids or len(label_ids) != len(set(label_ids)):
        raise ValueError('ALIGNMENT_ERROR')
    for row in inp:
        T.validate_input(row)
        if row['partition'] not in ('development', 'validation') or not row['patientdurablekey']:
            raise ValueError('SPLIT_ERROR')
    patients = {p: {x['patientdurablekey'] for x in inp if x['partition'] == p} for p in ('development', 'validation')}
    if patients['development'] & patients['validation']:
        raise ValueError('PATIENT_OVERLAP')
    full_hash = {p: {T.prompt_hash(x) for x in inp if x['partition'] == p} for p in patients}
    if full_hash['development'] & full_hash['validation']:
        raise ValueError('FULL_PROMPT_OVERLAP')
    current_hash = {p: {hashlib.sha256(T.norm(x['current_evidence']['text']).encode()).hexdigest()
                        for x in inp if x['partition'] == p} for p in patients}
    selected = [(x, y) for x, y in zip(inp, lab) if y.get('direction_evaluable') is True]
    cohorts = {p: [(x, y) for x, y in selected if x['partition'] == p] for p in patients}
    train, validation = cohorts['development'], cohorts['validation']
    def direction(label):
        value = Decimal(str(label['dxupdate']))
        if not value.is_finite() or value != value.to_integral_value() or not -2 <= value <= 2:
            raise ValueError('INVALID_LABEL')
        return (value > 0) - (value < 0)
    y_train = [direction(label) for _, label in train]
    y_val = [direction(label) for _, label in validation]
    if set(y_train) != set(T.LABELS) or not y_val:
        raise ValueError('INSUFFICIENT_CLASSES')
    counts = Counter(y_train)
    majority = min(T.LABELS, key=lambda k: (-counts[k], k))
    predictions = {'majority': [majority] * len(y_val)}
    iterations = {}
    warning_counts = {'convergence': 0, 'other': 0}
    private_warnings = []
    FAILURE['stage'] = 'TRAINING'
    for name, use_full in (('current_only', False), ('full_context', True)):
        model = Pipeline([('vectorizer', DictVectorizer(sparse=True, sort=True)), ('tfidf', TfidfTransformer(sublinear_tf=True)),
                          ('classifier', LogisticRegression(C=1, class_weight='balanced', solver='lbfgs', max_iter=2000, random_state=86))])
        train_x = [T.features(x, use_full) for x, _ in train]
        val_x = [T.features(x, use_full) for x, _ in validation]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            model.fit(train_x, y_train)
        for warning in caught:
            if issubclass(warning.category, ConvergenceWarning):
                warning_counts['convergence'] += 1
            else:
                warning_counts['other'] += 1
                private_warnings.append({'category': warning.category.__name__, 'message': str(warning.message)})
        iterations[name] = [int(v) for v in model.named_steps['classifier'].n_iter_]
        if any(issubclass(w.category, ConvergenceWarning) for w in caught):
            private_write(directory / 'warnings.json', private_warnings)
            private_write(result_path, {'status': 'FAILED', 'stage': 'TRAINING', 'error_type': 'CONVERGENCE_FAILURE', 'n_iter': iterations, 'warning_counts': warning_counts})
            raise RuntimeError('CONVERGENCE_FAILURE')
        predictions[name] = [int(v) for v in model.predict(val_x)]
        model_path = directory / (name + '.joblib')
        model_fd = os.open(model_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(model_fd, 'wb') as stream:
            joblib.dump(model, stream)
        if [int(v) for v in joblib.load(model_path).predict(val_x)] != predictions[name]:
            raise RuntimeError('MODEL_PREDICTION_MISMATCH')
    if any(len(v) != len(validation) for v in predictions.values()):
        raise ValueError('PREDICTION_COVERAGE_ERROR')
    FAILURE['stage'] = 'OUTPUT'
    prediction_rows = [{'item_id': x['item_id'], 'gold': y, **{k: v[i] for k, v in predictions.items()}}
                       for i, ((x, _), y) in enumerate(zip(validation, y_val))]
    private_write(directory / 'predictions.json', prediction_rows)
    end = {name: digest(path) for name, path in source_files.items()}
    if start != end:
        private_write(result_path, {'status': 'FAILED', 'stage': 'OUTPUT', 'error_type': 'SOURCE_CHANGED'})
        raise RuntimeError('SOURCE_CHANGED')
    artifact_hashes = {name: digest(directory / name) for name in ('current_only.joblib', 'full_context.joblib', 'predictions.json')}
    private_write(directory / 'provenance.json', {'file_hashes': start, 'config_sha256': config_hash,
                  'artifact_hashes': artifact_hashes, 'argv': ['--tag', tag, '--protocol', str(args.protocol)]})
    private_write(directory / 'warnings.json', private_warnings)
    result = {'status': 'COMPLETE', 'data_status': 'PREVIOUSLY_EXPOSED_DEVELOPMENT', 'config': CONFIG,
              'versions': {'python': sys.version.split()[0], 'sklearn': sklearn.__version__, 'numpy': np.__version__},
              'summary_scope': SUMMARY_SCOPE, 'n_iter': iterations, 'warning_counts': warning_counts, 'full_prompt_overlap': 0, 'patient_overlap': 0,
              'current_evidence_overlap_diagnostic': len(current_hash['development'] & current_hash['validation']),
              'target_current_overlap_diagnostic': len({T.prompt_hash(x, False) for x in inp if x['partition'] == 'development'} & {T.prompt_hash(x, False) for x in inp if x['partition'] == 'validation'}),
              'cohort': {p: {'n_total': sum(x['partition'] == p for x in inp), 'n_included': len(cohorts[p]),
                              'n_excluded': sum(x['partition'] == p for x in inp) - len(cohorts[p]),
                              'n_patients': len({x['patientdurablekey'] for x, _ in cohorts[p]}),
                              'label_support': {str(k): sum(direction(y) == k for _, y in cohorts[p]) for k in T.LABELS}} for p in patients},
              'metrics': {name: metrics(y_val, values) for name, values in predictions.items()},
              'delta_macro_f1': T.macro_f1(y_val, predictions['full_context']) - T.macro_f1(y_val, predictions['current_only']),
              'paired_patient_bootstrap': T.paired_patient_bootstrap(y_val, predictions['current_only'], predictions['full_context'],
                                                                     [x['patientdurablekey'] for x, _ in validation])}
    private_write(result_path, result)
    print('COMPLETE', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        allowed = {'PROTOCOL_MISMATCH', 'ELIGIBILITY_ERROR', 'ALIGNMENT_ERROR', 'SPLIT_ERROR', 'PATIENT_OVERLAP', 'FULL_PROMPT_OVERLAP', 'INVALID_LABEL', 'INSUFFICIENT_CLASSES', 'CONVERGENCE_FAILURE', 'SOURCE_CHANGED', 'PREDICTION_COVERAGE_ERROR', 'MODEL_PREDICTION_MISMATCH'}
        error_type = str(exc) if str(exc) in allowed else 'INTERNAL_ERROR'
        if FAILURE['path'] is not None and not FAILURE['path'].exists():
            private_write(FAILURE['path'], {'status': 'FAILED', 'stage': FAILURE['stage'], 'error_type': error_type})
        print('FAILED ' + FAILURE['stage'] + ' ' + error_type, file=sys.stderr, flush=True)
        sys.exit(1)
