"""사람 검증 도구(블라인드)·조정·평가·표본 추출 테스트. 합성 문서·합성 라벨만."""
from _base import T1, extract, syn_doc  # noqa: I001

import json
import tempfile
import unittest
from pathlib import Path

import evaluation as EV
import extractor as X
import sampling as S
import time_policy as TP
from annotation import adjudicate as ADJ
from annotation import annotate_cli as CLI
from annotation import tasks as TK


class Blinding(unittest.TestCase):
    def test_task_has_no_forbidden_content(self):
        """과제에는 PE 라벨·모델·추출기 결과가 없다. 판정 개념은 추출기 결과와 무관하게 전체 고정 목록."""
        task, key = TK.build_task(syn_doc(), "Denies hemoptysis. Left leg swelling.", T1, salt="s")
        TK.check_blind(task)
        dumped = TK.dumps(task)
        for word in ("ABSENT", "HP:0002105", "do02a:", "PE_POS", "UNVALIDATED"):
            self.assertNotIn(word, dumped.replace('"ABSENT"', ""), word)   # 라벨 집합의 'ABSENT' 문자열은 허용
        n_concepts = len(task["concepts_to_judge"])
        task2, _ = TK.build_task(syn_doc(), "Nothing relevant.", T1, salt="s")
        self.assertEqual(n_concepts, len(task2["concepts_to_judge"]))
        self.assertNotIn("source_id", json.dumps(task))
        self.assertEqual(key["source_id"], "SYN-DOC-1")

    def test_forbidden_key_rejected(self):
        """extra_context 에 PE 라벨·M3 결과가 들어오면 BLINDING_VIOLATION."""
        for bad in ({"pe_label": "PE_POS"}, {"m3_result": "x"}, {"nested": [{"evidence": []}]}):
            with self.assertRaises(TK.TaskBuildError):
                TK.build_task(syn_doc(), "x", T1, salt="s", extra_context=bad)

    def test_real_data_task_requires_validator_access(self):
        """실데이터 과제는 검증자 데이터 이용 권한 확인 없이는 생성 거부."""
        real = TP.DocumentMeta("R1", "RADIOLOGY_REPORT", "P", stored_at=T1, is_synthetic=False)
        with self.assertRaises(TK.TaskBuildError):
            TK.build_task(real, "x", T1, salt="s")
        t, _ = TK.build_task(real, "x", T1, salt="s", validator_access={
            "validator_id": "V1", "data_access_confirmed": True, "confirmed_by_user_at": "2150-01-01"})
        self.assertFalse(t["synthetic"])

    def test_reference_document_not_a_task(self):
        """색인 CTPA 판독문은 이 과제 입력이 아니다(참조 기준)."""
        d = TP.DocumentMeta("C", "RADIOLOGY_REPORT", "P", stored_at=T1, reference_role="INDEX_CTPA", is_synthetic=True)
        with self.assertRaises(TK.TaskBuildError):
            TK.build_task(d, "x", T1, salt="s")


