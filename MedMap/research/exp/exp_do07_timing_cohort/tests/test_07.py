"""EXP-DO-07 최소 안전 시험(무데이터)."""
import ast
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import audit_07a as A  # noqa: E402
import governance_07 as G7  # noqa: E402


class T(unittest.TestCase):
    def test_gate_refused_in_test(self):
        with self.assertRaises(G7.G.Refused):
            G7.G.gate_v5("RUN_SYNTH_07", True, A.SEALED, approval=G7.G.APPROVAL, isolated_output=True)

    def test_gate_paths(self):
        self.assertEqual(G7.G.EXPERIMENT, "EXP-DO-07")
        self.assertTrue(str(G7.G.APPROVAL).endswith("USER_APPROVAL_EXP-DO-07.json"))
        src = (ROOT / "audit_07a.py").read_text(encoding="utf-8")
        self.assertIn("approval=G7.G.APPROVAL", src)

    def test_no_test_split_counting(self):
        src = (ROOT / "audit_07a.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run")
        body = ast.get_source_segment(src, fn)
        i = body.index("if not P01.is_dev(row[i_sid]):")
        self.assertTrue(body[i:i + 80].split("\n")[1].strip() == "continue")    # TEST 행: 세지 않고 즉시 버림

    def test_chronic_preds(self):
        class P:
            is_copd = staticmethod(lambda c, v: False)
        hf = A.chronic_pred("HF", P)
        self.assertTrue(hf("I509", "10") and hf("42830", "9") and not hf("I21", "10"))
        self.assertTrue(A.chronic_pred("ASTHMA", P)("J4520", "10") and A.chronic_pred("CKD", P)("5853", "9"))

    def test_public_value_filter(self):
        res = {"reports": {"a": 3}, "visits": {"visits:COPD:PE_POS": 12, "visits:COPD:PE_NEG": 5}, "patients": {}, "orders": {},
               "poe_detail_fields": {"Study": 50}, "poe_detail_values": {"Study=CTA CHEST": 40, "Indication=free text": 40, "Study=RARE": 3},
               "n_chosen_visits_any_group": 1}
        p = A.public(res)
        self.assertEqual(p["reports"]["a"], "<10")
        self.assertIn("MASKED_GROUP", p["visits"]["visits:COPD"])
        self.assertEqual(set(p["poe_detail_values"]), {"Study=CTA CHEST"})

    def test_isolated_import(self):
        r = subprocess.run([sys.executable, "-I", "-c", f"import runpy; g=runpy.run_path({str(ROOT / 'audit_07a.py')!r}, run_name='x'); import governance_07"],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])


class Lib07(unittest.TestCase):
    def test_egfr_formula(self):
        import lib_07 as L
        v, why = L.egfr_ckd_epi_2021(0.8, "mg/dL", 50, "F")       # 손계산(계수 = NKF 2021 페이지): ≈ 89.7
        self.assertAlmostEqual(v, 89.7, delta=0.3)
        v, _ = L.egfr_ckd_epi_2021(1.0, "mg/dL", 60, "M")         # 손계산 ≈ 86.2
        self.assertAlmostEqual(v, 86.2, delta=0.3)
        v, _ = L.egfr_ckd_epi_2021(0.5, "mg/dL", 40, "F")         # Scr/κ < 1 → α 지수 경로
        self.assertGreater(v, 100)
        for args, why in (((1.0, "umol/L", 60, "M"), "UNIT_NOT_MGDL"), ((1.0, "mg/dL", None, "M"), "AGE_UNKNOWN"), ((1.0, "mg/dL", 17, "M"), "NOT_ADULT"),
                          ((1.0, "mg/dL", 60, "U"), "SEX_UNKNOWN")):
            self.assertIsNone(L.egfr_ckd_epi_2021(*args)[0])
            self.assertTrue(L.egfr_ckd_epi_2021(*args)[1].startswith(why))
        self.assertEqual(L.egfr_ckd_epi_2021(1.0, "mg/dL", 91, "M", age_capped=True)[1], "AGE_DEIDENTIFIED_CAP")

    def test_geneva_hr_exclusive(self):
        import lib_07 as L
        st = {k: "UNKNOWN" for k in L.GENEVA} | {"SURGERY_IMMOB": "UNKNOWN", "DVT_SIGNS": "UNKNOWN"}
        (lo, hi), _ = L.geneva_range(st, None)
        self.assertEqual((lo, hi), (0, 22))                         # 수정 전 코드: 심박수 3+5 중복 → 25
        (lo, hi), _ = L.geneva_range(st, 100)
        self.assertEqual(lo, 5)
        allabs = {k: "ABSENT" for k in st}
        self.assertEqual(L.geneva_range(allabs, 60)[1], "LOW")
        self.assertEqual(L.wells_range({k: "ABSENT" for k in L.WELLS}, 80)[1], "UNLIKELY")


