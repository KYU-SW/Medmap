"""EXP-DO-06 최소 안전 시험(합성·무데이터)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import audit_06 as A  # noqa: E402
import governance_06 as G6  # noqa: E402


class T(unittest.TestCase):
    def test_gate_refused_in_test(self):
        with self.assertRaises(G6.G.Refused):
            G6.G.gate_v5("RUN_SYNTH_06", True, A.SEALED, isolated_output=True)

    def test_gate_reads_06_approval_path(self):
        import inspect
        src = inspect.getsource(A.main) + open(ROOT / "governance_06.py", encoding="utf-8").read()
        self.assertGreaterEqual(src.count("approval=G"), 2)               # v5 기본 인자(EXP-DO-04-R1 승인 파일)로 새지 않게

    def test_isolated_mode_imports(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", "-c", f"import runpy,sys; sys.argv=['audit_06.py','--help']; runpy.run_path({str(ROOT / 'audit_06.py')!r}, run_name='x')"],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        r = subprocess.run([sys.executable, "-I", "-c", f"import runpy; g=runpy.run_path({str(ROOT / 'audit_06.py')!r}, run_name='x'); import governance_06"],
                           capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])            # 첫 실행 실패(ModuleNotFoundError) 재발 방지
        code = (f"import runpy; g=runpy.run_path({str(ROOT / 'audit_06.py')!r}, run_name='x'); g['V5'].V4.CtxV4(); "
                "import run_dev_pilot; from src import build, loader_real, loader_real_v3, extract_v2; print('ok')")
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=900)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])            # run() 안 import 순서(두 번째 실행 실패) 재발 방지 — 데이터 접근 없음

    def test_mask_cells(self):
        self.assertEqual(A.mask({"a": 3, "b": 12, "c": 0}), {"a": "<10", "b": 12, "c": 0})

    def test_group_mask_blocks_complement(self):
        res = {"n_cases": 178, "labs": {}, "specimen_type_values": {}, "time_audit": {"x": 170, "y": 8}, "cohort_flow": {},
               "t1_interpretation": {"egfr_lt_30|UNINTERPRETABLE|UNIT_MISMATCH:u": 170, "egfr_lt_30|ABSENT|": 8},
               "wells_geneva": {"component:HR_GT_100:PRESENT": 40, "component:HR_GT_100:ABSENT": 130, "component:HR_GT_100:UNKNOWN": 8}}
        p = A.public(res)
        self.assertIn("MASKED_GROUP", p["wells_geneva"]["component:HR_GT_100"])
        self.assertIn("MASKED_GROUP", p["time_audit"]["time"])
        self.assertIn("MASKED_GROUP", p["t1_interpretation"]["egfr_lt_30"])

    def test_wells_geneva_unknown_not_negative(self):
        st = {k: "UNKNOWN" for k in ("PRIOR_VTE", "HR_GT_100", "HR_75_94", "HR_GE_95", "SURGERY_IMMOB", "HEMOPTYSIS", "ACTIVE_CANCER",
                                     "DVT_SIGNS", "PE_MOST_LIKELY", "AGE_GT_65", "UNILAT_LIMB_PAIN")}
        (wl, wh), (gl, gh), wc, gc = A.wells_geneva(st)
        self.assertEqual((wl, wc, gc), (0, "UNDETERMINED", "UNDETERMINED"))
        st.update(HR_GT_100="ABSENT", HR_GE_95="ABSENT", HR_75_94="ABSENT", PRIOR_VTE="ABSENT", HEMOPTYSIS="ABSENT", AGE_GT_65="ABSENT")
        _w, (gl, gh), wc, gc = A.wells_geneva(st)
        self.assertEqual(wc, "UNDETERMINED")          # 주관 항목(3)·DVT 징후(3) 미상 → 항상 미결정
        self.assertEqual(gc, "UNDETERMINED")          # 수술·활성 암·일측 통증·촉진 부종 미상 → 범위 0~11

    def test_components_default_unknown(self):
        case = SimpleNamespace(rows=())
        rec = SimpleNamespace(fact=lambda c: SimpleNamespace(value="UNKNOWN"))
        self.assertTrue(all(v == "UNKNOWN" for v in A.components(case, rec).values()))


class AuditKeys(unittest.TestCase):
    def test_itemid_kept_and_no_test_flow(self):
        import inspect
        src = inspect.getsource(A.run)
        self.assertIn("itemid {k.split", src)                       # 같은 검사명 itemid 덮어쓰기 재발 방지(2026-11-28 감사 1차 결함)
        self.assertIn('"test" not in k.lower()', src)


class AuditReturn(unittest.TestCase):
    def test_return_has_all_sections(self):
        import ast
        tree = ast.parse((ROOT / "audit_06.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run")
        ret = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)][-1]
        keys = {k.value for k in ret.value.keys}
        self.assertEqual(keys, {"n_cases", "labs", "specimen_type_values", "t1_interpretation", "wells_geneva", "time_audit", "cohort_flow"})


class Public06(unittest.TestCase):
    def test_masks(self):
        import public_06 as P
        res = {"n_cases": 178,
               "R1": {"avail": {"T1:HR:AVAILABLE": 100, "T1:HR:SOURCE_ABSENT": 78, "T0:HR:AVAILABLE": 100, "T0:HR:SOURCE_ABSENT": 78},
                      "levels": {"T1:HR:L0": 100}, "F6": {"B4:EQUAL": 356}},
               "R3": {"avail": {"T1:HR:AVAILABLE": 105, "T1:HR:SOURCE_ABSENT": 73, "T0:HR:AVAILABLE": 100, "T0:HR:SOURCE_ABSENT": 78},
                      "levels": {"T1:HR:L0": 100}, "F6": {"B4:EQUAL": 356}}}
        g = P.mask(res)["groups"]
        self.assertIn("MASKED_GROUP", g["R1|avail|T1:HR"])          # 조건 간 차분 5 → 둘 다 가림
        self.assertIn("MASKED_GROUP", g["R3|avail|T1:HR"])
        self.assertIn("MASKED_GROUP", g["R1|levels|T1:HR"])         # 같은 시점·항목 묶음 연결
        self.assertNotIn("MASKED_GROUP", g["R1|F6|F6"])


class Run06(unittest.TestCase):
    def test_unit_alias_makes_rome_hr_interpretable(self):
        sys.path.insert(0, str(A.S3 / ".." / "exp_do04b_fix"))
        import _common  # noqa: F401
        import run_06 as R
        cx = R.CtxV6()
        C = A.V5.synthetic_cases()[0]
        T = C["case01"].t1
        r1 = R.interp(cx, R.pre_record(cx, C["case3"], C["extra"], T, "MAP-04A", False, {}))
        r3 = R.interp(cx, R.pre_record(cx, C["case3"], C["extra"], T, "MAP-04A", False, R.UNIT_ALIAS))
        self.assertNotIn(r1.fact("rome_hr_ge_95").value, ("TRUE", "FALSE"))
        self.assertIn(r3.fact("rome_hr_ge_95").value, ("TRUE", "FALSE"))
        self.assertTrue(any(dict(e.provenance or ()).get("unit_original") == "bpm" for e in r3.events))   # 원 단위 보존

    def test_run_smoke_and_removal(self):
        sys.path.insert(0, str(A.S3 / ".." / "exp_do04b_fix"))
        import _common  # noqa: F401
        import run_06 as R
        cx = R.CtxV6()
        cases = A.V5.synthetic_cases()[:3]
        res = R.run(cases, cx, {"R1": {}})["R1"]
        self.assertEqual(set(res["F6"]), {"B4:EQUAL"})
        self.assertEqual(set(res["F7"]), {"B5:EQUAL"})
        self.assertEqual(set(res["fallback"]), {"B4:NONE", "B5:NONE"})
        self.assertTrue(res["F3a_base_vs_K1shared"] and res["F3b_K1shared_vs_K1"])
        self.assertTrue(cx.new_ids and not (cx.new_ids & cx.base_ids))

    def test_remove_with_descendants(self):
        import run_06 as R
        E = lambda i, p=(): SimpleNamespace(event_id=i, provenance=p, source_event_key=None)  # noqa: E731
        evs = (E("a"), E("b", (("interpretation_of", "a"),)), E("c", (("parents", "b"),)), E("d"))
        keep, n = R.remove_with_descendants(evs, {"a"})
        self.assertEqual([e.event_id for e in keep], ["d"])
        self.assertEqual(n, 3)


if __name__ == "__main__":
    unittest.main()
