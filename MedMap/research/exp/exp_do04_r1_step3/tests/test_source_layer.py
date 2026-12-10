"""원천/추출 상태 분류 시험(합성 원천 테이블, 기대는 src/synth.py 에 실행 전 고정)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
sys.path.insert(0, str(_paths.EXP / "exp_do04b_fix"))
import _common  # noqa: E402,F401
import run_04r1_v3 as V3  # noqa: E402
_CX = V3.CtxR2()
from src import synth, build, availability as AV  # noqa: E402

PASS = ("AVAILABLE", "RULE_MISSING")
# 사전 기대 정의 오류(기대를 고치지 않고 기록): SBP 는 02B 개념이 없지만 원 사건이 검사 사양(LOINC 8480-6, 해석 규칙 PRESERVE)에 연결됨 → 규칙 부족
KNOWN_EXPECTATION_ERRORS = {("syn_src1", "v2", "SBP"): "RULE_MISSING", ("syn_src6", "v2", "SBP"): "RULE_MISSING"}


class SourceLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cx = _CX

    def _run(self, p, mode):
        case, extra, audit = build.struct_case(p, mode)
        T = p["t1"]
        rec = build.record(self.cx, case, extra, T, "MAP-04A", False, mode)
        kb, s = self.cx.K["K1"]
        res = self.cx.EF.evaluate(kb, s, rec, "04B-B0")[0]
        return {it: AV.classify(it, audit, rec, T, kb, res, mode) for it in AV.ITEMS}

    def test_expected_statuses(self):
        for p, exp in synth.cohort():
            for key, mode in (("T1", "v2"), ("T1_01a", "01a")):
                got = self._run(p, mode)
                for it, want in exp.get(key, {}).items():
                    with self.subTest(patient=p["key"], mode=mode, item=it):
                        st = got[it][0]
                        k = (p["key"], mode, it)
                        if k in KNOWN_EXPECTATION_ERRORS:
                            self.assertEqual(st, KNOWN_EXPECTATION_ERRORS[k])
                        elif want == "PASS":
                            self.assertIn(st, PASS)
                        else:
                            self.assertEqual(st, want, got[it][1])

    def test_unchecked(self):
        p, _ = synth.cohort()[0]
        case, extra, audit = build.struct_case(p, "v2")
        rec = build.record(self.cx, case, extra, p["t1"], "MAP-04A", False, "v2")
        kb, s = self.cx.K["K1"]
        res = self.cx.EF.evaluate(kb, s, rec, "04B-B0")[0]
        self.assertEqual({AV.classify(it, None, rec, p["t1"], kb, res, "v2", tables_checked=False)[0] for it in AV.ITEMS}, {"SOURCE_UNCHECKED"})


if __name__ == "__main__":
    unittest.main()