class CliAndAdjudication(unittest.TestCase):
    def _task(self):
        return TK.build_task(syn_doc(), "Denies hemoptysis. Left leg swelling.", T1, salt="s")[0]

    def test_cli_answers_mode_append_only(self):
        """일괄 입력 모드: 개념별 1줄 저장, 재입력은 revision+1 로 추가(이전 줄 보존). 모순 입력 거부."""
        with tempfile.TemporaryDirectory() as td:
            ans = {"HEMOPTYSIS": {"label": "ABSENT", "expression_present": True, "time_label": "AVAILABLE_AS_OF"},
                   "LOWER_LIMB_EDEMA": {"label": "PRESENT", "expression_present": True, "laterality": "LEFT"}}
            p = CLI.annotate(self._task(), "A1", Path(td), ans)
            CLI.annotate(self._task(), "A1", Path(td), ans)
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            n = len(TK.concepts_to_judge())
            self.assertEqual(len(rows), 2 * n)
            self.assertEqual({r["revision"] for r in rows if r["concept_key"] == "HEMOPTYSIS"}, {1, 2})
            with self.assertRaises(CLI.AnnotationError):
                CLI.annotate(self._task(), "A2", Path(td), {"HEMOPTYSIS": {"label": "NOT_MENTIONED", "expression_present": True}})

    def test_cli_real_task_needs_sealed_dir(self):
        """실데이터 과제 라벨은 봉인 폴더(~/medmap_exp_do02a_sealed) 밖에 저장 거부."""
        t = dict(self._task(), synthetic=False)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(CLI.AnnotationError):
                CLI.annotate(t, "A1", Path(td), {})

    def test_cli_interactive_uses_input(self):
        """대화형 모드는 input 함수로 답을 받는다(화면에 추출기 결과 없음)."""
        printed = []
        answers = iter(["PRESENT", "y", "AVAILABLE_AS_OF", "LEFT", "", "left leg swelling", ""] + [""] * 400)
        with tempfile.TemporaryDirectory() as td:
            CLI.annotate(self._task(), "A3", Path(td), None, input_fn=lambda _p: next(answers), print_fn=printed.append)
        self.assertFalse(any("do02a:" in str(x) or "UNVALIDATED" in str(x) for x in printed))

    def test_adjudication(self):
        """두 검증자 비교 → kappa·불일치 목록. 조정자는 원 검증자와 달라야 하고, 불일치 전부 근거와 함께 조정해야 gold 생성."""
        base = {"task_id": "t1", "guideline_version": "g", "synthetic": True, "revision": 1}
        recs = [dict(base, annotator_id="A", concept_key="HEMOPTYSIS", label="ABSENT"),
                dict(base, annotator_id="B", concept_key="HEMOPTYSIS", label="ABSENT"),
                dict(base, annotator_id="A", concept_key="DYSPNEA", label="PRESENT"),
                dict(base, annotator_id="B", concept_key="DYSPNEA", label="UNCERTAIN"),
                dict(base, annotator_id="A", concept_key="CHEST_PAIN", label="NOT_MENTIONED"),
                dict(base, annotator_id="B", concept_key="CHEST_PAIN", label="NOT_MENTIONED")]
        c = ADJ.compare(recs, "A", "B")
        self.assertEqual((c["n_agree"], c["n_disagree"]), (2, 1))
        self.assertIsNotNone(c["kappa_label"])
        with self.assertRaises(ValueError):
            ADJ.make_gold(recs, "A", "B", {}, "C")
        with self.assertRaises(ValueError):
            ADJ.make_gold(recs, "A", "B", {("t1", "DYSPNEA"): {"label": "PRESENT", "rationale": "r"}}, "A")
        g = ADJ.make_gold(recs, "A", "B", {("t1", "DYSPNEA"): {"label": "PRESENT", "rationale": "explicit"}}, "C")
        self.assertEqual({x["gold_type"] for x in g}, {"SYNTHETIC"})


