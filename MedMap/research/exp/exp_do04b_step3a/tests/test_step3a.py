"""STEP 3-A 테스트(합성 전용). 실행: cd exp_do04b_step3a && ~/ai_env/bin/python -I -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import _paths  # noqa: E402,F401
import regression as RG  # noqa: E402
import repro_fired as RFD  # noqa: E402
from md04bfix import kb_fix as KF, engine_fix as EF  # noqa: E402
from mdtemp import compare_t as CT, inc_t as IT  # noqa: E402
from mdr2 import pipeline_r2 as P2  # noqa: E402
from md3a import engine3a as E3  # noqa: E402


class Selection(unittest.TestCase):
    def test_unit_states(self):
        for cid, mods, rec in RG.unit_cases():
            s = KF.KnowledgeStore(mods)
            r = RG.both(KF.build_kb(s), s, P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=rec.events)), IT.TempState())
            with self.subTest(case=cid):
                self.assertEqual(r["v2"], [])
                self.assertEqual(r["inc"], [])
                self.assertFalse(r["fb"])

    def test_old_b6s_failure_reproduced_on_conflict_units(self):
        bad = []
        for cid, mods, rec in RG.unit_cases():
            s = KF.KnowledgeStore(mods)
            r = RG.both(KF.build_kb(s), s, P2.interpret(SimpleNamespace(patient_id=rec.patient_id, as_of=rec.as_of, events=rec.events)), IT.TempState())
            if r["old_b6s"]:
                bad.append(cid.split()[0])
        self.assertEqual(sorted(bad), ["U05", "U08", "U09", "U13"])              # 수정 전 결함(보존)

    def test_mass_change_cases(self):
        rows = RFD.run(lambda kb, s, rec: E3.evaluate(kb, s, rec)[0], "after")
        self.assertTrue(all(not r["diff"] for r in rows))


if __name__ == "__main__":
    unittest.main()
