"""PART C 통합 사례 1~6 의 온톨로지 쪽 부분 — 02A 산출물 대신 contract.ClinicalEvidence 합성 입력으로 검증(실제 원자료 없음).
흐름: 표준 근거(contract) → 온톨로지 매핑 → 환자 KG → 01B M3(기존 감사 엔진, 수정 없음). PE 진단 정확성 주장 없음."""
import unittest

import _common as X
from ontology import m3m4_adapter as AD
import coexistence_audit as M3  # noqa: E402  (m3m4_adapter 가 01B 경로를 등록)
from ontology import query as Q
from ontology import validators as V
from ontology.patient_kg import HypothesisInput, MeasurementInput, build_patient_kg, to_m3_inputs

KL = AD.KL


def S():
    return X.full_store()[0]


def run(evs, hyps=(), ms=()):
    s = S()
    kg = build_patient_kg(s, "SYN-P", "SYN-E", X.T0, evs, hyps, ms)
    m = to_m3_inputs(s, kg)
    r_ont = M3.audit(m.asof, m.chronic, AD.ontology_to_kb(s), extra_items=m.extra_items)
    r_yaml = M3.audit(m.asof, m.chronic, KL.load_relations(), extra_items=m.extra_items)
    fs = V.run_all(s, kg, m, AD.ontology_to_kb(s))
    return kg, m, r_ont, r_yaml, [f for f in fs if f.severity == V.FE]


COPD_HX = X.ev("hx", "SNOMEDCT:13645005", "Disease", "PRESENT", -100000, source_type="PROBLEM_LIST")


