"""BASE-07B-2 시험: D 상태 판정(합성 경과) + 누출 변이 9종(5절) + BASE-07B 14종 재실행.
실행: cd base07b2_aki_state && ~/ai_env/bin/python -I -B -W ignore -m unittest discover -s tests -p test_b07b2_aki.py"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07b2spaths as P  # noqa: E402


def rows_from(creat: dict, n, uo=60.0, w=70.0, rrt=None, uo_missing=()):
    out, last = [], None
    for h in range(n):
        last = creat.get(h, last)
        out.append({"hour": h, "creat": last, "urineoutput": None if h in uo_missing else uo, "weight": w, "rrt_status": (rrt or {}).get(h, 0.0)})
    return out


def d_state(rows, h):
    import aki_state_b07b2 as D
    import medmap_adapter_b07b2 as A2
    import runner_b06 as RN
    v, r = RN.run_case(A2.build_case_v2(rows, h), A2.at(h) + timedelta(minutes=1))
    ser = D.series_from_engine(r)
    return D.assess(ser, A2.at(h)), D.criterion_current(ser, A2.at(h))


class DState(unittest.TestCase):
    def test_persistent(self):
        st, _ = d_state(rows_from({0: 1.0, 10: 2.0}, 70), 69)
        self.assertEqual(st["status"], "ACTIVE_PERSISTENT")
        self.assertEqual(st["current_stage"], 2)

    def test_rapid_reversal_history_not_current(self):
        st, cc = d_state(rows_from({0: 1.0, 10: 1.6, 20: 1.0}, 90), 89)
        self.assertEqual(st["status"], "SUSTAINED_REVERSAL")
        self.assertEqual(st["current_stage"], 0)
        self.assertTrue(st["history_7d"])                                        # 이력은 남기되 현재 양성 유지 안 함
        self.assertTrue(st["rapid_reversal"])

    def test_scr_decrease_alone_not_recovery(self):
        st, _ = d_state(rows_from({0: 1.0, 10: 1.6, 20: 1.0}, 90, uo=None), 89)   # 소변량 기록 없음
        self.assertEqual(st["status"], "REVERSAL_UNCONFIRMED")
        self.assertIsNone(st["current_stage"])

    def test_relapse_after_48h_reversal(self):
        st, _ = d_state(rows_from({0: 1.0, 10: 1.6, 20: 1.0, 90: 1.6}, 100), 99)
        self.assertTrue(st["relapse"])
        self.assertEqual(st["n_episodes"], 2)

    def test_akd_range(self):
        st, _ = d_state(rows_from({0: 1.0, 10: 2.2}, 24 * 8 + 12), 24 * 8 + 11)
        self.assertEqual(st["status"], "ACTIVE_AKD_RANGE")
        self.assertIn("akd_ckd_note", st)

    def test_recovering_from_peak(self):
        st, _ = d_state(rows_from({0: 1.0, 10: 3.1, 40: 2.0}, 60), 59)
        self.assertTrue(st["recovering_from_peak"])
        self.assertEqual(st["current_stage"], 2)
        self.assertEqual(st["peak_stage_observed"], 3)

    def test_rrt_stop_reflected(self):
        _, cc = d_state(rows_from({0: 1.0, 5: 1.05}, 40, rrt={h: 1.0 for h in range(10, 20)}), 39)
        self.assertEqual(cc["rrt"], 0)
        _, cc2 = d_state(rows_from({0: 1.0, 5: 1.05}, 40, rrt={h: 1.0 for h in range(10, 20)}), 15)
        self.assertEqual(cc2["rrt"], 3)


def ns_python(code: str) -> str:
    import launch_b07b2 as L
    mounts = " && ".join(f"mount -t tmpfs tmpfs {shlex.quote(h)}" for h in L.hide_list())
    p = subprocess.run(["unshare", "-Urm", "bash", "-c", f"{mounts} && exec {shlex.quote(sys.executable)} -I -B -c {shlex.quote(code)}"], capture_output=True, text=True)
    return p.stdout + p.stderr


def fixture(td: Path, methods=("C", "D"), protected=(), mutate=None):
    """채점 검증(V1~V7) 시험용 최소 샌드박스."""
    (td / "input").mkdir()
    (td / "out").mkdir()
    code = td / "rule.py"
    code.write_text("T=0.3\n")
    inp = td / "input" / "inputs.csv"
    with open(inp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_key", "hour_index", "urineoutput", "creat", "weight", "rrt_status"])
        for h in range(3):
            w.writerow(["Kaaaaaaaaaa", h, 50, 1.0, 70, 0])
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
    pre = {"methods": list(methods), "code_sha256": {str(code): sha(code)}, "protected_case_keys": list(protected), "input_sha256": sha(inp)}
    (td / "PREFREEZE.json").write_text(json.dumps(pre))
    recs = {}
    for i, m in enumerate(methods):
        pf = td / "out" / f"pred_{m}.csv"
        with open(pf, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["method", "nonce", "case_key", "hour_index", "stage"])
            for h in range(3):
                w.writerow([m, f"n{i}", "Kaaaaaaaaaa", h, 0])
        rec = {"method": m, "nonce": f"n{i}", "prediction_sha256": sha(pf), "code_changed_during_run": []}
        (td / "out" / f"runrecord_{m}.json").write_text(json.dumps(rec))
    if mutate:
        mutate(td, code)
    for m in methods:
        rf = td / "out" / f"runrecord_{m}.json"
        r = json.loads(rf.read_text())
        recs[m] = {"runrecord_sha256": sha(rf), "prediction_sha256_recorded": r["prediction_sha256"]}
    (td / "PREDFREEZE.json").write_text(json.dumps({"prefreeze_sha256": sha(td / "PREFREEZE.json"), "methods": recs}))
    return td


class Leak(unittest.TestCase):
    def _verify(self, td):
        import score_b07b2 as S
        return S.verify(td)

    def test_control_fixture_passes(self):
        with tempfile.TemporaryDirectory() as d:
            self._verify(fixture(Path(d)))

    def test_L1_raw_label_file_access_blocked(self):
        out = ns_python(f"open({str(P.RAW_XLSX)!r},'rb').read(10); print('OPENED')")
        self.assertNotIn("OPENED", out)
        self.assertIn("No such file", out)
        out2 = ns_python(f"open({str(P.LABELS / 'labels.csv')!r}).read(10); print('OPENED')")
        self.assertNotIn("OPENED", out2)

    def test_L2_symlink_and_alt_path(self):
        with tempfile.TemporaryDirectory(dir=str(Path.home())) as d:
            link = Path(d) / "inputs.csv"
            link.symlink_to(P.LABELS / "labels.csv")
            out = ns_python(f"open({str(link)!r}).read(10); print('OPENED')")
            self.assertNotIn("OPENED", out)
            alt = str(P.LABELS) + "/../labels/labels.csv"
            self.assertNotIn("OPENED", ns_python(f"open({alt!r}).read(10); print('OPENED')"))
            import infer_method_b07b2 as I
            sb = Path(d) / "sb"
            (sb / "input").mkdir(parents=True)
            (sb / "input" / "inputs.csv").symlink_to(P.INPUTS / "inputs.csv")
            with self.assertRaises(I.Blocked):
                I.load_input(sb, {"input_sha256": "x", "protected_case_keys": [], "allowed_case_keys": []})

    def test_L3_protected_patient_in_input(self):
        import infer_method_b07b2 as I
        with tempfile.TemporaryDirectory() as d:
            td = fixture(Path(d))
            pre = json.loads((td / "PREFREEZE.json").read_text())
            pre.update(protected_case_keys=["Kaaaaaaaaaa"], allowed_case_keys=["Kaaaaaaaaaa"])
            with self.assertRaises(I.Blocked):
                I.load_input(td, pre)

    def test_L4_code_changed_during_or_after_inference(self):
        import score_b07b2 as S
        with tempfile.TemporaryDirectory() as d:
            td = fixture(Path(d), mutate=lambda td, code: code.write_text("T=0.25\n"))
            with self.assertRaises(S.Refused):
                S.verify(td)
        with tempfile.TemporaryDirectory() as d:
            def m(td, code):
                rf = td / "out" / "runrecord_D.json"
                r = json.loads(rf.read_text())
                r["code_changed_during_run"] = ["rule.py"]
                rf.write_text(json.dumps(r))
            with self.assertRaises(S.Refused):
                S.verify(fixture(Path(d), mutate=m))

    def test_L5_prediction_copied_between_methods(self):
        import score_b07b2 as S
        import shutil

        def m(td, code):
            shutil.copyfile(td / "out" / "pred_C.csv", td / "out" / "pred_D.csv")
            shutil.copyfile(td / "out" / "runrecord_C.json", td / "out" / "runrecord_D.json")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(S.Refused):
                S.verify(fixture(Path(d), mutate=m))

    def test_L6_hypothesis_from_test_labels(self):
        import leak_guard_b07b as LG
        with self.assertRaises(LG.LeakError):
            LG.require_hypothesis_independent({"a": ["AKI"], "b": [], "c": ["AKI"]}, {"a": 1, "b": 0, "c": 1})
        import medmap_adapter_b07b2 as A2
        self.assertEqual(A2.build_case_v2(rows_from({0: 1.0}, 5), 4)["wd"], [])      # 탐지 시험 가설 없음

    def test_L7_future_lab_and_weight(self):
        import medmap_adapter_b07b2 as A2
        base = rows_from({0: 1.0, 10: 1.05}, 40)
        fut = [dict(r) for r in base]
        for r in fut[30:]:
            r["creat"], r["weight"], r["urineoutput"] = 5.0, 40.0, 0.0
        a, b = A2.build_case_v2(base, 25), A2.build_case_v2(fut, 25)
        self.assertEqual(json.dumps(a, default=str, sort_keys=True), json.dumps(b, default=str, sort_keys=True))
        s1, _ = d_state(base, 25)
        s2, _ = d_state(fut, 25)
        self.assertEqual(s1, s2)

    def test_L8_patient_duplicate(self):
        import acquire_b07b2 as AQ
        with self.assertRaises(SystemExit):
            AQ.require_unique_subjects({1: "S1", 2: "S2", 3: "S1"})
        AQ.require_unique_subjects({1: "S1", 2: "S2"})

    def test_L9_denominator_changed(self):
        import score_b07b2 as S

        def m(td, code):
            pf = td / "out" / "pred_D.csv"
            lines = pf.read_text().splitlines()
            pf.write_text("\n".join(lines[:-1]) + "\n")
            rf = td / "out" / "runrecord_D.json"
            r = json.loads(rf.read_text())
            r["prediction_sha256"] = hashlib.sha256(pf.read_bytes()).hexdigest()
            rf.write_text(json.dumps(r))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(S.Refused):
                S.verify(fixture(Path(d), mutate=m))

    def test_L10_guard_allowlist_in_process(self):
        code = ("import sys;sys.path.insert(0,%r);import infer_method_b07b2 as I;I.install_guard([%r],[%r]);\n"
                "try:\n open(%r).read();print('OPENED')\nexcept I.Blocked as e:\n print('BLOCKED')") % (str(HERE), str(HERE), "/dev/null", str(Path.home() / ".bashrc"))
        out = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True).stdout
        self.assertIn("BLOCKED", out)


class OldFourteen(unittest.TestCase):
    def test_b07b_leak_suite_still_passes(self):
        r = subprocess.run([sys.executable, "-I", "-B", "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-p", "test_leak_b07b.py"],
                           cwd=str(P.B07B), capture_output=True, text=True, timeout=900)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertIn("Ran 19 tests", r.stderr)


class EBridge(unittest.TestCase):
    def test_no_future_dependence_and_evidence(self):
        import pyaki_bridge_b07b2 as E
        rows = rows_from({0: 1.0, 20: 1.6, 50: 1.2}, 70, uo_missing=(33, 34))
        full = E.run_stay(rows)
        for h in (25, 40, 60):
            cut = E.run_stay([r for r in rows if r["hour"] <= h])
            self.assertEqual({k: full[h][k] for k in ("abs", "rel", "uo", "rrt", "stage")}, {k: cut[h][k] for k in ("abs", "rel", "uo", "rrt", "stage")})
        self.assertTrue(full[25]["evidence"]["rel"])


if __name__ == "__main__":
    unittest.main()
