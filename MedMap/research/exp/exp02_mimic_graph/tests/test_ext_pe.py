"""ext_pe_eval 가상 데이터 테스트(실제 MIMIC-IV-Ext-PE·MIMIC 원문 없음 — 판독문은 전부 지어낸 문장)."""
from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import ext_pe_eval as X  # noqa: E402

COLS = ["note_id", "subject_id", "hadm_id", "text", "Type_of_PE", "charttime", "storetime"]
POS = "INDICATION: eval PE\nFINDINGS: Filling defect in the right lower lobe segmental artery.\nIMPRESSION: Acute pulmonary embolism."
NEG = "INDICATION: r/o PE\nFINDINGS: No filling defect.\nIMPRESSION: No pulmonary embolism."
CHR = "FINDINGS: Eccentric webs.\nIMPRESSION: Chronic pulmonary embolism in the left lower lobe."
PERS = "IMPRESSION: Unchanged pulmonary embolism in the left lower lobe."
SUSP = "IMPRESSION: Findings suspicious for pulmonary embolism."
QUAL = "IMPRESSION: Evaluation for pulmonary embolism is limited by respiratory motion."
PART = "IMPRESSION: No central or segmental pulmonary embolism."
NOMENTION = "INDICATION: eval for PE\nFINDINGS: Lungs are clear.\nIMPRESSION: No acute process."
NOHEAD = "Acute pulmonary embolism in the right main pulmonary artery."


def write_csv(path, rows, cols=COLS):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


