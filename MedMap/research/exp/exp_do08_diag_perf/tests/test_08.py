"""EXP-DO-08 안전·정확성 시험(합성 전용, 실데이터 접근 없음). 관문 C10 의 필수 시험."""
from __future__ import annotations

import inspect
import os
import random
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import numpy as np  # noqa: E402

import cdss_08 as CD  # noqa: E402,F401
import cohort_08 as CO  # noqa: E402
import eval_08 as E  # noqa: E402
import features_08 as FE  # noqa: E402
import public_08 as PU  # noqa: E402

UTC = timezone.utc
T0 = datetime(2150, 1, 1, 8, 0)


class Cohort(unittest.TestCase):
    def test_visit_selection_is_label_free(self):
        vs = [{"subject": "s1", "stay": "a", "intime": T0, "eligible": True, "status": "NEGATIVE"},
              {"subject": "s1", "stay": "b", "intime": T0 + timedelta(days=30), "eligible": True, "status": "ACUTE"},
              {"subject": "s2", "stay": "c", "intime": T0, "eligible": False, "status": "ACUTE"},
              {"subject": "s2", "stay": "d", "intime": T0 + timedelta(days=3), "eligible": True, "status": "NEGATIVE"}]
        a = CO.choose_first_visit(vs)
        flipped = [dict(v, status={"NEGATIVE": "ACUTE", "ACUTE": "NEGATIVE"}[v["status"]]) for v in vs]
        b = CO.choose_first_visit(flipped)
        self.assertEqual([v["stay"] for v in a], ["a", "d"])
        self.assertEqual([v["stay"] for v in a], [v["stay"] for v in b])
        self.assertNotIn("status", inspect.getsource(CO.choose_first_visit).split('"""')[2])

    def test_index_classification(self):
        ok = lambda c, s: None
        f = lambda labs, later=(): CO.classify_index_08(T0, T0 + timedelta(hours=5), [(T0 + timedelta(hours=1), T0 + timedelta(hours=2), l) for l in labs]
                                                         + [(T0 + timedelta(hours=3), T0 + timedelta(hours=4), l) for l in later], ok)["status"]
        self.assertEqual(f(["acute"]), "ACUTE")
        self.assertEqual(f(["acute", "subsegmental"]), "ACUTE")
        self.assertEqual(f(["acute", "negative"]), "CONFLICT")
        self.assertEqual(f(["negative"]), "NEGATIVE")
        self.assertEqual(f(["negative"], ["subsegmental"]), "DISCORDANT")
        self.assertEqual(f(["subsegmental"]), "SUBSEGMENTAL_ONLY")
        self.assertEqual(f(["chronic"]), "CHRONIC_ONLY")
        self.assertEqual(f(["equivocal"]), "EQUIVOCAL")
        self.assertEqual(CO.label_for("SUBSEGMENTAL_ONLY"), None)
        self.assertEqual(CO.label_for("SUBSEGMENTAL_ONLY", "S1_SUBSEG_POS"), 1)
        self.assertEqual(CO.label_for("CHRONIC_ONLY", "S2_CHRONIC_NEG"), 0)
        self.assertEqual(CO.label_for("EQUIVOCAL", "S1_SUBSEG_POS"), None)

    def test_fixed_timepoints_not_clipped(self):
        t1 = T0 + timedelta(minutes=40)
        T = CO.timepoint_time("T_60", T0, t1, None)
        self.assertEqual(T, T0 + timedelta(minutes=60))                 # min(도착+60, T1) 아님
        st = CO.tp_status(T, t1, None, None)
        self.assertFalse(st["included"])
        self.assertEqual(st["reference"], "REFERENCE_PERFORMED_BEFORE_T")
        st = CO.tp_status(CO.timepoint_time("T_30", T0, t1, T0 + timedelta(minutes=20)), t1, T0 + timedelta(minutes=20), T0 + timedelta(minutes=10))
        self.assertTrue(st["included"])
        self.assertEqual(st["order"], "AFTER_FIRST_CT_ORDER")
        self.assertTrue(st["departed"])
        self.assertEqual(CO.tp_status(T0, t1, None, None)["order"], "FIRST_CT_ORDER_TIME_UNKNOWN")

    def test_groups(self):
        g = CO.groups_of({"COPD": "CONFIRMED", "HF": "CONFIRMED", "ASTHMA": "NO_RECORD", "CKD": "HISTORY_INSUFFICIENT"})
        self.assertEqual(set(g), {"G7", "G1", "G2", "G3", "G4"})
        self.assertEqual(set(CO.groups_of({n: "NO_RECORD" for n in CO.CHRONIC})), {"G7", "G0"})

    def test_test_rows_not_counted(self):
        src = inspect.getsource(CO.real_cohort)
        blk = src.split("if not P01.is_dev(row[i_sid]):", 1)[1].split("ext[row[i_sid]]", 1)[0]
        self.assertNotIn("flow", blk)
        self.assertNotIn("+=", blk)


