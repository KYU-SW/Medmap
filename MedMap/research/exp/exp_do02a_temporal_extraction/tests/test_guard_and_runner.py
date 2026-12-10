"""실데이터 차단 방어 테스트 + 실데이터 실행기 거부 테스트. 실제 원자료를 열지 않는다(열려는 시도가 막히는지만 본다)."""
from _base import PKG, HERE  # noqa: I001  (가드 먼저)

import hashlib
import importlib
import json
import os
import subprocess
import tempfile
import re
import unittest
from pathlib import Path
from unittest import mock

import data_guard as G
import run_realdata as R

REAL = "<WINDOWS_HOME>/Downloads/mimic_raw/mimic-iv-note_2.2/note/discharge.csv.gz"
SEALED = str(Path.home() / "medmap_exp_do01_sealed" / "anything.json")


class GuardBlocks(unittest.TestCase):
    def test_guard_installed(self):
        """테스트 프로세스에는 가드가 설치되어 있다."""
        self.assertTrue(G.installed())

    def test_open_real_data_blocked(self):
        """원자료 경로 open → RealDataAccessBlocked(파일 존재 여부와 무관, 시도 자체 차단)."""
        with self.assertRaises(G.RealDataAccessBlocked):
            open(REAL, "rb")
        with self.assertRaises(G.RealDataAccessBlocked):
            import gzip
            gzip.open(REAL, "rt")

    def test_sealed_dirs_blocked(self):
        """~/medmap_exp_* 봉인 결과 경로 open·listdir 차단."""
        with self.assertRaises(G.RealDataAccessBlocked):
            open(SEALED)
        with self.assertRaises(G.RealDataAccessBlocked):
            os.listdir(str(Path.home() / "medmap_exp_do01b_sealed"))

    def test_listdir_downloads_blocked(self):
        """Downloads(원자료 폴더) 나열 차단."""
        with self.assertRaises(G.RealDataAccessBlocked):
            os.listdir("<WINDOWS_HOME>/Downloads")

    def test_subprocess_zcat_blocked(self):
        """zcat/head 등 하위 프로세스로 원자료에 접근하려는 시도 차단(실행 전 거부)."""
        with self.assertRaises(G.RealDataAccessBlocked):
            subprocess.run(["zcat", REAL], capture_output=True)
        with self.assertRaises(G.RealDataAccessBlocked):
            subprocess.run(f"zcat {REAL} | head -1", shell=True, capture_output=True)

    def test_non_forbidden_paths_allowed(self):
        """패키지 자체 소스와 HPO 공개 자료는 차단 대상 아님(오차단 방지)."""
        self.assertFalse(G.is_forbidden_path(str(PKG / "extractor.py")))
        self.assertFalse(G.is_forbidden_path(str(Path.home() / "medmap/data/hpo/hp.obo")))
        self.assertTrue(G.is_forbidden_path("<WINDOWS_HOME>/Downloads/mc-med/visits.csv"))

    def test_imports_do_not_touch_real_data(self):
        """모든 모듈을 다시 import(재실행)해도 금지 경로 접근 시도가 0건."""
        G.BLOCK_LOG.clear()
        for name in ("concepts", "time_policy", "extractor", "evidence_adapter", "evaluation", "sampling",
                     "pretest_research", "run_realdata", "annotation.tasks", "annotation.annotate_cli",
                     "annotation.adjudicate", "contract", "graph_engine"):
            importlib.reload(importlib.import_module(name))
        self.assertEqual(G.BLOCK_LOG, [])

    def test_every_test_module_installs_guard_first(self):
        """모든 tests/test_*.py 의 첫 import 는 _base(가드 설치)여야 한다."""
        for p in sorted(HERE.glob("test_*.py")):
            first = next(l for l in p.read_text(encoding="utf-8").splitlines()
                         if l.startswith(("import ", "from ")))
            self.assertTrue(first.startswith("from _base import"), p.name)

    def test_fixtures_contain_no_real_paths(self):
        """테스트·fixture·추출 모듈 소스에 원자료 경로 문자열이 없다(가드·실행기·이 파일 제외)."""
        allow = {"data_guard.py", "run_realdata.py", "test_guard_and_runner.py"}
        for p in list(PKG.glob("*.py")) + list(HERE.glob("*.py")) + list((PKG / "annotation").glob("*.py")):
            if p.name in allow:
                continue
            txt = p.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"/mnt/[a-z]/Users", txt), p.name)   # 윈도우 사용자 폴더 경로가 출력에 없어야 함
            self.assertNotIn("medmap_exp_do01", txt, p.name)


