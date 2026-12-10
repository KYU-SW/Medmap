"""BASE-04-AVAIL v2 시험(합성 자료만). v1 결함 5건이 v2 에서 재발하지 않는지, 단계 A~H·판정 틀 분리, 로더, 가림, 거부."""
from __future__ import annotations

import csv
import gzip
import hashlib
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import avail_core_b04 as A2  # noqa: E402
import public_avail_b04 as PA  # noqa: E402
import run_avail_b04 as RA  # noqa: E402

ARR = datetime(2150, 1, 10, 8, 0)
DEMO = {"age": 60, "capped": False, "sex": "M"}


def v(item, h, val="1.0", unit="mg/dL", store_h=1, none_store=False, fluid=None):
    c = ARR + timedelta(hours=h)
    return A2.lab_view({"itemid": item, "charttime": c, "storetime": None if none_store else c + timedelta(hours=store_h), "value": val, "valuenum": val,
                        "valueuom": unit, "ref_range_lower": "", "ref_range_upper": "", "fluid": fluid})


def st(labs, end=None, demo=DEMO):
    return A2.subject_stages(ARR, end or ARR + timedelta(days=5), labs, demo, [])


class V1DefectsFixed(unittest.TestCase):
    def test_1_future_scr_not_comparable_at_ed24(self):
        s = st([v("50912", 2), v("50912", 30)])                           # 두 번째는 T(=도착+24h) 이후
        self.assertFalse(s["ED24"]["SCR"]["G"])
        self.assertTrue(s["RETRO"]["SCR"]["G"])                             # 사후 평가 틀에서는 가능(분리)

    def test_2_baseline_without_storetime_not_counted(self):
        s = st([v("50912", 2), v("50912", -48, none_store=True)])
        self.assertFalse(s["ED24"]["SCR"]["H"])

    def test_3_future_uacr_not_in_chronicity(self):
        s = st([v("51070", -24 * 100, unit="mg/g"), v("51070", 24 * 30, unit="mg/g")], end=ARR + timedelta(days=60))
        self.assertFalse(s["ED24"]["UACR"]["G"])
        self.assertTrue(s["RETRO"]["UACR"]["G"])

    def test_4_empty_electrolytes_not_counted(self):
        s = st([v(i, 1, val="", unit="mEq/L") for i in ("50983", "50971", "50902", "50882")])
        self.assertTrue(s["ED24"]["ELECTROLYTES"]["A"])
        self.assertFalse(s["ED24"]["ELECTROLYTES"]["B"])
        self.assertFalse(s["ED24"]["ELECTROLYTES"]["F"])

    def test_5_zero_and_nan_scr_invalid(self):
        for bad in ("0", "nan", "-1", "inf"):
            s = st([v("50912", 2, val=bad)])
            self.assertTrue(s["ED24"]["SCR"]["A"])
            self.assertFalse(s["ED24"]["SCR"]["B"], bad)


class Stages(unittest.TestCase):
    def test_unit_and_specimen_and_method_stages(self):
        s = st([v("50912", 2, unit="g/L")])                                 # 값 유효, 단위 허용 목록 밖
        self.assertEqual((s["ED24"]["SCR"]["B"], s["ED24"]["SCR"]["C"], s["ED24"]["SCR"]["F"]), (True, False, False))
        s = st([v("50912", 2, val="120", unit="umol/L")])                   # 허용 변환 단위
        self.assertTrue(s["ED24"]["SCR"]["F"])
        s = st([v("53180", 2, val="55", unit="mL/min/1.73 m2")])            # eGFR: 식 이름 있는 itemid → D
        self.assertTrue(s["ED24"]["EGFR_REPORTED"]["D"] and s["ED24"]["EGFR_REPORTED"]["F"])

    def test_qualitative_urinalysis(self):
        s = st([v("51492", 1, val="NEG", unit=None), v("51466", 1, val="weird", unit=None)])
        self.assertTrue(s["ED24"]["URINALYSIS"]["F"])                       # 알려진 범주(NEG)
        s = st([v("51466", 1, val="weird", unit=None)])
        self.assertFalse(s["ED24"]["URINALYSIS"]["B"])                      # 모르는 용어 = 유효 값 아님

    def test_ckd_stages_need_demographics(self):
        labs = [v("50912", 2), v("50912", -24 * 120)]
        self.assertTrue(st(labs)["ED24"]["CKD_EGFR"]["G"])
        self.assertFalse(st(labs, demo={"age": 95, "capped": True, "sex": "M"})["ED24"]["CKD_EGFR"]["G"])
        self.assertFalse(st(labs, demo={"age": None, "capped": False, "sex": None})["ED24"]["CKD_EGFR"]["G"])