class Evaluation(unittest.TestCase):
    def test_kappa_known_value(self):
        """Cohen's kappa 손계산 값과 일치(po=0.75, pe=0.5 → 0.5). 단일 범주는 None."""
        self.assertAlmostEqual(EV.cohen_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"]), 0.5)
        self.assertIsNone(EV.cohen_kappa(["a", "a"], ["a", "a"]))

    def test_refuses_without_human_gold(self):
        """정답 없음·허용되지 않은 정답 유형(추출기 자기 라벨 등)·합성+사람 혼합 → 평가 거부."""
        with self.assertRaises(EV.EvaluationRefused):
            EV.evaluate({}, [])
        with self.assertRaises(EV.EvaluationRefused):
            EV.evaluate({}, [{"doc_ref": "d", "concept_key": "X", "label": "PRESENT", "gold_type": "SILVER_RULE"}])
        with self.assertRaises(EV.EvaluationRefused):
            EV.evaluate({}, [{"doc_ref": "d", "concept_key": "X", "label": "PRESENT", "gold_type": "SYNTHETIC"},
                             {"doc_ref": "d", "concept_key": "Y", "label": "PRESENT", "gold_type": "HUMAN_SINGLE"}])

    def test_synthetic_report_and_strata(self):
        """합성 정답 평가는 SYNTHETIC_ONLY 로 표시. 대표·보강 층은 따로 보고(합산 없음). 놓친 언급은 FN,
        NOT_MENTIONED↔ABSENT 혼동은 별도 집계."""
        docs = [(syn_doc("SYN-E1"), "Denies hemoptysis. Left leg swelling."), (syn_doc("SYN-E2"), "Coughing blood clots.")]
        evs = X.extract_many(docs, T1)
        ref = {"SYN-E1": "d1", "SYN-E2": "d2"}
        sysl = EV.system_labels(evs, ref)
        gold = [{"doc_ref": "d1", "concept_key": "HEMOPTYSIS", "label": "ABSENT", "gold_type": "SYNTHETIC", "stratum": "REPRESENTATIVE"},
                {"doc_ref": "d1", "concept_key": "LOWER_LIMB_EDEMA", "label": "PRESENT", "laterality": "LEFT",
                 "gold_type": "SYNTHETIC", "stratum": "REPRESENTATIVE"},
                {"doc_ref": "d1", "concept_key": "CHEST_PAIN", "label": "NOT_MENTIONED", "gold_type": "SYNTHETIC",
                 "stratum": "REPRESENTATIVE"},
                {"doc_ref": "d2", "concept_key": "HEMOPTYSIS", "label": "PRESENT", "gold_type": "SYNTHETIC", "stratum": "ENRICHMENT"}]
        rep = EV.evaluate(sysl, gold)
        self.assertTrue(rep["report_kind"].startswith("SYNTHETIC_ONLY"))
        self.assertEqual(set(rep["strata"]), {"REPRESENTATIVE", "ENRICHMENT"})
        self.assertNotIn("combined", rep)
        r = rep["strata"]["REPRESENTATIVE"]
        self.assertEqual((r["detection"]["tp"], r["detection"]["fp"], r["detection"]["fn"]), (2, 0, 0))
        self.assertEqual(r["laterality_agreement"], {"agree": 1})
        e = rep["strata"]["ENRICHMENT"]
        self.assertEqual(e["detection"]["fn"], 1)                 # 'coughing blood clots' 는 사전 밖 → 놓침(정직하게 FN)

    def test_public_view_masks_small_cells(self):
        """공개용 보기: 1~9 → '<10', 가린 칸이 있으면 비율 MASKED. 0 과 10 이상은 그대로."""
        v = EV.public_view({"tp": 3, "fp": 0, "fn": 12, "precision": 1.0})
        self.assertEqual(v, {"tp": "<10", "fp": 0, "fn": 12, "precision": "MASKED"})


class Sampling(unittest.TestCase):
    def _index(self):
        rows = []
        for i in range(60):
            rows.append({"doc_ref": f"d{i:03d}", "patient_key": f"SYN-P{i // 2}", "dataset": "SYN",
                         "keyword_hit": i % 7 == 0})
        return rows

    def test_patient_split_and_strata(self):
        """대표 표본은 환자당 1문서·키워드 무관, 보강 표본은 키워드 적중·대표와 중복 없음, 같은 seed 는 같은 결과."""
        a = S.sample(self._index(), split="EVAL_EXTRACTION", n_representative=5, n_enrichment=3, seed=7)
        b = S.sample(self._index(), split="EVAL_EXTRACTION", n_representative=5, n_enrichment=3, seed=7)
        self.assertEqual(a, b)
        rep_p = [r["patient_key"] for r in a["REPRESENTATIVE"]]
        self.assertEqual(len(rep_p), len(set(rep_p)))
        self.assertTrue(all(r["keyword_hit"] for r in a["ENRICHMENT"]))
        self.assertFalse({r["doc_ref"] for r in a["REPRESENTATIVE"]} & {r["doc_ref"] for r in a["ENRICHMENT"]})
        self.assertTrue(all(S.split_of(r["patient_key"]) == "EVAL_EXTRACTION"
                            for r in a["REPRESENTATIVE"] + a["ENRICHMENT"]))

    def test_exclusions(self):
        """Ext-PE TEST 환자·MC-MED 비TRAIN·봉인 표시·지정 제외 환자는 표본에서 빠진다."""
        tst = next(str(i) for i in range(1000) if S.is_extpe_test(str(i)))
        self.assertFalse(S.eligible({"patient_key": "x", "dataset": "MIMIC", "in_extpe": True, "subject_id": tst},
                                    S.split_of("x")))
        self.assertFalse(S.eligible({"patient_key": "x", "dataset": "MCMED", "mcmed_split": "VAL"}, S.split_of("x")))
        self.assertFalse(S.eligible({"patient_key": "x", "sealed": True}, S.split_of("x")))
        self.assertFalse(S.eligible({"patient_key": "x"}, S.split_of("x"), frozenset({"x"})))


if __name__ == "__main__":
    unittest.main()
