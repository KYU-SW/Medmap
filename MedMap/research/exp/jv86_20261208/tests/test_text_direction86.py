"""Synthetic-only tests; no real data or model training."""
import importlib.util
import unittest
import sys
from pathlib import Path
from sklearn.metrics import f1_score

path = Path(__file__).resolve().parents[1] / 'jv' / 'text_direction86.py'
sys.path.insert(0, str(path.parents[1]))
spec = importlib.util.spec_from_file_location('text_direction86', path)
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)


class FeaturesTests(unittest.TestCase):
    def setUp(self):
        self.record = {'item_id': 9, 'patientdurablekey': 'P', 'partition': 'development',
                       'target_differential': 'Target A', 'current_evidence': {'text': 'current sign', 'available_step': 2},
                       'One_Sentence_Extracted': 'summary signal', 'prior_evidence': [{'text': 'prior clue', 'available_step': 1}],
                       'order_semantics': 'SCT_ORDER_ONLY', 'actual_time': None, 'stage_truth': None}

    def test_leak_and_id_invariance(self):
        other = dict(self.record, item_id=10, patientdurablekey='other', partition='validation')
        self.assertEqual(T.features(self.record, True), T.features(other, True))
        for key in ('dxupdate', 'rationale', 'dxtrajectory', 'finaldx', 'Rule_Out'):
            with self.assertRaises(ValueError):
                T.features(dict(self.record, **{key: 'secret'}), True)

    def test_context_ablation(self):
        current, full = T.features(self.record, False), T.features(self.record, True)
        self.assertIn('G_CUR_current_sign', current)
        self.assertIn('H_target_a_CUR_current', current)
        self.assertTrue(all('SUMMARY' not in key and 'PRIOR' not in key for key in current))
        self.assertIn('G_SUMMARY_summary', full)
        self.assertIn('G_PRIOR_prior', full)
        self.assertEqual(current, T.features(dict(self.record, One_Sentence_Extracted='changed'), False))

    def test_metrics_reference(self):
        gold, pred = [-1, -1, 0, 1, 1], [-1, 1, 0, 0, 1]
        self.assertAlmostEqual(T.macro_f1(gold, pred), f1_score(gold, pred, labels=[-1, 0, 1], average='macro', zero_division=0))

    def test_group_bootstrap_order_and_alignment(self):
        y, a, b, groups = [-1, 0, 1, -1], [0, 0, 1, 1], [-1, 1, 1, -1], ['p1', 'p1', 'p2', 'p3']
        expected = T.paired_patient_bootstrap(y, a, b, groups, samples=100)
        ix = [3, 1, 2, 0]
        self.assertEqual(expected, T.paired_patient_bootstrap(*[[v[i] for i in ix] for v in (y, a, b, groups)], samples=100))
        with self.assertRaises(ValueError):
            T.paired_patient_bootstrap(y, a[:-1], b, groups, samples=10)

    def test_future_time_rejected(self):
        for bad in (dict(self.record, prior_evidence=[{'text': 'future', 'available_step': 2}]),
                    dict(self.record, actual_time='invented'), dict(self.record, stage_truth='SUSPECTED')):
            with self.assertRaises(ValueError):
                T.features(bad, True)

    def test_protocol_and_flags(self):
        script = path.parents[1] / 'tools' / 'real' / 'er_direction86.py'
        mod_spec = importlib.util.spec_from_file_location('er_direction86', script)
        mod = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(mod)
        rows = [{'partition': 'development' if i < 393 else 'validation',
                 'patientdurablekey': str(i % 192), 'encounterkey': str(i % 193)} for i in range(745)]
        label = {'dxupdate': '1', 'direction_valid': True, 'duplicate_key': False,
                 'conflicting_update': False, 'direction_evaluable': True, 'trajectory_valid': False}
        labels = [dict(label) for _ in rows]
        hashes = {'inputs': 'a', 'labels': 'b', 'source_preparation': 'c'}
        protocol = {'summary_scope': mod.SUMMARY_SCOPE, 'file_sha256': hashes,
                    'counts': {'rows': 745, 'development_rows': 393, 'validation_rows': 352, 'patients': 192, 'encounters': 193}}
        mod.validate_protocol(protocol, hashes, rows, labels)
        with self.assertRaises(ValueError):
            mod.validate_protocol(protocol, hashes, rows[:-1], labels[:-1])
        labels[0]['direction_evaluable'] = False
        with self.assertRaises(ValueError):
            mod.validate_protocol(protocol, hashes, rows, labels)


if __name__ == '__main__':
    unittest.main()