class DetailMetrics(unittest.TestCase):
    def test_aki_detail(self):
        s = st([v("50912", 2), v("50912", -24 * 3), v("50912", 20)])
        d = s["ED24"]["AKI_DETAIL"]
        self.assertTrue(d["48H_CRITERION"] and d["7D_BASELINE_CRITERION"] and d["SCR_STAGING"])
        self.assertFalse(d["UO_CRITERION"] or d["FULL_STAGING_SCR_AND_UO"])
        d = st([v("50912", 2), v("50912", -24 * 30)])["ED24"]["AKI_DETAIL"]
        self.assertTrue(d["OLDER_BASELINE_PRESUMPTION_NEEDED"] and not d["7D_BASELINE_CRITERION"])
        self.assertTrue(st([v("50912", 2)])["ED24"]["AKI_DETAIL"]["NO_PRIOR_SCR"])

    def test_ckd_detail(self):
        s = st([v("50912", 2), v("50912", -24 * 120), v("51070", -24 * 100, unit="mg/g"), v("51070", 3, unit="mg/g")])
        d = s["ED24"]["CKD_DETAIL"]
        self.assertTrue(d["EGFR_CALCULABLE"] and d["LONGTERM_COMPARISON"] and d["CHRONICITY_DATA"] and d["G_CATEGORY"] and d["A_CATEGORY"] and d["G_AND_A"])
        self.assertFalse(d["EGFR_REPORTED"])
        d = st([v("50912", 2)])["ED24"]["CKD_DETAIL"]
        self.assertTrue(d["EGFR_CALCULABLE"])
        self.assertFalse(d["G_CATEGORY"] or d["LONGTERM_COMPARISON"])                # 이전 값 없으면 비정상 상태 평가 불가 → G 보류
        d = st([v("53180", 2, val="55", unit="mL/min/1.73 m2"), v("50912", 3), v("50912", -24 * 30)], demo={"age": None, "capped": False, "sex": None})["ED24"]["CKD_DETAIL"]
        self.assertTrue(d["EGFR_REPORTED"] and not d["EGFR_CALCULABLE"] and d["G_CATEGORY"])


class ProjectRecordPath(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(HERE.parents[1] / "project_governance"))
        import governance_project as GP
        import json as _j
        self.GP, self.j = GP, _j
        self.td = tempfile.TemporaryDirectory()
        self.old = GP.RECORD
        d = _j.loads((HERE.parents[1] / "project_governance" / "PROJECT_DATA_GOVERNANCE_DRAFT.json").read_text(encoding="utf-8"))
        d.update(confirmed_by_user=True, user_statement=GP.USER_STATEMENT, confirmed_at="2026-11-30T10:00:00+09:00")
        d["data_access"].update(physionet_credentialed=True, required_training_completed=True)
        self.rec = d
        GP.RECORD = Path(self.td.name) / "rec.json"

    def tearDown(self):
        self.GP.RECORD = self.old
        self.td.cleanup()

    def probs(self, rec, extra=None):
        import governance_avail_b04 as GA
        if rec is not None:
            self.GP.RECORD.write_text(self.j.dumps(rec, ensure_ascii=False), encoding="utf-8")
        elif self.GP.RECORD.exists():
            self.GP.RECORD.unlink()
        appr = {"approval_type": GA.G.APPROVAL_TYPE, "experiment": GA.G.EXPERIMENT, "approved_by": "user", "user_statement": GA.G.STATEMENT, "user_confirmed_at": "x",
                "allowed_datasets": list(GA.G.REQUESTED["datasets"]), "allowed_cohort": GA.G.REQUESTED["cohort"], "not_allowed": list(GA.G.FORBIDDEN_REQUIRED),
                "allowed_timepoints": list(GA.G.REQUESTED["timepoints"]), "allowed_outputs": list(GA.G.REQUESTED["outputs"]), "data_use_conditions": {},
                "institution_irb": {"status": "PROJECT_RECORD", "project_record_sha256": self.GP.sha(self.GP.RECORD) if rec is not None else None}}
        return [x for x in GA.G.check_approval(appr) if not x.startswith(("C07", "C09"))]

    def test_valid_record_replaces_per_experiment_irb(self):
        self.assertEqual(self.probs(self.rec), [])

    def test_missing_or_unconfirmed_or_out_of_scope(self):
        self.assertIn("P01:no_project_record", self.probs(None))
        bad = dict(self.rec, confirmed_by_user=None)
        self.assertIn("P02:not_user_confirmed", self.probs(bad))
        narrow = dict(self.rec, allowed_datasets=["MIMIC-IV-ED 2.2"])
        self.assertTrue([x for x in self.probs(narrow) if x.startswith("P04")])
        blk = self.j.loads(self.j.dumps(self.rec))
        blk["ethics"]["blocking_requirement_identified"] = True
        self.assertIn("P07:blocking_requirement_or_unassessed", self.probs(blk))


