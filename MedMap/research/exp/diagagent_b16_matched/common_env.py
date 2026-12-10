"""Shared DDXPlus DEV10 environment; no model, network or protected data.

The question registry follows BASE15 Sim: binary metadata intersected with
STEP16B NPZ question keys and selectable catalog IDs (excluding E_134/E_152).
Answers use the BASE15 synthetic closed-world membership convention only.
"""
from __future__ import annotations

import ast
import csv
from itertools import islice
import json
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
DEV = PROJECT / 'exp/base16_eval/outputs/b16/set_DEV.csv'
PRED = PROJECT / 'exp/base16_eval/outputs/b16/pred_DEV_P1.jsonl'
PREPARED = ROOT / 'smoke/prepared.json'
EVIDENCE = Path.home() / 'medmap_b11_external/data/release_evidences.json'
NPZ = Path.home() / 'medmap/exp/step16b_next_information_validation/ig_table_step16b_train.npz'
EXCLUDED = frozenset({'E_134', 'E_152'})


def normalize(value: str) -> str:
    return ' '.join(value.split()).casefold()


def load_evidence() -> tuple[dict, set[str]]:
    """Return (metadata, allowed IDs), derived from the existing F1 registry."""
    metadata = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    with ZipFile(NPZ) as archive:
        keys = {n[:-4] for n in archive.namelist() if n.endswith('.npy') and '/' not in n}
    allowed = {e for e, v in metadata.items() if v.get('data_type') == 'B'
               and e in keys and e not in EXCLUDED}
    if not allowed or any(not metadata[e].get('question_en') for e in allowed):
        raise ValueError('Missing allowed binary question labels')
    return metadata, allowed


