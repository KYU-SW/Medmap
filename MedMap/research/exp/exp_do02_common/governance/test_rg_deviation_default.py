"""임시 폴더의 가짜 프로젝트에서만 rg.py 를 실행한다(실제 실험·의료 데이터 접근 없음)."""
import subprocess, sys, tempfile, unittest
from pathlib import Path
import yaml

RG = Path.home() / ".claude/research-guardian/bin/rg.py"
HERE = Path(__file__).resolve().parent

def run(cwd, *args):
    return subprocess.run([sys.executable, str(RG), *args], cwd=cwd, capture_output=True, text=True)

class RgDeviationDefault(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Path(self.tmp.name)
        r = run(self.d, "init"); self.assertEqual(r.returncode, 0, r.stderr)
        r = run(self.d, "new-exp", "--id", "EXP-T", "--title", "t")
        if r.returncode != 0: self.skipTest("rg.py new-exp 인자 형식 다름: " + r.stderr[-200:])
    def tearDown(self): self.tmp.cleanup()

    def _devs(self):
        p = next(self.d.glob(".research-guardian/experiments/*/deviations.yaml"))
        return yaml.safe_load(p.read_text())["deviations"]

    def test_current_default_is_user_approved(self):
        """현 동작 문서화: --approved-by 없이 기록하면 approved_by=user, status=APPROVED (문제)."""
        run(self.d, "deviation", "--exp", "EXP-T", "--field", "f", "--reason", "r")
        dv = self._devs()[-1]
        self.assertEqual(dv["approved_by"], "user"); self.assertEqual(dv["status"], "APPROVED")

    def test_wrapper_refuses_user_without_evidence(self):
        r = subprocess.run([sys.executable, str(HERE / "safe_deviation.py"), "--exp", "EXP-T", "--field", "f",
                            "--reason", "r", "--approved-by", "user"], cwd=self.d, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2); self.assertIn("REFUSED", r.stderr)

    def test_wrapper_records_pending(self):
        r = subprocess.run([sys.executable, str(HERE / "safe_deviation.py"), "--exp", "EXP-T", "--field", "f",
                            "--reason", "r", "--approved-by", "NONE_PENDING_USER_APPROVAL"],
                           cwd=self.d, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._devs()[-1]["approved_by"], "NONE_PENDING_USER_APPROVAL")

if __name__ == "__main__":
    unittest.main()
