"""사양 §10 실행 전 합성 안전 테스트. **이 파일의 어떤 테스트도 실행기를 실데이터 모드로 성공시키지 않는다**:
테스트 프로세스에서는 run_r1 이 조건과 무관하게 거부하고(첫 검사), 01A 로더는 호출 시 예외를 던지는 감시자로 바꿔 둔다(이중 장치),
실데이터 경로는 02A·02B 감사 훅이 막는다(삼중 장치)."""
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from _common import BASE, ROOT, case, dx, pipeline, row
import run_dev_pilot as P01
from r1 import _paths as P
from r1.cohort import CohortError, observe_01a, r1_is_dev, to_struct, verify_dev_scope
from r1.copd_mapping import PatientMixError
from r1.structural import OtherEncounterLink, ReferenceLeak, StructCase, link_guard

sys.path.insert(0, str(ROOT))
import run_r1 as R  # noqa: E402


class LoaderSentinel:
    calls = 0

    def __call__(self, *a, **k):
        LoaderSentinel.calls += 1
        raise AssertionError("01A 실데이터 로더가 테스트에서 호출됨")


class _Fixture(unittest.TestCase):
    def setUp(self):
        self._orig = P01.real_cases
        P01.real_cases = LoaderSentinel()
        LoaderSentinel.calls = 0
        self.tmp = Path(tempfile.mkdtemp(prefix="r1test_"))
        self.rg = self.tmp / "rg"
        self.rg.mkdir()
        (self.rg / "manifest.yaml").write_text("experiment_id: EXP-DO-03A-R1\nreview_status: RUN\n", encoding="utf-8")
        (self.rg / "protocol.lock.json").write_text("{}", encoding="utf-8")
        self.appr = self.tmp / "approval.json"
        shutil.copy(P.APPROVAL, self.appr)
        self.env = {"DO03A_R1_APPROVED": "1"}

    def tearDown(self):
        P01.real_cases = self._orig
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.assertEqual(LoaderSentinel.calls, 0)

    def g(self, **kw):
        a = dict(argv_real="r1_test_run", env=self.env, rg_dir=self.rg, approval_path=self.appr, freeze_diff=lambda: [],
                 out_dirs=(self.tmp / "out_s", self.tmp / "out_p"), in_test=[])
        a.update(kw)
        return R.gate(**a)


class TestProcessAlwaysRefused(_Fixture):
    def test_reasons_detected_here(self):
        why = R.test_process_reasons()
        self.assertIn("unittest", why)
        self.assertIn("ENV_DO03A_R1_UNDER_TEST", why)
        self.assertIn("DO02A_GUARD_INSTALLED", why)
        self.assertIn("NOT_INVOKED_AS_SCRIPT", why)

    def test_gate_refuses_even_if_all_conditions_true(self):
        self.assertTrue(self.g())                                          # 조건 전부 참(테스트 표식만 뺀 순수 검사) → 통과
        with self.assertRaises(R.Refused) as cm:
            self.g(in_test=R.test_process_reasons())                       # 실제 프로세스 표식 → 무조건 거부
        self.assertIn("BLOCKED_TEST_PROCESS", str(cm.exception))

    def test_main_real_refused_before_any_io(self):
        from md03a.guards import G02A
        n_block = len(G02A.BLOCK_LOG)
        os.environ["DO03A_R1_APPROVED"] = "1"
        try:
            with self.assertRaises(R.Refused) as cm:
                R.main(["--real", "r1_unittest_should_never_run"])
        finally:
            os.environ.pop("DO03A_R1_APPROVED", None)
        self.assertIn("BLOCKED_TEST_PROCESS", str(cm.exception))
        self.assertEqual(len(G02A.BLOCK_LOG), n_block)          # 봉인 경로조차 건드리지 않고 거부(가드 차단 시도 0)
        self.assertFalse((ROOT / "outputs" / "r1_unittest_should_never_run").exists())

    def test_import_does_not_call_loader(self):
        importlib.reload(R)
        import r1.cohort
        importlib.reload(r1.cohort)
        self.assertEqual(LoaderSentinel.calls, 0)

    def test_runner_has_no_module_level_execution(self):
        src = (ROOT / "run_r1.py").read_text(encoding="utf-8")
        tail = src[src.rindex("if __name__"):]
        self.assertIn("sys.exit(main())", tail)
        self.assertEqual(src.count("load_cohort("), 1 + src.count("def load_cohort("))   # main 안 1회 호출뿐


class EachConditionRequired(_Fixture):
    def test_flag(self):
        with self.assertRaises(R.Refused):
            self.g(argv_real=None)
        with self.assertRaises(R.Refused):
            self.g(env={})

    def test_rg_run_and_lock(self):
        (self.rg / "manifest.yaml").write_text("review_status: NEEDS_FIX\n", encoding="utf-8")
        with self.assertRaises(R.Refused):
            self.g()
        (self.rg / "manifest.yaml").write_text("review_status: RUN\n", encoding="utf-8")
        (self.rg / "protocol.lock.json").unlink()
        with self.assertRaises(R.Refused):
            self.g()

    def test_approval_required_and_scope(self):
        self.appr.unlink()
        with self.assertRaises(R.Refused):
            self.g()
        d = json.loads(P.APPROVAL.read_text(encoding="utf-8"))
        for bad in ({**d, "approved_by": "coordinator"}, {**d, "experiment": "EXP-DO-03A"}, {**d, "allowed": d["allowed"][:-1]},
                    {**d, "not_allowed": []}, {**d, "user_confirmed_at": ""}):
            self.appr.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(R.Refused):
                self.g()

    def test_freeze_and_existing_output(self):
        with self.assertRaises(R.Refused):
            self.g(freeze_diff=lambda: ["code:x"])
        (self.tmp / "out_s").mkdir()
        with self.assertRaises(R.Refused):
            self.g()

    def test_real_approval_file_is_r1_specific(self):
        d = json.loads(P.APPROVAL.read_text(encoding="utf-8"))
        self.assertEqual(d["experiment"], "EXP-DO-03A-R1")
        self.assertTrue(all(s in d["allowed"] for s in R.DATA_SCOPE))