def load_dev10() -> tuple[list[dict], list[str]]:
    """Return (cases, classes); cases contain private truth/H/evidence fields."""
    saved = json.loads(PREPARED.read_text(encoding='utf-8'))
    classes = saved['classes']
    if len(classes) != 49 or len({normalize(c) for c in classes}) != 49:
        raise ValueError('Expected 49 distinct class labels')
    with DEV.open(encoding='utf-8', newline='') as f:
        rows = list(islice(csv.DictReader(f), 10))
    predictions = {}
    with PRED.open(encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            if item['i'] < 10:
                if item['i'] in predictions:
                    raise ValueError('Duplicate DEV prediction')
                predictions[item['i']] = item
    if len(rows) != 10 or set(predictions) != set(range(10)):
        raise ValueError('Expected DEV indices 0 through 9')
    cases = []
    for i, row in enumerate(rows):
        pred = predictions[i]
        if (row['PATHOLOGY'] != pred['truth'] or classes[pred['ti']] != pred['truth']
                or classes[pred['Hi']] != pred['H']):
            raise ValueError(f'DEV alignment mismatch: {i}')
        evidences = ast.literal_eval(row['EVIDENCES'])
        if not isinstance(evidences, list) or not all(isinstance(e, str) for e in evidences):
            raise ValueError(f'Invalid evidence list: {i}')
        codes = {e.split('_@_')[0] for e in evidences}
        if row['INITIAL_EVIDENCE'] not in codes:
            raise ValueError(f'Initial evidence absent from synthetic case: {i}')
        cases.append({'i': i, 'age': int(row['AGE']), 'sex': row['SEX'],
                      'initial_code': row['INITIAL_EVIDENCE'], 'truth': pred['truth'],
                      'H': pred['H'], '_evidence_codes': codes})
    return cases, classes


class SyntheticEnvironment:
    """One synthetic case; failed/unsupported requests consume the same budget."""

    def __init__(self, case: dict, metadata: dict, allowed_ids: set[str], budget: int = 3):
        if not isinstance(budget, int) or budget < 0:
            raise ValueError('budget must be nonnegative')
        initial = case['initial_code']
        if metadata[initial].get('data_type') != 'B':
            raise ValueError('Initial evidence must be binary')
        self._age, self._sex = case['age'], case['sex']
        self._initial = {'code': initial, 'question': metadata[initial]['question_en'], 'answer': 'Yes'}
        self._positive = frozenset(case['_evidence_codes'])
        self._metadata = metadata
        self._allowed = frozenset(allowed_ids)
        if any(e not in metadata or metadata[e].get('data_type') != 'B' for e in self._allowed):
            raise ValueError('Only known binary evidence may be allowed')
        self._asked = {initial}
        self._history = []
        self._budget = budget
        self._labels = {}
        for code in self._allowed:
            self._labels.setdefault(normalize(metadata[code]['question_en']), []).append(code)

    @property
    def remaining(self) -> int:
        return self._budget - len(self._history)

    def observe(self) -> dict:
        return {'age': self._age, 'sex': self._sex, 'initial': dict(self._initial),
                'history': [dict(item) for item in self._history], 'remaining': self.remaining}

    def request(self, action: str) -> dict:
        if self.remaining == 0:
            raise ValueError('Question budget exhausted')
        item = {'request': action if isinstance(action, str) else None, 'status': None, 'code': None, 'question': None,
                'answer': None, 'attempt': len(self._history) + 1}
        ids = re.findall(r'(?<![A-Za-z0-9_])E_\d+(?![A-Za-z0-9_])', action, flags=re.I) if isinstance(action, str) else []
        pair = None
        if isinstance(action, str) and len(ids) == 1:
            pair = re.fullmatch(r'E_\d+[ \t]*(?::[ \t]*(.+)|\.[ \t]+(.+)|\([ \t]*(.+?)[ \t]*\)\.?)',
                                action.strip(), flags=re.I)
        single = isinstance(action, str) and re.fullmatch(r'E_\d+\.?', action.strip(), flags=re.I)
        if not isinstance(action, str) or (ids and not single and not pair):
            item['status'] = 'INVALID'
        elif pair and ids[0].upper() in self._metadata and normalize(next(g for g in pair.groups() if g is not None)) != normalize(self._metadata[ids[0].upper()]['question_en']):
            item['status'] = 'INVALID'
        else:
            matches = [ids[0].upper()] if ids else self._labels.get(normalize(action), [])
            if len(matches) > 1 or (not action.strip()):
                item['status'] = 'INVALID'
            elif not matches or matches[0] not in self._allowed:
                item['status'] = 'UNAVAILABLE'
            elif matches[0] in self._asked:
                item.update(status='DUPLICATE', code=matches[0])
            else:
                code = matches[0]
                self._asked.add(code)
                item.update(status='ANSWERED', code=code, question=self._metadata[code]['question_en'],
                            answer='Yes' if code in self._positive else 'No')
        self._history.append(item)
        return dict(item)


def parse_diagnosis(text: str, classes: list[str]) -> dict:
    """Extract a single final or provisional field, then apply exact-label mapping."""
    lookup = {normalize(c): c for c in classes}
    if len(lookup) != len(classes):
        raise ValueError('Ambiguous normalized diagnosis labels')
    fields = re.findall(r'^[ \t]*(Diagnosis|Current diagnosis):[ \t]*([^\r\n]*)', text, re.I | re.M)
    final = [v.strip() for k, v in fields if k.casefold() == 'diagnosis']
    current = [v.strip() for k, v in fields if k.casefold() == 'current diagnosis']
    values, state = (final, 'FINAL') if final else (current, 'PROVISIONAL')
    if len(values) != 1 or not values[0]:
        return {'state': 'ABSTAIN', 'mapping_status': 'MISSING', 'field_text': None, 'diagnosis': None}
    value = values[0]
    if normalize(value) in {'unknown', 'abstain', 'insufficient information'}:
        return {'state': 'ABSTAIN', 'mapping_status': 'MISSING', 'field_text': value, 'diagnosis': None}
    diagnosis = lookup.get(normalize(value))
    return {'state': state, 'mapping_status': 'EXACT' if diagnosis is not None else 'UNMAPPED',
            'field_text': value, 'diagnosis': diagnosis}