class Features(unittest.TestCase):
    def _case(self):
        from types import SimpleNamespace
        it = T0.replace(tzinfo=UTC)
        rows = [{"concept": "HR", "available_at": it.isoformat(), "performed_at": it.isoformat(), "value": "110"},
                {"concept": "CC_DYSPNEA", "available_at": it.isoformat(), "value_category": "PRESENT"},
                {"concept": "HX_VTE", "available_at": (it - timedelta(days=100)).isoformat(), "value_category": "PRESENT"}]
        ev = lambda c, v, u, ob, av: SimpleNamespace(concept=c, value=v, unit=u, observed_at=ob, available_at=av, kind="LAB", status="PRESENT")
        extra = [ev("RAW:DDIMER", 800.0, "ng/mL FEU", it + timedelta(minutes=10), it + timedelta(minutes=50)),
                 ev("RAW:DDIMER", 500.0, "ng/mL", it + timedelta(minutes=10), it + timedelta(minutes=90)),
                 ev("RAW:CREATININE", 1.0, "mg/dL", it + timedelta(minutes=5), it + timedelta(minutes=40))]
        return SimpleNamespace(rows=rows), extra, it

    def test_availability_and_units(self):
        c3, extra, it = self._case()
        import lib_07 as L
        x = FE.features_at(c3, extra, {"age": 70, "capped": False, "sex": "F", "chronic": {"COPD": "CONFIRMED"}, "n_prior": 2}, it + timedelta(minutes=60),
                           egfr_fn=L.egfr_ckd_epi_2021)
        self.assertEqual(x["lab_DDIMER_NGML_FEU"], 800.0)
        self.assertIsNone(x["lab_DDIMER_NGML"])                        # 저장 90분 → T_60 에는 아직 없음
        self.assertEqual(FE.lab_state(x, "DDIMER_NGML"), "CHARTED_NOT_STORED_BY_T")
        self.assertEqual(FE.lab_state(x, "NTPROBNP"), "NOT_CHARTED_BY_T")
        self.assertIsNotNone(x["egfr_ckdepi2021"])
        self.assertEqual(x["v_HR_last"], 110.0)
        self.assertEqual(x["cc_dyspnea"], 1)
        self.assertEqual(x["hx_HX_VTE"], 1)
        x0 = FE.features_at(c3, extra, {"age": 70, "sex": "F"}, it + timedelta(minutes=30), egfr_fn=L.egfr_ckd_epi_2021)
        self.assertIsNone(x0["egfr_ckdepi2021"])                       # 크레아티닌 저장 40분

    def test_forbidden_meta(self):
        c3, extra, it = self._case()
        for k in ("status", "label", "first_ct", "t1", "outtime", "disposition"):
            with self.assertRaises(ValueError):
                FE.features_at(c3, extra, {"age": 70, k: "x"}, it)


class Eval(unittest.TestCase):
    def test_budget_ties_expected(self):
        y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 0])
        s = np.array([3, 3, 3, 3, 2, 2, 2, 2, 2, 2])
        b = E.budget_expected(y, s, 0.20)                               # K=2, 동점 4개 중 양성 2 → 기대 1
        self.assertAlmostEqual(b["exp_detected"], 1.0)
        self.assertAlmostEqual(b["detection_rate"], 0.5)
        y2 = y[::-1].copy()
        s2 = s[::-1].copy()
        self.assertAlmostEqual(E.budget_expected(y2, s2, 0.20)["exp_detected"], 1.0)     # 순서 무관

    def test_cv_uses_training_folds_only(self):
        rng = np.random.default_rng(0)
        X = rng.normal(size=(300, 5))
        y = (X[:, 0] + rng.normal(size=300) > 1).astype(int)
        f, k = E.make_folds(y, y)
        o1, _ = E.cv_model("LR", X, y, f)
        y2 = y.copy()
        y2[f == 0] = 1 - y2[f == 0]                                    # 검증 fold 0 라벨을 바꿔도 fold 0 예측은 불변
        o2, _ = E.cv_model("LR", X, y2, f)
        self.assertTrue(np.allclose(o1[f == 0], o2[f == 0]))
        o3, _ = E.cv_model("LGBM", X, y, f)
        o4, _ = E.cv_model("LGBM", X, y2, f)
        self.assertTrue(np.allclose(o3[f == 0], o4[f == 0]))

    def test_thresholds_and_calibration(self):
        rng = np.random.default_rng(1)
        p = rng.uniform(0.01, 0.99, 2000)
        y = (rng.uniform(size=2000) < p).astype(int)
        c = E.calibration(y, p)
        self.assertAlmostEqual(c["cal_slope"], 1.0, delta=0.2)
        self.assertAlmostEqual(c["cal_intercept"], 0.0, delta=0.2)
        th = E.thresholds_from(p, y, y.mean())
        self.assertGreaterEqual(((p >= th["sens_0.90"]) & (y == 1)).sum() / y.sum(), 0.90)

    def test_holm(self):
        h = E.holm({"a": 0.01, "b": 0.015, "c": 0.04, "d": 0.5})          # 0.05/4, 0.05/3, 0.05/2
        self.assertEqual(h, {"a": True, "b": True, "c": False, "d": False})


