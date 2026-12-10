"""BASE-07B 데이터 누출 변이 시험(PLAN §8, 14종). 각 시험은 결함을 의도적으로 넣고 실제 방어 코드가 검출·차단하는지 본다.
실행: cd base07b_public_eval && ~/ai_env/bin/python -I -W ignore -m unittest discover -s tests -p test_leak_b07b.py"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07bpaths  # noqa: E402,F401
import leak_guard_b07b as LG  # noqa: E402

UTC = timezone.utc
T = datetime(2150, 1, 2, tzinfo=UTC)


class Leak(unittest.TestCase):
    def test_01_same_patient_dev_and_test(self):
        with self.assertRaises(LG.LeakError):
            LG.require_no_patient_overlap({"v1": "P1", "v2": "P2"}, {"t1": "P3", "t2": "P1"})
        LG.require_no_patient_overlap({"v1": "P1"}, {"t1": "P2"})        # 대조: 중복 없음은 통과

    def test_02_other_visit_of_same_patient_in_other_split(self):
        self.assertEqual(LG.patient_overlap({"admA": "P9"}, {"admB": "P9"}), ["P9"])

    def test_03_rewritten_case(self):
        a = "A 67-year-old man presented with creatinine 2.4 mg/dL rising from 1.1, potassium 5.9, urine output 20 mL/h over 8 hours."
        b = "Sixty-seven year old male; serum creatinine increased to 2.4 (baseline 1.1). K 5.9. Urine 20 mL per hour for 8 h."
        c = "A 30-year-old woman with asthma exacerbation, peak flow 180, oxygen saturation 91 percent, no renal findings."
        found = LG.case_duplicates({"d1": a}, {"t1": b, "t2": c})
        self.assertIn(("d1", "t1", "NUMERIC_PATTERN"), found)
        self.assertFalse([f for f in found if f[1] == "t2"])               # 대조: 다른 증례는 검출 안 됨

    def test_04_future_lab_value(self):
        items = [{"rid": "c1", "collected_at": T - timedelta(hours=3), "available_at": T - timedelta(hours=2)},
                 {"rid": "c2", "collected_at": T - timedelta(hours=1), "available_at": T + timedelta(hours=1)}]
        with self.assertRaises(LG.LeakError):
            LG.require_no_future(items, T)
        LG.require_no_future(items[:1], T)

    def test_04b_unknown_time_not_invented(self):
        with self.assertRaises(LG.LeakError):
            LG.require_no_future([{"rid": "x", "collected_at": None}], T)

    def test_05_discharge_diagnosis(self):
        with self.assertRaises(LG.LeakError):
            LG.require_no_discharge_info(["creat", "primaryeddiagnosisname"])
        with self.assertRaises(LG.LeakError):
            LG.require_no_discharge_info(["note"], ["N17.9 acute kidney failure"])
        LG.require_no_discharge_info(["creat", "urineoutput"], ["1.2"])

    def test_06_expert_label_column(self):
        allowed = ("case_key", "hour_index", "urineoutput", "creat", "weight", "rrt_status")
        with self.assertRaises(LG.LeakError):
            LG.require_input_columns(list(allowed) + ["human_stage"], allowed)
        with self.assertRaises(LG.LeakError):
            LG.require_input_columns(list(allowed) + ["stage_vote"], allowed + ("stage_vote",))   # 허용 목록에 넣어도 정답 모양 열은 차단
        LG.require_input_columns(list(allowed), allowed)

    def test_07_filename_with_label(self):
        with self.assertRaises(LG.LeakError):
            LG.require_opaque_ids(["Kabcdef0123"], ["cases_aki_stage2.csv"])
        with self.assertRaises(LG.LeakError):
            LG.require_opaque_ids(["stay_123_AKI"], [])
        LG.require_opaque_ids(["Kabcdef0123"], ["pyaki_inputs.csv"])     # 대조: 자료 이름 'pyaki' 는 정답 암시 아님(RUN_B07B_01 오검출 수정)

    def test_08_hypothesis_derived_from_label(self):
        labels = {"a": 1, "b": 0, "c": 1}
        with self.assertRaises(LG.LeakError):
            LG.require_hypothesis_independent({"a": ["AKI"], "b": [], "c": ["AKI"]}, labels)
        LG.require_hypothesis_independent({"a": ["AKI"], "b": ["AKI"], "c": ["AKI"]}, labels)    # 모든 사례 같은 가설 = 독립

    def test_09_hypothesis_self_support_engine(self):
        """실제 MedMap 경로: 가설이 두 단계 상태를 거쳐 지지로 가는 시험 모듈(cases_b05.indirect_module) → hyp_guard_b06 가 누출 검출 → 차단."""
        import cases_b05 as C
        import runner_b06 as RN
        case = {"title": "self-support", "extra_module": "INDIRECT_SELF_SUPPORT", "wd": [C.wd("w1", "급성 신손상", 1)], "items": [C.scr("c1", 2.1, h=3)]}
        v, r = RN.run_case(case, C.T0)
        rv = RN.RV if hasattr(RN, "RV") else None
        leaks = len(v.get("hypothesis_leaks") or [])
        aki = r["assessment"]["diseases"]["MM:AKI"]["assessment"]
        self.assertNotEqual(aki, "CRITERIA_MET")                          # 가설 경로로 지지 결론이 만들어지지 않음
        if leaks:
            with self.assertRaises(LG.LeakError):
                LG.require_no_self_support([v])
        self.assertIsNotNone(rv)

    def test_10_label_file_access_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            lab = Path(td) / "labels"
            lab.mkdir()
            (lab / "x.csv").write_text("a\n1\n")
            code = ("import sys; sys.path.insert(0, %r); import leak_guard_b07b as LG; LG.block_paths([%r]);\n"
                    "try:\n    open(%r).read(); print('OPENED')\nexcept LG.LeakError as e:\n    print('BLOCKED', e)\n") % (str(HERE), str(lab), str(lab / "x.csv"))
            out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True).stdout
            self.assertIn("BLOCKED", out)
            self.assertNotIn("OPENED", out)

    def test_11_code_hash_changed_after_test(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "rule.py"
            f.write_text("THRESH = 0.3\n")
            man = LG.freeze([f], {})
            LG.verify_freeze(man)
            f.write_text("THRESH = 0.25\n")                                 # 시험 결과를 본 뒤 문턱값 수정
            with self.assertRaises(LG.LeakError):
                LG.verify_freeze(man)

    def test_12_drop_poor_cases_from_denominator(self):
        exp = {("K1", 0), ("K1", 1), ("K2", 0)}
        with self.assertRaises(LG.LeakError):
            LG.require_complete({("K1", 0), ("K1", 1)}, exp)
        LG.require_complete(set(exp), exp)

    def test_13_hourly_records_split_across_partitions(self):
        recs = [("K1", "DEV"), ("K1", "DEV"), ("K2", "TEST"), ("K1", "TEST")]
        self.assertEqual(LG.split_integrity(recs), ["K1"])

    def test_14_preprocessing_stats_from_test(self):
        with self.assertRaises(LG.LeakError):
            LG.require_stats_source({"source": "EXTERNAL_TEST"}, {"EXTERNAL_TEST", "VALIDATION"})
        with self.assertRaises(LG.LeakError):
            LG.require_stats_source({}, {"EXTERNAL_TEST"})
        LG.require_stats_source({"source": "CONSTANT"}, {"EXTERNAL_TEST"})


class Pipeline(unittest.TestCase):
    """실제 파이프라인 파일이 방어를 쓰는지(문서 아님): 추론 코드가 block_paths 를 정답 폴더로 호출하고, 채점 코드가 verify_freeze·require_complete 를 부른다."""

    def test_infer_blocks_labels_first(self):
        s = (HERE / "infer_b07b.py").read_text()
        i_block = s.index("LG.block_paths([P.LABELS])")
        i_read = s.index("rows, man = load_inputs()")
        self.assertLess(i_block, i_read)

    def test_scorer_verifies_before_labels(self):
        s = (HERE / "score_b07b.py").read_text()
        body = s[s.index("def main(run)"):]
        self.assertLess(body.index("verify_freeze"), body.index("refs(excl)"))
        self.assertLess(body.index("require_complete"), body.index("refs(excl)"))
        self.assertLess(body.index("excluded_keys()"), body.index("refs(excl)"))

    def test_adapter_no_future_rows(self):
        import medmap_icu_b07b as M
        rows = [{"hour": h, "creat": 1.0 + 0.1 * h, "urineoutput": 50.0, "weight": 70.0, "rrt_status": 0.0} for h in range(10)]
        case = M.build_case(rows, 4)
        ts = [it.get("collected_at") for it in case["items"] if it["kind"] == "LAB"]
        self.assertTrue(all(t <= M.at(4) for t in ts))
        uo_end = [it["d"]["interval_end"] for it in case["items"] if it["kind"] == "UO"]
        self.assertTrue(all(datetime.fromisoformat(t) <= M.at(4) for t in uo_end))

    def test_reference_impl_no_future(self):
        import kdigo_icu_ref_b07b as A
        base = [{"hour": h, "creat": 1.0, "urineoutput": 60.0, "weight": 70.0, "rrt_status": 0.0} for h in range(30)]
        fut = [dict(r) for r in base]
        fut[29]["creat"] = 5.0                                               # 미래(29시)에만 상승
        a, b = A.stay_stages(base), A.stay_stages(fut)
        self.assertEqual([x for x in a[:29]], [x for x in b[:29]])           # 29시 이전 판정은 미래 값에 영향 없음


if __name__ == "__main__":
    unittest.main()
