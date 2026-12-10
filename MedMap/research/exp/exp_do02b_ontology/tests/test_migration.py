"""46개 관계 마이그레이션: 개수가 아니라 의미 동일성 검증. 원본 relations.yaml 불변."""
import shutil
import tempfile
import unittest
from pathlib import Path

import _common as X
from ontology import migrate_relations as MR
from ontology import m3m4_adapter as AD

KL = AD.KL


def doc():
    return MR.load_relations_doc()


class Counts(unittest.TestCase):
    def test_46_relation_ids_and_scopes(self):
        s, rep = X.core_store()
        self.assertEqual(rep.n_relations, 46)
        self.assertEqual(len({a.relation_id for a in s.assertions.values() if a.leg("order") is not None}), 46)
        self.assertEqual(rep.by_scope, {"USE": 23, "USE_AS_CONTEXT_ONLY": 18, "DO_NOT_USE": 5})
        self.assertEqual(set(r["id"] for r in doc()["relations"]), set(MR.RESOLUTION))

    def test_source_unchanged_and_matches_freeze(self):
        before = MR.sha256_file(MR.RELATIONS_PATH)
        X.fresh_full_store()
        self.assertEqual(before, MR.sha256_file(MR.RELATIONS_PATH))
        self.assertEqual(before, MR.freeze_relations_sha())


class FieldPreservation(unittest.TestCase):
    def test_all_original_fields_preserved(self):
        s, _ = X.core_store()
        scope2 = MR.SCOPE2USE
        for e in doc()["relations"]:
            aids = s.by_relation[e["id"]]
            self.assertTrue(aids, e["id"])
            refs = e["source"] if isinstance(e["source"], list) else [e["source"]]
            for aid in aids:
                a = s.assertions[aid]
                self.assertEqual(a.applicability_conditions, str(e["applicability_conditions"]))
                self.assertEqual(a.limitations, str(e["limitations"]))
                self.assertEqual(a.evidence_type, e["evidence_level"])
                self.assertEqual(a.certainty, e["certainty"])
                self.assertEqual(a.permitted_use, scope2[e["algorithm_use_scope"]])
                self.assertEqual(a.leg("relation_type"), e["relation_type"])
                self.assertEqual(a.leg("finding"), dict(e["finding"] or {}))
                self.assertEqual(a.leg("discriminative_evidence"), e["discriminative_evidence"])
                self.assertEqual([(r.source_id, r.citation, r.url, r.location, r.verification) for r in a.source_refs],
                                 [(x["id"], x["citation"], x["url"], x["location"], x["verification"]) for x in refs])

    def test_semantic_tags_come_from_01b_table(self):
        s, _ = X.core_store()
        for rid, (kind, val, _w) in KL.V1_TABLE.items():
            tags = s.assertions[s.by_relation[rid][0]].semantic_tags
            self.assertTrue(tags, rid)
        self.assertIn("FLAG:coexistence_plausible", s.assertions["MIG-R020"].semantic_tags)
        self.assertIn("SINGLE_SCORE_ITEM", s.assertions["MIG-R035"].semantic_tags)

    def test_legacy_subject_equals_01b_rule(self):
        """의미 동일성: 소견 개념의 01B 이름(legacy)이 01B _v1_subject 규칙 결과와 같다(일반 vs 흉막성 흉통, 일측 하지 등)."""
        s, _ = X.core_store()
        for e in doc()["relations"]:
            want = KL._v1_subject(e["finding"] or {})
            a = s.assertions[s.by_relation[e["id"]][0]]
            side = a.object_id if a.predicate in ("CAN_EXPLAIN", "HAS_RISK_FACTOR") else a.subject_id
            got = AD.legacy_of(s, side)
            if want is not None and e["relation_type"] not in ("NOT_INFORMATIVE", "COEXISTENCE_PLAUSIBLE", "ONTOLOGY_CONSTRAINT"):
                self.assertEqual(got, want, e["id"])