def synth_records(n=600, seed=3):
    rng = random.Random(seed)
    recs = []
    names = [c for g in FE.feature_names().values() for c in g]
    for i in range(n):
        pos = rng.random() < 0.15
        status = "ACUTE" if pos else rng.choice(["NEGATIVE"] * 8 + ["SUBSEGMENTAL_ONLY", "CHRONIC_ONLY", "EQUIVOCAL", "DISCORDANT"])
        chronic = {c: ("CONFIRMED" if rng.random() < 0.2 else "NO_RECORD") for c in CO.CHRONIC}
        tp = {}
        for t in ("T_ED", "T_30", "T_60", "T_PRECT", "T_REPORT"):
            x = {c: (rng.random() if not c.startswith("labst") else int(rng.random() < 0.3)) for c in names}
            x["v_HR_last"] = 80 + 30 * pos + rng.gauss(0, 15)
            o = rng.random()
            st = {"included": not (t == "T_REPORT" and False), "reference": "PRE_REFERENCE",
                  "order": "AFTER_FIRST_CT_ORDER" if (t == "T_60" and o < 0.1) else ("BEFORE_FIRST_CT_ORDER" if o < 0.7 else "FIRST_CT_ORDER_TIME_UNKNOWN"),
                  "departed": False}
            b1 = rng.choice([3, 2, 2]) if pos else rng.choice([3, 2, 2, 2, 1])
            tp[t] = {"st": st, "x": x, "f6": {c: rng.random() for c in CD.F6_NAMES},
                     "score": {"B1": b1, "B2": b1, "B3": b1, "B6": rng.choice([0, 1, 2, 3]), "B7": b1 * 1000 + rng.randint(0, 3)},
                     "status": {"B1": "SUPPORTED", "B2": "SUPPORTED", "B3": "SUPPORTED"},
                     "obs": {"pe_cue_risk_fired": rng.randint(0, 2), "nonspec_fired": 1, "not_fired_unknown": 1, "ddimer_uninterpretable": 0, "b1_abstain": int(b1 == 2),
                             "adi_review": "NO_SIGNAL"}, "clin": {"geneva": "UNDETERMINED", "wells": "UNDETERMINED"}}
        recs.append({"key": f"k{i}", "status": status, "chronic": chronic, "groups": CO.groups_of(chronic), "tiebreak": rng.randint(0, 10**9), "tp": tp, "issues": []})
    return recs


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import analysis_08 as AN
        cls.res = AN.analyze(synth_records(), B=30)
        cls.pub = PU.build(cls.res)

    def test_primary_present(self):
        self.assertIn("M2", self.res["primary"])
        self.assertIn("B1", self.res["primary"])
        self.assertIn("M2_vs_B1", self.res["primary_comparisons"])
        self.assertTrue(set(self.res["primary_verdicts"].values()) <= {"IMPROVED", "WORSENED", "NO_DIFFERENCE_CONFIRMED", "INSUFFICIENT_SAMPLE", "NOT_APPLICABLE"})

    def test_public_masking_passes_and_no_patient_level(self):
        self.assertEqual(PU.check(self.pub), [])
        self.assertNotIn("_patient_level_sealed", self.pub)
        self.assertNotIn("keys", str(list(self.pub)))

    def test_check_detects_small_and_diffs(self):
        self.assertTrue(PU.check({"x": {"a": 3}}))
        self.assertTrue(PU.check({"flow": {"a:b:c": 50, "a:d:c": 55}}))
        self.assertTrue(PU.check({"other_analyses": {"u": {"n": 100, "pos": 20}, "v": {"n": 104, "pos": 20}}}))
        self.assertEqual(PU.check(PU.build({"flow": {"a:b:c": 50, "a:d:c": 55, "a:e:f": 3}})), [])


