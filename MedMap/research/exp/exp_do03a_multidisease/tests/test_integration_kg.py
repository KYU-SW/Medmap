"""M1·M2·M3 통합, 근거 의존성·중복, 환자 시간 KG, 경고, 독립 실행·모듈 추가 영향."""
import dataclasses
import json
import unittest

import _common as X
from md03a.alert_management import alert_metrics
from md03a.engine import evaluate
from md03a.evidence_fusion import group_items
from md03a.integration import patient_units
from md03a.module_loader import index_modules, load_module_file, MODULE_DIR
from md03a.patient_graph import ASSESSMENT_PREDICATES, validate_integrated
from ontology.schema import KnowledgeAssertion, PREDICATES


def h(a):
    return json.dumps(a.to_dict(), sort_keys=True, default=str)


class Independence(unittest.TestCase):
    def test_module_order_and_isolation(self):
        store, mis = X.core()
        for s in X.scenarios():
            kg = X.kg_of(s)
            a = X.run_modules(store, mis, kg)
            b = X.run_modules(store, list(reversed(mis)), kg)
            alone = {mi.module.module_id: evaluate(store, mi, kg) for mi in mis}
            for m in a:
                self.assertEqual(h(a[m]), h(b[m]), s.sid)
                self.assertEqual(h(a[m]), h(alone[m]), s.sid)

    def test_pe_module_change_does_not_affect_copd(self):
        store, mis = X.core()
        copd = [m for m in mis if m.module.module_id == "copd"][0]
        pe = [m for m in mis if m.module.module_id == "pe"][0]
        pe2 = index_modules(store, [dataclasses.replace(pe.module, relation_ids=tuple(r for r in pe.module.relation_ids if r != "R035"))])[0]
        for s in X.scenarios():
            kg = X.kg_of(s)
            self.assertEqual(h(evaluate(store, copd, kg)), h(X.run_modules(store, [copd, pe2], kg)["copd"]))
        self.assertNotEqual(pe.khash, pe2.khash)

    def test_adding_modules_keeps_copd_pe_identical(self):
        from ontology.builder import build_store
        from md03a.module_loader import extra_module_paths
        store, mis = X.core()
        full, _ = build_store()
        mis_f = index_modules(full, [load_module_file(MODULE_DIR / "copd.yaml"), load_module_file(MODULE_DIR / "pe.yaml")]
                              + [load_module_file(p) for p in extra_module_paths()])
        for s in X.scenarios():
            a = X.run_modules(store, mis, X.kg_of(s, store))
            b = X.run_modules(full, mis_f, X.kg_of(s, full))
            for m in ("copd", "pe"):
                self.assertEqual(h(a[m]), h(b[m]), s.sid)
        lc1 = X.run_modules(full, mis_f, X.kg_of(X.scen("LC1"), full))
        self.assertEqual(lc1["lung_cancer"].assessment_status, "SUPPORTED")            # 진단 기록(하위 개념 선암) — 추론 아님
        self.assertEqual(lc1["lung_cancer"].supporting_evidence[0].role, "DIAGNOSIS_RECORD")


class Methods(unittest.TestCase):
    def test_m1_union_hides_unknown_m2_holds(self):
        _kg, a = X.run(X.scen("S04"))
        self.assertNotIn("pe", X.integrate_m1(a)["shown"])
        m2 = X.integrate_m2(a)
        self.assertEqual(m2["dispositions"]["pe"], "HELD_UNKNOWN")
        self.assertIn("pe", m2["shown"])

    def test_m2_never_deletes_without_verified_exclusion(self):
        for s in X.scenarios() + list(X.variants().values()):
            _kg, a = X.run(s)
            m2 = X.integrate_m2(a)
            for m, d in m2["dispositions"].items():
                self.assertNotEqual(d, "EXCLUDED_VERIFIED")
                if d in ("RETAINED", "HELD_UNKNOWN", "HELD_WEAKENED"):
                    self.assertIn(m, m2["shown"])

    def test_m1_union_preserves_sources(self):
        _kg, a = X.run(X.scen("S03"))
        u = X.integrate_m1(a)["evidence_union"]
        self.assertTrue(all(x[4] for x in u))
        self.assertGreater(len(u), len({x[1] for x in u}))                              # 공유 근거가 모듈마다 따로 들어감(합집합의 성질)

    def test_m3_same_dispositions_as_m2(self):
        store, mis = X.core()
        for s in X.scenarios():
            kg, a = X.run(s)
            self.assertEqual(X.integrate_m2(a)["dispositions"], X.integrate_m3(store, kg, a, mis)["dispositions"])