class DataScopeAndLeakGuards(unittest.TestCase):
    def test_dev_only(self):
        ids = [str(10000000 + i) for i in range(400)]
        self.assertEqual([r1_is_dev(s) for s in ids], [P01.is_dev(s) for s in ids])        # 독립 구현 = 01A 규칙
        dev = [s for s in ids if r1_is_dev(s)]
        test = [s for s in ids if not r1_is_dev(s)]
        verify_dev_scope(dev)
        with self.assertRaises(CohortError):
            verify_dev_scope(dev + test[:1])

    def test_reference_label_never_enters_structural_input(self):
        with self.assertRaises(ReferenceLeak):
            StructCase.from_mapping({"case_key": "k", "intime": BASE, "t1": BASE, "rows": [], "label": "X"})
        with self.assertRaises(ReferenceLeak):
            case("k", [dict(row("k", 1, "CC_DYSPNEA", 0, value_category="PRESENT"), label="X")])
        rows = [row("k", 1, "CTPA", 10, value_category="POSITIVE"), row("k", 2, "CC_DYSPNEA", 0, value_category="PRESENT")]
        cv, kg, _a, _m = pipeline(case("k", rows))
        self.assertEqual(cv.blocked_reference_rows, 1)
        self.assertFalse([o for o in kg.observations.values() if "CTPA" in o.evidence.concept_id])

    def test_after_T_records_excluded(self):
        rows = [row("k", 1, "DDIMER", 30, lag=400, value="2", unit="x", value_category="ABNORMAL"),
                row("k", 2, "HR", 300, value="130", unit="bpm")]                 # T1(240분) 이후 결과·관측
        c = case("k", rows)
        cv, kg, _a, m3 = pipeline(c)
        for o in kg.observations.values():
            self.assertLessEqual(o.evidence.available_at, c.t1)
        self.assertFalse([e for e in cv.legacy if e.concept_id in ("MM:DDIMER_RESULT_POSITIVE", "MM:HR")])
        from ontology import validators as V
        self.assertFalse([f for f in V.validate_time(kg, m3) if f.severity == "FORMAL_ERROR"])

    def test_patient_mixing_blocked(self):
        with self.assertRaises(PatientMixError):
            case("k", [row("other", 1, "CC_DYSPNEA", 0, value_category="PRESENT")])
        with self.assertRaises(PatientMixError):
            case("k", records=[dx("other", "J449")])

    def test_other_encounter_result_not_current(self):
        from r1.contract_r1 import AssertionStatus, MappingStatus, R1EvidenceV2, TimeAvailability
        e = R1EvidenceV2(patient_key="k", evidence_id="x", source_record_key="r", concept_id="MM:HR", concept_type="Sign",
                         mapping_status=MappingStatus.EXACT_MATCH, assertion_status=AssertionStatus.PRESENT, source_type="S", source_version="v",
                         time_availability=TimeAvailability.AVAILABLE_AS_OF, encounter_key="enc:other_visit", temporality="CURRENT",
                         available_at=BASE)
        with self.assertRaises(OtherEncounterLink):
            link_guard(e, "k")


class CohortObserver(unittest.TestCase):
    def test_observer_returns_original_results_and_restores(self):
        class Fake:
            @staticmethod
            def is_copd(c, v):
                return c.startswith("J44")

            @staticmethod
            def prior_available(entries, t, pred, latest=False):
                hits = [dt for dt, _s, cs in entries if dt < t and any(pred(c, v) for c, v in cs)]
                return (max(hits) if latest else min(hits)) if hits else None

            @staticmethod
            def choose_visits(v):
                return list(v), {}
        o1, o2 = Fake.prior_available, Fake.choose_visits
        ents = [(BASE - timedelta(days=9), "adm", [("J449", "10"), ("I10", "10")]), (BASE + timedelta(days=1), "ed", [("J441", "10")])]
        with observe_01a(Fake) as cap:
            self.assertEqual(Fake.prior_available(ents, BASE, Fake.is_copd, latest=True), o1(ents, BASE, Fake.is_copd, latest=True))
            Fake.choose_visits([{"subject": "s1"}])
        self.assertIs(Fake.prior_available, o1)
        self.assertIs(Fake.choose_visits, o2)
        (t, latest, recs), = cap["copd_latest"]
        self.assertEqual([(r[2], r[3]) for r in recs], [("J449", "10")])          # 시점 이후 기록·비 COPD 코드 제외
        self.assertEqual(cap["chosen_subjects"], ["s1"])

    def test_alignment_mismatch_stops(self):
        with self.assertRaises(CohortError):
            to_struct([{"key": "c1"}], {"copd_latest": []})


if __name__ == "__main__":
    unittest.main()
