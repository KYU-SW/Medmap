import json
import unittest

import common_env as m


class CommonEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.meta = {
            'E_1': {'data_type': 'B', 'question_en': 'Initial symptom?'},
            'E_2': {'data_type': 'B', 'question_en': 'Fever?'},
            'E_3': {'data_type': 'B', 'question_en': 'Cough?'},
            'E_4': {'data_type': 'C', 'question_en': 'Pain location?'},
        }
        self.case = {'i': 0, 'age': 40, 'sex': 'F', 'initial_code': 'E_1',
                     'truth': 'SECRET_TRUTH', 'H': 'SECRET_H',
                     '_evidence_codes': {'E_1', 'E_2'}}
        self.env = m.SyntheticEnvironment(self.case, self.meta, {'E_1', 'E_2', 'E_3'})

    def test_observed_only_and_yes_no(self):
        before = json.dumps(self.env.observe())
        self.assertNotIn('SECRET_TRUTH', before)
        self.assertNotIn('SECRET_H', before)
        self.assertNotIn('_evidence_codes', before)
        yes = self.env.request('fever?')
        no = self.env.request('E_3')
        self.assertEqual((yes['status'], yes['answer']), ('ANSWERED', 'Yes'))
        self.assertEqual((no['status'], no['answer']), ('ANSWERED', 'No'))
        self.assertEqual(self.env.observe()['remaining'], 1)
        self.assertNotIn('SECRET_TRUTH', json.dumps(self.env.observe()))

    def test_invalid_unavailable_duplicate_consume_budget(self):
        self.assertEqual(self.env.request('E_2 and E_3')['status'], 'INVALID')
        self.assertEqual(self.env.request('complete blood count')['status'], 'UNAVAILABLE')
        self.assertEqual(self.env.request('E_1')['status'], 'DUPLICATE')
        self.assertEqual(self.env.remaining, 0)
        self.assertTrue(all(x['answer'] is None for x in self.env.observe()['history']))
        with self.assertRaises(ValueError):
            self.env.request('E_2')

    def test_repeat_and_unavailable_are_not_answered(self):
        self.assertEqual(self.env.request('E_2')['status'], 'ANSWERED')
        self.assertEqual(self.env.request('E_2')['status'], 'DUPLICATE')
        self.assertEqual(self.env.request('E_4')['status'], 'UNAVAILABLE')
        self.assertEqual(self.env.remaining, 0)

    def test_embedded_ids_never_return_answers(self):
        for action in ('CBC or E_1', 'E_1 + ultrasound', '[E_1]', 'E_1 E_2'):
            with self.subTest(action=action):
                env = m.SyntheticEnvironment(self.case, self.meta, {'E_1', 'E_2', 'E_3'})
                item = env.request(action)
                self.assertEqual(item['status'], 'INVALID')
                self.assertIsNone(item['answer'])
                self.assertEqual(env.remaining, 2)
        self.assertEqual(self.env.request('E_999')['status'], 'UNAVAILABLE')

    def test_single_id_terminal_period(self):
        item = self.env.request('e_2.')
        self.assertEqual((item['status'], item['code'], item['answer']), ('ANSWERED', 'E_2', 'Yes'))
        self.assertEqual(self.env.remaining, 2)

    def test_id_and_exact_question(self):
        for action in ('E_2: Fever?', 'E_2 (Fever?).', 'E_2. Fever?'):
            with self.subTest(action=action):
                env = m.SyntheticEnvironment(self.case, self.meta, {'E_1', 'E_2', 'E_3'})
                item = env.request(action)
                self.assertEqual((item['status'], item['code'], item['answer']), ('ANSWERED', 'E_2', 'Yes'))
        for action in ('E_2: Cough?', 'CBC or E_2', 'E_2: Fever? E_3'):
            with self.subTest(action=action):
                env = m.SyntheticEnvironment(self.case, self.meta, {'E_1', 'E_2', 'E_3'})
                item = env.request(action)
                self.assertEqual(item['status'], 'INVALID')
                self.assertIsNone(item['answer'])
                self.assertEqual(env.remaining, 2)

    def test_diagnosis_fields_exact_only(self):
        classes = ['Bronchitis', 'Pneumonia']
        result = m.parse_diagnosis('Current diagnosis: Pneumonia\nDiagnosis: bronchitis', classes)
        self.assertEqual((result['state'], result['mapping_status'], result['diagnosis']),
                         ('FINAL', 'EXACT', 'Bronchitis'))
        result = m.parse_diagnosis('Current diagnosis: Pneumonia.', classes)
        self.assertEqual((result['state'], result['mapping_status']), ('PROVISIONAL', 'UNMAPPED'))
        self.assertEqual(result['field_text'], 'Pneumonia.')
        self.assertEqual(m.parse_diagnosis('no field', classes)['state'], 'ABSTAIN')
        self.assertEqual(m.parse_diagnosis('Diagnosis: UNKNOWN', classes)['state'], 'ABSTAIN')
        self.assertEqual(m.parse_diagnosis('Diagnosis:\nReason: test', classes)['state'], 'ABSTAIN')

    def test_private_fields_do_not_change_observation(self):
        altered = dict(self.case, truth='OTHER', H='OTHER', _evidence_codes={'E_1', 'E_3'})
        other = m.SyntheticEnvironment(altered, self.meta, {'E_1', 'E_2', 'E_3'})
        self.assertEqual(self.env.observe(), other.observe())

    def test_real_dev10_registry(self):
        cases, classes = m.load_dev10()
        metadata, allowed = m.load_evidence()
        self.assertEqual((len(cases), len(classes)), (10, 49))
        self.assertFalse({'E_134', 'E_152'} & allowed)
        for case in cases:
            env = m.SyntheticEnvironment(case, metadata, allowed)
            self.assertEqual(len(env.observe()['history']), 0)
            self.assertNotIn('truth', env.observe())
            self.assertNotIn('H', env.observe())


if __name__ == '__main__':
    unittest.main()
