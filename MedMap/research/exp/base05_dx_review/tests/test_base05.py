"""BASE-05 시험(합성 입력만). 실행: cd exp/base05_dx_review && ~/ai_env/bin/python -I -W ignore -m unittest discover -s tests -p test_base05.py"""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b05paths  # noqa: E402,F401
import mut_b05  # noqa: E402
mut_b05.apply()                      # 변이 시험 때만(B05_MUTATION) 결함 주입 — 평소에는 아무것도 안 함
import yaml  # noqa: E402

import cases_b05 as C  # noqa: E402
import contract_b05 as CT  # noqa: E402
import runner_b05 as RN  # noqa: E402

EXP = yaml.safe_load((HERE / "tests" / "expected_b05.yaml").read_text(encoding="utf-8"))
_CACHE = {}


def rv(cid, T=None, kb="K_B05"):
    T = T or C.T0
    k = (cid, T, kb)
    if k not in _CACHE:
        _CACHE[k] = RN.run_case(C.CASES[cid], T, kb_key=kb)
    return _CACHE[k]


def blk(v, concept=None):
    bs = v["reviews"]
    return bs[0] if concept is None else next(b for b in bs if b["concept"] == concept)


def fired(r):
    return {f"{k[0]}:{k[1]}" for k, e in (r["_result"].rule_evals or {}).items() if e.firing == "FIRED"}


