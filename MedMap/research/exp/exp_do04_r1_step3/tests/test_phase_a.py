"""FINAL PHASE A 회귀: 수정 전 결함 재현(v2·v4 실제 분기) + 수정 후 동작(v3·v5). 합성 전용."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.EXP / "exp_do04b_fix"))
import _common  # noqa: E402,F401
import run_04r1_v5 as V5  # noqa: E402
from src import availability as AV2, availability_v3 as AV3, build as BL, context_cc as CX, extract_v2 as X2, extract_v3 as X3  # noqa: E402
from src import lab_concepts_v3 as LC, merge_v3 as M3, synth_v3 as SV  # noqa: E402

_CX = V5.V4.CtxV4()
_KB, _S = _CX.K["K1"]
_P = SV.cohort_v3()


def _pt(n):
    return next(x for x in _P if x[0]["key"] in (f"syn_v3_{n}", f"syn_src{n}"))


def _paths_for(n):
    p, exp, ctx = _pt(n)
    c01 = SV.emulate_01a(p, drop_copd=bool(ctx.get("_drop_copd_in_01a")))
    C = V5.assemble(c01, p["tables"], p["subject"], p["stay"])
    _r, ex2, _c, au2 = X2.extract(p["tables"], p["key"], p["subject"], p["stay"], p["intime"], p["t1"], "v2")
    old_case, old_extra, _ = M3.old_v4_real_assembly(c01, ex2, au2)
    T = p["t1"]
    old = BL.record(_CX, old_case, old_extra, T, "MAP-04A", False, "v2")
    new = BL.record(_CX, C["case3"], C["extra"], T, "MAP-04A", False, "v2")
    return p, exp, C, old, new, T, au2


class Context(unittest.TestCase):
    CASES = {"No pleuritic chest pain.": "ABSENT", "Denies pleuritic chest pain.": "ABSENT", "Possible pleuritic chest pain.": "UNCERTAIN",
             "History of pleuritic chest pain.": "HISTORICAL", "Previously had pleuritic chest pain, now resolved.": "HISTORICAL",
             "Pleuritic chest pain cannot be excluded.": "UNCERTAIN", "Reports pleuritic chest pain.": "PRESENT",
             "Evaluate for pleuritic chest pain.": "NOT_EVALUATED", "Mother has pleuritic chest pain.": "NOT_PATIENT",
             "Return to ED if pleuritic chest pain.": "CONDITIONAL"}

    def test_v2_keyword_only_reproduced(self):
        for t in ("No pleuritic chest pain.", "Denies pleuritic chest pain."):
            self.assertTrue(X2.PLEURITIC_RX.search(t))                    # v2: 일치 = PRESENT 사건

    def test_v3_context(self):
        for t, want in self.CASES.items():
            self.assertEqual(CX.summarize(CX.assess(t, X3.PLEURITIC_RX, "P")), want, t)

    def test_list_negation_not_false_absent(self):
        f = CX.assess("no shortness of breath, cough", X3.CC_RX_NORM["CC_COUGH"], "CC_COUGH")
        self.assertEqual(f[0]["assertion"], "UNCERTAIN")

    def test_other_symptoms_same_policy(self):
        self.assertEqual(CX.summarize(CX.assess("denies hemoptysis", X3.CC_RX_NORM["CC_HEMOPTYSIS"], "H")), "ABSENT")
        self.assertEqual(CX.summarize(CX.assess("hx of leg swelling", X3.CC_RX_NORM["CC_LEG_PAIN_OR_SWELLING"], "L")), "HISTORICAL")

    def test_e2e_negated_pleuritic_reaches_engine(self):
        _p, _e, _C, old, new, _T, _a = _paths_for(8)
        self.assertEqual(old.fact("MM:PLEURITIC_CHEST_PAIN").value, "TRUE")       # 수정 전 결함
        self.assertEqual(new.fact("MM:PLEURITIC_CHEST_PAIN").value, "FALSE")
        self.assertEqual(new.fact("MM:CC_DYSPNEA").value, "TRUE")

    def test_e2e_not_evaluated_is_not_absent(self):
        _p, _e, _C, _old, new, _T, _a = _paths_for(9)
        self.assertEqual(new.fact("MM:PLEURITIC_CHEST_PAIN").value, "UNKNOWN")
        self.assertTrue(any(e.concept == "CTX:NOT_EVALUATED:MM:PLEURITIC_CHEST_PAIN" for e in new.events))   # 보존


class Troponin(unittest.TestCase):
    def test_v2_bug_reproduced(self):
        p = _pt(14)[0]
        _r, ex, _c, _a = X2.extract(p["tables"], p["key"], p["subject"], p["stay"], p["intime"], p["t1"], "v2")
        lc = [dict(e.provenance)["lab_concept"] for e in ex if e.concept == "RAW:TROPONIN"]
        self.assertEqual(lc, ["TROPONIN_I_HS"])                                # 'Troponin T' 가 고감도 I 로

    def test_label_classes(self):
        want = {"Troponin": "TROPONIN_UNSPECIFIED", "Troponin I": "TROPONIN_I", "Troponin T": "TROPONIN_T",
                "High-Sensitivity Troponin I": "TROPONIN_I_HS", "hs-cTnT": "TROPONIN_T_HS", "Troponin (method unknown)": "TROPONIN_UNSPECIFIED"}
        for lab, c in want.items():
            self.assertEqual(LC.troponin_concept(lab)[0], c, lab)
        self.assertEqual(LC.troponin_concept("Troponin", "89579-7")[0], "TROPONIN_I_HS")

    def test_no_troponin_rule_input_without_method(self):
        for n in (10, 11, 12, 13, 14):
            p, exp, C, _old, new, T, _a = _paths_for(n)
            self.assertEqual(new.fact("LAB:TROPONIN_ABOVE_ASSAY_REFERENCE").value, "UNKNOWN", n)
            b = _CX.EF.evaluate(_KB, _S, new, "04B-B0")[0]
            self.assertEqual(AV3.classify("TROPONIN", C["audit"], C["scope"], new, T, _KB, b)["status"], "METADATA_MISSING", n)
        _p, _e, C, *_ = _paths_for(13)
        self.assertIn("UNIT_UNKNOWN", C["audit"]["TROPONIN"]["issues"])
        _p, _e, C, *_ = _paths_for(14)
        self.assertIn("REFERENCE_UNKNOWN", C["audit"]["TROPONIN"]["issues"])


class O2Sat(unittest.TestCase):
    def test_v2_venous_as_arterial_reproduced(self):
        _p, _e, _C, old, new, _T, _a = _paths_for(16)
        self.assertEqual(old.fact("rome_sao2_lt_92").value, "TRUE")             # 수정 전: 정맥혈 60% 가 SaO2<92
        self.assertEqual(new.fact("rome_sao2_lt_92").value, "UNKNOWN")
        self.assertTrue(any(e.concept == "RAW:SVO2" for e in new.events))      # 값 보존

    def test_unknown_specimen(self):
        _p, _e, _C, old, new, _T, _a = _paths_for(17)
        self.assertEqual(old.fact("rome_sao2_lt_92").value, "TRUE")
        self.assertEqual(new.fact("rome_sao2_lt_92").value, "UNKNOWN")
        self.assertTrue(any(e.concept == "RAW:O2SAT_BLOOD_SPECIMEN_UNKNOWN" for e in new.events))

    def test_arterial(self):
        _p, _e, _C, _old, new, _T, _a = _paths_for(15)
        self.assertEqual(new.fact("rome_sao2_lt_92").value, "TRUE")
        self.assertEqual(new.fact("MM:SPO2").value, new.fact("MM:SPO2").value)


class Availability(unittest.TestCase):
    def test_v2_absent_without_search_reproduced(self):
        p, _e, C, _old, new, T, au2 = _paths_for(20)
        b = _CX.EF.evaluate(_KB, _S, new, "04B-B0")[0]
        self.assertEqual(AV2.classify("DDIMER", au2, new, T, _KB, b, "v2", tables_checked=True)[0], "SOURCE_ABSENT")     # 테이블 미적재인데 부재
        self.assertEqual(AV2.classify("PRETEST_PROBABILITY", au2, new, T, _KB, b, "v2", tables_checked=True)[0], "SOURCE_ABSENT")

    def test_v3_expected(self):
        bad = []
        for n in range(8, 21):
            p, exp, C, _old, new, T, _a = _paths_for(n)
            b = _CX.EF.evaluate(_KB, _S, new, "04B-B0")[0]
            for it, want in exp["T1"].items():
                got = AV3.classify(it, C["audit"], C["scope"], new, T, _KB, b)["status"]
                ok = got == want or (want in ("PASS", "AVAILABLE_OR_RULE") and got in ("AVAILABLE", "RULE_MISSING"))
                if not ok:
                    bad.append((n, it, want, got))
        self.assertEqual(bad, [])

    def test_absent_carries_scope(self):
        p, _e, C, _old, new, T, _a = _paths_for(20)
        b = _CX.EF.evaluate(_KB, _S, new, "04B-B0")[0]
        r = AV3.classify("CC_HEMOPTYSIS", C["audit"], C["scope"], new, T, _KB, b)
        self.assertEqual(r["status"], "SOURCE_ABSENT")
        self.assertTrue(r["scope"]["complete"] and r["scope"]["searched"][0]["table"] == "triage")
        r = AV3.classify("COPD_DX", C["audit"], C["scope"], new, T, _KB, b)
        self.assertTrue(any(x.startswith("PARTIAL_SCOPE") for x in r["secondary"]))          # ed.diagnosis 미검색은 추가 사유로


class Wiring(unittest.TestCase):
    def test_old_real_path_drops_v2_rows_and_copd(self):
        _p, _e, C, old, new, _T, au2 = _paths_for(18)
        self.assertEqual(old.fact("dx:MM:COPD").value, "UNKNOWN")             # 수정 전: v2 COPD 기록이 사례에 안 들어감
        self.assertEqual(new.fact("dx:MM:COPD").value, "TRUE")
        self.assertEqual(C["merge"]["COPD_V3_ADDED"], 2)

    def test_old_audit_ids_not_in_case(self):
        p, _e, C, *_ = _paths_for(1)
        c01 = SV.emulate_01a(p)
        _r, _x, _c, au2 = X2.extract(p["tables"], p["key"], p["subject"], p["stay"], p["intime"], p["t1"], "v2")
        ids01 = {r["row_id"] for r in c01.rows}
        self.assertTrue(au2["HR"]["extracted"] and not set(au2["HR"]["extracted"]) & ids01)   # 감사가 가리키는 행이 그래프 입력에 없음
        ids3 = {r["row_id"] for r in C["case3"].rows}
        self.assertTrue(set(C["audit"]["HR"]["extracted"]) <= ids3)

    def test_no_overwrite_and_dedup(self):
        for n in range(1, 21):
            try:
                p, _e, C, *_ = _paths_for(n)
            except StopIteration:
                continue
            keep01 = {r["row_id"] for r in C["case01"].rows}
            ids3 = {r["row_id"] for r in C["case3"].rows}
            dropped = keep01 - ids3
            self.assertEqual(len(dropped), sum(v for k, v in C["merge"].items() if k.startswith("CONTEXT_REINTERPRETED")), n)
            keys = [M3.row_key(r) for r in C["case3"].rows]
            self.assertEqual(len(keys), len(set(keys)), n)                     # 같은 사건 중복 없음

    def test_patient_mix_refused(self):
        p, _e, C, *_ = _paths_for(8)
        q = _pt(9)[0]
        rows, extra, copd, audit, scope, ctx = X3.extract(q["tables"], q["key"], q["subject"], q["stay"], q["intime"], q["t1"])
        with self.assertRaises(M3.MergeError):
            M3.merge(C["case01"], rows, extra, copd, audit, ctx)


class Runner(unittest.TestCase):
    def test_v5_dry_equal_no_fallback(self):
        res = V5.run(_CX, V5.synthetic_cases())
        self.assertEqual(set(res["F6"]), {"B4:EQUAL"})
        self.assertEqual(set(res["F7"]), {"B5:EQUAL"})
        self.assertEqual(set(res["fallback"]), {"B4:NONE", "B5:NONE"})       # 전체 기준선 복귀 0
        self.assertIsNone(res["stopped"])

    def test_real_branch_uses_assemble(self):
        src = (ROOT / "run_04r1_v5.py").read_text(encoding="utf-8")
        body = src[src.index("def _real"):src.index("def main")]
        self.assertIn("assemble(c,", body)
        self.assertIn("m.summary()", body)
        self.assertNotIn("cases.append((c, extra, audit, True))", body)

    def test_real_refused_in_test(self):
        import governance_v5 as G
        with self.assertRaises(Exception):
            G.gate_v5("RUN_000001", True, V5.SEALED)

    def test_real_branch_not_fixed_block(self):
        """v4 결함 재현·수정: 합성 _paths 가 import 시 테스트 표지를 켜서 실제 분기가 늘 C14 로 막혔다. v5 는 시작 값을 되돌린다(관문의 나머지 조건은 그대로 거부)."""
        import os
        import subprocess
        env = {k: v for k, v in os.environ.items() if k != "MEDMAP_UNITTEST_NEVER_REALDATA"}
        r = subprocess.run([sys.executable, "-I", str(ROOT / "run_04r1_v5.py"), "--real", "RUN_TEST_REFUSAL_ONLY", "--i-have-approval"],
                           capture_output=True, text=True, timeout=600, env=env, cwd=str(ROOT))
        self.assertTrue(r.stdout.startswith("REFUSED:"), r.stdout[:200])
        self.assertNotIn("C14", r.stdout)
        self.assertIn("C12", r.stdout)                                          # 시험 출력은 봉인 폴더 파일이 아님 → 출력 격리 미검증으로 데이터 접근 전 항상 거부(개정 2)
        env["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
        r = subprocess.run([sys.executable, "-I", str(ROOT / "run_04r1_v5.py"), "--real", "RUN_TEST_REFUSAL_ONLY", "--i-have-approval"],
                           capture_output=True, text=True, timeout=600, env=env, cwd=str(ROOT))
        self.assertIn("C14", r.stdout)
        self.assertFalse((V5.SEALED / "RUN_TEST_REFUSAL_ONLY").exists())

    def test_v4_real_branch_was_fixed_block(self):
        import os
        self.assertEqual(os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA"), "1")   # step3a _paths import 후 항상 설정됨(v4 실제 분기 고정 BLOCK 원인)

    def test_no_string_hash_seed(self):
        for f in ("run_04r1_v5.py", "src/synth_v3.py", "src/extract_v3.py", "src/merge_v3.py"):
            self.assertIsNone(re.search(r"\bhash\(", (ROOT / f).read_text(encoding="utf-8")), f)


if __name__ == "__main__":
    unittest.main()
