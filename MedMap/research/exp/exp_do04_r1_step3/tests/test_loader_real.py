"""실데이터 로더의 읽기·걸러내기 경로를 합성 gz·zip 파일로만 시험(실제 파일 미접근)."""
import csv
import gzip
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _paths  # noqa: E402,F401
from src import loader_real as LR, synth  # noqa: E402


def wgz(path, rows, cols):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


class Loader(unittest.TestCase):
    def test_filters_by_subject_and_stay(self):
        cohort = [p for p, _ in synth.cohort()]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            hosp = d / "hosp"
            hosp.mkdir()
            for t in LR.HOSP:
                rows = cohort[0]["tables"]["d_labitems"] if t == "d_labitems" else [r for p in cohort for r in p["tables"].get(t, [])]
                wgz(hosp / f"{t}.csv.gz", rows, LR.COLS[t])
            zp = d / "ed.zip"
            with zipfile.ZipFile(zp, "w") as z:
                for t in LR.EDT:
                    b = io.BytesIO()
                    with gzip.GzipFile(fileobj=b, mode="wb") as g:
                        tw = io.TextIOWrapper(g, newline="")
                        w = csv.DictWriter(tw, fieldnames=LR.COLS[t])
                        w.writeheader()
                        for p in cohort:
                            for r in p["tables"].get(t, []):
                                w.writerow({c: r.get(c, "") for c in LR.COLS[t]})
                        tw.flush()
                        tw.detach()
                    z.writestr(f"mimic-iv-ed-2.2/ed/{t}.csv.gz", b.getvalue())
            tabs = LR.load_tables({"S1", "S3"}, {"ST1", "ST3"}, hosp, zp)
            self.assertTrue(tabs["labevents"] and all(r["subject_id"] in ("S1", "S3") for r in tabs["labevents"]))
            self.assertTrue(all(r["stay_id"] in ("ST1", "ST3") for r in tabs["triage"]))
            pp = LR.per_patient(tabs, "S1")
            self.assertEqual({r["subject_id"] for r in pp["labevents"]}, {"S1"})
            self.assertEqual(len(pp["labevents"]), len(cohort[0]["tables"]["labevents"]))


if __name__ == "__main__":
    unittest.main()
