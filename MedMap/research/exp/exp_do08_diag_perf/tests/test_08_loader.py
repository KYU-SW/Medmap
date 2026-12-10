"""EXP-DO-08 실데이터 로더(real_cohort) 형식 시험 — 실제 파일과 같은 열 구성의 소형 합성 파일(임시 폴더)로 전체 경로 실행. 실데이터 접근 없음."""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import cdss_08  # noqa: E402,F401
import cohort_08 as CO  # noqa: E402


def dev_ids(n, dev=True):
    out, i = [], 900000
    while len(out) < n:
        i += 1
        if (hashlib.sha256(f"EXTPE|{i}".encode()).hexdigest()[0] in "0123") == dev:
            out.append(str(i))
    return out


def wgz(path, header, rows):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def gz_bytes(header, rows):
    b = io.BytesIO()
    with gzip.GzipFile(fileobj=b, mode="wb") as g:
        t = io.StringIO()
        w = csv.writer(t)
        w.writerow(header)
        w.writerows(rows)
        g.write(t.getvalue().encode())
    return b.getvalue()


class Loader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import run_06 as R6
        R6.V5.V4.CtxV4()
        import run_dev_pilot as P01
        cls.P01 = P01
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "hosp").mkdir()
        a, b, c, e = dev_ids(4)
        t = dev_ids(1, dev=False)[0]
        cls.ids = (a, b, c, e, t)
        # Ext-PE: a 급성(두 번째 방문은 음성), b 첫 적격 방문 음성·이후 급성, c 아분절, e 이전 기록 없음 음성, t TEST
        with open(d / "extpe.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["subject_id", "note_id", "Type_of_PE", "text"])
            w.writerows([[a, "n1", "Acute", "x"], [a, "n2", "negative", "x"], [b, "n3", "negative", "x"], [b, "n4", "acute", "x"], [c, "n5", "subsegmental", "x"],
                         [e, "n6", "negative", "x"], [t, "n7", "acute", "x"]])
        wgz(d / "rad.csv.gz", ["note_id", "subject_id", "charttime", "storetime", "text"],
            [["n1", a, "2150-01-10 10:00:00", "2150-01-10 11:00:00", ""], ["n2", a, "2150-03-01 10:00:00", "2150-03-01 11:00:00", ""],
             ["n3", b, "2150-01-05 09:30:00", "2150-01-05 10:30:00", ""], ["n4", b, "2150-02-05 09:30:00", "2150-02-05 10:30:00", ""],
             ["n5", c, "2150-01-07 08:20:00", "2150-01-07 09:00:00", ""], ["n6", e, "2150-01-08 12:00:00", "2150-01-08 13:00:00", ""],
             ["n7", t, "2150-01-08 12:00:00", "2150-01-08 13:00:00", ""]])
        wgz(d / "hosp/admissions.csv.gz", ["subject_id", "hadm_id", "admittime", "dischtime"],
            [[a, "h0", "2149-06-01 00:00:00", "2149-06-05 00:00:00"], [a, "h1", "2150-01-10 12:00:00", "2150-01-15 00:00:00"],
             [b, "h2", "2149-01-01 00:00:00", "2149-01-03 00:00:00"], [c, "h3", "2149-01-01 00:00:00", "2149-01-03 00:00:00"]])
        wgz(d / "hosp/diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"],
            [[a, "h0", "1", "J449", "10"], [a, "h0", "2", "I509", "10"], [a, "h1", "1", "I2699", "10"], [b, "h2", "1", "N183", "10"], [c, "h3", "1", "J45909", "10"]])
        wgz(d / "hosp/patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"], [[a, "F", "70", "2150"], [b, "M", "50", "2150"], [c, "F", "91", "2150"],
                                                                                                [e, "M", "40", "2150"]])
        wgz(d / "hosp/poe.csv.gz", ["poe_id", "poe_seq", "subject_id", "hadm_id", "ordertime", "order_type", "order_subtype", "transaction_type",
                                    "discontinue_of_poe_id", "discontinued_by_poe_id", "order_provider_id", "order_status"],
            [["p1", "1", a, "", "2150-01-10 09:10:00", "Radiology", "CT Scan", "New", "", "", "", "Inactive"],
             ["p2", "1", b, "", "2150-01-05 08:50:00", "Radiology", "General Xray", "New", "", "", "", "Inactive"]])
        wgz(d / "hosp/d_labitems.csv.gz", ["itemid", "label", "fluid", "category"],
            [["51196", "D-Dimer", "Blood", "Hematology"], ["50912", "Creatinine", "Blood", "Chemistry"], ["50983", "Sodium", "Blood", "Chemistry"],
             ["51003", "Troponin T", "Blood", "Chemistry"]])
        lh = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "order_provider_id", "charttime", "storetime", "value", "valuenum", "valueuom",
              "ref_range_lower", "ref_range_upper", "flag", "priority", "comments"]
        wgz(d / "hosp/labevents.csv.gz", lh,
            [["1", a, "", "s1", "51196", "", "2150-01-10 08:40:00", "2150-01-10 09:50:00", "900", "900", "ng/mL FEU", "0", "500", "abnormal", "", ""],
             ["2", a, "", "s2", "50912", "", "2150-01-10 08:40:00", "2150-01-10 09:20:00", "1.1", "1.1", "mg/dL", "0.4", "1.1", "", "", ""],
             ["3", a, "", "s3", "50983", "", "2150-01-10 08:40:00", "2150-01-10 09:20:00", "140", "140", "mEq/L", "135", "145", "", "", ""],
             ["4", t, "", "s4", "50912", "", "2150-01-08 08:40:00", "2150-01-08 09:20:00", "1.1", "1.1", "mg/dL", "0.4", "1.1", "", "", ""]])
        edh = {"edstays": ["subject_id", "hadm_id", "stay_id", "intime", "outtime", "gender", "race", "arrival_transport", "disposition"],
               "diagnosis": ["subject_id", "stay_id", "seq_num", "icd_code", "icd_version", "icd_title"],
               "triage": ["subject_id", "stay_id", "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity", "chiefcomplaint"],
               "vitalsign": ["subject_id", "stay_id", "charttime", "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "rhythm", "pain"]}
        edr = {"edstays": [[a, "", "e0", "2149-12-01 08:00:00", "2149-12-01 12:00:00", "F", "", "", "HOME"],
                           [a, "h1", "e1", "2150-01-10 08:30:00", "2150-01-10 12:00:00", "F", "", "", "ADMITTED"],
                           [a, "", "e2", "2150-03-01 08:30:00", "2150-03-01 12:00:00", "F", "", "", "HOME"],
                           [b, "", "e3", "2150-01-05 08:30:00", "2150-01-05 12:00:00", "M", "", "", "HOME"],
                           [b, "", "e4", "2150-02-05 08:30:00", "2150-02-05 12:00:00", "M", "", "", "ADMITTED"],
                           [c, "", "e5", "2150-01-07 08:00:00", "2150-01-07 12:00:00", "F", "", "", "HOME"],
                           [e, "", "e6", "2150-01-08 08:00:00", "2150-01-08 14:00:00", "M", "", "", "HOME"],
                           [t, "", "e7", "2150-01-08 08:00:00", "2150-01-08 14:00:00", "M", "", "", "HOME"]],
               "diagnosis": [[a, "e0", "1", "J45909", "10", "asthma"]],
               "triage": [[a, "e1", "98", "112", "24", "91", "120", "70", "", "2", "Dyspnea, chest pain"], [b, "e3", "98", "80", "16", "99", "130", "80", "", "3", "cough"],
                          [c, "e5", "98", "90", "18", "97", "125", "75", "", "3", "syncope"], [e, "e6", "98", "70", "14", "99", "135", "85", "", "4", "leg swelling"]],
               "vitalsign": [[a, "e1", "2150-01-10 09:00:00", "98", "118", "26", "90", "115", "70", "", ""]]}
        with zipfile.ZipFile(d / "ed.zip", "w") as z:
            for n, h in edh.items():
                z.writestr(f"mimic-iv-ed-2.2/ed/{n}.csv.gz", gz_bytes(h, edr[n]))
        cls.saved = (P01.H, P01.ED, P01.EXTPE, P01.RAD)
        P01.H, P01.ED, P01.EXTPE, P01.RAD = d / "hosp", d / "ed.zip", d / "extpe.csv", d / "rad.csv.gz"
        cls.out = CO.real_cohort()

    @classmethod
    def tearDownClass(cls):
        cls.P01.H, cls.P01.ED, cls.P01.EXTPE, cls.P01.RAD = cls.saved
        cls.tmp.cleanup()

    def test_selection_and_labels(self):
        cases, flow, tabs, d_lab, item2c = self.out
        a, b, c, e, t = self.ids
        by = {x["subject"]: x for x in cases}
        self.assertNotIn(t, by)                                        # TEST 환자 없음
        self.assertEqual(by[a]["stay"], "e1")
        self.assertEqual(by[a]["status"], "ACUTE")                    # 대소문자 무관
        self.assertEqual(by[b]["stay"], "e3")                          # 라벨 무관: 첫 적격 방문(음성) 선택, 이후 급성 방문으로 대체 안 함
        self.assertEqual(by[b]["status"], "NEGATIVE")
        self.assertEqual(by[c]["status"], "SUBSEGMENTAL_ONLY")
        self.assertTrue(by[c]["capped"])
        self.assertEqual(by[a]["chronic"], {"COPD": "CONFIRMED", "HF": "CONFIRMED", "ASTHMA": "CONFIRMED", "CKD": "NO_RECORD"})
        self.assertEqual(by[b]["chronic"]["CKD"], "CONFIRMED")
        self.assertEqual(by[e]["chronic"], {k: "HISTORY_INSUFFICIENT" for k in CO.CHRONIC})
        self.assertIsNotNone(by[a]["first_ct"])
        self.assertIsNone(by[b]["first_ct"])                           # X-ray 주문은 CT 아님
        self.assertEqual(flow["s2_dev_subjects"], 4)
        self.assertFalse(any("test" in k.lower() for k in flow))

    def test_labs_filtered_and_tables_scoped(self):
        cases, flow, tabs, d_lab, item2c = self.out
        a, b, c, e, t = self.ids
        self.assertNotIn(t, tabs)
        items = {r["itemid"] for r in tabs[a]["labevents"]}
        self.assertEqual(items, {"51196", "50912"})                   # 나트륨은 추출기 미사용 → 사전 필터에서 제외
        self.assertIn("triage", tabs[a])

    def test_full_record_path(self):
        import run_06 as R6
        import run_08 as R8
        cases, flow, tabs, d_lab, item2c = self.out
        cx = R6.CtxV6()
        fkb = cdss_08.adi_kb(cx.K["K1"][0])
        a = self.ids[0]
        cc = next(x for x in cases if x["subject"] == a)
        tp_ = {"d_labitems": d_lab, **{k: tabs[a].get(k, []) for k in ("labevents", "admissions", "diagnoses_icd", "edstays", "triage", "vitalsign")}}
        rows = CO.rows_01a_style(cc, tp_, item2c, self.P01)
        sc = R8.struct_case("d8c_00001", cc, rows, self.P01)
        C = R6.V5.assemble(sc, tp_, cc["subject"], cc["stay"])
        r = R8.case_record(cx, fkb, C, cc, "d8c_00001", 1)
        x60 = r["tp"]["T_60"]["x"]
        self.assertEqual(x60["lab_DDIMER_NGML_FEU"], None)            # 저장 09:50 > T_60 09:30
        x = r["tp"]["T_REPORT"]["x"]
        self.assertEqual(x["lab_DDIMER_NGML_FEU"], 900.0)
        self.assertIsNotNone(x60["egfr_ckdepi2021"])                   # 크레아티닌 저장 09:20 ≤ 09:30
        self.assertEqual(x60["chronic_COPD"], 1)
        self.assertEqual(x60["cc_dyspnea"], 1)
        self.assertEqual(r["tp"]["T_60"]["st"]["order"], "AFTER_FIRST_CT_ORDER")    # CT 주문 09:10
        self.assertEqual(r["tp"]["T_30"]["st"]["order"], "BEFORE_FIRST_CT_ORDER")
        self.assertIsNotNone(r["tp"]["T_PRECT"])
        self.assertIn(r["tp"]["T_60"]["status"]["B2"], CDSS_OK)


CDSS_OK = {"SUPPORTED", "CONFLICT", "UNKNOWN", "WEAKENED", "EXCLUDED", "NOT_APPLICABLE"}

if __name__ == "__main__":
    unittest.main()