class TestCasesAgainstGuidelineExpectations(unittest.TestCase):
    def check_common(self, cid):
        e = EXP[cid]
        v, r = rv(cid)
        b = blk(v)
        if "existence" in e and isinstance(e["existence"], str):
            self.assertEqual(b["existence"]["status"], e["existence"], cid)
        for eid, cat in (e.get("categories") or {}).items():
            row = next(x for x in b["findings"] if x["event_id"] == eid)
            self.assertEqual(row["category"], cat, f"{cid} {eid} {row['relations']}")
        for cat in e.get("no_category", []):
            self.assertEqual(b["findings_by_category"][cat], [], f"{cid} {cat}")
        if "criteria_met" in e:
            self.assertEqual(sorted(b["criteria_met"]), sorted(e["criteria_met"]), cid)
        if "stage_at_least" in e:
            self.assertEqual(b["subtype_severity"]["severity"]["stage_at_least"], e["stage_at_least"], cid)
        if "contradicting" in e:
            self.assertEqual(len(b["contradicting"]), e["contradicting"], cid)
        if "candidates" in e and isinstance(e["candidates"], list):
            self.assertEqual([d["candidate"] for d in b["differential"]["candidates"]], e["candidates"], cid)
        for lit, st in (e.get("literal") or {}).items():
            self.assertEqual(r["extra_report"].literals[lit][0], st, f"{cid} {lit}")
        if "gfr_category" in e:
            self.assertEqual(b["subtype_severity"]["gfr_category"], e["gfr_category"], cid)
        self.assertEqual(v["self_support_violations"], [], cid)
        self.assertEqual(CT.validate(CT.to_contract(v)), [], cid)
        return v, r, b

    def test_C01_agree(self):
        self.check_common("C01")

    def test_C02_not_met_is_not_exclusion(self):
        v, r, b = self.check_common("C02")
        self.assertTrue(b["existence"]["not_met_is_not_exclusion"])
        self.assertNotIn("EXCLUDED", b["existence"]["status"])

    def test_C03_insufficient_is_not_refutation(self):
        v, r, b = self.check_common("C03")
        self.assertEqual(b["contradicting"], [])
        self.assertTrue(b["info_needs"]["criteria"])

    def test_C04_contradiction_of_claimed_stage_only(self):
        v, r, b = self.check_common("C04")
        self.assertEqual(b["contradicting"][0]["rule"], "RVK-D01")
        self.assertEqual(b["existence"]["status"], "CRITERIA_MET")               # AKI 존재는 모순 아님
        self.assertIn("A", next(x for x in b["findings"] if x["event_id"] == "c2:raw")["all_categories"])

    def test_C04_unknown_criterion_blocks_contradiction(self):
        case = dict(C.CASES["C04"])
        case["items"] = [x for x in case["items"] if x.get("rid") != "krt"]    # 신대체요법 미확인 → 모순 아님(약화·미확인)
        v, r = RN.run_case(case, C.T0)
        self.assertEqual(blk(v)["contradicting"], [])

    def test_C05_compatible_is_not_causal_and_unregistered_is_F(self):
        v, r, b = self.check_common("C05")
        for x in b["compatible"]:
            self.assertIn("확정하지 않음", " ".join(rr.get("limit", "") for rr in x["relations"]))

    def test_C06_ckd_with_rapid_rise(self):
        v, r, b = self.check_common("C06")
        self.assertTrue(b["subtype_severity"]["staging_withheld"])
        self.assertTrue(b["differential"]["candidates"][0]["coexistence_possible"])

    def test_C07_coexistence_not_mutually_exclusive(self):
        v, r = rv("C07")
        e = EXP["C07"]
        for c, st in e["existence"].items():
            b = blk(v, c)
            self.assertEqual(b["existence"]["status"], st)
            self.assertEqual(b["differential"]["candidates"], [])
            self.assertEqual([x["candidate"] for x in b["differential"]["coexistence_reviews"]], e["coexistence_reviews"][c])

    def test_C08_reported_vs_calculated_conflict(self):
        self.check_common("C08")

    def test_C09_units(self):
        v, r, b = self.check_common("C09")
        self.assertGreaterEqual(len(b["info_needs"]["interpretation"]), EXP["C09"]["interpretation_needs_min"])

    def test_C09B_lower_bound(self):
        self.check_common("C09B")

    def test_C10_duplicate_evidence_not_independent(self):
        v, r, b = self.check_common("C10")
        s = b["supporting"][0]
        self.assertEqual(s["n_independent_origins"], EXP["C10"]["independent_origins"])
        self.assertGreaterEqual(len(s["fired_rules"]), EXP["C10"]["fired_rules_min"])
        self.assertLess(s["n_independent_origins"], len(s["fired_rules"]) + len(s["derived_and_interpretation"]))

    def test_C11_correction_and_withdrawal(self):
        v0, _ = rv("C11", C.T0)
        self.assertEqual(blk(v0)["existence"]["status"], "CRITERIA_MET")
        v2, _ = rv("C11", C.T0 + timedelta(hours=2))
        self.assertEqual(v2["reviews"], [])

    def test_C12_patient_mix_blocked(self):
        v, r = rv("C12")
        self.assertEqual(v["status"], "BLOCKED_PATIENT_MIX")

    def test_C13_unregistered_disease_not_unexplained(self):
        v, r = rv("C13")
        b = blk(v)
        self.assertEqual(b["existence"]["status"], "NOT_EVALUABLE")
        self.assertTrue(set(x["category"] for x in b["findings"]) <= {"F", "G"})
        self.assertEqual(b["unexplained"], [])

    def test_C13B_unregistered_finding_is_F(self):
        self.check_common("C13B")

    def test_C14_C15_self_support_blocked_and_detected(self):
        for cid in ("C14", "C15"):
            e = EXP[cid]
            v5, r5 = rv(cid, kb="K_B05")
            self.assertEqual(len(v5["self_support_violations"]), e["K_B05"]["violations"], cid)
            f5 = fired(r5)
            for x in e["K_B05"]["not_fired"]:
                self.assertNotIn(x, f5, cid)
            self.assertTrue(any(x in f5 for x in e["K_B05"]["fired_any"]), cid)
            v4, r4 = rv(cid, kb="K_B04")
            self.assertGreaterEqual(len(v4["self_support_violations"]), e["K_B04"]["violations_min"], cid)

    def test_C16_no_rerequest_of_available_info(self):
        v, r, b = self.check_common("C16")
        self.assertEqual(b["subtype_severity"]["albuminuria_category"], ["A2"])
        txt = str({k: v2 for k, v2 in b["info_needs"].items() if k != "dropped_already_available"})
        self.assertNotIn("UACR 결과 없음", txt)
        self.assertNotIn("urine_albumin_creatinine_ratio", txt)


