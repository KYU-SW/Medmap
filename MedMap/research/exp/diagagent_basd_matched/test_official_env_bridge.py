import unittest

import official_env_bridge as bridge


class BridgeTests(unittest.TestCase):
    def test_binary_decoding(self):
        meta = {'type-donnes': 'B'}
        self.assertEqual(bridge.decode_block(meta, [1])['answer'], 'Yes')
        self.assertEqual(bridge.decode_block(meta, [-1])['answer'], 'No')
        with self.assertRaises(ValueError):
            bridge.decode_block(meta, [0])

    def test_categorical_and_multi_decoding(self):
        meta = {'type-donnes': 'C', 'possible-values': ['V_1', 'V_2'],
                'value_meaning': {'V_1': {'en': 'none'}, 'V_2': {'en': 'left'}}}
        self.assertEqual(bridge.decode_block(meta, [-1, 1])['answer'], [{'value': 'V_2', 'label': 'left'}])
        multi = dict(meta, **{'type-donnes': 'M'})
        self.assertEqual(len(bridge.decode_block(multi, [1, 1])['answer']), 2)
        with self.assertRaises(ValueError):
            bridge.decode_block(meta, [1, 1])

    def test_integer_categorical_scaling(self):
        meta = {'type-donnes': 'C', 'possible-values': [0, 1, 2, 3], 'value_meaning': {}}
        self.assertEqual(bridge.decode_block(meta, [0.75], True)['answer'], [{'value': 2, 'label': '2'}])
        with self.assertRaises(ValueError):
            bridge.decode_block(meta, [0.7], True)

    def test_exact_actions_and_no_invented_tests(self):
        registry = [{'code': 'E_1', 'question': 'Fever?', 'type': 'B'},
                    {'code': 'E_2', 'question': 'Pain?', 'type': 'C'}]
        for action in ('E_1', 'E_1.', 'Fever?', 'E_1: Fever?', 'E_1 (Fever?).', 'E_1. Fever?'):
            self.assertEqual(bridge.match_action(action, registry), ('MATCHED', 'E_1'))
        for action in ('CBC or E_1', 'E_1: Pain?', '[E_1]', 'E_1 E_2'):
            self.assertEqual(bridge.match_action(action, registry), ('INVALID', None))
        self.assertEqual(bridge.match_action('complete blood count', registry), ('UNAVAILABLE', None))

    def test_import_does_not_load_patient_data_or_model(self):
        import sys
        self.assertNotIn('dataset', sys.modules)
        self.assertNotIn('torch', sys.modules)

    def test_public_initial_state_does_not_expose_private_patient_fields(self):
        class Frame:
            def __getitem__(self, key):
                row, col = key
                values = [0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1]
                return values[col]

        class Simulator:
            sample_size, symptom_size, diag_size, turns = 10, 223, 49, 0
            symptom_index_2_key = [f'E_{i}' for i in range(223)]
            symptom_data = {f'E_{i}': {'type-donnes': 'B', 'question_en': f'Question {i}?'} for i in range(223)}
            symptom_data_types = ['B'] * 223
            symptom_to_obs_mapping = {i: [11, 12] for i in range(223)}
            categorical_integer_symptoms = set()
            cached_patients = [{'initial_symptom': 0, 'truth': 'SECRET_TRUTH', 'H': 'SECRET_H',
                                'pres_evi': ['SECRET_EVIDENCE']} for _ in range(10)]
            inquired_symptoms = [[1] + [0] * 222]

            def initialize_state(self, indices):
                return Frame(), ['SECRET_TRUTH'], None, None, None

        env = bridge.OfficialEnvBridge(Simulator())
        observed = env.reset_dev_case(0)
        self.assertEqual(observed['age_range'], '30–44')
        self.assertEqual(observed['initial']['answer'], 'Yes')
        for secret in ('SECRET_TRUTH', 'SECRET_H', 'SECRET_EVIDENCE'):
            self.assertNotIn(secret, repr(observed))
        with self.assertRaises(ValueError):
            env.reset_dev_case(10)


if __name__ == '__main__':
    unittest.main()
