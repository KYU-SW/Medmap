"""BASE-10A 시험: 결함 9건 재현 해소 + 12질환 대표·경계 사례(expected_b10a.yaml, 실행 전 손 계산 — 실행 후 정정 2건은 파일에 표시) + 지원 수준(실행 기준)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401
import capability_b10a as CAP  # noqa: E402


class TestDefectsFixed(unittest.TestCase):
    def test_repro_all_fixed(self):
        p = subprocess.run([sys.executable, "-I", "-B", "-W", "ignore", str(ROOT / "repro" / "repro_defects_b10a.py"), str(ROOT)], capture_output=True, text=True, timeout=900)
        d = json.loads(p.stdout)
        self.assertEqual(d["n_bad"], 0, {k: v for k, v in d["defects"].items() if v["bad"]})


class TestScenarios(unittest.TestCase):
    pass


def _mk(dz):
    def t(self):
        res, outs = CAP.run_dz(dz)
        bad = {k: v for k, v in res.items() if v["status"] == "FAIL"}
        self.assertEqual(bad, {}, dz)
    return t


for _dz in CAP.CONCEPT:
    setattr(TestScenarios, f"test_{_dz}", _mk(_dz))


class TestLevels(unittest.TestCase):
    def test_levels_from_execution_not_declaration(self):
        import service_b09 as S9
        sup = S9.support_table()
        for k, v in sup.items():
            if v["level"] != "L0":
                self.assertTrue(str(v["level_basis"]).startswith("실행 결과("), k)
            self.assertNotEqual(v["level"], "L4", k)

    def test_iron_deficiency_not_l3_without_differential_knowledge(self):
        import service_b09 as S9
        self.assertEqual(S9.support_table()["MM:IRON_DEFICIENCY"]["level"], "L2")


if __name__ == "__main__":
    unittest.main()


class TestInterpreterDefenseInDepth(unittest.TestCase):
    """서비스 입력 단계 충돌 처리를 거치지 않고(사례에 직접 넣어) 해석기만으로도 같은 시각 충돌을 세지 않는지 — 이중 방어(변이 M4 검출용)."""

    def test_same_time_conflict_not_counted_in_interpreter(self):
        import cases_b09 as CB
        import service_b09 as S9
        case = S9.to_case(CB.req("제2형 당뇨병"))
        c = S9.S8._dt(CB.D1)
        a = S9.S8._dt(CB.D1A)
        for i, v in enumerate((5.0, 7.0)):
            case["items"].append({"kind": "LAB", "rid": f"Z{i}", "code": "LOINC:4548-4", "value": v, "unit": "%", "collected_at": c, "available_at": a, "ref": None,
                                  "method": None, "specimen_id": None, "corrects": None, "patient": None})
        case["items"].append({"kind": "LAB", "rid": "Z9", "code": "LOINC:1558-6", "value": 140, "unit": "mg/dL", "collected_at": c, "available_at": a, "ref": None,
                              "method": None, "specimen_id": None, "corrects": None, "patient": None})
        v, r, blocked = S9._run(case)
        st = v["reviews"][0]["existence"]["status"]
        self.assertFalse(st.startswith("CRITERIA_MET"), st)
        self.assertIn("CONFLICTING_SAME_TIME", str((r.get("b09_findings") or {}).get("dm_two_abnormal_results")))
