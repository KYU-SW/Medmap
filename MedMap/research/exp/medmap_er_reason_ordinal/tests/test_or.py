"""합성 단위 테스트(환자 자료 없음): 단조성 보정, 확률 합 1·음수 없음, 동점 규칙, 학습 겹 한정 변환기, BASE 설정 동일,
부트스트랩 재표본이 er3_eval 과 동일, 저장·재로드 동일, 판정 규칙."""
import sys
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import or1_run as RUN  # noqa: E402
from or_common import BL, EV, PairedBoot, err_type  # noqa: E402
from or_model import CUTS, CumulativeBinaryOrdinal, argmax_score, cum_to_probs, pava_nonincreasing  # noqa: E402

SC = (-2, -1, 0, 1, 2)
WORDS = {-2: "strongly against", -1: "slightly against", 0: "neutral unrelated", 1: "slightly supports", 2: "strongly supports"}


def synth(n=300, seed=0):
    rng = np.random.default_rng(seed)
    cands = ["sepsis", "pneumonia", "pulmonary embolism", "appendicitis"]
    rows = []
    for i in range(n):
        s = int(rng.choice(SC))
        rows.append({"candidate": cands[i % 4], "evidence": f"{WORDS[s]} {cands[i % 4]} finding{i % 7}", "y": s, "patientdurablekey": f"p{i // 3}",
                     "encounterkey": f"e{i // 3}", "row": i, "ev_has_final": False})
    return pd.DataFrame(rows)


class TestMonotone(unittest.TestCase):
    def test_pava_nonincreasing_and_probs(self):
        rng = np.random.default_rng(1)
        q = rng.random((500, 4))
        f = pava_nonincreasing(q)
        self.assertTrue((np.diff(f, axis=1) <= 1e-12).all())
        P = cum_to_probs(f)
        self.assertTrue((P >= 0).all())
        self.assertTrue(np.allclose(P.sum(1), 1.0))
        # 이미 단조이면 그대로
        g = np.sort(q, axis=1)[:, ::-1]
        self.assertTrue(np.allclose(pava_nonincreasing(g), g))

    def test_pava_known_case(self):
        self.assertTrue(np.allclose(pava_nonincreasing(np.array([[0.9, 0.5, 0.7, 0.1]])), [[0.9, 0.6, 0.6, 0.1]]))
        self.assertTrue(np.allclose(pava_nonincreasing(np.array([[0.2, 0.4, 0.6, 0.8]])), [[0.5, 0.5, 0.5, 0.5]]))

    def test_tie_rule_more_negative(self):
        P = np.array([[0.3, 0.3, 0.2, 0.1, 0.1], [0.1, 0.1, 0.2, 0.3, 0.3], [0, 0, 1, 0, 0]])
        self.assertEqual(list(argmax_score(P)), [-2, 1, 0])


