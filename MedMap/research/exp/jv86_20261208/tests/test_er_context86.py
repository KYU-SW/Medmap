"""Synthetic-only regression tests; no restricted sources accessed."""
import importlib.util
import json
import unittest
from pathlib import Path

path = Path(__file__).resolve().parents[1] / 'tools' / 'real' / 'er_context86.py'
spec = importlib.util.spec_from_file_location('er_context86', path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.case = {'One_Sentence_Extracted': 'synthetic', 'differential_1': 'A',
                     'evidence_1': 'one', 'evidence_2': 'two', 'evidence_3': 'future'}
        self.reason = {'encounterkey': 'e1', 'differential': 'A', 'evidence': '  two ',
                       'dxupdate': 'SYNTH_LABEL', 'rationale': 'SECRET_RATIONALE', 'dxtrajectory': 'SECRET_TRAJECTORY'}

    def test_prefix_and_no_label_leak(self):
        status, inp, label = mod.build_item(self.case, self.reason, 'p1', 1)
        self.assertEqual(status, 'matched')
        self.assertEqual(inp['prior_evidence'], [{'available_step': 1, 'text': 'one'}])
        self.assertEqual(inp['current_evidence']['available_step'], 2)
        self.assertNotIn('future', json.dumps(inp))
        for key in ('dxupdate', 'rationale', 'dxtrajectory', 'SYNTH_LABEL', 'SECRET_RATIONALE'):
            self.assertNotIn(key, json.dumps(inp))
        self.assertEqual(label['dxupdate'], 'SYNTH_LABEL')

    def test_ambiguous_and_missing(self):
        self.case['evidence_3'] = 'two'
        self.assertEqual(mod.build_item(self.case, self.reason, 'p1', 1)[0], 'ambiguous_evidence')
        self.reason['evidence'] = 'not found'
        self.assertEqual(mod.build_item(self.case, self.reason, 'p1', 1)[0], 'unmatched_evidence')
        self.reason['evidence'] = 'one'
        self.reason['differential'] = 'other'
        self.assertEqual(mod.build_item(self.case, self.reason, 'p1', 1)[0], 'differential_mismatch')

    def test_patient_split_and_conflict(self):
        self.assertEqual(mod.split_of('p1'), mod.split_of('p1'))
        self.assertEqual(mod.split_of('p1'), mod.split_of(' p1 '))
        patients = mod.patient_map([{'encounterkey': ' e1 ', 'patientdurablekey': ' p1 '},
                                    {'encounterkey': 'e2', 'patientdurablekey': 'p1'},
                                    {'encounterkey': 'e3', 'patientdurablekey': 'p2'},
                                    {'encounterkey': 'e3', 'patientdurablekey': 'p3'}])
        self.assertEqual(mod.split_of(patients['e1']), mod.split_of(patients['e2']))
        self.assertIsNone(patients['e3'])
        self.assertEqual(mod.build_item(self.case, self.reason, patients['e3'], 1)[0], 'patient_scope_unknown')
        _, inp, _ = mod.build_item(self.case, dict(self.reason, encounterkey=' e1 '), ' p1 ', 1)
        self.assertEqual((inp['encounterkey'], inp['patientdurablekey']), ('e1', 'p1'))

    def test_missing_summary(self):
        self.case['One_Sentence_Extracted'] = '  '
        self.assertEqual(mod.build_item(self.case, self.reason, 'p1', 1)[0], 'missing_case_summary')

    def test_direction_and_trajectory_validation(self):
        for value in ('-2', '-1', '0', '1.0', '2'):
            self.assertTrue(mod.direction_valid(value))
        for value in ('-3', '3', '1.2', 'NaN', 'Infinity', '', 'x'):
            self.assertFalse(mod.direction_valid(value))
        self.assertTrue(mod.trajectory_valid('{"disease": 1}'))
        for value in ('{}', '{"disease": 6}', '{"disease": 1.5}', 'not json'):
            self.assertFalse(mod.trajectory_valid(value))

    def test_duplicates_excluded_but_preserved(self):
        _, inp1, label1 = mod.build_item(self.case, self.reason, 'p1', 1)
        other = dict(self.reason, dxupdate='-1', dxtrajectory='bad')
        _, inp2, label2 = mod.build_item(self.case, other, 'p1', 2)
        items = [(inp1, label1), (inp2, label2)]
        mod.annotate_labels(items)
        for inp, label in items:
            self.assertTrue(label['duplicate_key'])
            self.assertTrue(label['conflicting_update'])
            self.assertFalse(label['direction_evaluable'])
            self.assertNotIn('duplicate_key', inp)
        self.assertEqual(len(items), 2)

    def test_trajectory_invalid_does_not_suppress_direction(self):
        reason = dict(self.reason, dxupdate='1', dxtrajectory='invalid')
        _, inp, label = mod.build_item(self.case, reason, 'p1', 1)
        mod.annotate_labels([(inp, label)])
        self.assertTrue(label['direction_evaluable'])
        self.assertFalse(label['trajectory_valid'])


if __name__ == '__main__':
    unittest.main()