class Prefilter(unittest.TestCase):
    def test_labevents_prefilter_equivalent(self):
        """lab_itemids 로 거른 labevents 와 전체 labevents 의 v3 추출 결과가 같다(합성 v3 코호트 전체)."""
        import run_06 as R6
        R6.V5.V4.CtxV4()                                           # 01A 경로 설정(run_07 과 같은 순서)
        import run_dev_pilot as P01
        from src import extract_v3 as X3, lab_concepts_v3 as LC, synth_v3 as SV
        V5 = R6.V5
        n_cmp = 0
        for p, _e, _c in SV.cohort_v3():
            tabs = p["tables"]
            keep, _ = CO.lab_itemids(P01, tabs.get("d_labitems", []), X3._lab_item, LC.SPECIMEN_TYPE_RX)
            filt = dict(tabs, labevents=[r for r in tabs.get("labevents", []) if r.get("itemid") in keep])
            c01 = SV.emulate_01a(p)
            a = V5.assemble(c01, tabs, p["subject"], p["stay"])
            b = V5.assemble(c01, filt, p["subject"], p["stay"])
            self.assertEqual([(e.event_id, e.concept, e.value, e.status) for e in a["extra"]], [(e.event_id, e.concept, e.value, e.status) for e in b["extra"]])
            self.assertEqual(a["case3"].rows, b["case3"].rows)
            n_cmp += 1
        self.assertGreater(n_cmp, 5)


class CaseRecordPath(unittest.TestCase):
    def test_case_record_on_synthetic_v3_cases_and_label_isolation(self):
        """실행기의 사례 경로(v5 assemble → R3b 기록 → B1·B2·B3·B6·B7·F6 + F0~F5)를 합성 v3 사례로. 참조 라벨(status)을 바꿔도 입력·점수 불변."""
        import run_06 as R6
        import run_08 as R8
        from src import synth_v3 as SV
        cx = R6.CtxV6()
        fkb = CD.adi_kb(cx.K["K1"][0])
        n = 0
        for p, _e, _c in list(SV.cohort_v3())[:6]:
            c01 = SV.emulate_01a(p)
            C = R6.V5.assemble(c01, p["tables"], p["subject"], p["stay"])
            c = {"age": 70, "capped": False, "sex": "F", "chronic": {k: "NO_RECORD" for k in CO.CHRONIC}, "n_prior": 1, "intime": c01.intime,
                 "t1": c01.t1, "outtime": None, "first_ct": None}
            a = R8.case_record(cx, fkb, C, {**c, "status": "ACUTE"}, c01.case_key, 7)
            b = R8.case_record(cx, fkb, C, {**c, "status": "NEGATIVE"}, c01.case_key, 7)
            for tp in ("T_ED", "T_30", "T_60", "T_REPORT"):
                ta, tb = a["tp"][tp], b["tp"][tp]
                if ta is None or "x" not in ta:
                    continue
                self.assertEqual(ta["x"], tb["x"])
                self.assertEqual(ta["score"], tb["score"])
                self.assertEqual(ta["f6"], tb["f6"])
                self.assertEqual(set(ta["score"]), {"B1", "B2", "B3", "B6", "B7"})
                n += 1
            self.assertIsNone(a["tp"]["T_PRECT"])
        self.assertGreater(n, 6)


class Runner(unittest.TestCase):
    def test_runner_refuses_in_test_and_prints_safe_line(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", str(HERE / "run_08.py"), "--real", "RUN_TEST_X1", "--i-have-approval"], capture_output=True, text=True,
                           env=dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1"), timeout=900, cwd=str(HERE))
        lines = r.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("REFUSED:C14"), lines[0][:40])
        self.assertEqual(r.stderr.strip(), "")

    def test_features_have_no_label_inputs(self):
        names = [c for g in FE.feature_names().values() for c in g] + list(CD.F6_NAMES)
        for bad in ("label", "ctpa", "type_of_pe", "order", "first_ct", "dispo", "admit", "status_"):
            self.assertFalse([n for n in names if bad in n.lower()], bad)


if __name__ == "__main__":
    unittest.main()
