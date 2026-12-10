"""PHASE 9 실행기 안전장치 테스트(실데이터 미사용)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


class Runner(unittest.TestCase):
    def run_cli(self, *args, env=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("DO01B_")}
        e.update(env or {})
        return subprocess.run([sys.executable, "-B", str(HERE / "run_do01b_reapply.py"), *args], env=e, capture_output=True, text=True)

    def test_dry_run_synthetic(self):
        """기대: 합성 dry-run 은 rc=0, 지식 출처가 '합성 픽스처'로 표시되고 M0~M3 판정이 모두 집계된다. 파일을 만들지 않는다."""
        r = self.run_cli("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        self.assertIn("합성 픽스처", r.stdout)
        for m in ("M0|", "M1|", "M4|", "M3|", "M1_SENS_SHARED_COPD|"):
            self.assertIn(m, r.stdout)

    def test_real_blocked_without_approval(self):
        """기대: 승인 환경변수 없으면 BLOCKED, 봉인 폴더 미생성."""
        # 2026-11-24 사고로 UNITTEST_NEVER 폴더가 실제 첫 실행 결과로 존재할 수 있다(삭제 금지).
        # 그래서 '미생성' 대신 '호출 전후 폴더 상태 불변'을 확인한다.
        d = Path.home() / "medmap_exp_do01b_sealed" / "UNITTEST_NEVER"
        def _snap():
            return sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in d.iterdir()) if d.exists() else None
        before = _snap()
        r = self.run_cli("--real", "UNITTEST_NEVER")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BLOCKED", r.stderr)
        self.assertEqual(_snap(), before)

    def test_real_blocked_without_rg_run(self):
        """기대: 승인이 있어도 RG review_status 가 RUN 이 아니면 BLOCKED."""
        # 실행 전에 manifest 상태를 확인한다. RUN 이면 이 호출이 실데이터 실행이 되므로 호출 자체를 하지 않는다
        # (2026-11-24 사고: 실행 후 stderr 로 skip 판정 → UNITTEST_NEVER 실데이터 실행 발생, RG deviation 기록).
        import re as _re
        _mf = Path(__file__).resolve().parents[3] / ".research-guardian/experiments/EXP-DO-01B/manifest.yaml"
        _m = _re.search(r"^review_status:\s*['\"]?(\w+)", _mf.read_text(encoding="utf-8"), _re.M)
        if _m is None or _m.group(1) == "RUN":
            self.skipTest("manifest 가 RUN(또는 확인 불가) — 실데이터 실행 방지를 위해 호출하지 않음")
        r = self.run_cli("--real", "UNITTEST_NEVER", env={"DO01B_APPROVED": "1"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("RG review_status", r.stderr)


if __name__ == "__main__":
    unittest.main()


class ConsistencyCheck(unittest.TestCase):
    def test_check_against_01a(self):
        """기대: 01A 봉인과 군·라벨·M0(=01A A) 판정이 같으면 CONSISTENT, M0 한 칸이라도 다르면 BLOCKED_INTERPRETATION(중단 조건 6·8)."""
        import json
        import tempfile
        sys.path.insert(0, str(HERE))
        import run_do01b_reapply as R

        def o(d):
            tp = {"results": [{"baseline": "A_assess_working_dx", "decision": d}], "concept_states": {"RR": "NO_RECORD"}}
            return {"label": "PE_POS", "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}

        def e(d):
            tp = {"M0": d, "concept_states": {"RR": "NO_RECORD"}}
            return {"label": "PE_POS", "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.json"
            p.write_text(json.dumps({"cases": [o("SIGNAL"), o("HOLD")]}))
            self.assertEqual(R.check_against_01a([e("SIGNAL"), e("HOLD")], p)["status"], "CONSISTENT")
            bad = R.check_against_01a([e("SIGNAL"), e("NO_SIGNAL")], p)
            self.assertEqual((bad["status"], bad["m0_vs_01a_A_mismatch"]), ("BLOCKED_INTERPRETATION", 2))


class Gate1Runner(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(HERE))
        import run_do01b_reapply as R
        self.R = R

    def test_compare_points_rule(self):
        """기대(사전 고정, 검정 아님): PE_POS 경고 ≥ 이고 PE_NEG 경고 ≤ 이면 동작점 우세, 반대면 상대 우세, 교차면 비교 불가, 같으면 동일. 차이 명수 병기."""
        def op(p, n):
            return {"PE_POS": {"narrow_k": p}, "PE_NEG": {"narrow_k": n}}
        R = self.R
        self.assertTrue(R.compare_points(op(5, 10), op(3, 20), "narrow").startswith("A_OPERATING_POINT_DOMINANCE_NO_TEST(ΔPE_POS=+2명, ΔPE_NEG=-10명"))
        self.assertTrue(R.compare_points(op(3, 20), op(5, 10), "narrow").startswith("B_OPERATING_POINT_DOMINANCE_NO_TEST"))
        self.assertTrue(R.compare_points(op(5, 30), op(3, 20), "narrow").startswith("NOT_COMPARABLE_CROSSING"))
        self.assertTrue(R.compare_points(op(3, 20), op(3, 20), "narrow").startswith("SAME_OPERATING_POINT"))
        self.assertIn("검정 없음", R.compare_points(op(3, 20), op(3, 20), "narrow"))

    def test_stop_condition_5_flag(self):
        """기대: M3 PE_POS 좁은 경고 0 + PE_NEG 경고가 M0 보다 적으면 stop_condition_5 = BLOCKED_NEW_ALGORITHM_CLAIM 자동 표시."""
        def e(label, m0, m3):
            tp = {"M0": m0, "M1": "NO_SIGNAL", "M1_SENS_SHARED_COPD": "NO_SIGNAL", "M1_SENS_UNGRADED": "NO_SIGNAL", "M4": "NO_SIGNAL", "M3": m3,
                  "detail": {"M3": {"missing_levels": {"CONTRACT": ["x"], "CASE": []}, "review_basis": ""}}}
            return {"label": label, "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}
        evs = [e("PE_POS", "SIGNAL", "HOLD_MISSING_INFORMATION")] + [e("PE_NEG", "SIGNAL", "HOLD_MISSING_INFORMATION")] * 3
        self.assertTrue(self.R.aggregate(evs)["stop_condition_5"].startswith("BLOCKED"))
        evs2 = [e("PE_POS", "SIGNAL", "COEXISTENCE_REVIEW")] + [e("PE_NEG", "SIGNAL", "HOLD_MISSING_INFORMATION")] * 3
        self.assertEqual(self.R.aggregate(evs2)["stop_condition_5"], "NOT_TRIGGERED")

    def test_concept_state_consistency(self):
        """기대: 01A 봉인 사례의 개념 상태와 01B 입력 상태가 한 칸이라도 다르면 BLOCKED_INTERPRETATION."""
        import json
        import tempfile

        def o(st):
            tp = {"results": [{"baseline": "A_assess_working_dx", "decision": "HOLD"}], "concept_states": {"RR": st}}
            return {"label": "PE_POS", "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}

        def e(st):
            tp = {"M0": "HOLD", "concept_states": {"RR": st}}
            return {"label": "PE_POS", "exac_subgroup": False, "timepoints": {"T0": tp, "T1": tp}}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "s.json"
            p.write_text(json.dumps({"cases": [o("NO_RECORD")]}))
            self.assertEqual(self.R.check_against_01a([e("NO_RECORD")], p)["status"], "CONSISTENT")
            self.assertEqual(self.R.check_against_01a([e("CONFIRMED_POSITIVE")], p)["concept_state_mismatch"], 2)
            p.write_text(json.dumps({"cases": [{**o("NO_RECORD"), "timepoints": {k: {kk: vv for kk, vv in v.items() if kk != "concept_states"}
                                                                                   for k, v in o("NO_RECORD")["timepoints"].items()}}]}))
            r = self.R.check_against_01a([e("NO_RECORD")], p)                       # 01A 쪽 개념 상태 없음 → 조용히 건너뛰지 않고 불일치
            self.assertEqual((r["status"], r["concept_state_missing"]), ("BLOCKED_INTERPRETATION", 2))

    def test_freeze_detects_change(self):
        """기대: FREEZE.json 이 현재 상태와 같으면 차이 0. V1_TABLE 이 바뀌면 v1_table 차이를 보고(실행 중단 근거)."""
        R = self.R
        if not R.FREEZE.exists():
            self.skipTest("FREEZE.json 미생성")
        self.assertEqual(R.freeze_check(), [])
        orig = dict(R.KL.V1_TABLE)
        try:
            R.KL.V1_TABLE["R999"] = ("FLAG", "x", "y")
            self.assertIn("v1_table", R.freeze_check())
        finally:
            R.KL.V1_TABLE.clear()
            R.KL.V1_TABLE.update(orig)

    def test_cite_01a(self):
        """기대: 비교 B 는 01A 봉인 C1·C2 칸을 재계산 없이 인용(출처 표시)."""
        if not self.R.SEALED_01A.exists():
            self.skipTest("01A 봉인 없음")
        c = self.R.cite_01a_c1_c2()
        self.assertIn("재계산 없음", c["source"])
        self.assertTrue(all(k.startswith(("C1_", "C2_")) for k in c["cells"]["T1"]))


class Gate2Runner(unittest.TestCase):
    def test_run_index_lists_failed(self):
        """기대: 이전 실행 폴더는 성공·실패 모두 목록화. 첫 완료 실행이 주 결과."""
        import tempfile
        sys.path.insert(0, str(HERE))
        import run_do01b_reapply as R
        orig = R.SEALED
        try:
            with tempfile.TemporaryDirectory() as td:
                R.SEALED = Path(td)
                self.assertTrue(R._run_index()["label"].startswith("FIRST_RUN"))
                (Path(td) / "a_failed").mkdir()
                (Path(td) / "b_ok").mkdir()
                (Path(td) / "b_ok" / "reapply_sealed.json").write_text("{}")
                ri = R._run_index()
                self.assertEqual([x["status"] for x in ri["prior_runs"]], ["FAILED_OR_INCOMPLETE", "COMPLETED"])
                self.assertIn("b_ok", ri["label"])
        finally:
            R.SEALED = orig

    def test_freeze_includes_knowledge_files(self):
        """기대: FREEZE 대상에 DisMech PE·COPD yaml·HPO hp.obo 포함."""
        sys.path.insert(0, str(HERE))
        import run_do01b_reapply as R
        self.assertEqual(set(R.freeze_state()["knowledge_files"]), {"Pulmonary_Embolism.yaml", "Chronic_Obstructive_Pulmonary_Disease.yaml", "hp.obo"})
