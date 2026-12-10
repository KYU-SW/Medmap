"""환자별 KG: 일반 지식과 분리, 시점 관문, 중복·모순, 계층 상향만, 가설 vs 확진, 결정론·순서 무관."""
import random
import unittest

import _common as X
from ontology.patient_kg import HypothesisInput, PatientKGError, build_patient_kg, to_engine_patient_record, to_m3_inputs


def S():
    return X.full_store()[0]


class Separation(unittest.TestCase):
    def test_patient_nodes_not_in_general_store(self):
        s = X.fresh_full_store()
        n0 = len(s.concepts), len(s.assertions), s.version_hash()
        kg = build_patient_kg(s, "SYN", "E", X.T0, [X.ev("a", "HP:0002094")])
        self.assertEqual(n0, (len(s.concepts), len(s.assertions), s.version_hash()))
        self.assertTrue(any(e.predicate == "INSTANCE_OF" and e.dst == "MM:CC_DYSPNEA" for e in kg.edges))
        self.assertEqual({n.node_type for n in kg.nodes.values()}, {"Patient", "Encounter", "ClinicalObservation", "SourceDocument"})


class TimeGate(unittest.TestCase):
    def test_reasons(self):
        evs = [X.ev("ok", "HP:0002094"), X.ev("late", "HP:0002094", avail=10), X.ev("unc", "HP:0002105", ta="TIME_UNCERTAIN"),
               X.ev("retro", "HP:0002105", ta="RETROSPECTIVE_ONLY", source_type="DISCHARGE_SUMMARY"),
               X.ev("noav", "HP:0002105", avail=None), X.ev("docl", "HP:0012735", avail=-10, documented=30)]
        kg = build_patient_kg(S(), "SYN", "E", X.T0, evs)
        self.assertEqual(dict((e, w) for e, w, _ in kg.excluded),
                         {"late": "AVAILABLE_AFTER_AS_OF", "unc": "TIME_UNCERTAIN", "retro": "RETROSPECTIVE_ONLY", "noav": "AVAILABLE_AT_MISSING",
                          "docl": "DOCUMENTED_AFTER_AS_OF"})
        self.assertEqual(list(kg.observations), ["obs:ok"])


class Assertions(unittest.TestCase):
    def test_duplicates_not_independent(self):
        evs = [X.ev("d1", "HP:0002105", source="TRIAGE-1"), X.ev("d2", "HP:0002105", source="MD-NOTE-1", avail=-30)]
        kg = build_patient_kg(S(), "SYN", "E", X.T0, evs)
        self.assertEqual(len(kg.observations), 2)                           # 원본 2건 보존
        self.assertEqual(kg.dup_groups[0][2], "POSSIBLE_DUPLICATE_DIFFERENT_SOURCES")
        self.assertEqual(len(kg.independent_present_groups()), 1)          # 독립 근거 수 증가 없음

    def test_conflict(self):
        kg = build_patient_kg(S(), "SYN", "E", X.T0, [X.ev("c1", "HP:0002105"), X.ev("c2", "HP:0002105", status="ABSENT")])
        self.assertEqual(kg.conflicts, [("MM:CC_HEMOPTYSIS", ("obs:c1", "obs:c2"))])
        m = to_m3_inputs(S(), kg)
        self.assertEqual(m.asof.items["CC_HEMOPTYSIS"].state, "INDETERMINATE")

    def test_unmapped_and_broad_preserved_not_used(self):
        evs = [X.ev("u1", "UNMAPPED:가슴이 묵직함", mapping="UNMAPPED"), X.ev("b1", "HP:0033771", mapping="BROAD_MATCH")]
        kg = build_patient_kg(S(), "SYN", "E", X.T0, evs)
        self.assertEqual({o.obs_id: (o.usable, o.mapping_reason) for o in kg.observations.values()},
                         {"obs:u1": (False, "UNMAPPED_PRESERVED"), "obs:b1": (False, "REFERENCE_ONLY_MAPPING:BROAD_MATCH")})

    def test_family_history_and_past_not_current(self):
        evs = [X.ev("f1", "HP:0002105", experiencer="FAMILY", status="NOT_PATIENT"), X.ev("p1", "HP:0002105", status="HISTORICAL",
                                                                                         temporality="PAST")]
        m = to_m3_inputs(S(), build_patient_kg(S(), "SYN", "E", X.T0, evs))
        self.assertEqual(m.asof.items["CC_HEMOPTYSIS"].state, "NO_RECORD")
        self.assertEqual({w for _o, w in m.unused}, {"NOT_PATIENT:FAMILY", "HISTORICAL_NOT_CURRENT_FINDING"})

    def test_history_item(self):
        m = to_m3_inputs(S(), build_patient_kg(S(), "SYN", "E", X.T0, [X.ev("v", "MM:HX_VTE", "MedicalHistory", "HISTORICAL",
                                                                                 temporality="PAST")]))
        self.assertEqual(m.asof.items["HX_VTE"].state, "CONFIRMED_POSITIVE")


class Hypotheses(unittest.TestCase):
    def test_provisional_and_confirmed(self):
        evs = [X.ev("dx", "MM:PE", "Disease", provenance={"diagnosis_status": "CONFIRMED"}, source_type="RADIOLOGY_FINAL_DX")]
        kg = build_patient_kg(S(), "SYN", "E", X.T0, evs, [HypothesisInput("h", "MM:PE", "AUDIT_CANDIDATE")])
        self.assertEqual([n.attr("status") for n in kg.nodes.values() if n.node_type == "ClinicalHypothesis"], ["PROVISIONAL"])
        self.assertEqual([n.attr("explains_all_findings") for n in kg.nodes.values() if n.node_type == "ConfirmedDiagnosis"], [False])

    def test_physician_hypothesis_needs_available_evidence(self):
        with self.assertRaises(PatientKGError):
            build_patient_kg(S(), "SYN", "E", X.T0, [X.ev("n", "HP:0002094", avail=10)],
                             [HypothesisInput("h", "MM:COPD_EXACERBATION", "PHYSICIAN_RECORDED", "n")])


class Determinism(unittest.TestCase):
    def test_order_invariance(self):
        evs = [X.ev(f"e{i}", c, status=st) for i, (c, st) in enumerate(
            [("HP:0002094", "PRESENT"), ("HP:0002105", "ABSENT"), ("HP:0012735", "PRESENT"), ("MM:CC_LEG_PAIN_OR_SWELLING", "PRESENT")])]
        ref = build_patient_kg(S(), "SYN", "E", X.T0, evs)
        for seed in range(5):
            sh = list(evs)
            random.Random(seed).shuffle(sh)
            k = build_patient_kg(S(), "SYN", "E", X.T0, sh)
            self.assertEqual((sorted(k.nodes), sorted(map(repr, k.edges)), k.excluded, k.dup_groups, k.hierarchy_derived),
                             (sorted(ref.nodes), sorted(map(repr, ref.edges)), ref.excluded, ref.dup_groups, ref.hierarchy_derived))

    def test_engine_patient_record_adapter(self):
        pr = to_engine_patient_record(S(), build_patient_kg(S(), "SYN", "E", X.T0, [X.ev("a", "HP:0002094")]))
        self.assertEqual([r.node_id for r in pr.all_records()], ["HP:0002094"])


if __name__ == "__main__":
    unittest.main()
