"""BASE-12D 시험: 새 계층 원칙(하드코딩 금지·출처 대조·이전 단계 무수정·문맥 복원·대응표 규칙)."""
from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b12dpaths  # noqa: E402,F401
import suspicion_b11 as Q11  # noqa: E402
import suspicion_b12d as B  # noqa: E402

PY = sys.executable


class TestNoHardcode(unittest.TestCase):
    def test_layer_code_has_no_disease_ids(self):
        for f in ("suspicion_b12d.py", "service_b12d.py"):
            src = (HERE / f).read_text(encoding="utf-8")
            code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#"))
            code = re.sub(r'""".*?"""', "", code, flags=re.S)
            self.assertFalse(re.findall(r"MM:[A-Z_]+", code), f)
            for w in ("PNEUMONIA", "MYOCARDIAL", "HEART_FAILURE", "ANEMIA", "폐렴", "심근경색", "심부전", "빈혈"):
                self.assertNotIn(w, code, f)


class TestSources(unittest.TestCase):
    def test_all_quotes_verified(self):
        rep = B.validate(B._load("suspicion_b12d.yaml"))
        self.assertTrue(rep)
        self.assertTrue(all(v == "VERIFIED" for v in rep.values()), rep)

    def test_bad_quote_rejected(self):
        k = B._load("suspicion_b12d.yaml")
        dz = next(iter(k["add"]))
        k["add"][dz]["supporting"][0]["source"] = dict(k["add"][dz]["supporting"][0]["source"], quote="this sentence is not in the source text xyz")
        with self.assertRaises(B.B12DKnowledgeError):
            B.validate(k)

    def test_new_concept_rejected(self):
        k = B._load("suspicion_b12d.yaml")
        k["add"]["MM:NOT_A_KNOWN_CONCEPT"] = k["add"][next(iter(k["add"]))]
        with self.assertRaises(B.B12DKnowledgeError):
            B.validate(k)


class TestLayer(unittest.TestCase):
    def test_active_restores(self):
        import review_b09 as RV
        k0, l0 = Q11.knowledge, RV.lit_status
        with B.active():
            self.assertIsNot(Q11.knowledge, k0)
        self.assertIs(Q11.knowledge, k0)
        self.assertIs(RV.lit_status, l0)

    def test_base_knowledge_object_unchanged(self):
        before = {dz: len(d.get("supporting") or []) for dz, d in Q11.knowledge()["diseases"].items()}
        B.merged()
        after = {dz: len(d.get("supporting") or []) for dz, d in Q11.knowledge()["diseases"].items()}
        self.assertEqual(before, after)

    def test_mixed_questions_not_on_narrow_codes(self):
        m = B.evidence_map()["binary"]
        for e in ("E_67", "E_89", "E_174", "E_175", "E_217", "E_13"):
            self.assertTrue(all(c.startswith("B12D:") for c in m[e]["codes"]), e)

    def test_positive_only_and_common_keys(self):
        r = B.map_tokens(["E_91", "E_201", "E_55_@_V_101", "E_57_@_V_121"])
        self.assertIn("B12D:FEVER", r["b12d"])
        self.assertIn("B12D:PAIN_SITE_JAW", r["b12d"])
        r2 = B.map_tokens(["E_91", "E_201"], keys={"E_201"})
        self.assertEqual(r2["b12d"], set())


class TestPreviousStagesUnchanged(unittest.TestCase):
    def test_freeze_checks(self):
        for d, t in (("base10b_general", "tools/freeze_b10b.py"), ("base11_combo", "tools/freeze_b11.py")):
            p = subprocess.run([PY, "-I", "-B", "-W", "ignore", t, "--check"], cwd=str(HERE.parent / d), capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, d + p.stdout[-500:] + p.stderr[-500:])


if __name__ == "__main__":
    unittest.main()
