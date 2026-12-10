"""PE 규칙 v3 합성 문장 테스트(전부 지어낸 문장 — 실제 판독문 없음). 기대값 = 보고서 단위 예측 클래스."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import ext_pe_eval as X  # noqa: E402
import ext_pe_eval_v3 as E3  # noqa: E402

POS, NEG, CHR, UNC, NOM = "PRED_ACUTE_POS", "PRED_NEGATIVE", "PRED_CHRONIC_OR_PERSISTENT", "PRED_UNCERTAIN", "PRED_NO_MENTION"

# (유형, 문장, v3b 기대, v2 결과가 맞았는지(회귀 검사 대상))
CASES = [
    ("명백한 급성 양성", "Acute pulmonary embolism in the right lower lobe segmental arteries.", POS, True),
    ("명백한 음성", "No pulmonary embolism.", NEG, True),
    ("짧은 부정", "Negative for pulmonary embolism.", NEG, True),
    ("긴 부정 + 연결 구문(to suggest)",
     "There is no filling defect within the main, lobar, segmental, or subsegmental pulmonary arteries to suggest pulmonary embolism.", NEG, False),
    ("긴 부정 + 연결 구문(presence of)",
     "No intraluminal filling defect is identified in the pulmonary arterial tree to indicate the presence of a pulmonary embolism.", NEG, False),
    ("부정 검사 표현", "Negative examination for acute pulmonary embolism.", NEG, False),
    ("양성 문장에 suggest", "Findings to suggest acute pulmonary embolism in the left lower lobe.", POS, True),
    ("양성 + 연결 구문, 부정 없음", "Filling defects in the right lower lobe arteries consistent with pulmonary embolism.", POS, True),
    ("급성+만성 동시", "Acute on chronic pulmonary embolism in the right lower lobe.", POS, None),
    ("새 급성 + 만성 혼재", "New acute pulmonary embolism superimposed on chronic emboli in the left lower lobe.", POS, None),
    ("만성만", "Chronic pulmonary embolism in the right lower lobe.", CHR, True),
    ("이전과 동일(뒤쪽 단서)", "Pulmonary embolism in the left lower lobe, unchanged from the prior study.", CHR, False),
    ("만성, 급성 없음 명시", "Chronic pulmonary embolism without acute component.", CHR, True),
    ("만성 + 새 급성 없음(부정어와 acute 사이 단어)", "Chronic pulmonary embolism in the left lower lobe, no new acute clot.", CHR, True),
    ("과거 병력", "Patient with history of pulmonary embolism.", UNC, True),
    ("불확실", "Findings suspicious for pulmonary embolism.", UNC, True),
    ("배제 불가", "Small subsegmental pulmonary embolism cannot be excluded.", UNC, True),
    ("부분 음성", "No central or segmental pulmonary embolism.", UNC, True),
    ("영상 품질 부족", "Evaluation for pulmonary embolism is limited by respiratory motion.", UNC, True),
    ("중심 음성 + 말초 양성(다른 문장)",
     "No central pulmonary embolism. Acute pulmonary embolism in a right lower lobe subsegmental artery.", POS, True),
    ("다른 문장에 양성·음성", "No pulmonary embolism in the left lung. Filling defect in the right lower lobe artery.", POS, True),
    ("이중 부정(같은 절 새 긍정 절)",
     "No pleural effusion and there are filling defects in the right lower lobe arteries to suggest pulmonary embolism.", POS, None),
    ("다른 질환 음성 + PE 양성", "No aortic dissection. Acute pulmonary embolism.", POS, True),
    ("다른 질환 음성만", "No aortic dissection or pneumothorax.", NOM, True),
    ("의뢰 사유에만 PE", None, NOM, True),
    ("안정적 소견(앞쪽 단서)", "Stable pulmonary embolism in the left lower lobe.", CHR, True),
]
INDICATION_ONLY = "INDICATION: eval for pulmonary embolism\nFINDINGS: Lungs are clear.\nIMPRESSION: No acute process."


def rep(sent):
    return INDICATION_ONLY if sent is None else f"FINDINGS: See below.\nIMPRESSION: {sent}"


class TV3(unittest.TestCase):
    def test_v3b_expected(self):
        for name, sent, want, _ in CASES:
            self.assertEqual(E3.predict_variant(rep(sent), "v3b")[0], want, name)

    def test_no_regression_where_v2_was_right(self):
        for name, sent, want, v2_ok in CASES:
            if v2_ok:
                self.assertEqual(E3.predict_variant(rep(sent), "v2")[0], want, f"v2 기대 확인: {name}")
                for v in ("v3a", "v3b"):
                    self.assertEqual(E3.predict_variant(rep(sent), v)[0], want, f"{v} 회귀: {name}")

    def test_v3a_fixes_negation_only(self):
        neg_cases = [c for c in CASES if c[0].startswith(("긴 부정", "부정 검사"))]
        for name, sent, want, _ in neg_cases:
            self.assertEqual(E3.predict_variant(rep(sent), "v3a")[0], NEG, name)
            self.assertEqual(E3.predict_variant(rep(sent), "v2")[0], POS, f"v2 는 오류였음: {name}")
        s = rep("Pulmonary embolism in the left lower lobe, unchanged from the prior study.")
        self.assertEqual(E3.predict_variant(s, "v3a")[0], POS)                 # v3a 는 만성 규칙 없음
        self.assertEqual(E3.predict_variant(s, "v3b")[0], CHR)

    def test_v2_variant_equals_frozen_predict(self):
        for _, sent, _, _ in CASES:
            self.assertEqual(E3.predict_variant(rep(sent), "v2")[0], X.predict(rep(sent))[0])


if __name__ == "__main__":
    unittest.main()