class TestModel(unittest.TestCase):
    def setUp(self):
        self.df = synth()
        self.tr, self.te = self.df.iloc[:240], self.df.iloc[240:].copy()

    def test_same_transformer_and_settings(self):
        base = BL.make_model(RUN.INPUTS).fit(self.tr, self.tr["y"])
        o = CumulativeBinaryOrdinal(base.named_steps["feat"], BL.LR).fit(self.tr, self.tr["y"])
        self.assertIs(o.feat, base.named_steps["feat"])
        for c in CUTS:
            p = o.clfs[c].get_params()
            for k, v in BL.LR.items():
                self.assertEqual(p[k], v)
        self.assertEqual(BL.TFIDF["ngram_range"], (1, 2))
        self.assertEqual(BL.LR, {"C": 1.0, "solver": "lbfgs", "max_iter": 5000})

    def test_vocab_train_only_and_probs_valid(self):
        base = BL.make_model(RUN.INPUTS).fit(self.tr, self.tr["y"])
        o = CumulativeBinaryOrdinal(base.named_steps["feat"], BL.LR).fit(self.tr, self.tr["y"])
        self.te["evidence"] = "zzunseenword " + self.te["evidence"]
        self.assertNotIn("zzunseenword", base.named_steps["feat"].named_transformers_["evidence"].vocabulary_)
        P, raw, q = o.predict_proba(self.te)
        self.assertTrue((P >= 0).all() and np.allclose(P.sum(1), 1))
        self.assertTrue((np.diff(q, axis=1) <= 1e-12).all())
        self.assertTrue(set(o.predict(self.te)) <= set(SC))

    def test_learns_signal(self):
        base = BL.make_model(RUN.INPUTS).fit(self.tr, self.tr["y"])
        o = CumulativeBinaryOrdinal(base.named_steps["feat"], BL.LR).fit(self.tr, self.tr["y"])
        self.assertGreater((o.predict(self.te) == self.te["y"].to_numpy()).mean(), 0.6)

    def test_one_class_boundary_raises(self):
        tr = self.tr.copy()
        tr["y"] = 2
        base = BL.make_model(RUN.INPUTS)
        tr2 = tr.copy()
        tr2.loc[tr2.index[:5], "y"] = -2
        base.fit(tr2, tr2["y"])
        with self.assertRaises(ValueError):
            CumulativeBinaryOrdinal(base.named_steps["feat"], BL.LR).fit(tr, tr["y"])

    def test_run_cv_fold_separation_and_reload(self):
        R = pl.from_pandas(self.df)
        R = R.with_columns(fold=pl.col("patientdurablekey").map_elements(lambda p: EV.patient_fold(p, 5, "T"), return_dtype=pl.Int64))
        o = RUN.run_cv(R, keep_models=True)
        self.assertEqual(len(o["models"]), 5)
        self.assertTrue(np.array_equal(o["pred_base"], argmax_score(o["P_base"])))
        # 같은 환자 → 같은 겹
        g = R.group_by("patientdurablekey").agg(pl.col("fold").n_unique())
        self.assertEqual(int(g["fold"].max()), 1)
        # 시험 행이 해당 겹 모델 학습에 쓰이지 않음: 겹 k 모델의 TF-IDF 어휘에 겹 k 에만 있는 단어가 없어야 함
        df = self.df.copy()
        df.loc[R["fold"].to_numpy() == 0, "evidence"] = df.loc[R["fold"].to_numpy() == 0, "evidence"] + " onlyinfoldzero"
        R2 = pl.from_pandas(df).with_columns(fold=R["fold"])
        o2 = RUN.run_cv(R2, keep_models=True)
        v0 = o2["models"][0]["base"].named_steps["feat"].named_transformers_["evidence"].vocabulary_
        self.assertFalse(any("onlyinfoldzero" in t for t in v0))
        with tempfile.TemporaryDirectory() as d:
            res = RUN.synthetic_reload_check(o["models"], Path(d))
            self.assertTrue(res["all_equal"])
            self.assertTrue(all(r["shared_transformer_after_load"] for r in res["folds"]))
            self.assertIn("ordinal", joblib.load(Path(d) / "fold0.joblib"))
        o3 = RUN.run_cv(R)
        self.assertTrue(np.array_equal(o["P_ord"], o3["P_ord"]))          # 결정론


