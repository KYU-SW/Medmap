"""합성 단위 테스트(환자 자료 없음): 겹 분리, 학습 겹 한정 적합, 음성 대조, 같은 모델 설정."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import bl1_models as M  # noqa: E402
from bl_common import EV  # noqa: E402


def synth(n=200, seed=0):
    rng = np.random.default_rng(seed)
    cands = ["sepsis", "pneumonia", "pulmonary embolism", "appendicitis"]
    rows = []
    for i in range(n):
        c = cands[i % 4]
        good = rng.random() < 0.5
        rows.append({"candidate": c, "evidence": ("strongly supports " if good else "argues against ") + c, "y": 2 if good else -2, "pat": f"p{i // 2}"})
    return pd.DataFrame(rows)


class TestModels(unittest.TestCase):
    def test_same_settings_and_inputs(self):
        c, d = M.make_model(["candidate"]), M.make_model(["candidate", "evidence"])
        self.assertEqual(c.named_steps["clf"].get_params(), d.named_steps["clf"].get_params())
        self.assertEqual([t[0] for t in d.named_steps["feat"].transformers], ["candidate", "evidence"])
        self.assertEqual(M.TFIDF["ngram_range"], (1, 2))

    def test_vocab_from_train_only(self):
        df = synth()
        tr, te = df.iloc[:150], df.iloc[150:].copy()
        te["evidence"] = "zzunseenword " + te["evidence"]
        m = M.make_model(["candidate", "evidence"]).fit(tr, tr["y"])
        self.assertNotIn("zzunseenword", m.named_steps["feat"].named_transformers_["evidence"].vocabulary_)
        m.predict(te)                                                                # 처음 보는 단어가 있어도 예측 가능(무시됨)

    def test_evidence_signal_and_shuffle_control(self):
        df = synth(400, 1)
        tr, te = df.iloc[:300], df.iloc[300:].copy()
        c = M.make_model(["candidate"]).fit(tr, tr["y"]).predict(te)
        dm = M.make_model(["candidate", "evidence"]).fit(tr, tr["y"])
        d = dm.predict(te)
        sh = te.copy()
        sh["evidence"] = sh["evidence"].to_numpy()[np.random.default_rng(3).permutation(len(sh))]
        s = dm.predict(sh)
        acc = lambda p: float(np.mean(p == te["y"].to_numpy()))  # noqa: E731
        self.assertGreater(acc(d), acc(c) + 0.3)                                     # 근거에 신호가 있으면 D > C
        self.assertLess(acc(s), acc(d) - 0.3)                                        # 섞으면 신호 사라짐

    def test_patient_folds_disjoint(self):
        df = synth()
        f = [EV.patient_fold(p, M.K) for p in df["pat"]]
        o = EV.fold_overlap(list(df["pat"]), list(df["pat"]), M.K)
        self.assertEqual(o["patients_in_multiple_folds"], 0)
        self.assertEqual(sum(o["rows_per_fold"]), len(df))
        self.assertEqual(len(set(f)), M.K)

    def test_run_cv_path(self):
        import polars as pl
        df = synth(300, 2)
        R = pl.DataFrame({"row": list(range(len(df))), "patientdurablekey": list(df["pat"]), "encounterkey": list(df["pat"]), "candidate": list(df["candidate"]),
                          "evidence": list(df["evidence"]), "y": [int(v) for v in df["y"]], "cand_n": list(df["candidate"])})
        R = M.with_folds(R, "test")
        pred, perms, info = M.run_cv(R, nperm=3)
        self.assertTrue(all(isinstance(v, int) for p in pred.values() for v in p))                  # 모든 행이 정확히 한 번 예측됨(None 없음)
        self.assertEqual(sum(int(f["test_rows"]) for f in info), R.height)
        self.assertEqual(len(perms), 3)
        acc = lambda p: np.mean(np.array(p) == R["y"].to_numpy())  # noqa: E731
        self.assertGreater(acc(pred["D"]), acc(pred["C"]))
        self.assertLess(np.mean([acc(q) for q in perms]), acc(pred["D"]))

    def test_masking_helpers(self):
        self.assertEqual((M.masked_rate(5, 100), M.masked_rate(95, 100), M.masked_rate(50, 100)), ("<10건", "<10건", 0.5))
        self.assertIn("note", M.confusion3([2, -1, 0], [2, -1, 0]))                                  # 작은 칸 → 미공개
        big = M.confusion3([2] * 20 + [-1] * 20 + [0] * 20, [2] * 20 + [-1] * 20 + [0] * 20)
        self.assertEqual(big["증가"]["증가"], 20)
        self.assertEqual(M.verdict([0.01, 0.05])[:2], "개선")
        self.assertEqual(M.verdict([-0.02, 0.05])[:5], "차이 불확")
        self.assertTrue(M.agree_rule("개선(…)", 6, 0))
        self.assertFalse(M.agree_rule("개선(…)", 5, 0))                                              # 과반 = 엄격히 >5
        self.assertFalse(M.agree_rule("차이 불확실(…)", 0, 8))                                         # 반복 과반이 악화면 불일치
        self.assertTrue(M.agree_rule("차이 불확실(…)", 3, 2))


if __name__ == "__main__":
    unittest.main()