class PublicAndRunner(unittest.TestCase):
    def test_masking(self):
        per = [st([v("50912", 2)])] * 40 + [st([v("50912", 2), v("50912", 4)])] * 4
        pub = PA.build({"counts_v2": A2.aggregate(per), "counts_v1_same_rows": {}, "unit_strings": {"UNIT:CREATININE:mg/dL": 500, "UNIT:CREATININE:<none>": 3},
                        "qualitative_terms": {}})
        self.assertEqual(PA.check(pub), [])
        self.assertEqual(pub["unit_strings"]["UNIT:CREATININE:<none>"], "<10")

    def test_near_total_range_only_when_no_is_small(self):
        sealed = {"counts_v2": {"COHORT:subjects:ALL:N": 500, "ED24:SCR:A:YES": 497, "ED24:SCR:A:NO": 3, "ED24:UACR:A:YES": 100, "ED24:UACR:A:NO": 400},
                  "counts_v1_same_rows": {}, "unit_strings": {}, "qualitative_terms": {}, "lab_timing_rows": {"TIMING:CREATININE:ED24": 900, "TIMING:CREATININE:NO_CHARTTIME": 2}}
        pub = PA.build(sealed)
        self.assertEqual(PA.check(pub), [])
        self.assertEqual(pub["counts_v2"]["ED24:SCR:A:NO"], "<10")
        self.assertEqual(pub["near_total_ranges"], {"ED24:SCR:A:YES": "491–499"})
        self.assertEqual(pub["lab_timing_rows"]["TIMING:CREATININE:NO_CHARTTIME"], "<10")

    def test_refuses_without_approval(self):
        self.assertEqual(RA.main(["--real", "RUN_TEST_B04X", "--i-have-approval"]), 2)
        self.assertFalse((RA.SEALED / "RUN_TEST_B04X").exists())

    def test_loader_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            H = d / "hosp"
            H.mkdir()
            sids = [str(200000 + i) for i in range(40)]
            is_dev = lambda s: hashlib.sha256(("EXTPE|" + s).encode()).hexdigest()[0] in "0123"   # noqa: E731
            dev = [s for s in sids if is_dev(s)]
            with open(d / "extpe.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["subject_id", "other"])
                w.writerows([[s, "x"] for s in sids])

            def gz(name, cols, rows):
                with gzip.open(H / name, "wt", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(cols)
                    w.writerows(rows)
            gz("admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"], [[f"h{s}", s, "2150-01-15 00:00:00"] for s in sids])
            gz("patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"], [[s, "M", "60", "2150"] for s in sids])
            gz("diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"], [])
            gz("d_labitems.csv.gz", ["itemid", "label", "fluid", "category"], [["50912", "Creatinine", "Blood", "Chemistry"]])
            cols = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "order_provider_id", "charttime", "storetime", "value", "valuenum", "valueuom",
                    "ref_range_lower", "ref_range_upper", "flag", "priority", "comments"]
            rows = []
            for i, s in enumerate(sids):
                rows.append([i, s, f"h{s}", "", "50912", "", "2150-01-10 10:00:00", "2150-01-10 11:00:00", "1.2", "1.2", "mg/dL", "0.5", "1.2", "", "", ""])
                rows.append([1000 + i, s, f"h{s}", "", "50912", "", "2150-01-11 20:00:00", "2150-01-11 21:00:00", "1.6", "1.6", "mg/dL", "0.5", "1.2", "", "", ""])
            gz("labevents.csv.gz", cols, rows)
            ed = [{"subject_id": s, "hadm_id": f"h{s}", "intime": "2150-01-10 08:00:00", "outtime": "2150-01-10 14:00:00"} for s in sids]
            P = SimpleNamespace(EXTPE=d / "extpe.csv", H=H, is_dev=is_dev, ts=lambda x: datetime.fromisoformat(x) if x else None,
                                norm=lambda c: c.replace(".", "").upper(), _ed=lambda name, cols: iter(ed),
                                _gz=lambda p, cols: ({c: r.get(c, "") for c in cols} for r in csv.DictReader(gzip.open(p, "rt", newline=""))))
            out = RA.load_and_aggregate(P)
            c = out["counts_v2"]
            n = len(dev)
            self.assertEqual(c["COHORT:subjects:ALL:N"], n)
            self.assertEqual(c["ED24:SCR:G:YES"] if "ED24:SCR:G:YES" in c else 0, 0)     # 두 번째 값은 도착+36h — ED24 밖
            self.assertEqual(c["RETRO:SCR:G:YES"], n)
            self.assertEqual(out["counts_v1_same_rows"]["aki_delta_evaluable:YES"], n)   # v1 은 미래 값을 비교 가능으로 셈(전후 비교에서 차이로 드러남)
            self.assertEqual(out["unit_strings"]["UNIT:CREATININE:mg/dL"], 2 * n)


if __name__ == "__main__":
    unittest.main()
