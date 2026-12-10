"""신규 승인 경로 관문 차단 시험(합성 승인 파일·임시 고정 파일). 실제 승인 파일·데이터에 접근하지 않는다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import governance_v5 as G  # noqa: E402


class GateV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.CODE = G.code_files()                         # 실제 적재 목록(별도 프로세스) — 시험 동안 재사용
        cls.KNOW = G.knowledge_files()

    def setUp(self):
        self.td = Path(tempfile.mkdtemp())
        self.duc, self.pre, self.fz, self.sf = (self.td / n for n in ("duc.md", "prereg.md", "frozen.json", "safety.json"))
        self.duc.write_text("조건", encoding="utf-8")
        self.pre.write_text("사전등록", encoding="utf-8")
        self.fz.write_text(json.dumps({"code": {f: G.sha(G.EXP / f) for f in self.CODE}, "knowledge": {f: G.sha(G.EXP / f) for f in self.KNOW},
                                       "prereg": G.sha(self.pre)}), encoding="utf-8")
        self.sf.write_text(json.dumps({"passed": True, "frozen_sha256": G.sha(self.fz)}), encoding="utf-8")
        self.p = [mock.patch.object(G, "DUC", self.duc), mock.patch.object(G, "PREREG", self.pre), mock.patch.object(G, "FROZEN", self.fz),
                  mock.patch.object(G, "SAFETY", self.sf), mock.patch.object(G, "_in_test", return_value=False),
                  mock.patch.object(G, "code_files", return_value=self.CODE), mock.patch.object(G, "knowledge_files", return_value=self.KNOW)]
        for x in self.p:
            x.start()
        self.appr = self.td / "approval.json"
        self.good = {"approval_type": G.APPROVAL_TYPE, "experiment": G.EXPERIMENT, "approved_by": "user", "user_statement": G.STATEMENT,
                     "user_confirmed_at": "2026-11-27T00:00:00+09:00", "allowed_datasets": list(G.REQUESTED["datasets"]),
                     "allowed_cohort": G.REQUESTED["cohort"], "not_allowed": list(G.FORBIDDEN_REQUIRED),
                     "data_use_conditions": {"confirmed_by_user": True, "doc_sha256": G.sha(self.duc)},
                     "institution_irb": {"status": "CONFIRMED_EXEMPT", "evidence_ref": "SYNTHETIC-TEST"}, "frozen_sha256": G.sha(self.fz),
                     "prereg_sha256": G.sha(self.pre), "allowed_timepoints": ["T0", "T1"], "allowed_outputs": list(G.REQUESTED["outputs"])}

    def tearDown(self):
        for x in self.p:
            x.stop()

    def gate(self, d=None, flag=True, env=None, approval=None):
        if d is not None:
            self.appr.write_text(json.dumps(d), encoding="utf-8")
        return G.gate_v5("RUN_SYNTH_01", flag, self.td / "sealed", approval or self.appr, env={} if env is None else env)

    def blocked(self, code, **k):
        with self.assertRaises(G.Refused) as cm:
            self.gate(**k)
        self.assertIn(code, str(cm.exception))

    def mod(self, **kv):
        d = json.loads(json.dumps(self.good))
        d.update(kv)
        return d

    def test_00_all_conditions_pass(self):                  # 관문 자체가 늘 막히는 '고정 BLOCK' 이 아님을 확인
        self.assertEqual(self.gate(self.good)["approval_type"], G.APPROVAL_TYPE)

    def test_01_no_approval(self):
        self.blocked("C01", approval=self.td / "none.json")

    def test_01b_statement_missing(self):
        self.blocked("C01", d=self.mod(user_statement="agent wrote this"))

    def test_02_dataset(self):
        self.blocked("C02", d=self.mod(allowed_datasets=["MIMIC-IV 3.1 hosp", "MIMIC-IV-ED 2.2"]))
        self.blocked("C02", d=self.mod(allowed_datasets=G.REQUESTED["datasets"][:3]))        # Note 2.2 시각 사용 누락 승인 거부

    def test_03_cohort(self):
        self.blocked("C03", d=self.mod(allowed_cohort="ALL_ED"))

    def test_04_forbidden_list_and_loader(self):
        self.blocked("C04", d=self.mod(not_allowed=["Ext-PE TEST"]))
        with mock.patch.object(G, "static_forbidden_scan", return_value=["note.text"]):
            self.blocked("C04:forbidden_table", d=self.good)

    def test_05_data_use(self):
        self.blocked("C05", d=self.mod(data_use_conditions={"confirmed_by_user": False, "doc_sha256": G.sha(self.duc)}))

    def test_06_institution(self):
        self.blocked("C06", d=self.mod(institution_irb={"status": "UNCONFIRMED", "evidence_ref": ""}))

    def test_07_code_hash(self):
        fz = json.loads(self.fz.read_text())
        fz["code"][next(iter(fz["code"]))] = "0" * 64
        self.fz.write_text(json.dumps(fz))
        self.blocked("C07", d=self.mod(frozen_sha256=G.sha(self.fz)))

    def test_08_knowledge_hash(self):
        fz = json.loads(self.fz.read_text())
        fz["knowledge"][next(iter(fz["knowledge"]))] = "0" * 64
        self.fz.write_text(json.dumps(fz))
        self.blocked("C08", d=self.mod(frozen_sha256=G.sha(self.fz)))

    def test_09_prereg(self):
        self.blocked("C09", d=self.mod(prereg_sha256="0" * 64))

    def test_10_safety_tests(self):
        self.sf.write_text(json.dumps({"passed": False, "frozen_sha256": G.sha(self.fz)}))
        self.blocked("C10", d=self.good)
        self.sf.write_text(json.dumps({"passed": True, "frozen_sha256": "0" * 64}))   # 다른 코드에서 나온 통과 증거
        self.blocked("C10", d=self.good)

    def test_11_flag(self):
        self.blocked("C11", d=self.good, flag=False)

    def test_12_agent_env(self):
        self.blocked("C12", d=self.good, env={"CLAUDECODE": "1"})

    def test_12b_agent_env_isolated_passes(self):
        self.assertEqual(G.gate_v5("RUN_SYNTH_01", True, self.td / "sealed", self._w(self.good), env={"CLAUDECODE": "1"}, isolated_output=True)["experiment"], G.EXPERIMENT)

    def test_12c_isolation_check_real_fds(self):
        self.assertFalse(G.isolated_output_ok(self.td / "no_such_dir"))      # 시험 프로세스 출력은 봉인 폴더 파일이 아님

    def test_06b_statute_determination(self):
        ok = {"status": G.INST_STATUTE, "determined_by": "user", "irb_confirmed": False, "evidence_ref": "X",
              "basis": list(G.INST_STATUTE_BASIS), "institution_rule_checked": False}
        self.assertEqual(self.gate(self.mod(institution_irb=ok))["experiment"], G.EXPERIMENT)
        for bad in ({**ok, "irb_confirmed": True}, {**ok, "basis": ["생명윤리법 제2조 제1호"]}, {k: v for k, v in ok.items() if k != "institution_rule_checked"}):
            self.blocked("C06", d=self.mod(institution_irb=bad))

    def _w(self, d):
        self.appr.write_text(json.dumps(d), encoding="utf-8")
        return self.appr

    def test_13_broader_scope(self):
        self.blocked("C13", d=self.mod(allowed_timepoints=["T0"]))

    def test_14_test_process(self):
        with mock.patch.object(G, "_in_test", return_value=True):
            self.blocked("C14", d=self.good)

    def test_template_is_refused(self):
        t = ROOT / "governance" / "USER_APPROVAL_TEMPLATE_v5.json"
        if t.is_file():
            with self.assertRaises(G.Refused):
                self.gate(approval=t)

    def test_no_rg_status_written(self):
        src = (ROOT / "governance_v5.py").read_text(encoding="utf-8")
        self.assertNotIn("rg.py", src.split('"""', 2)[2])     # 관문이 RG 기록 도구를 호출하지 않는다(RUN 위조 방지)
        self.assertNotIn("set-status", src)


if __name__ == "__main__":
    unittest.main()