class TestInvariants(unittest.TestCase):
    def test_patient_data_identical_regardless_of_wd(self):
        case = C.CASES["C01"]
        _, _, ws = C.build(case)
        outs = []
        for label in ("급성 신손상", "만성 신장병", None):
            c = dict(case)
            c["wd"] = [C.wd("w1", label, 1)] if label else []
            v, r = RN.run_case(c, C.T0)
            outs.append((v["patient_record_fingerprint"], {k: x[:2] for k, x in r["extra_report"].literals.items()}))
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], outs[2])

    def test_every_finding_has_provenance_and_rule_or_reason(self):
        for cid in ("C01", "C04", "C05", "C09", "C13B"):
            v, r = rv(cid)
            for x in blk(v)["findings"]:
                self.assertTrue(x["event_id"] and x["relations"], cid)
                for rel in x["relations"]:
                    self.assertTrue(rel.get("why"), cid)

    def test_E_requires_registered_other_knowledge(self):
        """E(설명 어려움)는 다른 질환에 등록된 설명·단서 규칙이 있을 때만. 등록 없음 → F."""
        case = {"title": "AKI 가설 + 트로포닌 상승(PE 단서 규칙 PX04 등록)", "wd": [C.wd("w1", "급성 신손상", 1)],
                "items": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.5, h=4), C.lab("t1", "TNI", 80, "ng/L", h=4, ref=(0.0, 26.0), method="hs-cTnI")]}
        v, r = RN.run_case(case, C.T0)
        b = blk(v)
        row = next(x for x in b["findings"] if x["event_id"] == "t1:raw")
        self.assertEqual(row["category"], "E", row["relations"])
        rel = next(x for x in row["relations"] if x["cat"] == "E")
        self.assertIn("MM:PE", rel["other_registered"])
        self.assertIn("pe:PX04", rel["rule"])
        self.assertIn("다른 질환이 설명한다는 뜻 아님", rel["limit"])

    def test_differential_not_forced(self):
        v, r = rv("C01")
        self.assertEqual(blk(v)["differential"]["candidates"], [])

    def test_safety_separate_and_no_auto_treatment(self):
        v, r = rv("C06")
        self.assertTrue(v["safety"]["separate_from_diagnosis"])
        self.assertIn("자동 결정하지 않음", v["safety"]["policy"])

    def test_dependents_of_corrected_lab(self):
        import evidence_deps_b05 as ED
        v, r = rv("C11", C.T0)
        d = v["_deps"].dependents("c2:raw")
        self.assertIn("aki_b03:A01", d["rules"])
        self.assertIn("state:MM:AKI_CRITERIA_MET", d["conclusions"])

    def test_product_slot_mapping_concept_mismatch(self):
        v, r = rv("C01")
        c = CT.to_contract(v)
        ext = CT.to_doctor_view_extensions(c, product_concepts={"DDX:PNEUMONIA"})
        self.assertTrue(all(x["status"] == "NOT_AVAILABLE" for x in ext.values()))
        ext2 = CT.to_doctor_view_extensions(c)
        self.assertEqual(ext2["diagnosis_coverage"]["status"], "AVAILABLE_RESEARCH")
        sys.path.insert(0, str(HERE.parents[2]))
        try:
            from medmap import doctor_view as DV
            for s in ("diagnosis_coverage", "unexplained_findings", "alternatives", "timeline", "turning_points"):
                self.assertIn(s, DV.EXTENSION_REASONS)
        except ImportError:
            self.skipTest("제품 모듈 import 불가")


class TestTimeline(unittest.TestCase):
    def test_timeline_steps(self):
        import timeline_b05 as TL
        res = TL.run_timeline()
        exp = EXP["TIMELINE"]["steps"]
        self.assertEqual(len(res), len(exp))
        for s, e in zip(res, exp):
            self.assertTrue(s["no_future_leakage"], s["step"])
            act = s["summary"]["active"]
            if "active" in e:
                self.assertEqual(len(act), e["active"], s["step"])
                continue
            a = act[0]
            self.assertEqual(a["existence"], e["existence"], s["step"])
            if "aki_stage" in e:
                self.assertEqual(a["aki_stage"], e["aki_stage"], s["step"])
            if "differential" in e:
                self.assertEqual(a["differential"], e["differential"], s["step"])
            if "concept" in e:
                self.assertEqual(a["concept"], e["concept"], s["step"])
        t5 = res[4]["diff_vs_previous"]
        self.assertTrue(any(n["kind"] == "CORRECTION" and n["linked_to_changed_finding"] for n in t5["new_inputs_in_window"]))


