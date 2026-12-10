"""BASE-03-AVAIL 시험(합성 자료만 — 실제 파일 형식을 흉내 낸 임시 파일). 실데이터 접근 없음."""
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
import avail_core as AC  # noqa: E402
import public_avail as PA  # noqa: E402
import run_avail as RA  # noqa: E402

T = datetime(2150, 1, 10, 8, 0)


def lab(i, h, v="1.0", store_h=1):
    c = T + timedelta(hours=h)
    return (i, c, c + timedelta(hours=store_h), v)


class Flags(unittest.TestCase):
    def test_aki_and_ckd_evaluability(self):
        f = AC.subject_flags(T, [lab("50912", 2), lab("50912", -24 * 5), lab("50912", -24 * 120), lab("50912", 30)], [])
        self.assertTrue(f["scr_index_24h"] and f["aki_ratio_7d_baseline"] and f["aki_scr_criterion_evaluable"] and f["ckd_egfr_chronicity_evaluable"])
        self.assertTrue(f["ref_scr_48h"] and not f["ref_scr_90_365d"])
        f = AC.subject_flags(T, [lab("50912", 2)], [])
        self.assertTrue(f["aki_no_prior_scr"] and not f["aki_scr_criterion_evaluable"])
        f = AC.subject_flags(T, [lab("50912", 2), lab("50912", -24 * 30)], [])
        self.assertTrue(f["aki_ratio_older_baseline_only"] and not f["aki_ratio_7d_baseline"])

    def test_index_requires_result_available_within_24h(self):
        f = AC.subject_flags(T, [lab("50912", 2, store_h=30)], [])
        self.assertFalse(f["scr_index_24h"])

    def test_non_numeric_ignored_and_krt_code_time(self):
        f = AC.subject_flags(T, [lab("50912", 2, v="")], [(T - timedelta(days=1), [("Z992", "10")]), (T + timedelta(days=3), [("N186", "10")])])
        self.assertFalse(f["scr_any"])
        self.assertTrue(f["krt_dx_code_before_T"])
        f = AC.subject_flags(T, [], [(T + timedelta(days=3), [("Z992", "10")])])
        self.assertFalse(f["krt_dx_code_before_T"])                       # T 이후 퇴원 코드는 세지 않음

    def test_uacr_and_electrolytes(self):
        f = AC.subject_flags(T, [lab("51070", -24 * 100), lab("51070", 1)] + [lab(i, 1) for its in AC.LYTE_ITEMS.values() for i in its], [])
        self.assertTrue(f["uacr_chronicity_evaluable"] and f["electrolytes_index_24h"])


class Public(unittest.TestCase):
    def test_small_cells_and_complementary_masked(self):
        flags = [AC.subject_flags(T, [lab("50912", 2)], [])] * 50 + [AC.subject_flags(T, [lab("50912", 2), lab("50912", -24)], [])] * 3
        pub = PA.build({"counts": AC.aggregate(flags)})
        self.assertEqual(PA.check(pub), [])
        a = pub["availability"]
        self.assertEqual(a["aki_ratio_7d_baseline:YES"], "<10")
        self.assertEqual(a["aki_ratio_7d_baseline:NO"], "<10")              # 합계(53) 역산 방지 — 같은 묶음 전체 가림

    def test_check_detects_unmasked(self):
        self.assertTrue(PA.check({"availability": {"x:YES": 3, "x:NO": 40}}))


class Runner(unittest.TestCase):
    def test_refuses_without_approval_and_in_test_process(self):
        self.assertEqual(RA.main(["--real", "RUN_TEST_XYZ", "--i-have-approval"]), 2)
        self.assertFalse((RA.SEALED / "RUN_TEST_XYZ").exists())
        self.assertEqual(RA.main(["--real", "RUN_TEST_XYZ"]), 2)

    def test_loader_on_synthetic_files_drops_test_split(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            H = d / "hosp"
            H.mkdir()
            sids = [str(100000 + i) for i in range(40)]
            is_dev = lambda s: hashlib.sha256(("EXTPE|" + s).encode()).hexdigest()[0] in "0123"   # noqa: E731
            dev = [s for s in sids if is_dev(s)]
            with open(d / "extpe.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["subject_id", "note_id", "other"])
                for s in sids:
                    w.writerow([s, f"n{s}", "x"])

            def gz(name, cols, rows):
                with gzip.open(H / name, "wt", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(cols)
                    w.writerows(rows)
            gz("admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"], [[f"h{s}", s, "2150-01-01 00:00:00"] for s in sids])
            gz("diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"], [[s, f"h{s}", "Z99.2", "10"] for s in sids])
            gz("labevents.csv.gz", ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "valuenum"],
               [[i, s, "", "", "50912", "2150-01-10 10:00:00", "2150-01-10 11:00:00", "1.2"] for i, s in enumerate(sids)])
            ed = [{"subject_id": s, "intime": "2150-01-10 08:00:00"} for s in sids]
            P = SimpleNamespace(EXTPE=d / "extpe.csv", H=H, is_dev=is_dev, ts=lambda x: datetime.fromisoformat(x) if x else None,
                                norm=lambda c: c.replace(".", "").upper(), _ed=lambda name, cols: iter(ed),
                                _gz=lambda p, cols: ({c: r.get(c, "") for c in cols} for r in csv.DictReader(gzip.open(p, "rt", newline=""))))
            out = RA.load_and_aggregate(P)
            c = out["counts"]
            self.assertEqual(c["cohort:dev_subjects_in_extpe"], len(dev))
            self.assertEqual(c["cohort:dev_subjects_with_ed_visit"], len(dev))   # TEST 분할 환자는 세지 않음
            self.assertEqual(c["scr_index_24h:YES"], len(dev))
            self.assertEqual(c["krt_dx_code_before_T:YES"], len(dev))
            self.assertNotIn("subject", str(out).replace("subjects", ""))       # 환자 식별자 없음


if __name__ == "__main__":
    unittest.main()