class Run07(unittest.TestCase):
    def test_public_masks(self):
        import public_07 as P
        res = {"n_cases": 178, "R2_status": {"T0:pe:UNKNOWN": 170, "T0:pe:SUPPORTED": 8, "T1:copd:SUPPORTED": 178},
               "R3_status": {"T1:copd:SUPPORTED": 178}, "R2_avail": {"T_ED:EGFR:SOURCE_ABSENT": 100, "T1:EGFR:SOURCE_ABSENT": 95},
               "R3_avail": {"T_ED:EGFR:SOURCE_ABSENT": 100, "T1:EGFR:SOURCE_ABSENT": 95}}
        g = P.mask(res)["groups"]
        self.assertIn("MASKED_GROUP", g["R2_status|T0|pe"])
        self.assertIn("MASKED_GROUP", g["R2_avail|T1|EGFR"])            # 시점 간 차이 5
        self.assertNotIn("MASKED_GROUP", g["R3_status|T1|copd"])

    def test_load_meta_naive_times(self):
        import run_07 as R
        from datetime import datetime, timezone
        from types import SimpleNamespace
        rows = {"patients": [{"subject_id": "S1", "gender": "F", "anchor_age": "70", "anchor_year": "2100"}],
                "poe": [{"subject_id": "S1", "ordertime": "2100-03-01 09:00:00", "order_type": "Radiology", "order_subtype": "CT Scan", "transaction_type": "New"}]}
        P01 = SimpleNamespace(H=Path("/nonexistent"), _gz=lambda path, cols: rows["patients" if "patients" in str(path) else "poe"],
                              ts=lambda s: datetime.fromisoformat(s))          # 01A 와 같이 시간대 없는 시각
        c = SimpleNamespace(case_key="k1", intime=datetime(2100, 3, 1, 8, tzinfo=timezone.utc), t1=datetime(2100, 3, 1, 12, tzinfo=timezone.utc))
        m = R.load_meta([c], {"k1": ("S1", "ST1", None)}, P01)["k1"]          # 수정 전: TypeError(naive 대 aware 비교)
        self.assertEqual(m["first_ct"], datetime(2100, 3, 1, 9, tzinfo=timezone.utc))
        self.assertEqual((m["age"], m["sex"], m["capped"]), (70, "F", False))

    def test_unstructured_egfr_not_pending(self):
        import run_07 as R
        from src import synth_v3 as SV
        cx = R.R6.CtxV6()
        p = SV.patient(91, "SOB", labs=[SV.lab("S91", "5", 30, 1.6, "mg/dL", hi="1.1"), SV.lab("S91", "6", 30, None, "")])
        c01 = SV.emulate_01a(p)
        C = R.V5.assemble(c01, p["tables"], p["subject"], p["stay"])
        eg, _ = R.egfr_events(C["extra"], 70, False, "F")
        for unstruct, want in ((False, "UNCERTAIN"), (True, "PRESENT")):          # 변경 1 재현·수정
            ex = tuple(C["extra"]) + tuple(eg)
            if unstruct:
                ex = tuple(R.reconcept_unstructured(e) for e in ex)
            rv = R.R6.interp(cx, R.R6.pre_record(cx, C["case3"], ex, c01.t1, "MAP-04A", False, R.R6.UNIT_ALIAS))
            st = {e.status for e in rv.events if e.concept == "egfr_lt_45"}
            self.assertIn(want, st)
            if unstruct:
                self.assertTrue(any(e.concept == "RAW:EGFR_RECORDED_NO_STRUCTURED_VALUE" for e in rv.events))   # 보존

    def test_smoke_synthetic(self):
        import run_07 as R                    # 시험 프로세스는 MEDMAP_UNITTEST_NEVER_REALDATA=1 + unittest 적재로 실데이터 관문이 항상 거부
        cx = R.R6.CtxV6()
        cases = R.V5.synthetic_cases()[:3]
        meta = {c["case01"].case_key: {"age": 70, "capped": False, "sex": "F", "first_ct": c["case01"].intime + R.timedelta(minutes=90),
                                       "age_gt_65": "PRESENT"} for c in cases}
        res = R.run(cases, cx, meta)
        self.assertTrue(res["egfr_compute_reason"])
        self.assertIn("T_PRECT:BEFORE_FIRST_CT_ORDER", res["pretest"])
        self.assertTrue(any(k.startswith("T_PRECT:") for k in res["R3_status"]))


if __name__ == "__main__":
    unittest.main()