class TestResidualDefectFixes(unittest.TestCase):
    def test_D6_exact_event_id(self):
        import engine_b04 as E4
        self.assertEqual(E4._exact_ancestors(["KK_c2:raw"], {}), {"KK_c2:raw"})
        self.assertNotIn("K_c2:raw", E4._exact_ancestors(["KK_c2:raw:egfr"], {"KK_c2:raw:egfr": ["KK_c2:raw"]}))

    def test_D6_exact_event_id_in_engine_output(self):
        case = {"title": "ID 부분 문자열", "wd": [C.wd("w1", "급성 신손상", 1)],
                "items": [C.scr("K_c2", 1.0, d=200), C.scr("KK_c1", 1.0, h=30), C.scr("KK_c2", 1.5, h=4)]}
        v, r = RN.run_case(case, C.T0)
        lay = r["assessment"]["b04"]["evidence_layers"]
        self.assertNotIn("aki_scr_rise_ge_0_3_48h", lay["K_c2:raw"]["interp_literals"])     # 200일 전 값은 48시간 기준의 근거가 아님
        self.assertIn("aki_scr_rise_ge_0_3_48h", lay["KK_c2:raw"]["interp_literals"])

    def test_D7_guard_transitive_and_sev_risk(self):
        cx = RN.cx_for(C.CASES["C15"])
        g = cx.hyp_guard_b05
        self.assertIn("state:TY", g["tainted_literals"])
        rules = {(x["module"], x["rule"]) for x in g["rules_changed"]}
        for k in (("copd", "CX06"), ("copd", "CX08"), ("test_indirect", "T3"), ("test_indirect", "T4")):
            self.assertIn(k, rules)
        self.assertNotIn(("test_indirect", "T5"), rules)                       # 검토 권고(do:)는 유지

    def test_D8_bound_text_preserved(self):
        v, r = rv("C09B")
        n = [x for x in r["assessment"]["b04"]["lab_normalization"] if x["event_id"] == "e1:raw"][0]
        self.assertEqual(n["status"], "ABOVE_DETECTION")

    def test_catalog_notation(self):
        import labresult_b04 as LR
        import engine_b05 as E5
        E5.use_catalog_b05()
        def n(itemid, v, u=None):
            return LR.normalize({"event_id": "x", "patient_key": "p", "itemid": itemid, "value": v, "unit": u, "specimen": None})
        self.assertEqual(n("51466", "LGE").value_qual, "LARGE")
        self.assertEqual(n("51466", "MO").status, "UNINTERPRETABLE")
        self.assertEqual(n("51492", ">300", "mg/dL").value_qual, "POS_3_OR_HIGHER")
        self.assertEqual(n("51492", "15", "mg/dL").status, "UNINTERPRETABLE")
        self.assertEqual(n("51492", "NEG", "mg/dL").value_qual, "NEG")
        self.assertEqual(n("51492", "TR", "mg/dL").value_qual, "TRACE")
        self.assertEqual(n("51099", 0.5, "Ratio").status, "UNIT_INCOMPATIBLE")
        self.assertEqual(n("51099", 0.5, "mg/mg").value_std, 500.0)
        r = LR.normalize({"event_id": "x", "patient_key": "p", "itemid": "50920", "value": ">60", "unit": None, "method": "MDRD"})
        self.assertEqual(r.status, "UNIT_UNKNOWN")
        r = LR.normalize({"event_id": "x", "patient_key": "p", "itemid": "50920", "value": ">60", "unit": "mL/min/1.73m2", "method": "MDRD"})
        self.assertEqual(r.status, "ABOVE_DETECTION")

    def test_missing_unit_policy_switch(self):
        import engine_b05 as E5
        case = C.CASES["C09"]
        cx_on = E5.context(missing_unit_policy=True)
        evs, labs, ws = C.build(case)
        r = E5.run(cx_on, patient_key="P1", T=C.T0, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=C.DEMO, encounter_key="E1")
        n = [x for x in r["assessment"]["b04"]["lab_normalization"] if x["event_id"] == "e1:raw"][0]
        self.assertEqual(n["status"], "RESULTED")
        RN._CX.clear()