class Meaning(unittest.TestCase):
    def setUp(self):
        self.s, _ = X.core_store()

    def a(self, rid, i=0):
        return self.s.assertions[self.s.by_relation[rid][i]]

    def test_copd_present_vs_exacerbation(self):
        self.assertEqual((self.a("R001").subject_id, self.a("R010").subject_id), ("MM:COPD_PRESENT", "MM:COPD_EXACERBATION"))
        self.assertEqual({x.object_id for x in self.s.out("MM:COPD", "HAS_STATE")}, {"MM:COPD_PRESENT", "MM:COPD_EXACERBATION"})

    def test_shared_findings_both_states(self):
        for rid in ("R021", "R022", "R023", "R024"):
            self.assertEqual({self.s.assertions[x].object_id for x in self.s.by_relation[rid]}, {"MM:COPD_EXACERBATION", "MM:PE"})
            self.assertTrue(all(self.s.assertions[x].predicate == "SHARED_NONSPECIFIC" for x in self.s.by_relation[rid]))

    def test_review_cues_risk_factors(self):
        for rid in ("R033", "R035", "R036"):
            self.assertEqual((self.a(rid).predicate, self.a(rid).permitted_use), ("DISCRIMINATING_FOR_REVIEW", "ACTIVE_FOR_REASONING"))
        for rid in ("R040", "R041", "R042"):
            self.assertEqual((self.a(rid).predicate, self.a(rid).subject_id), ("HAS_RISK_FACTOR", "MM:PE"))
        self.assertEqual(self.a("R041").required_conditions, ("MM:ACTIVE_MALIGNANCY_DOCUMENTED",))

    def test_ddimer_conditions(self):
        r50, r51 = self.a("R050"), self.a("R051")
        self.assertEqual((r50.predicate, r50.result_polarity, r50.required_conditions),
                         ("WEAKENS_HYPOTHESIS", "NEGATIVE", ("MM:PRETEST_NON_HIGH_DOCUMENTED",)))
        self.assertEqual((r51.predicate, r51.result_polarity), ("NOT_INFORMATIVE_FOR", "POSITIVE"))

    def test_general_vs_pleuritic(self):
        self.assertEqual(self.a("R033").subject_id, "MM:PLEURITIC_CHEST_PAIN")
        self.assertEqual(self.a("R014").object_id, "MM:CC_CHEST_PAIN")
        r60 = self.a("R060")
        self.assertEqual((r60.predicate, r60.subject_id, r60.object_id, r60.permitted_use),
                         ("MUST_NOT_MAP_TO", "MM:CC_CHEST_PAIN", "MM:PLEURITIC_CHEST_PAIN", "PROHIBITED_FOR_REASONING"))

    def test_prohibited_relations(self):
        prohib = {a.relation_id for a in self.s.assertions.values() if a.permitted_use == "PROHIBITED_FOR_REASONING"}
        self.assertEqual(prohib, {"R057", "R058", "R060", "R061", "R062"})

    def test_unverified_evidence_levels_preserved(self):
        ver = {r.verification for a in self.s.assertions.values() for r in a.source_refs if a.leg("order") is not None}
        self.assertTrue({"ORIGINAL", "ABSTRACT", "ORIGINAL_EXCERPT"} <= ver)


class Failures(unittest.TestCase):
    def test_sha_mismatch_stops(self):
        with tempfile.TemporaryDirectory(dir=str(X.ROOT / "logs")) as d:
            p = Path(d) / "relations.yaml"
            shutil.copy(MR.RELATIONS_PATH, p)
            p.write_text(p.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
            with self.assertRaises(MR.MigrationError):
                MR.build_core_store(relations_path=p)

    def test_missing_resolution_stops(self):
        saved = MR.RESOLUTION.pop("R035")
        try:
            with self.assertRaises(MR.MigrationError):
                MR.build_core_store()
        finally:
            MR.RESOLUTION["R035"] = saved


if __name__ == "__main__":
    unittest.main()
