"""§22 개선 전후 동일성(합성): 판정·출처·활성 규칙·충돌·경고·판단층 KG·M0 정규화 해시가 같고, 캐시가 변경 시 무효화되는지."""
import sys
import unittest

from _common import ROOT

sys.path.insert(0, str(ROOT / "perf"))


class PerfEquivalence(unittest.TestCase):
    def test_outputs_identical_before_after(self):
        import profile_r1 as PR
        from md03a.module_loader import default_modules, index_modules
        from ontology.migrate_relations import build_core_store
        from r1.perf_cache import HashCachedStore, cached_relations
        from r1._paths import load_03a_scenarios
        scenarios = load_03a_scenarios().scenarios
        base, _ = build_core_store()
        scs = scenarios()
        b = PR.one_pass(base, index_modules(base, default_modules()), scs, "b")
        cs = HashCachedStore.from_store(base)
        with cached_relations() as st:
            a = PR.one_pass(cs, index_modules(cs, default_modules()), scs, "a")
        self.assertEqual([x["hash"] for x in b], [x["hash"] for x in a])
        self.assertEqual(st["parsed"], 1)
        self.assertGreater(st["served"], 0)
        self.assertTrue(cs.verify())

    def test_cache_invalidated_on_change(self):
        from ontology.migrate_relations import build_core_store
        from r1.perf_cache import HashCachedStore
        base, _ = build_core_store()
        cs = HashCachedStore.from_store(base)
        h0 = cs.version_hash()
        a = next(iter(cs.assertions))
        cs.remove_assertion(a)
        self.assertNotEqual(cs.version_hash(), h0)
        self.assertTrue(cs.verify())

    def test_relations_cache_restored(self):
        import knowledge_loader as KL
        from r1.perf_cache import cached_relations
        orig = KL.load_relations
        with cached_relations():
            self.assertIsNot(KL.load_relations, orig)
        self.assertIs(KL.load_relations, orig)

    def test_t0_offset_matches_01a(self):
        import run_dev_pilot as P01
        from r1.structural import T0_OFFSET
        self.assertEqual(T0_OFFSET, P01.T0_OFFSET)


if __name__ == "__main__":
    unittest.main()