class TExtPE(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_gold_map(self):
        self.assertEqual(X.normalize_gold("Acute"), "ACUTE")
        self.assertEqual(X.normalize_gold(" subsegmental "), "SUBSEGMENTAL")
        self.assertEqual(X.normalize_gold("Chronic"), "CHRONIC")
        self.assertEqual(X.normalize_gold("Equivocal"), "EQUIVOCAL")
        self.assertEqual(X.normalize_gold("Negative"), "NEGATIVE")
        self.assertEqual(X.normalize_gold("maybe"), "INVALID")
        self.assertEqual(X.normalize_gold(None), "INVALID")

    def test_predict_classes(self):
        cases = [(POS, "PRED_ACUTE_POS"), (NEG, "PRED_NEGATIVE"), (CHR, "PRED_CHRONIC_OR_PERSISTENT"),
                 (PERS, "PRED_CHRONIC_OR_PERSISTENT"), (SUSP, "PRED_UNCERTAIN"), (QUAL, "PRED_UNCERTAIN"),
                 (PART, "PRED_UNCERTAIN"), (NOMENTION, "PRED_NO_MENTION"), ("", "PRED_NO_MENTION")]
        for text, want in cases:
            self.assertEqual(X.predict(text)[0], want, text)
        self.assertEqual(X.predict(NOMENTION)[2], "SECTIONS")             # 의뢰 사유의 PE 는 무시
        p, _, route = X.predict(NOHEAD)
        self.assertEqual((p, route), ("PRED_ACUTE_POS", "NO_HEADERS_WHOLE_TEXT"))
        p, _, route = X.predict("INDICATION: PE?\nOPINION: No pulmonary embolism.")
        self.assertEqual((p, route), ("PRED_NEGATIVE", "FALLBACK_DROP_INDICATION"))

    def test_load_duplicates_invalid_missing(self):
        rows = [{"note_id": "n1", "subject_id": "1", "text": POS, "Type_of_PE": "Acute"},
                {"note_id": "n1", "subject_id": "1", "text": POS, "Type_of_PE": "Acute"},          # 동일 중복 → 병합
                {"note_id": "n2", "subject_id": "2", "text": NEG, "Type_of_PE": "Negative"},
                {"note_id": "n2", "subject_id": "2", "text": NEG, "Type_of_PE": "Acute"},          # 충돌 → 제외
                {"note_id": "n3", "subject_id": "3", "text": NEG, "Type_of_PE": "??"},             # 잘못된 라벨
                {"note_id": "", "subject_id": "4", "text": NEG, "Type_of_PE": "Negative"},         # note_id 없음
                {"note_id": "n5", "subject_id": "5", "text": "", "Type_of_PE": "Negative"}]        # 빈 원문
        write_csv(self.d / "a.csv", rows)
        got, q = X.load_rows(self.d / "a.csv")
        self.assertEqual(sorted(r["note_id"] for r in got), ["n1", "n5"])
        self.assertEqual(q["duplicate_note_id_identical_merged"], 1)
        self.assertEqual(q["duplicate_note_id_conflict_excluded"], 1)
        self.assertEqual(q["invalid_label_excluded"], 1)
        self.assertEqual(q["missing_note_id"], 1)
        self.assertEqual(q["empty_text"], 1)
        write_csv(self.d / "b.csv", [{"note_id": "x"}], cols=["note_id", "text"])
        with self.assertRaises(ValueError):
            X.load_rows(self.d / "b.csv")

    def test_metrics_policies(self):
        pairs = ([("ACUTE", "PRED_ACUTE_POS")] * 8 + [("ACUTE", "PRED_NEGATIVE")] * 2 + [("ACUTE", "PRED_UNCERTAIN")] * 2 +
                 [("NEGATIVE", "PRED_NEGATIVE")] * 20 + [("NEGATIVE", "PRED_ACUTE_POS")] * 1 + [("NEGATIVE", "PRED_NO_MENTION")] * 3 +
                 [("CHRONIC", "PRED_CHRONIC_OR_PERSISTENT")] * 3 + [("CHRONIC", "PRED_ACUTE_POS")] * 1 +
                 [("SUBSEGMENTAL", "PRED_ACUTE_POS")] * 1 + [("SUBSEGMENTAL", "PRED_UNCERTAIN")] * 1 +
                 [("EQUIVOCAL", "PRED_UNCERTAIN")] * 2)
        m = X.metrics(pairs)
        p1 = m["P1_abstain_excluded"]
        self.assertEqual((p1["TP"], p1["FP"], p1["FN"], p1["TN"], p1["abstained"]), (9, 2, 2, 23, 8))
        self.assertEqual(p1["sensitivity_recall"], round(9 / 11, 4))
        self.assertEqual(p1["specificity"], round(23 / 25, 4))
        self.assertEqual(p1["precision_ppv"], round(9 / 11, 4))
        p2 = m["P2_abstain_as_not_positive"]
        self.assertEqual((p2["TP"], p2["FN"], p2["abstained"]), (9, 5, 0))       # 보류 → 양성 아님(보수적 민감도)
        self.assertLess(p2["sensitivity_recall"], p1["sensitivity_recall"])
        self.assertEqual(m["subsegmental_detected"], [1, 2])
        self.assertEqual(m["chronic_called_acute"], [1, 4])
        self.assertEqual(m["equivocal_pred_distribution"], {"PRED_UNCERTAIN": 2})
        self.assertEqual(m["abstain_rate_by_gold"]["EQUIVOCAL"], 1.0)
        self.assertEqual(sum(m["confusion_raw"].values()), len(pairs))
        mk = X.mask(m)
        self.assertEqual(mk["P1_abstain_excluded"]["TP"], "<10")
        self.assertEqual(mk["P1_abstain_excluded"]["TN"], 23)

    def test_wilson_and_split(self):
        lo, hi = X.wilson(9, 11)
        self.assertTrue(0 < lo < 9 / 11 < hi < 1)
        self.assertIsNone(X.wilson(0, 0))
        self.assertEqual(X.split_of("123"), X.split_of("123"))
        self.assertEqual({X.split_of(str(i)) for i in range(200)}, {"DEV", "TEST"})

    def test_run_end_to_end_and_sha_guard(self):
        rows = []
        texts = [(POS, "Acute"), (NEG, "Negative"), (CHR, "Chronic"), (SUSP, "Equivocal"), (NOMENTION, "Negative")]
        for i in range(40):
            t, g = texts[i % 5]
            rows.append({"note_id": f"v{i}", "subject_id": str(i), "text": t, "Type_of_PE": g})
        write_csv(self.d / "v.csv", rows)
        X.freeze(self.d / "proto")
        X.run(self.d / "v.csv", self.d / "proto" / "ext_pe_protocol.json", self.d / "pub", None, None)
        r = json.loads((self.d / "pub" / "ext_pe_eval_public.json").read_text(encoding="utf-8"))
        self.assertEqual(r["metrics_ALL"]["n"], 40)
        self.assertEqual(r["metrics_ALL"]["P1_abstain_excluded"]["specificity"], 1.0)
        self.assertNotIn("text", json.dumps(r))                                  # 공개 출력에 원문 키 없음
        self.assertFalse(any(t[0][:20] in json.dumps(r) for t in texts))         # 원문 문장 없음
        bad = json.loads((self.d / "proto" / "ext_pe_protocol.json").read_text(encoding="utf-8"))
        bad["code_sha256"]["mimic_adapter.py"] = "0" * 64
        (self.d / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(SystemExit):
            X.run(self.d / "v.csv", self.d / "bad.json", self.d / "pub2", None, None)


if __name__ == "__main__":
    unittest.main()