class RunnerRefuses(unittest.TestCase):
    def test_refuses_inside_guarded_process(self):
        """가드가 설치된 프로세스(테스트)에서는 플래그·승인과 무관하게 GUARD_ACTIVE 로 거부."""
        with self.assertRaises(R.GateRefused) as cm:
            R.check_gates(True, None)
        self.assertIn("GUARD_ACTIVE", str(cm.exception))

    def test_main_returns_refusal_code(self):
        """main() 은 거부 시 종료 코드 2, 원자료를 열지 않는다."""
        G.BLOCK_LOG.clear()
        self.assertEqual(R.main(["--i-confirm-real-data-access", "--scope", "x.json"]), 2)
        self.assertEqual(G.BLOCK_LOG, [])

    def _setup(self, d: Path, status="RUN", lock=True, approved_by="user", token="tok-123", change_scope=False):
        man = d / "manifest.yaml"
        man.write_text(f"id: EXP-DO-02A\nreview_status: {status}\n", encoding="utf-8")
        lk = d / "protocol.lock.json"
        if lock:
            lk.write_text("{}", encoding="utf-8")
        scope = d / "scope.json"
        scope.write_text(json.dumps({"dataset": "mimic_radiology", "documents": []}), encoding="utf-8")
        proto = d / "PROTOCOL.md"
        proto.write_text("protocol", encoding="utf-8")
        ap = d / "approval.json"
        ap.write_text(json.dumps({"approved_by": approved_by, "user_confirmed_at": "2150-01-01T00:00:00+00:00",
                                  "scope_sha256": R.sha256_file(scope), "protocol_sha256": R.sha256_file(proto),
                                  "token_sha256": hashlib.sha256(token.encode()).hexdigest()}), encoding="utf-8")
        if change_scope:
            scope.write_text(json.dumps({"dataset": "mimic_discharge", "documents": []}), encoding="utf-8")
        return dict(manifest=man, lock=lk, approval=ap, protocol=proto), scope

    def _check(self, flag=True, env_token="tok-123", **kw):
        with tempfile.TemporaryDirectory() as td:
            paths, scope = self._setup(Path(td), **kw)
            with mock.patch.object(G, "installed", return_value=False):
                return R.check_gates(flag, scope, env={"MEDMAP_DO02A_APPROVAL_TOKEN": env_token} if env_token else {},
                                     **paths)

    def _refused(self, code, **kw):
        with self.assertRaises(R.GateRefused) as cm:
            self._check(**kw)
        self.assertIn(code, str(cm.exception))

    def test_gate_logic(self):
        """G1 플래그 없음 / G2 RUN 아님·lock 없음 / G3 승인자≠user·토큰 불일치·승인 후 범위 변경 → 각각 거부.
        세 조건이 모두 맞을 때만 통과(합성 임시 파일로만 확인, 원자료 없음)."""
        self._refused("G1_NO_FLAG", flag=False)
        self._refused("G2_NOT_RUN", status="NEEDS_FIX")
        self._refused("G2_NO_PROTOCOL_LOCK", lock=False)
        self._refused("G3_APPROVAL_NOT_BY_USER", approved_by="claude")
        self._refused("G3_TOKEN_MISMATCH", env_token="wrong")
        self._refused("G3_TOKEN_MISMATCH", env_token=None)
        self._refused("G3_SCOPE_CHANGED_AFTER_APPROVAL", change_scope=True)
        info = self._check()
        self.assertEqual(info["approval"]["approved_by"], "user")

    def test_no_real_approval_or_manifest_present(self):
        """현재 저장소에는 사용자 승인 파일이 없다(승인 대기 상태 확인)."""
        self.assertFalse(R.APPROVAL.exists())


if __name__ == "__main__":
    unittest.main()
