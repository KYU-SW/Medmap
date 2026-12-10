"""Pure text features and patient-paired metrics for SCT direction experiments."""
import hashlib
import random
import re
from collections import Counter

LABELS = (-1, 0, 1)
FORBIDDEN = {'dxupdate', 'rationale', 'dxtrajectory', 'finaldx', 'rule_out', 'decision_factors', 'treatment_plan'}


def norm(text):
    return ' '.join((text or '').lower().split())


def validate_input(record):
    if {str(k).lower() for k in record} & FORBIDDEN:
        raise ValueError('FORBIDDEN_INPUT_FIELD')
    if not isinstance(record.get('current_evidence'), dict) or not isinstance(record.get('prior_evidence'), list):
        raise ValueError('INPUT_SCHEMA_ERROR')
    if record.get('order_semantics') != 'SCT_ORDER_ONLY' or record.get('actual_time', 'MISSING') is not None or record.get('stage_truth', 'MISSING') is not None:
        raise ValueError('INPUT_TIME_SCOPE_ERROR')
    current = record['current_evidence']
    step = current.get('available_step')
    if type(step) is not int or not 1 <= step <= 5 or not norm(current.get('text')):
        raise ValueError('INPUT_EVIDENCE_ERROR')
    previous = 0
    for item in record['prior_evidence']:
        if not isinstance(item, dict) or type(item.get('available_step')) is not int or not previous < item['available_step'] < step or not norm(item.get('text')):
            raise ValueError('INPUT_EVIDENCE_ERROR')
        previous = item['available_step']
    if not norm(record.get('One_Sentence_Extracted')):
        raise ValueError('INPUT_SUMMARY_ERROR')


def features(record, full):
    validate_input(record)
    target = norm(record['target_differential'])
    if not target:
        raise ValueError('EMPTY_TARGET')
    target_key = '_'.join(re.findall(r'[a-z0-9]+', target))
    if not target_key:
        raise ValueError('EMPTY_TARGET_TOKENS')
    output = Counter({'TARGET_' + target_key: 1})
    fields = {'CUR': record['current_evidence']['text']}
    if full:
        fields['SUMMARY'] = record['One_Sentence_Extracted']
        fields['PRIOR'] = ' '.join(item['text'] for item in record['prior_evidence'])
    for name, text in fields.items():
        words = re.findall(r'[a-z0-9]+', (text or '').lower())
        grams = words + [words[i] + '_' + words[i + 1] for i in range(len(words) - 1)]
        for gram in grams:
            output[f'G_{name}_{gram}'] += 1
            output[f'H_{target_key}_{name}_{gram}'] += 1
    return output


def prompt_hash(record, full=True):
    validate_input(record)
    fields = [record['target_differential'], record['current_evidence']['text']]
    if full:
        fields += [record['One_Sentence_Extracted']] + [x['text'] for x in record['prior_evidence']]
    payload = '\x00'.join(norm(x) for x in fields)
    return hashlib.sha256(payload.encode()).hexdigest()


def macro_f1(y, pred):
    if not y or len(y) != len(pred):
        raise ValueError('ALIGNMENT_ERROR')
    return sum((2 * sum(a == c and b == c for a, b in zip(y, pred)) /
                (sum(a == c for a in y) + sum(b == c for b in pred)))
               if (sum(a == c for a in y) + sum(b == c for b in pred)) else 0.0 for c in LABELS) / 3


def paired_patient_bootstrap(y, current, full, patients, samples=1000, seed=20261209):
    if not y or not (len(y) == len(current) == len(full) == len(patients)):
        raise ValueError('ALIGNMENT_ERROR')
    grouped = {}
    for index, patient in enumerate(patients):
        grouped.setdefault(patient, []).append(index)
    keys = sorted(grouped)
    rng = random.Random(seed)
    differences = []
    for _ in range(samples):
        indices = [i for _ in keys for i in grouped[rng.choice(keys)]]
        actual = [y[i] for i in indices]
        differences.append(macro_f1(actual, [full[i] for i in indices]) - macro_f1(actual, [current[i] for i in indices]))
    differences.sort()
    def percentile(p):
        pos = (len(differences) - 1) * p
        lo = int(pos)
        hi = min(lo + 1, len(differences) - 1)
        return differences[lo] + (differences[hi] - differences[lo]) * (pos - lo)
    return {'low': percentile(.025), 'high': percentile(.975), 'samples': samples}
