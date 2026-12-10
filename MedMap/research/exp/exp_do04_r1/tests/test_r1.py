"""04-R1 실행 보호·매핑 테스트(합성 전용). 실데이터 경로를 열지 않는다."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "exp_do04b_fix"))
import _paths  # noqa: E402,F401
import _common  # noqa: E402,F401  (실데이터 차단 가드)
import run_04r1 as R  # noqa: E402


class Guard(unittest.TestCase):
    def _cli(self, *a):
        import os
        env = {k: v for k, v in os.environ.items() if k != "MEDMAP_UNITTEST_NEVER_REALDATA"}      # 다음 관문까지 확인(잠금 파일 없음이 전제)
        return subprocess.run([sys.executable, "-I", str(ROOT / "run_04r1.py"), *a], capture_output=True, text=True, env=env)

    def test_refused_in_test_process(self):
        with self.assertRaisesRegex(Exception, "테스트"):
            R.gate("RUN_000001", True)

    def test_refused_without_flag_then_without_rg(self):
        if (R.RG_DIR / "protocol.lock.json").exists():
            self.skipTest("RG lock 존재 — 실제 CLI 호출 안 함")
        p = self._cli("--real", "RUN_000001")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("명시 플래그", p.stderr)
        p = self._cli("--real", "RUN_000001", "--i-have-approval")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("protocol.lock.json", p.stderr)

    def test_draft_status_and_freeze_mismatch(self):
        from unittest import mock
        from governance import realdata_guard as G
        with tempfile.TemporaryDirectory() as t, mock.patch.object(G, "_in_test", return_value=False):
            t = Path(t)
            (t / "protocol.lock.json").write_text("{}")
            ap = t / "a.json"
            with self.assertRaisesRegex(Exception, "승인"):
                R.gate("RUN_000001", True, t, ap)
            ap.write_text("EXP-DO-04-R1")
            (t / "manifest.yaml").write_text("review_status: DRAFT\n")
            with self.assertRaisesRegex(R.Refused, "DRAFT"):
                R.gate("RUN_000001", True, t, ap)
            (t / "manifest.yaml").write_text("review_status: RUN\n")
            with self.assertRaisesRegex(R.Refused, "FREEZE"):
                R.gate("RUN_000001", True, t, ap, freeze=t / "none.json")

    def test_reference_label_refused(self):
        cx = R.Ctx()
        c = R.synthetic_cases(cx)[0]
        with self.assertRaises(cx.ST.ReferenceLeak):
            cx.ST.StructCase(c.case_key, c.intime, c.t1, tuple(dict(r, label="X") for r in c.rows[:1]), ())


class Mapping(unittest.TestCase):
    def test_variants_undotted_codes(self):
        cx = R.Ctx()
        exp = {"MAP-R1": {"49121": False, "49120": False, "49122": False, "4920": False},
               "MAP-04A": {"496": True, "49121": True, "49120": True, "49122": True, "4920": False}}
        for v, d in exp.items():
            for code, want in d.items():
                self.assertEqual(R.var_table(cx, v).lookup("ICD9CM", code).target is not None, want, (v, code))


if __name__ == "__main__":
    unittest.main()