class FusionAndAlerts(unittest.TestCase):
    def test_same_record_and_multi_document_grouped(self):
        a = X.run(X.scen("S09"))[1]["pe"]
        self.assertEqual(a.status_groups(), ["G:MM:CC_HEMOPTYSIS+MM:PLEURITIC_CHEST_PAIN"])
        dep = [d for d in a.evidence_dependencies if d["group_id"] == "G:MM:CC_HEMOPTYSIS+MM:PLEURITIC_CHEST_PAIN"][0]
        self.assertIn("SAME_RECORD", dep["reasons"])
        self.assertIn("SAME_CONCEPT_MULTI_DOCUMENT", dep["reasons"])

    def test_same_document_different_findings_not_merged(self):
        _kg, a = X.run_evs([X.copd_hx(), X.ev("he", "HP:0002105", source="DOC-1"), X.ev("pl", "HP:0033771", source="DOC-1")])
        self.assertEqual(len(a["pe"].status_groups()), 2)

    def test_depends_on_fixture_merges(self):
        """픽스처(의학 지식 아님): 저장소 사본에 DEPENDS_ON 단언 1건을 넣으면 두 단서가 1 묶음이 된다."""
        store, mis = X.core()
        s2 = store.copy()
        s2.add_assertion(KnowledgeAssertion("FIX-DEP-1", "FIX-DEP-1", "MM:CC_HEMOPTYSIS", "DEPENDS_ON", "MM:PLEURITIC_CHEST_PAIN",
                                            "SRC:02B_MODEL", "-", "-", "MODEL_DESIGN", "fixture", "fixture", "fixture", "fixture",
                                            "UNVALIDATED", "ACTIVE_FOR_REASONING", "2026-11-24", "2026-11-24"))
        evs = [X.copd_hx(), X.ev("he", "HP:0002105"), X.ev("pl", "HP:0033771")]
        from scenarios.synthetic_scenarios import Scenario
        kg = X.kg_of(Scenario("FX", "fx", evs), s2)
        pe = index_modules(s2, [m.module for m in mis if m.module.module_id == "pe"])[0]
        a = evaluate(s2, pe, kg)
        self.assertEqual(len(a.status_groups()), 1)

    def test_grouped_alerts_fewer_and_keep_review(self):
        store, mis = X.core()
        for s in X.scenarios():
            kg, a = X.run(s)
            raw = X.integrate_m3(store, kg, a, mis, "RAW_PER_FIRING")["alerts"]
            grp = X.integrate_m3(store, kg, a, mis, "GROUPED")["alerts"]
            self.assertLessEqual(len(grp), len(raw), s.sid)
            raw_pe_review = any(x["module"] == "pe" and x["level"] == "REVIEW_RECOMMENDED" for x in raw)
            grp_pe_review = any(x["module"] == "pe" and x["level"] == "REVIEW_RECOMMENDED" for x in grp)
            self.assertEqual(raw_pe_review, grp_pe_review, s.sid)
            self.assertFalse(any(x["level"] == "URGENT_REVIEW" for x in grp + raw))
            units = patient_units(store, kg, a)
            self.assertEqual(alert_metrics(grp, units, set())["duplicate"], 0, s.sid)

    def test_deferred_for_unknown(self):
        store, mis = X.core()
        kg, a = X.run(X.scen("S12"))
        al = X.integrate_m3(store, kg, a, mis)["alerts"]
        d = [x for x in al if x["module"] == "pe"][0]
        self.assertEqual(d["level"], "DEFERRED")
        self.assertIn("MM:HX_VTE", d["context_risk"])


class PatientKG(unittest.TestCase):
    def test_integrated_kg_valid_and_traceable(self):
        store, mis = X.core()
        for s in X.scenarios() + list(X.variants().values()):
            kg, a = X.run(s)
            m3 = X.integrate_m3(store, kg, a, mis)
            ik = m3["integrated_kg"]
            self.assertEqual(validate_integrated(ik, {e.evidence_id for e in s.evidences}, store), [], s.sid)
            for _s, p, _d, at in ik.edges_of("HAS_ATTRIBUTION"):
                self.assertTrue(at["source"]["patient_source"][0])

    def test_new_predicates_not_in_02b_and_02b_kg_untouched(self):
        for p in ASSESSMENT_PREDICATES:
            self.assertNotIn(p, PREDICATES)                                             # 02B 관계와 이름 중복 없음
        store, mis = X.core()
        s = X.scen("S03")
        kg = X.kg_of(s)
        before = (len(kg.edges), len(kg.nodes))
        X.integrate_m3(store, kg, X.run_modules(store, mis, kg), mis)
        self.assertEqual(before, (len(kg.edges), len(kg.nodes)))

    def test_two_patients_no_mixing(self):
        store, mis = X.core()
        k1, k2 = X.kg_of(X.scen("S03"), pid="P1"), X.kg_of(X.scen("S03"), pid="P2")
        i1 = X.integrate_m3(store, k1, X.run_modules(store, mis, k1), mis)["integrated_kg"]
        i2 = X.integrate_m3(store, k2, X.run_modules(store, mis, k2), mis)["integrated_kg"]
        self.assertFalse({n for n in i1.nodes if n.startswith("assessment:")} & {n for n in i2.nodes if n.startswith("assessment:")})

    def test_timeline_order_and_coretained(self):
        store, mis = X.core()
        kg, a = X.run(X.scen("S11"))
        ik = X.integrate_m3(store, kg, a, mis)["integrated_kg"]
        times = [t[0] for t in ik.timeline]
        self.assertEqual(times, sorted(times))
        self.assertEqual(len(ik.edges_of("CO_RETAINED_WITH")), 1)

    def test_conflict_recorded_for_physician(self):
        store, mis = X.core()
        kg, a = X.run(X.scen("S08"))
        c = [x for x in X.integrate_m3(store, kg, a, mis)["conflicts"] if x["type"] == "RECORD_CONFLICT"]
        self.assertEqual((c[0]["concept"], c[0]["resolution"], c[0]["auto_resolved"]), ("MM:CC_HEMOPTYSIS", "PHYSICIAN_REVIEW", False))


class GroupItemsEmpty(unittest.TestCase):
    def test_empty(self):
        store, _ = X.core()
        self.assertEqual(group_items(store, None, []), [])


if __name__ == "__main__":
    unittest.main()
