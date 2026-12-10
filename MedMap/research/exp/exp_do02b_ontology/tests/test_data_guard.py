"""방어 테스트: 합성 테스트·import 가 실제 의료 데이터(·공식 원본 대용량 파일)를 열지 못한다."""
import re
import unittest
from pathlib import Path

import _common as X  # noqa: F401  (가드 설치)
from ontology import data_guard as G

ROOT = Path(__file__).resolve().parents[1]


class Guard(unittest.TestCase):
    def test_installed(self):
        self.assertTrue(G.is_installed())
        self.assertTrue(G.official_raw_blocked())

    def test_patient_paths_blocked_builtin_open(self):
        for p in ("/srv/x/physionet.org/files/mimic-iv-note/2.2/note/discharge.csv.gz", "/data/MC-MED/visits.csv",
                  "/data/ext_pe/test.csv", "/data/sealed/results.json", "/srv/x/medmap_restricted/a.csv"):
            with self.assertRaises(G.DataAccessBlocked, msg=p):
                open(p)

    def test_patient_paths_blocked_pathlib(self):
        with self.assertRaises(G.DataAccessBlocked):
            Path("/nonexistent/mimic_iv_ed/triage.csv").read_text()

    def test_official_raw_blocked_in_tests(self):
        with self.assertRaises(G.DataAccessBlocked):
            open(str(Path.home() / "medmap/data/umls/2026AA/META/MRCONSO.RRF"))
        with self.assertRaises(G.DataAccessBlocked):
            open(str(Path.home() / "medmap/data/snomed/SnomedCT_InternationalRF2_PRODUCTION_20260901T120000Z/x/sct2_Concept.txt"))

    def test_allowed_paths_still_work(self):
        self.assertTrue((ROOT / "modules" / "core_copd_pe.yaml").read_text(encoding="utf-8").startswith("#"))

    def test_package_source_has_no_patient_data_paths(self):
        """정적 검사: 패키지·모듈·테스트 소스에 환자 데이터 경로·로더가 없다(가드 정의 파일과 이 테스트 제외)."""
        pat = re.compile(r"(mimic|physionet|mc[-_]?med|ext[-_]?pe|holdout|read_csv|note/discharge)", re.I)
        allow = {"data_guard.py", "test_data_guard.py"}
        bad = []
        for f in list((ROOT / "ontology").glob("*.py")) + list((ROOT / "tests").glob("*.py")) + list((ROOT / "tools").glob("*.py")) + \
                list((ROOT / "scalability").glob("*.py")):
            if f.name in allow:
                continue
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if pat.search(line) and "MIMIC 코호트" not in line:
                    bad.append(f"{f.name}:{i}")
        self.assertEqual(bad, [])

    def test_import_does_no_patient_io(self):
        """모든 패키지 모듈 import 가 가드 아래에서 성공(환자 경로 접근이 있었다면 DataAccessBlocked)."""
        import importlib
        for m in ("schema", "store", "migrate_relations", "m3m4_adapter", "codes", "patient_kg", "query", "validators", "export_rdf",
                  "builder"):
            importlib.import_module(f"ontology.{m}")


if __name__ == "__main__":
    unittest.main()
