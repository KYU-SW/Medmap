"""04B 실제 자료 적용 전 안전 시험 10종(79회차 사용자 2차 지시 1항). 실제 제한 자료를 열지 않는다(시험 프로세스).
실행: python -I tools/temporal_safety_tests.py (이 파일을 unittest 로 돌리고 결과·코드 해시를 증거로 저장)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ENG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENG))
from temporal_b19 import common, guard  # noqa: E402

T0 = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def ev(eid, concept, status="PRESENT", m=-30, **prov):
    return {"event_id": eid, "concept": concept, "status": status, "observed_at": T0 + timedelta(minutes=m),
            "available_at": T0 + timedelta(minutes=m), "provenance": prov}


class T(unittest.TestCase):
    def test_01_synthetic_normal(self):
        from temporal_b19 import run_synthetic as S
        r = S.corr_cases_run()
        self.assertTrue(len(r) >= 15)
        self.assertTrue(all(v["ok"] for v in r.values()))

    def test_02_synthetic_runner_blocks_real(self):
        for p in (Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp" / "admissions.csv.gz",
                  Path.home() / "medmap_ext_data" / "cache" / "b19_conv" / "mimic4_labevents_dev.parquet"):
            with self.assertRaises(guard.Refused):
                guard.check_path(p, "synthetic")
        r = subprocess.run([sys.executable, "-I", str(ENG / "temporal_b19" / "run_synthetic.py"), str(Path.home() / "medmap_ext_data" / "x.json")],
                           capture_output=True, text=True, timeout=300)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SYNTHETIC_RUNNER_REAL_PATH", r.stderr)

    def test_03_unapproved_real_access_blocked(self):
        from temporal_b19 import run_real as R
        with self.assertRaises(guard.Refused):            # 시험 프로세스 → 무조건 거부(자료 열기 전)
            R.preflight()
        with self.assertRaises(guard.Refused):
            guard.require_approval(Path(tempfile.gettempdir()) / "no_such_approval_b19.txt")
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("다른 실험 승인 EXP-DO-04-R1")
        with self.assertRaises(guard.Refused):
            guard.require_approval(Path(f.name))
        with self.assertRaises(guard.Refused):            # 허용 목록 밖 실제 경로
            guard.check_path(Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp" / "diagnoses_icd.csv.gz", "real")
        # 별도 프로세스(표시 없음)에서도 승인 파일 없으면 거부
        env = {k: v for k, v in os.environ.items() if k != "MEDMAP_UNITTEST_NEVER_REALDATA"}
        code = ("import sys;sys.path.insert(0,%r);from temporal_b19 import run_real as R,guard as G;G.APPROVAL_FILE=G.Path('/nonexistent_b19');"
                "\ntry:\n R.preflight();print('NOT_REFUSED')\nexcept G.Refused as e:\n print('REFUSED',e)") % str(ENG)
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=300, env=env)
        self.assertIn("REFUSED", r.stdout)
        self.assertNotIn("NOT_REFUSED", r.stdout)

    def test_04_sealed_blocked(self):
        import b19_guard as G
        sealed = min(G._test2())
        self.assertFalse(guard.subject_allowed(sealed))
        for p in ("/srv/x/mc-med/split_chrono_test.csv", "/data/release_test_patients.csv"):
            with self.assertRaises(PermissionError):
                guard.check_path(p, "synthetic")

    def test_05_restricted_output_blocked(self):
        self.assertEqual(guard.emit({"n": 3, "r": 0.5, "x": None, "ok": True, "l": [1, 2]}), {"n": 3, "r": 0.5, "x": None, "ok": True, "l": [1, 2]})
        for bad in ({"note": "patient text"}, {"l": ["SECRET"]}, {"bad key with space": 1}, "raw"):
            with self.assertRaises(guard.Refused):
                guard.emit(bad)

    def test_06_exception_no_raw_output(self):
        secret = "SYNTH_SECRET_7f3a_PATIENT_TEXT"
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(f"print({secret!r})\nraise ValueError({secret!r})\n")
        r = subprocess.run([sys.executable, "-I", str(guard.EXP / "base19_eval" / "tools" / "safe_run.py"), "temporal_safety_exc", "--", sys.executable, f.name],
                           capture_output=True, text=True, timeout=120)
        self.assertNotIn(secret, r.stdout + r.stderr)
        self.assertIn("ValueError", r.stdout)

    def test_07_algorithm_preserved(self):
        common._load()
        from mdr2.corr_cases import cases
        from mdr2 import record_r2 as R2
        from mdtemp.scenarios_t import t
        for cid, _d, evs, m, concept, exp_val, _r in cases():
            direct = R2.R2Record("P1", t(m), tuple(evs)).fact(concept).value
            wrapped = common.effective(list(evs), t(m), "P1")["facts"][concept]
            self.assertEqual(direct, wrapped, cid)
            self.assertEqual(wrapped, exp_val, cid)

    def test_08_future_blocked(self):
        r = common.effective([ev("a", "c1", m=-10), ev("f", "c2", m=+30)], T0)
        self.assertEqual(r["facts"]["c1"], "TRUE")
        self.assertNotEqual(r["facts"]["c2"], "TRUE")
        self.assertEqual(r["excluded"].get("f"), "AVAILABLE_AFTER_AS_OF")
        self.assertEqual(r["future_leak"], 0)
        r2 = common.effective([{"event_id": "d", "concept": "c3", "status": "PRESENT", "kind": "DISCHARGE_DX", "observed_at": T0 - timedelta(days=1),
                                "available_at": T0 - timedelta(days=1)}], T0)
        self.assertNotEqual(r2["facts"]["c3"], "TRUE")      # 사후 진단은 입력 아님

    def test_09_correction_retraction_remove_old(self):
        r = common.effective([ev("x", "s", "PRESENT", m=-30), ev("c", "s", "ABSENT", m=-10, supersedes="x")], T0)
        self.assertEqual(r["facts"]["s"], "FALSE")
        self.assertEqual(r["excluded"].get("x"), "SUPERSEDED")
        r2 = common.effective([ev("x", "s", "PRESENT", m=-30, retracted="true", retracted_at=(T0 - timedelta(minutes=5)).isoformat())], T0)
        self.assertNotEqual(r2["facts"]["s"], "TRUE")
        self.assertEqual(r2["excluded"].get("x"), "RETRACTED")

    def test_10_same_algorithm_both_runners(self):
        from temporal_b19 import run_real as R, run_synthetic as S
        items = [ev("x", "s", m=-30), ev("c", "s", "ABSENT", m=-10, supersedes="x"), ev("f", "k", m=40), ev("u", "z", m=-5)]
        items[3]["available_at"] = None
        items[3]["observed_at"] = None
        a, b = R.process(items, T0), S.process(items, T0)
        self.assertEqual(json.dumps(a, sort_keys=True, default=str), json.dumps(b, sort_keys=True, default=str))


if __name__ == "__main__":
    unittest.main()
