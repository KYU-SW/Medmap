"""합성 단위 테스트(실제 모델·환자 자료 없음): 로짓 분해 = predict_proba, 요약, 엄격 표현 가능 여부, OOV, 문장 세트 고정성, 판정 규칙 분기 경계."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(HERE))
import rc1_analyze as RC  # noqa: E402
import rc_rules as RU  # noqa: E402
import rc_sentences as SS  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "medmap_er_reason_baselines" / "src"))
import bl1_models as BL  # noqa: E402


def synth_pipe():
    rng = np.random.default_rng(0)
    words = {-2: "no embolism ruled out", -1: "unlikely mild", 0: "unrelated note", 1: "possible filling defect", 2: "acute pulmonary embolism confirmed"}
    rows = [{"candidate": "pulmonary embolism", "evidence": words[s] + f" w{i % 9}", "y": s} for i, s in enumerate(int(rng.choice(RC.SC)) for _ in range(300))]
    df = pd.DataFrame(rows)
    return BL.make_model(["candidate", "evidence"]).fit(df, df["y"])


class TModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.E = RC.Explainer(synth_pipe())

    def test_decomposition_matches_pipeline(self):
        for s in ("acute pulmonary embolism confirmed", "no embolism", "", "zzz unseen"):
            d = self.E.decompose(s)
            self.assertTrue(np.allclose(d["p_manual"], d["p_pipe"], atol=1e-9))
            self.assertTrue(np.allclose(d["intercept"] + d["cand"] + d["evid"], d["logit"]))
            self.assertEqual(RC.SC[int(d["p_pipe"].argmax())], d["pred_pipe"])

    def test_summary(self):
        s = RC.summarize([0.4, 0.1, 0.1, 0.2, 0.2])
        self.assertEqual((s["argmax"], s["p_increase"], s["median_score(탐색, 선택 근거 아님)"]), (-2, 0.4, -1))
        self.assertAlmostEqual(s["expected_score(탐색, 선택 근거 아님)"], -0.3)        # −0.8−0.1+0.2+0.4
        self.assertAlmostEqual(s["top1_minus_top2_prob"], 0.2)

    def test_strict_representable_and_oov(self):
        self.assertTrue(self.E.representable("filling defect"))
        self.assertTrue(self.E.representable("acute pulmonary embolism"))          # 구성 bigram 모두 존재
        self.assertFalse(self.E.representable("embolism confirmed defect"))        # 'confirmed defect' 없음
        self.assertFalse(self.E.representable("qqqq"))
        self.assertEqual(self.E.oov_share("acute pulmonary"), 0.0)
        self.assertEqual(self.E.oov_share("qqqq wwww"), 1.0)

    def test_buckets(self):
        self.assertEqual(RC.bucket(0.05), "+작음")
        self.assertEqual(RC.bucket(-0.3), "−중간")
        self.assertEqual(RC.bucket(2.0), "+큼")
        self.assertEqual(RC.qbin(0.6), "0.5~0.75")


class TSentences(unittest.TestCase):
    def test_fixed_and_refs(self):
        ids = [s[0] for s in SS.SENTENCES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(SS.R1, "CT pulmonary angiogram: no pulmonary embolism identified.")
        for sid, _, _, ref, _, _ in SS.SENTENCES:
            if ref:
                self.assertLess(ids.index(ref), ids.index(sid))
        for a, b in SS.NEG_PAIRS + SS.CONTROL_PAIRS + SS.NAME_PAIRS:
            self.assertIn(a, ids)
            self.assertIn(b, ids)
        self.assertTrue(set(SS.H3A_DENOM) <= set(ids) and set(SS.JITTER_SET) <= set(ids))
        self.assertFalse(set(SS.H3A_DENOM) & set(SS.JITTER_SET))                   # 불변 점검은 판정 분모에서 분리


class TRules(unittest.TestCase):
    def test_h7(self):
        self.assertEqual(RU.h7_implementation({"a": True, "b": True})[0], "CONTRADICTED")
        self.assertEqual(RU.h7_implementation({"a": True, "b": False})[0], "SUPPORTED")
        self.assertEqual(RU.h7_implementation({"a": "yes"})[0], "SUPPORTED")          # 참(True)만 통과

    def test_h6(self):
        self.assertEqual(RU.h6_argmax_masking(-2, -2, 0.10, -0.10), "SUPPORTED")
        self.assertEqual(RU.h6_argmax_masking(-2, -2, 0.099, -0.2), "INCONCLUSIVE")
        self.assertEqual(RU.h6_argmax_masking(-2, -2, 0.04, -0.04), "CONTRADICTED")
        self.assertEqual(RU.h6_argmax_masking(-2, 1, 0.3, -0.3), "INCONCLUSIVE")
        self.assertEqual(RU.h6_argmax_masking(-2, -2, 0.15, -0.02), "INCONCLUSIVE")       # P(−2) 조건도 필요(변이 검사에서 발견)

    def test_h5_not_tautological(self):
        self.assertEqual(RU.h5_prior_tilt(1.0, 0.5, -0.4, True), "SUPPORTED")
        self.assertEqual(RU.h5_prior_tilt(1.0, 0.5, +0.4, True), "INCONCLUSIVE")       # 근거도 1위 쪽 → 사전 기울기 단독 아님
        self.assertEqual(RU.h5_prior_tilt(1.0, 0.5, -0.4, False), "INCONCLUSIVE")
        self.assertEqual(RU.h5_prior_tilt(0.2, 0.1, -0.5, True), "INCONCLUSIVE")       # 근거가 더 큼(1위 정의상 total≥0 아니면 생기지 않지만 경계 확인)
        self.assertEqual(RU.h5_prior_tilt(-0.3, 0.1, 0.5, True), "CONTRADICTED")

    def test_h3a(self):
        self.assertEqual(RU.h3a_insensitivity([True] * 8 + [False] * 2)[0], "SUPPORTED")
        self.assertEqual(RU.h3a_insensitivity([True] * 7 + [False] * 3)[0], "INCONCLUSIVE")
        self.assertEqual(RU.h3a_insensitivity([True] * 5 + [False] * 5)[0], "CONTRADICTED")
        self.assertEqual(RU.h3a_insensitivity([])[0], "NOT_EVALUATED")

    def test_h1_uses_control(self):
        self.assertEqual(RU.h1_negation_response([0.01, 0.02], [0.1]), "SUPPORTED")
        self.assertEqual(RU.h1_negation_response([0.01, 0.02], [0.005]), "INCONCLUSIVE")   # 전반 둔감 — 대조보다 작지 않음
        self.assertEqual(RU.h1_negation_response([0.2, 0.3], [0.1]), "CONTRADICTED")
        self.assertEqual(RU.h1_negation_response([0.2, 0.3], [0.4]), "INCONCLUSIVE")

    def test_h2_h4(self):
        self.assertEqual(RU.h2_designated_expression(-0.1), "SUPPORTED")
        self.assertEqual(RU.h2_designated_expression(0.0), "SUPPORTED")
        self.assertEqual(RU.h2_designated_expression(0.05), "INCONCLUSIVE")
        self.assertEqual(RU.h2_designated_expression(0.2), "CONTRADICTED")
        self.assertEqual(RU.h2_designated_expression(None), "NOT_EVALUATED")
        self.assertEqual(RU.h4_vocab_shift(0.9, 0.8, 0.5, 0.6, 0.2, 0.2), "SUPPORTED")
        self.assertEqual(RU.h4_vocab_shift(0.1, 0.1, 0.5, 0.6, 0.2, 0.2), "CONTRADICTED")
        self.assertEqual(RU.h4_vocab_shift(0.9, 0.1, 0.5, 0.6, 0.2, 0.2), "INCONCLUSIVE")
        self.assertEqual(RU.h4_vocab_shift(None, 0.1, 0.5, 0.6, 0.2, 0.2), "NOT_EVALUATED")



class TMainHelpers(unittest.TestCase):
    """2차 심사 MAJOR 1: main 안 계산(H2 집합·특징군 합·가림 분기)을 합성 파이프로 검증."""

    @classmethod
    def setUpClass(cls):
        cls.E = RC.Explainer(synth_pipe())

    def test_r2_only_excludes_disease_and_shared(self):
        x1 = self.E.decompose("no embolism ruled out")["x"]
        x2 = self.E.decompose("possible filling defect pulmonary embolism")["x"]
        names = [str(self.E.names[j]) for j in RC.r2_only_features(self.E, x1, x2)]
        self.assertTrue(names)
        self.assertFalse(any("pulmonary" in n or "embolism" in n for n in names))
        self.assertTrue(all(n.startswith("evidence__") for n in names))
        g = RC.feature_group_sums(self.E, x1, x2)
        self.assertEqual(set(g), {"R2_only", "R1_only", "shared_reweight", "candidate"})
        self.assertAlmostEqual(g["candidate"], 0.0)                                  # 후보 블록 동일

    def test_apply_mask_path(self):
        dec = {k: {RC.K_MARGIN: {"top": -2, "runner_up": 1, "intercept": "+작음", "candidate": "+중간", "evidence": "−작음", "total": "+작음"},
                   RC.K_C: {"intercept": "0작음", "candidate": "−큼", "evidence": "+작음"}} for k in ("R1", "R2", "EMPTY")}
        H = {RC.H5_NAME: {"verdict": "SUPPORTED", "note": "근거 없음 예측이 R2 와 같음 True"}, RC.H3A_NAME: {"verdict": "SUPPORTED", "note": "근거 없음과 같은 argmax"}}
        d2, H2 = RC.apply_mask(dec, H, True)
        self.assertNotIn("EMPTY", d2)
        self.assertEqual(d2["R2"][RC.K_MARGIN]["candidate"], "가림")
        self.assertEqual(d2["R1"][RC.K_C]["candidate"], "가림")
        self.assertNotIn("R2 와 같음", H2[RC.H5_NAME]["note"])
        self.assertEqual(dec["R2"][RC.K_MARGIN]["candidate"], "+중간")               # 입력 객체는 바뀌지 않음
        self.assertEqual(H2[RC.H5_NAME]["verdict"], "SUPPORTED")
        d3, _ = RC.apply_mask(dec, H, False)
        self.assertIn("EMPTY", d3)

    def test_h4_min_n(self):
        self.assertEqual(RU.h4_vocab_shift(0.9, 0.8, 0.5, 0.6, 0.2, 0.2, 29, 100), "NOT_EVALUATED")
        self.assertEqual(RU.h4_vocab_shift(0.9, 0.8, 0.5, 0.6, 0.2, 0.2, 30, 100), "SUPPORTED")


if __name__ == "__main__":
    unittest.main()