class TestStats(unittest.TestCase):
    def test_pairedboot_matches_er3_eval(self):
        rng = np.random.default_rng(3)
        n = 400
        pats = [f"p{i // 4}" for i in range(n)]
        y = [int(v) for v in rng.choice(SC, n)]
        a, b = [int(v) for v in rng.choice(SC, n)], [int(v) for v in rng.choice(SC, n)]
        ref = EV.paired_cluster_bootstrap(y, a, b, pats, "mae_among_answered", 300, 7)
        pb = PairedBoot(pats, 300, 7)
        ra, rb = RUN.rates(y, a), RUN.rates(y, b)
        d = pb.diff(*ra["mae"], *rb["mae"])
        self.assertTrue(np.allclose(ref["ci95"], d["ci95"], atol=1e-12))
        self.assertAlmostEqual(ref["diff"], d["diff"], places=12)
        ref2 = EV.paired_cluster_bootstrap(y, a, b, pats, "exact_of_all(보류=오답)", 300, 7)
        self.assertTrue(np.allclose(ref2["ci95"], pb.diff(*ra["exact"], *rb["exact"])["ci95"], atol=1e-12))

    def test_numpy_int_inputs_converted(self):
        y = np.array([-2, 0, 1, 2] * 10)
        self.assertEqual(RUN.ints(y)[:4], [-2, 0, 1, 2])
        self.assertIsInstance(RUN.ints(y)[0], int)
        EV.metrics(RUN.ints(y), RUN.ints(y))

    def test_rates_partition_errors(self):
        rng = np.random.default_rng(5)
        y, p = rng.choice(SC, 1000), rng.choice(SC, 1000)
        r = RUN.rates(y, p)
        tot = r["reversal_of_all"][0] + r["strength_of_all"][0] + r["zero_confusion_of_all"][0] + r["exact"][0]
        self.assertTrue(np.allclose(tot, 1.0))
        types = [err_type(int(a), int(b)) for a, b in zip(y, p)]
        self.assertEqual(int(r["reversal_of_all"][0].sum()), types.count("방향 반대"))
        self.assertEqual(int(r["strength_of_all"][0].sum()), types.count("강도"))
        self.assertEqual(int(r["zero_confusion_of_all"][0].sum()), types.count("변화 없음 혼동"))

    def test_verdict_and_agree(self):
        v = RUN.verdict_lower_better
        self.assertTrue(v([-0.2, -0.01]).startswith("개선"))
        self.assertTrue(v([0.01, 0.2]).startswith("악화"))
        self.assertTrue(v([-0.1, 0.1]).startswith("차이 불확실"))
        vp = RUN.verdict_primary
        self.assertTrue(vp(-0.06, [-0.1, -0.02]).startswith("개선"))
        self.assertTrue(vp(-0.05, [-0.1, -0.02]).startswith("개선"))
        self.assertTrue(vp(-0.014, [-0.024, -0.005]).startswith("통계적으로만"))
        self.assertTrue(vp(0.02, [0.01, 0.03]).startswith("악화"))
        self.assertTrue(vp(-0.02, [-0.05, 0.01]).startswith("차이 불확실"))
        imp, unc, wor, stat = vp(-0.1, [-0.2, -0.05]), vp(0, [-0.1, 0.1]), vp(0.1, [0.05, 0.2]), vp(-0.01, [-0.02, -0.001])
        self.assertTrue(RUN.agree_rule(imp, [imp] * 6 + [unc] * 4, 10))
        self.assertFalse(RUN.agree_rule(imp, [imp] * 5 + [stat] * 5, 10))           # 통계적으로만은 개선으로 세지 않음
        self.assertFalse(RUN.agree_rule(unc, [wor] * 6 + [unc] * 4, 10))
        self.assertTrue(RUN.agree_rule(unc, [imp] * 5 + [wor] * 5, 10))
        self.assertTrue(RUN.agree_rule(stat, [stat] * 6 + [imp] * 4, 10))

    def test_case_uses_final_verdict(self):
        imp = RUN.verdict_primary(-0.1, [-0.2, -0.05])
        self.assertTrue(RUN.decide_case(RUN.final_verdict(imp, False), [0.01, 0.05], True).startswith("CASE C — 분할 민감"))
        self.assertTrue(RUN.decide_case(RUN.final_verdict(imp, True), [0.01, 0.05], True).startswith("CASE B"))
        self.assertTrue(RUN.decide_case(RUN.final_verdict(imp, True), [-0.01, 0.05], True).startswith("CASE A"))
        self.assertTrue(RUN.decide_case(RUN.final_verdict(imp, True), [-0.01, 0.05], False).startswith("CASE E"))
        stat = RUN.verdict_primary(-0.01, [-0.02, -0.001])
        self.assertTrue(RUN.decide_case(stat, None, True).startswith("CASE C — 통계적으로만"))
        self.assertTrue(RUN.decide_case(RUN.verdict_primary(0.1, [0.05, 0.2]), None, True).startswith("CASE D"))

    def test_bundle_blocks_subtraction(self):
        self.assertIn("note", RUN.bundle({"a": 3, "b": 70, "c": 4}))
        self.assertIn("note", RUN.bundle({"a": 3, "b": 74}))                          # 합 77 공개 + 한 칸 → 묶음 봉인
        self.assertEqual(RUN.bundle({"a": 0, "b": 77}), {"a": 0, "b": 77})
        self.assertEqual(RUN.bundle({"a": 10, "b": 67}), {"a": 10, "b": 67})

    def test_error_profile_masks_small(self):
        y = np.array([0] * 20 + [1] * 20 + [-1] * 20)
        p = np.array([0] * 3 + [1] * 17 + [1] * 20 + [-1] * 20)
        pub, sealed = RUN.error_profile(y, p)
        self.assertEqual(sealed["zero"]["zero_hit"], 3)
        self.assertEqual(pub["zero_recall"], "<10건")
        self.assertIn("note", pub["zero_detail"])                                   # 0점 세부 묶음 봉인 → 20−17 역산 불가
        self.assertNotIn("errors", pub)                                              # 오답 수 정확값 비공개
        # 3×3 에 작은 칸(0→0 =3)이 있으면 3×3 을 다시 정하는 세부 전부 봉인
        self.assertIn("note", pub["confusion3(행=정답 방향, 열=예측 방향)"])
        for k in ("strength_confusions", "reversal_by_side"):
            self.assertIn("note", pub[k])
        self.assertIsInstance(pub["per_score"], str)

    def test_error_profile_public_when_large(self):
        rng = np.random.default_rng(9)
        y = rng.choice(SC, 3000)
        p = rng.choice(SC, 3000)
        pub, _ = RUN.error_profile(y, p)
        self.assertNotIn("note", pub["zero_detail"])
        self.assertEqual(sum(pub["zero_detail"][k] for k in ("zero_hit", "zero_to_+1", "zero_to_-1", "zero_to_±2")), pub["gold_zero_rows"])


