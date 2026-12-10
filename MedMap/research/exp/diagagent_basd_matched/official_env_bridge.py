"""Adapter for the official BASD DEV simulator; import does not load data or a model.

Configuration matches BASE16 DEV L3: seed 2919, test mode, L=3, initial
evidence enabled, turn in state, differential enabled, 223-question registry.
The threshold 0.5 and masked action policy belong to BASD's agent, not this
environment; this bridge charges each unsupported/duplicate request one of
three adapter attempts. It uses official batched state transitions directly.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
from pathlib import Path
import random
import re
import sys
from types import SimpleNamespace

BASE = Path.home() / 'medmap_b11_external'
CODE = BASE / 'ddxplus/code/basd'
DEV = BASE / 'data/b15_f1_DEV.zip'
EVIDENCE = BASE / 'data/release_evidences.json'
CONDITIONS = BASE / 'data/release_conditions.json'
AGE_RANGES = ('0 (<1)', '1–4', '5–14', '15–29', '30–44', '45–59', '60–74', '75+')


def normalize(text):
    return ' '.join(text.split()).casefold()


def match_action(action, registry):
    """Exact ID, exact label, or ID paired with its exact label only."""
    if not isinstance(action, str) or not action.strip():
        return 'INVALID', None
    by_id = {item['code']: item for item in registry}
    ids = re.findall(r'(?<![A-Za-z0-9_])E_\d+(?![A-Za-z0-9_])', action, re.I)
    if len(ids) > 1:
        return 'INVALID', None
    if ids:
        code = ids[0].upper()
        single = re.fullmatch(r'E_\d+\.?', action.strip(), re.I)
        pair = re.fullmatch(r'E_\d+[ \t]*(?::[ \t]*(.+)|\.[ \t]+(.+)|\([ \t]*(.+?)[ \t]*\)\.?)', action.strip(), re.I)
        if not single and not pair:
            return 'INVALID', None
        if code not in by_id:
            return 'UNAVAILABLE', None
        if pair and normalize(next(g for g in pair.groups() if g is not None)) != normalize(by_id[code]['question']):
            return 'INVALID', None
        return 'MATCHED', code
    matches = [item['code'] for item in registry if normalize(item['question']) == normalize(action)]
    return ('MATCHED', matches[0]) if len(matches) == 1 else ('INVALID', None) if matches else ('UNAVAILABLE', None)


def decode_block(meta, block, integer_categorical=False):
    """Decode only a queried official observation block, never target state."""
    dtype = meta.get('type-donnes', meta.get('data_type'))
    if dtype == 'B':
        if len(block) != 1 or float(block[0]) not in (-1.0, 1.0):
            raise ValueError('Unexpected queried binary block')
        return {'type': 'B', 'answer': 'Yes' if float(block[0]) == 1 else 'No'}
    values = meta['possible-values']
    if dtype not in ('C', 'M') or not values:
        raise ValueError('Unsupported evidence metadata')
    if dtype == 'C' and integer_categorical:
        if len(block) != 1:
            raise ValueError('Unexpected integer categorical block')
        matches = [i for i in range(len(values)) if math.isclose(float(block[0]), (i + 1) / len(values), abs_tol=1e-6)]
    else:
        if len(block) != len(values) or any(float(v) not in (-1.0, 1.0) for v in block):
            raise ValueError('Unexpected categorical/multi block')
        matches = [i for i, value in enumerate(block) if float(value) == 1.0]
    if not matches or (dtype == 'C' and len(matches) != 1):
        raise ValueError('Unrecognized categorical/multi value')
    meanings = meta.get('value_meaning') or {}
    decoded = []
    for idx in matches:
        raw = values[idx]
        label = (meanings.get(str(raw)) or {}).get('en')
        decoded.append({'value': raw, 'label': label if label is not None else str(raw)})
    return {'type': dtype, 'answer': decoded}


def build_dev10_bridge():
    """Load official BASD simulator and the fixed DEV zip (explicit call only)."""
    if 'dataset' in sys.modules:
        old = Path(getattr(sys.modules['dataset'], '__file__', '')).resolve()
        if old != (CODE / 'dataset.py').resolve():
            raise RuntimeError('Conflicting dataset module already loaded')
    sys.path.insert(0, str(CODE))
    module = importlib.import_module('dataset')
    args = SimpleNamespace(no_initial_evidence=False, interaction_length=3,
                           include_turns_in_state=True, no_differential=False, train=False,
                           evi_meta_path=str(EVIDENCE), patho_meta_path=str(CONDITIONS))
    random.seed(2919)
    simulator = module.ASDPatientInteractionSimulator(args, patient_filepath=str(DEV), train=False)
    return OfficialEnvBridge(simulator)


class OfficialEnvBridge:
    def __init__(self, simulator, max_attempts=3):
        if simulator.sample_size < 10 or simulator.symptom_size != 223 or simulator.diag_size != 49:
            raise ValueError('Expected DEV >=10, 223 evidence items and 49 diagnoses')
        if max_attempts != 3:
            raise ValueError('This protocol fixes max attempts at three')
        self._sim = simulator
        self._registry = []
        for index, code in enumerate(simulator.symptom_index_2_key):
            meta = simulator.symptom_data[code]
            self._registry.append({'code': code, 'question': meta['question_en'],
                                   'type': simulator.symptom_data_types[index]})
        if len({x['code'] for x in self._registry}) != 223:
            raise ValueError('Unexpected evidence registry')
        self._indices = {item['code']: i for i, item in enumerate(self._registry)}
        self._frame = None
        self._history = []

    def allowed_question_registry(self):
        return [dict(x) for x in self._registry]

    def reset_dev_case(self, index):
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < 10:
            raise ValueError('Only DEV indices 0–9 are allowed')
        if self._sim.cached_patients[index]['initial_symptom'] is None:
            raise ValueError('Dataset initial symptom required for deterministic alignment')
        frame, _, _, _, _ = self._sim.initialize_state(indices=[index])
        first = [i for i, v in enumerate(self._sim.inquired_symptoms[0]) if v == 1]
        if len(first) != 1:
            raise ValueError('Expected exactly one initial evidence')
        initial_index = first[0]
        self._frame = frame
        self._asked = {self._registry[initial_index]['code']}
        self._history = []
        self._initial = self._observed(initial_index)
        if self._initial['type'] != 'B' or self._initial['answer'] != 'Yes':
            raise ValueError('Expected a positive binary initial symptom')
        age = [i for i, x in enumerate(frame[0, 1:9]) if x == 1]
        sex = [i for i, x in enumerate(frame[0, 9:11]) if x == 1]
        if len(age) != 1 or len(sex) != 1:
            raise ValueError('Invalid official demographic encoding')
        self._age_range, self._sex = AGE_RANGES[age[0]], ('M', 'F')[sex[0]]
        return self.observations()

    def _observed(self, index):
        item = self._registry[index]
        start, end = self._sim.symptom_to_obs_mapping[index]
        meta = self._sim.symptom_data[item['code']]
        value = decode_block(meta, self._frame[0, start:end], index in self._sim.categorical_integer_symptoms)
        return {'code': item['code'], 'question': item['question'], **value}

    def observations(self):
        if self._frame is None:
            raise RuntimeError('Reset a DEV case first')
        return {'age_range': self._age_range, 'sex': self._sex, 'initial': dict(self._initial),
                'history': [dict(x) for x in self._history], 'attempts_remaining': 3 - len(self._history),
                'turn_count': int(self._sim.turns), 'attempt_count': len(self._history)}

    def request(self, action):
        if self._frame is None:
            raise RuntimeError('Reset a DEV case first')
        if len(self._history) >= 3:
            raise ValueError('Attempt budget exhausted')
        status, code = match_action(action, self._registry)
        result = {'attempt': len(self._history) + 1, 'request': action if isinstance(action, str) else None,
                  'status': status, 'code': code, 'observation': None}
        if status == 'MATCHED' and code in self._asked:
            result['status'] = 'DUPLICATE'
        elif status == 'MATCHED':
            import numpy as np
            index = self._indices[code]
            frame, _, _ = self._sim.step(self._frame, np.array([index]), np.array([False]))
            self._frame = frame
            self._asked.add(code)
            result['status'] = 'ANSWERED'
            result['observation'] = self._observed(index)
        self._history.append(result)
        return dict(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-dev10', action='store_true', required=True,
                        help='Initialize the official DEV simulator and check the first ten initial states')
    parser.parse_args()
    bridge = build_dev10_bridge()
    for index in range(10):
        bridge.reset_dev_case(index)
    print(json.dumps({'status': 'INITIAL_STATES_CHECKED', 'cases': 10, 'questions': len(bridge.allowed_question_registry())}))


if __name__ == '__main__':
    main()