class Case1(unittest.TestCase):
    """COPD 보유·현재 호흡곤란·일반 흉통·객혈 미확인."""
    def test(self):
        evs = [COPD_HX, X.ev("dy", "HP:0002094"), X.ev("cp", "HP:0100749"), X.ev("he", "HP:0002105", status="NOT_MENTIONED")]
        kg, m, r, r2, fe = run(evs)
        self.assertEqual(fe, [])
        self.assertEqual(r, r2)                                               # 기존 입력·지식과 호환(같은 판정)
        self.assertTrue(m.chronic.present)
        self.assertIsNone(m.chronic.exacerbation_origin)                     # 보유 ≠ 악화(악화 가설 자동 생성 없음)
        self.assertEqual(m.asof.items["CC_CHEST_PAIN"].state, "CONFIRMED_POSITIVE")
        self.assertNotIn("EXT:HP:0033771", m.extra_items)                    # 일반 흉통 → 흉막성 매핑 없음
        self.assertEqual(m.asof.items["CC_HEMOPTYSIS"].state, "NO_RECORD")   # 미확인 유지(음성 아님)
        cls = {x.concept: x.cls for x in r.residual}
        self.assertEqual(cls["CC_DYSPNEA"], "EXPLAINED_BY_CHRONIC_STATE")
        self.assertEqual(r.decision, "HOLD_MISSING_INFORMATION")
        with_exac = run(evs, [HypothesisInput("h", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")])[2]
        self.assertEqual(with_exac.hypotheses["COPD_EXACERBATION_HYPOTHESIS"], "EXPERIMENTAL_ASSIGNED")


class Case2(unittest.TestCase):
    """COPD·호흡 시 악화 흉통·좌측 하지 부종·객혈 명시적 부정."""
    def evs(self, pleur_mapping):
        return [COPD_HX, X.ev("cp", "HP:0033771", mapping=pleur_mapping),
                X.ev("leg", "MM:CC_LEG_PAIN_OR_SWELLING", laterality="LEFT"), X.ev("he", "HP:0002105", status="ABSENT")]

    def test_related_mapping_not_used(self):
        """02A 가 '호흡 시 악화 흉통'을 흉막성과 RELATED 로만 매핑하면 흉막성 근거로 쓰지 않는다(참조 보존)."""
        kg, m, r, r2, fe = run(self.evs("RELATED_MATCH"))
        self.assertEqual((fe, r), ([], r2))
        self.assertEqual(kg.observations["obs:cp"].mapping_reason, "REFERENCE_ONLY_MAPPING:RELATED_MATCH")
        self.assertNotIn("EXT:HP:0033771", {k for k, v in m.extra_items.items() if v.state == "CONFIRMED_POSITIVE"})
        uni = "EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)"
        self.assertEqual(m.extra_items[uni].state, "CONFIRMED_POSITIVE")    # 좌측 = 일측(후조합)
        self.assertEqual(m.asof.items["CC_HEMOPTYSIS"].state, "CONFIRMED_NEGATIVE")
        self.assertEqual(r.decision, "COEXISTENCE_REVIEW")                   # 검토 표시일 뿐 PE 진단 아님
        self.assertEqual(r.hypotheses["alt_hypothesis_origin"][:15], "AUDIT_CANDIDATE")
        prov = Q.q8_provenance(S(), "R036").items[0]
        self.assertIn("좌우", prov["applicability"])

    def test_exact_mapping_used_and_bilateral_not_unilateral(self):
        kg, m, r, r2, fe = run(self.evs("EXACT_MATCH"))
        self.assertEqual((fe, r), ([], r2))
        self.assertEqual(m.extra_items["EXT:HP:0033771"].state, "CONFIRMED_POSITIVE")
        evs = [COPD_HX, X.ev("leg", "MM:CC_LEG_PAIN_OR_SWELLING", laterality="BILATERAL")]
        _kg, m2, r3, r4, fe2 = run(evs)
        self.assertNotIn("EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)", m2.extra_items)
        self.assertEqual((fe2, r3), ([], r4))


class Case2With02AStyleCodes(unittest.TestCase):
    """02A CONCEPT_DICTIONARY 표기(하지 부종 HP:0010741 + laterality, COPD → HP:0006510 RELATED)로 넣었을 때의 동작."""
    def test_pedal_edema_left_is_unilateral(self):
        kg, m, r, r2, fe = run([COPD_HX, X.ev("le", "HP:0010741", "Sign", laterality="LEFT")])
        self.assertEqual((fe, r), ([], r2))
        self.assertEqual(m.extra_items["EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)"].state, "CONFIRMED_POSITIVE")

    def test_peripheral_edema_left_not_unilateral_leg(self):
        kg, m, r, r2, fe = run([COPD_HX, X.ev("pe", "HP:0012398", "Sign", laterality="LEFT")])
        self.assertNotIn("EXT:HP:0012514|HP:0012398 + HP:0012833(Unilateral)", m.extra_items)

    def test_copd_as_hpo_related_is_not_chronic_present(self):
        """인터페이스 공백: 02A 가 COPD 를 HP:0006510(표현형) RELATED 로 주면 COPD 보유로 쓰지 않는다(질병 개념 EXACT 필요)."""
        kg, m, r, r2, fe = run([X.ev("hx2", "HP:0006510", "MedicalHistory", "PRESENT", -100000, mapping="RELATED_MATCH"),
                                X.ev("dy", "HP:0002094")])
        self.assertFalse(m.chronic.present)
        self.assertEqual(r.decision, "NOT_APPLICABLE")


class Case3(unittest.TestCase):
    """COPD·T1 이후 퇴원 요약·PE 확진 기록 → 미래 차단, 원본 보존, 추론 제외."""
    def test(self):
        base = [COPD_HX, X.ev("dy", "HP:0002094")]
        late = [X.ev("ds", "MM:PE", "Disease", "PRESENT", 2880, ta="NOT_AVAILABLE_AS_OF", source_type="DISCHARGE_SUMMARY",
                     provenance={"diagnosis_status": "CONFIRMED"}),
                X.ev("ds2", "HP:0002105", status="HISTORICAL", ta="RETROSPECTIVE_ONLY", source_type="DISCHARGE_SUMMARY", avail=2880)]
        kg, m, r, r2, fe = run(base + late)
        kg0, m0, r0, _, _ = run(base)
        self.assertEqual(fe, [])
        self.assertEqual(r, r0)                                              # 미래 문서가 판정을 바꾸지 않음
        self.assertEqual({e for e, _w, _o in kg.excluded}, {"ds", "ds2"})
        self.assertEqual(kg.confirmed, [])
        self.assertTrue(all(o.evidence_id for _e, _w, o in kg.excluded))    # 원본 객체 보존


class Case4(unittest.TestCase):
    """폐암·세부 조직형·병리·분자 검사·치료 — COPD 코드 수정 없이 확장(미검증 관계는 합성 표시)."""
    def test(self):
        evs = [X.ev("path", "MM:HISTOLOGY_RESULT_ADENOCARCINOMA", "TestResult", source_type="PATHOLOGY_REPORT"),
               X.ev("dx", "SNOMEDCT:254626006", "DiseaseSubtype", provenance={"diagnosis_status": "CONFIRMED"}, source_type="PATHOLOGY_REPORT"),
               X.ev("egfr", "LOINC:21665-5", "GeneticTest", source_type="MOLECULAR_REPORT"),
               X.ev("egfr_r", "MM:EGFR_RESULT_DETECTED", "TestResult", source_type="MOLECULAR_REPORT"),
               X.ev("rx", "RXNORM:1721560", "Medication", source_type="MEDICATION_ORDER")]
        kg, m, r, r2, fe = run(evs)
        self.assertEqual(fe, [])
        self.assertEqual(kg.confirmed[0][1], "MM:LUNG_ADENOCARCINOMA")
        ups = {anc for o, anc, _p in kg.hierarchy_derived if o == "obs:dx"}
        self.assertTrue({"MM:NSCLC", "MM:LUNG_MALIGNANT_NEOPLASM"} <= ups)
        self.assertIn("MM:EGFR_MUTATION_ANALYSIS", {o.concept_id for o in kg.observations.values()})   # 검사 개념(일반)
        self.assertNotEqual(kg.observations["obs:egfr"].concept_id, kg.observations["obs:egfr_r"].concept_id)  # 검사 ≠ 결과 인스턴스
        syn = [a for a in S().assertions.values() if a.module == "lung_cancer" and a.predicate == "TREATED_WITH"]
        self.assertTrue(syn and all(a.is_synthetic and a.permitted_use == "UNVALIDATED" for a in syn))
        self.assertEqual(r.decision, "NOT_APPLICABLE")                       # COPD 없음 → COPD 공존 감사 비적용(코드 수정 없음)
        self.assertEqual(AD.compare_kb(AD.ontology_to_kb(S()), KL.load_relations()), [])


class Case5(unittest.TestCase):
    """CKD·빈혈·혈액·철 검사·기존 만성질환 — 단위·결과 연결, 미측정 vs 정상, 기존 vs 추가 가설 분리."""
    def test(self):
        evs = [X.ev("ckd", "SNOMEDCT:709044004", "Disease", "PRESENT", -100000, source_type="PROBLEM_LIST"),
               X.ev("hb", "LOINC:718-7", "LaboratoryTest"), X.ev("fe", "LOINC:2276-4", "LaboratoryTest")]
        ms = [MeasurementInput("m-hb", "hb", "MM:HEMOGLOBIN", "RESULTED", 9.1, "MM:UNIT_G_DL", "LOINC:718-7", "MM:REFRANGE_HGB_SYNTH", "LOW",
                               "SYNTHETIC_ADULT"),
              MeasurementInput("m-fe", "fe", "MM:FERRITIN", "NOT_PERFORMED")]
        hyps = [HypothesisInput("h-ida", "MM:IRON_DEFICIENCY_ANEMIA", "AUDIT_CANDIDATE")]
        kg, m, r, r2, fe = run(evs, hyps, ms)
        self.assertEqual(fe, [])
        self.assertEqual(r.decision, "NOT_APPLICABLE")                       # COPD 엔진은 CKD 조합을 다루지 않음(명시)
        f = [x for x in kg.measurements if x.measurement_id == "m-fe"][0]
        self.assertEqual((f.status, f.interpretation), ("NOT_PERFORMED", None))   # 미측정 ≠ 정상
        hyp = [n for n in kg.nodes.values() if n.node_type == "ClinicalHypothesis"]
        self.assertEqual([(n.attr("concept"), n.attr("status")) for n in hyp], [("MM:IRON_DEFICIENCY_ANEMIA", "PROVISIONAL")])
        self.assertEqual(kg.observations["obs:ckd"].concept_id, "MM:CKD")    # 기존 만성질환(관측) vs 추가 가설(가설 노드) 분리
        need = {c for c, _s, _r in Q.q7_missing_information(S(), kg, "MM:IRON_DEFICIENCY_ANEMIA").items}
        self.assertEqual(need, set())                                          # ACTIVE 지식 없음 → 미확인 정보 목록 없음(합성은 기본 미사용)
        self.assertTrue([r for r in Q.q6_test_conditions(S(), "MM:FERRITIN").items if r[0] == "CONDITION"])


class Case6(unittest.TestCase):
    """같은 소견이 두 문서에 기록 → 각 원본 보존, 동일 사건 가정 금지, 중복 가능성 표시, 독립 근거 수 증가 금지."""
    def test(self):
        one = [COPD_HX, X.ev("he1", "HP:0002105", source="TRIAGE-9")]
        two = one + [X.ev("he2", "HP:0002105", source="MDNOTE-9", avail=-20)]
        kg1, m1, r1, _, _ = run(one, [HypothesisInput("h", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")])
        kg2, m2, r2, r2y, fe = run(two, [HypothesisInput("h", "MM:COPD_EXACERBATION", "EXPERIMENTAL_ASSIGNED")])
        self.assertEqual(fe, [])
        self.assertEqual(r2, r2y)
        self.assertEqual(len([o for o in kg2.observations if o.startswith("obs:he")]), 2)
        self.assertEqual(kg2.dup_groups[0][2], "POSSIBLE_DUPLICATE_DIFFERENT_SOURCES")
        self.assertEqual(len(r2.alt_groups), len(r1.alt_groups))             # 독립 구별 근거 묶음 수 동일
        self.assertEqual(r1.decision, r2.decision)
        self.assertTrue(m2.asof.items["CC_HEMOPTYSIS"].reasons[0].startswith("MERGED_POSSIBLE_DUPLICATES"))


if __name__ == "__main__":
    unittest.main()
