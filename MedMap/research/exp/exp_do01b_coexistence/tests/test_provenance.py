"""provenance.py 테스트(임시 파일만)."""
import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance as PV  # noqa: E402


class Provenance(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = Path(self.td.name)
        (self.d / "code.py").write_text("print(1)\n")
        (self.d / "PROTOCOL.md").write_text("p\n")
        (self.d / "input.csv").write_text("a,b\n1,2\n")
        (self.d / "run.log").write_text("ok\n")

    def tearDown(self):
        self.td.cleanup()

    def rec(self, name="r1.json", **kw):
        return PV.RunRecord("RUN1", self.d / name, [self.d / "code.py"], [self.d / "PROTOCOL.md"], [self.d / "input.csv"],
                            ["python", "x.py", "--real", "RUN1"], log_path=str(self.d / "run.log"), **kw)

    def test_intact_record(self):
        """기대: 변경 없는 실행 → INTACT, 코드 SHA 정확, 권한 600, 명령·환경·종료 코드 기록."""
        r = self.rec()
        r.start()
        out = self.d / "out.json"
        out.write_text("{}")
        d = r.finish(0, [out])
        self.assertEqual(d["integrity"]["status"], "INTACT")
        self.assertEqual(d["code_before"][0]["sha256"], hashlib.sha256(b"print(1)\n").hexdigest())
        self.assertEqual(d["returncode"], 0)
        self.assertEqual(d["command"][-1], "RUN1")
        self.assertIn("python_version", d["env"])
        self.assertEqual(stat.S_IMODE(os.stat(self.d / "r1.json").st_mode), 0o600)
        self.assertEqual(json.loads((self.d / "r1.json").read_text())["status"], "FINISHED")

    def test_code_change_detected(self):
        """기대: 실행 중 코드 파일이 바뀌면 CHANGED_DURING_RUN, code_changed 에 그 경로."""
        r = self.rec()
        r.start()
        (self.d / "code.py").write_text("print(2)\n")
        d = r.finish(0)
        self.assertEqual(d["integrity"]["status"], "CHANGED_DURING_RUN")
        self.assertEqual(d["integrity"]["code_changed"], [str(self.d / "code.py")])

    def test_input_change_and_missing(self):
        """기대: 입력 변경 → CHANGED_DURING_RUN, 존재하지 않는 프로토콜 → MISSING."""
        r = self.rec()
        r.start()
        (self.d / "input.csv").write_text("a,b\n1,3\n")
        self.assertEqual(r.finish(1)["integrity"]["input_changed"], [str(self.d / "input.csv")])
        r2 = PV.RunRecord("RUN2", self.d / "r2.json", [self.d / "code.py"], [self.d / "NOPE.md"], [], ["x"])
        r2.start()
        self.assertEqual(r2.finish(0)["integrity"]["status"], "MISSING")

    def test_no_overwrite_and_size_limit(self):
        """기대: 같은 경로 증적 재생성 거부. 크기 상한 초과 입력은 SHA 생략 표시(크기·mtime 은 기록)."""
        r = self.rec()
        r.start()
        with self.assertRaises(FileExistsError):
            self.rec().start()
        r3 = self.rec("r3.json", input_sha_max=1)
        d = r3.start()
        self.assertEqual(d["inputs_before"][0]["sha256"], "SKIPPED_SIZE_OVER_LIMIT")
        self.assertIn("size", d["inputs_before"][0])

    def test_finish_requires_start(self):
        """기대: start 없이 finish 하면 예외."""
        with self.assertRaises(RuntimeError):
            self.rec("r4.json").finish(0)


if __name__ == "__main__":
    unittest.main()