class TestMainSynthetic(unittest.TestCase):
    """main() 전 구간을 합성 자료로 실행(실제 ER-REASON 미사용). 정확 재현 경로와 재현 실패 경로."""

    def _setup(self, d: Path, corrupt: bool):
        import json
        import types
        df = synth(n=300, seed=4)
        df["summary"] = "LEAK " + df["y"].astype(str)                                 # 입력에 쓰이면 안 되는 열
        R = pl.from_pandas(df)
        n = R.height
        fake = types.SimpleNamespace(**{k: getattr(BL, k) for k in ("K", "SALT", "LR", "TFIDF", "make_model", "with_folds", "confusion3")})
        fake.load = lambda: R
        fake.OUT = d / "bl_out"
        (fake.OUT / "s0_X").mkdir(parents=True)
        (fake.OUT / "s0_X" / "s0_preaudit.json").write_text(json.dumps({"rows_linked": n, "rows_total": n + 5}))
        Rf = BL.with_folds(R, BL.SALT)
        o = RUN.run_cv(Rf)
        pred = o["pred_base_predict"].copy()
        if corrupt:
            pred[0] = 2 if pred[0] != 2 else -2
        (d / "old").mkdir()
        pl.DataFrame({"row": Rf["row"], "patientdurablekey": Rf["patientdurablekey"], "fold": Rf["fold"], "y": Rf["y"], "pred_D": pred}).write_parquet(d / "old" / "predictions.parquet")
        (d / "pub.json").write_text(json.dumps({"methods": {"A": {"mae": 1.3}, "B": {"mae": 1.3}}}))
        self.patch = {"BL": fake, "OUT": d / "out", "OR_SEALED": d / "sealed", "BL_SEALED_RUN": d / "old", "BL_PUBLIC": d / "pub.json", "PRE_RUN": "X",
                      "N_ROWS": n, "NREP": 2, "NBOOT": 200}
        self.saved = {k: getattr(RUN, k) for k in self.patch}
        for k, v in self.patch.items():
            setattr(RUN, k, v)

    def tearDown(self):
        for k, v in getattr(self, "saved", {}).items():
            setattr(RUN, k, v)

    def _run(self, corrupt):
        import json
        import os
        import stat
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self._setup(d, corrupt)
            RUN.main("T1")
            res = json.loads((d / "out" / "s1_T1" / "s1_ordinal.json").read_text())
            sealed = d / "sealed" / "s1_T1"
            for f in ("predictions.parquet", "config.json", "s1_unmasked.json", "models/fold0.joblib"):
                self.assertEqual(stat.S_IMODE(os.stat(sealed / f).st_mode), 0o600, f)
            self.assertEqual(stat.S_IMODE(os.stat(sealed).st_mode), 0o700)
            with self.assertRaises(SystemExit):
                RUN.main("T1")                                                       # 같은 RUN_ID 재실행 거부
            txt = (d / "out" / "s1_T1" / "s1_ordinal.json").read_text()
            self.assertNotIn("LEAK", txt)
            self.assertNotIn("patientdurablekey", json.dumps(res["reproduction"]))
            return res

    def test_main_exact(self):
        res = self._run(False)
        self.assertEqual(res["reproduction"]["status"], "REPRODUCED_EXACT")
        self.assertTrue(res["determinism_two_runs"]["PASS"])
        self.assertTrue(res["saved_model_reload"]["all_equal"])
        self.assertTrue(res["primary"]["bootstrap_identical_to_er3_eval"])
        self.assertFalse(res["case"].startswith("CASE E"))
        self.assertTrue(res["primary"]["comparison_scope"].startswith("006 D 정확 재현"))
        fv = res["final_verdict"]
        self.assertTrue(res["case"].startswith("CASE C") or fv.startswith("개선") or fv.startswith("악화"))

    def test_main_reproduction_failed(self):
        res = self._run(True)
        self.assertEqual(res["reproduction"]["status"], "REPRODUCTION_FAILED")
        self.assertTrue(res["case"].startswith("CASE E"))
        self.assertTrue(res["primary"]["comparison_scope"].startswith("REPRODUCTION_FAILED"))
        self.assertEqual(res["reproduction"]["mismatch_rows_vs_006"], "<10")

if __name__ == "__main__":
    unittest.main()