class TestAvailV3(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(HERE / "avail"))
        import avail_core_b05 as AV
        self.AV = AV
        self.arr = datetime(2150, 1, 1, 10, tzinfo=timezone.utc)

    def v(self, concept, h, val=1.0, status="RESULTED", s_h=None, D=True, unit="mg/dL"):
        t = self.arr + timedelta(hours=h)
        return {"concept": concept, "t": t, "s": t + timedelta(hours=1 if s_h is None else s_h), "status": status, "B": status != "NO_VALUE", "C": True, "D": D,
                "value_std": val, "unit_std": unit}

    def demo(self):
        return {"age": 60, "sex": "M", "capped": False}

    def test_D1_later_index_scr(self):
        # 입원 중 +60h 1.0 → +70h 1.5: 첫 지표(+1h)와는 48h 를 넘어 v2 RETRO 는 48h 비교 불가로 셈
        labs = [self.v("CREATININE", 1, 1.0), self.v("CREATININE", 60, 1.0), self.v("CREATININE", 70, 1.5)]
        out = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=100), labs, self.demo(), [])
        self.assertFalse(out["v2_same_rows"]["RETRO"]["AKI_DETAIL"]["48H_CRITERION"])   # v2 결함 재현
        self.assertTrue(out["RETRO"]["AKI_DETAIL"]["48H_CRITERION"])
        self.assertFalse(out["ED24"]["AKI_DETAIL"]["48H_CRITERION"])                   # ED24 틀(+24h)에는 +60·+70h 가 없음

    def test_D2_g_not_evaluable_during_rapid_change(self):
        labs = [self.v("CREATININE", -24 * 200, 1.0), self.v("CREATININE", -24 * 100, 1.0), self.v("CREATININE", -10, 1.0), self.v("CREATININE", 5, 2.0)]
        out = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=30), labs, self.demo(), [])
        self.assertTrue(out["v2_same_rows"]["ED24"]["CKD_DETAIL"]["G_CATEGORY"])     # v2 결함 재현
        self.assertFalse(out["ED24"]["CKD_DETAIL"]["G_CATEGORY"])
        stable = [self.v("CREATININE", -24 * 200, 1.0), self.v("CREATININE", -24 * 100, 1.0), self.v("CREATININE", 5, 1.05)]
        out2 = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=30), stable, self.demo(), [])
        self.assertTrue(out2["ED24"]["CKD_DETAIL"]["G_CATEGORY"])

    def test_D3_frame_vs_all_records(self):
        labs = [self.v("UACR", 24 * 5, 30.0, unit="mg/g")]                         # 퇴실 이후 기록만
        out = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=30), labs, self.demo(), [])
        self.assertTrue(out["v2_same_rows"]["ED24"]["UACR"]["A"])
        self.assertFalse(out["ED24"]["UACR"]["A"])
        self.assertTrue(out["ED24"]["UACR"]["ALLREC_A"])
        self.assertTrue(out["RETRO"]["UACR"]["POST_FRAME_RECORDS_EXCLUDED"])

    def test_D4_electrolytes_any_vs_all(self):
        labs = [self.v("SODIUM", 2, 140.0, unit="mmol/L")]
        out = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=30), labs, self.demo(), [])
        self.assertTrue(out["ED24"]["ELECTROLYTES"]["F_ANY"])
        self.assertFalse(out["ED24"]["ELECTROLYTES"]["F_ALL4"])

    def test_D5_egfr_record_vs_interpretable(self):
        labs = [self.v("EGFR", 2, None, status="UNIT_UNKNOWN", unit=None), self.v("EGFR", 3, None, status="ABOVE_DETECTION", unit="mL/min/{1.73_m2}")]
        out = self.AV.subject_stages_v3(self.arr, self.arr + timedelta(hours=30), labs, self.demo(), [])
        d = out["ED24"]["EGFR_REPORTED_DETAIL"]
        self.assertTrue(d["RECORD_IN_FRAME"])
        self.assertFalse(d["NUMERIC_INTERPRETABLE"])
        self.assertTrue(d["LOWER_BOUND_ONLY"])
        self.assertTrue(d["UNIT_MISSING"])


if __name__ == "__main__":
    unittest.main()
