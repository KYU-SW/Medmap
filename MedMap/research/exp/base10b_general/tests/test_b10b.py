"""BASE-10B 시험 — ① BASE-10A 평가·재현 결함 6건 재현·수정 확인 ② 의심 질환 검토(12질환, 기대 상태는 실행 전 지식 파일 규칙에서 손 계산)
③ 확정 진단 판정 무변경(BASE-10A 대표 사례 102개 존재 상태 동일) ④ 누출 방어(의사 가설 자기 지지·정답 차단·동결 차단)."""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401
import eval_mimic_demo_b10b as EV  # noqa: E402
import service_b09 as S  # noqa: E402
import suspicion_b10b as Q  # noqa: E402

T = "2026-06-01T12:00:00+00:00"


def lab(t, v, u, ref, at="2026-06-01T08:00:00+00:00", avail=None, **k):
    return {"test": t, "value": v, "unit": u, "collected_at": at, "available_at": avail or at, **({"ref": ref} if ref else {}), **k}


def obs(c, st="PRESENT", val=None):
    return {"code": c, "status": st, "at": "2026-06-01T09:00:00+00:00", **({"value": val} if val is not None else {})}


def req(labs=(), observations=(), wd=(), **k):
    return {"patient_id": "P1", "as_of": T, "demographics": {"age": 60, "sex": "M"}, "labs": list(labs), "observations": list(observations),
            "working_diagnoses": [{"label": w, "entered_at": T} for w in wd], **k}


SCR = lambda v, at, ref=(0.5, 1.2): lab("SCR", v, "mg/dL", list(ref), at)  # noqa: E731
OLD_AKI = [SCR(1.0, "2026-02-20T08:00:00+00:00"), SCR(2.2, "2026-02-21T08:00:00+00:00"), SCR(1.0, "2026-02-28T08:00:00+00:00"),
           SCR(1.0, "2026-05-30T08:00:00+00:00"), SCR(1.0, "2026-06-01T08:00:00+00:00")]
TNI = lambda v, at: lab("TNI", v, "ng/L", [0, 26], at, method="hs-cTnI")  # noqa: E731
# (사례, 질환) → 기대 의심 상태(실행 전 손 계산: knowledge/suspicion_b10b.yaml 규칙)
SUSP = {
    "AKI_RISE": (req([SCR(1.0, "2026-05-30T20:00:00+00:00"), SCR(1.5, "2026-06-01T08:00:00+00:00")]), {"MM:AKI": "SUPPORTED"}),
    "AKI_OLD_RECOVERED": (req(OLD_AKI), {"MM:AKI": "WEAK"}),
    "SCR_SINGLE_HIGH": (req([SCR(2.0, "2026-06-01T08:00:00+00:00")]), {"MM:AKI": "SUPPORTED", "MM:CKD": "SUPPORTED"}),
    "SCR_SINGLE_NORMAL": (req([SCR(0.8, "2026-06-01T08:00:00+00:00")]), {"MM:AKI": "WEAK", "MM:CKD": "WEAK"}),
    "A1C_SINGLE": (req([lab("HBA1C", 7.0, "%", [4, 6])]), {"MM:T2D": "SUPPORTED"}),
    "GLU_NO_SYMPTOM": (req([lab("GLU", 250, "mg/dL", [70, 100])]), {"MM:T2D": "INFO_NEEDED"}),
    "GLU_SYMPTOM": (req([lab("GLU", 250, "mg/dL", [70, 100])], [obs("MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")]), {"MM:T2D": "SUPPORTED"}),
    "CHEST_PAIN_ONLY": (req([], [obs("MM:CC_CHEST_PAIN")]), {"MM:MYOCARDIAL_INFARCTION": "INFO_NEEDED"}),
    "HS_TNI_HIGH": (req([TNI(80, "2026-06-01T08:00:00+00:00")]), {"MM:MYOCARDIAL_INFARCTION": "SUPPORTED"}),
    "NTPROBNP_HIGH": (req([lab("NTPROBNP", 3000, "pg/mL", [0, 353])]), {"MM:HEART_FAILURE": "SUPPORTED"}),
    "DYSPNEA_ONLY": (req([], [obs("MM:CC_DYSPNEA")]), {"MM:PE": "INFO_NEEDED", "MM:HEART_FAILURE": "INFO_NEEDED", "MM:COPD": "INFO_NEEDED"}),
    "DYSPNEA_VTE": (req([], [obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE")]), {"MM:PE": "SUPPORTED"}),
    # [실행 후 정정] 기대값 WEAK → INFO_NEEDED: 손 계산 때 Q3(혈역학 불안정 + 증상)의 부분 충족을 빠뜨림 — 규칙 정의상 혈역학 상태·임상 확률 미확인이면 '구별 정보 부족'이 맞음
    "DYSPNEA_NO_RISK": (req([], [obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE", "ABSENT"), obs("MM:HX_LOWER_LIMB_FRACTURE", "ABSENT")]), {"MM:PE": "INFO_NEEDED"}),
    "DYSPNEA_NO_RISK_STABLE": (req([], [obs("MM:CC_DYSPNEA"), obs("MM:HX_VTE", "ABSENT"), obs("MM:HX_LOWER_LIMB_FRACTURE", "ABSENT"),
                                        obs("MM:HAEMODYNAMIC_INSTABILITY", "ABSENT"), obs("OBS:PE_CLINICAL_PROBABILITY", val="LOW")]), {"MM:PE": "WEAK"}),
    "PE_PERFUSION_NORMAL": (req([], [obs("OBS:VQ_SCAN_RESULT", val="NORMAL_PERFUSION")], ["폐색전증"]), {"MM:PE": "WEAK"}),
    "PNA_SIGNS": (req([], [obs("MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED")]), {"MM:PNEUMONIA": "SUPPORTED"}),
    "COUGH_ONLY": (req([], [obs("MM:CC_COUGH")]), {"MM:PNEUMONIA": "INFO_NEEDED"}),
    "COPD_RISK": (req([], [obs("MM:CC_DYSPNEA"), obs("MM:HX_RISK_EXPOSURE")]), {"MM:COPD": "SUPPORTED"}),
    "ECOPD": (req([], [obs("MM:HX_COPD_DIAGNOSED"), obs("MM:DYSPNEA_WORSENING")]), {"MM:COPD_EXACERBATION": "SUPPORTED"}),
    "WORSENING_ONLY": (req([], [obs("MM:DYSPNEA_WORSENING")]), {"MM:COPD_EXACERBATION": "INFO_NEEDED"}),
    "LUNG_MASS": (req([], [obs("MM:LUNG_MASS_OR_NODULE_ON_IMAGING")]), {"MM:LUNG_CANCER": "SUPPORTED"}),
    "HEMOPTYSIS_ONLY": (req([], [obs("MM:CC_HEMOPTYSIS")]), {"MM:LUNG_CANCER": "INFO_NEEDED"}),
    "FERRITIN_LOWISH": (req([lab("FERRITIN", 50, "ug/L", [15, 300])]), {"MM:IRON_DEFICIENCY": "SUPPORTED"}),
    "HB_LOW_ONLY": (req([lab("HB", 9.0, "g/dL", [13.5, 17.5])]), {"MM:IRON_DEFICIENCY": "SUPPORTED", "MM:IRON_DEFICIENCY_ANEMIA": "INFO_NEEDED"}),
    "HB_LOW_FER": (req([lab("HB", 9.0, "g/dL", [13.5, 17.5]), lab("FERRITIN", 50, "ug/L", [15, 300])]), {"MM:IRON_DEFICIENCY_ANEMIA": "SUPPORTED"}),
}


def _susp(r):
    return S.review(copy.deepcopy(r))["suspicion_review"]


class TestSuspicionStates(unittest.TestCase):
    pass


def _mk(name, r, exp):
    def t(self):
        sv = _susp(r)["by_disease"]
        self.assertEqual({k: sv[k]["state"] for k in exp}, exp, name)
    return t


for _n, (_r, _e) in SUSP.items():
    setattr(TestSuspicionStates, f"test_{_n}", _mk(_n, _r, _e))


class TestSuspicionPolicy(unittest.TestCase):
    def test_empty_request_no_alert(self):
        sv = _susp(req())
        self.assertEqual(sv["candidates"], [])
        self.assertTrue(all(v["state"] == "NOT_ASSESSABLE" and not v["actions"] and not v["safety_actions"] for v in sv["by_disease"].values()))

    def test_hypothesis_not_self_support(self):
        sv = _susp(req(wd=list(EV.LABELS.values())))
        self.assertEqual(sv["candidates"], [])
        self.assertTrue(all(v["state"] == "NOT_ASSESSABLE" for v in sv["by_disease"].values()))

    def test_dyspnea_alone_not_candidate(self):
        sv = _susp(SUSP["DYSPNEA_ONLY"][0])
        self.assertNotIn("MM:PE", [c["concept"] for c in sv["candidates"]])
        kinds = [a["kind"] for a in sv["by_disease"]["MM:PE"]["actions"]]
        self.assertIn("ASK", kinds)                                   # 위험인자 질문
        self.assertEqual(sv["by_disease"]["MM:PE"]["safety_actions"], [])

    def test_suspicion_not_converted_to_diagnosis(self):
        o = S.review(copy.deepcopy(SUSP["DYSPNEA_VTE"][0] | {"working_diagnoses": [{"label": "폐색전증", "entered_at": T}]}))
        b = next(x for x in o["reviews"] if x["concept"] == "MM:PE")
        self.assertEqual(b["suspicion"]["state"], "SUPPORTED")
        self.assertFalse(str(b["existence"]["status"]).startswith("CRITERIA_MET"))

    def test_old_aki_against_and_no_candidate(self):
        sv = _susp(SUSP["AKI_OLD_RECOVERED"][0])
        self.assertEqual([a["id"] for a in sv["by_disease"]["MM:AKI"]["against"]], ["N1"])
        self.assertNotIn("MM:AKI", [c["concept"] for c in sv["candidates"]])

    def test_already_available_not_requested(self):
        r = req([SCR(2.0, "2026-06-01T08:00:00+00:00"), lab("UACR", 45, "mg/g", None)])
        acts = [a["item"] for a in _susp(r)["by_disease"]["MM:CKD"]["actions"]]
        self.assertFalse(any("ACR)" in a and a.startswith("소변") for a in acts), acts)

    def test_single_a1c_repeat_test(self):
        kinds = [a["kind"] for a in _susp(SUSP["A1C_SINGLE"][0])["by_disease"]["MM:T2D"]["actions"]]
        self.assertIn("REPEAT_TEST", kinds)

    def test_pending_result_await(self):
        r = req([SCR(2.0, "2026-06-01T08:00:00+00:00"), {"test": "SCR", "value": None, "unit": "mg/dL", "collected_at": "2026-06-01T10:00:00+00:00", "state": "PENDING"}])
        kinds = [a["kind"] for a in _susp(r)["by_disease"]["MM:AKI"]["actions"]]
        self.assertEqual(kinds[0], "AWAIT_RESULT")

    def test_safety_separate_list(self):
        sv = _susp(SUSP["SCR_SINGLE_HIGH"][0])["by_disease"]["MM:AKI"]
        self.assertTrue(sv["safety_actions"] and all(a["kind"] == "SAFETY_REVIEW" for a in sv["safety_actions"]))
        self.assertFalse(any(a["kind"] == "SAFETY_REVIEW" for a in sv["actions"]))

    def test_unit_missing_not_used(self):
        r = req([lab("SCR", 2.0, None, [0.5, 1.2])])
        self.assertEqual(_susp(r)["by_disease"]["MM:AKI"]["state"], "NOT_ASSESSABLE")

    def test_knowledge_registry_rejects_hypothesis_and_bad_quote(self):
        import yaml
        k = yaml.safe_load(Q.KNOW.read_text(encoding="utf-8"))
        k1 = copy.deepcopy(k)
        k1["diseases"]["MM:PE"]["supporting"][0]["all_of"] = ["hyp:MM:PE"]
        with self.assertRaises(Q.SuspicionKnowledgeError):
            Q.validate(k1)
        k2 = copy.deepcopy(k)
        k2["diseases"]["MM:T2D"]["supporting"][0]["source"]["quote"] = "이 문장은 원문에 없음"
        if R_has_text("B09-ADA26"):
            with self.assertRaises(Q.SuspicionKnowledgeError):
                Q.validate(k2)

    def test_all_12_registered(self):
        self.assertEqual(set(Q.knowledge()["diseases"]), set(EV.LABELS))


def R_has_text(sid):
    import registry_b09 as R
    return R._source_text(sid) is not None


class TestEvalDefectsFixed(unittest.TestCase):
    """BASE-10A 평가·재현 결함 재현(수정 전 FLAT0) → 수정 후(FLAT) 확인."""

    def _r(self, labs, start="2026-05-25T00:00:00+00:00"):
        return {"as_of": T, "encounter_start": start, "demographics": {"age": 60, "sex": "M"}, "labs": labs}

    def test_d1_old_recovered_aki(self):
        r = self._r(OLD_AKI)
        self.assertEqual(EV.flat(r, fixed=False)["MM:AKI"], "CRITERIA_MET")         # 결함 재현(BASE-10A 단순 기준)
        self.assertEqual(EV.flat(r, fixed=True)["MM:AKI"], "CRITERIA_NOT_MET")
        cur = self._r([SCR(1.0, "2026-05-30T20:00:00+00:00"), SCR(1.5, "2026-06-01T08:00:00+00:00")])
        self.assertEqual(EV.flat(cur, fixed=True)["MM:AKI"], "CRITERIA_MET")

    def test_d4_unit_missing_not_defaulted(self):
        r = self._r([lab("HBA1C", 7.0, None, [4, 6], "2026-01-01T08:00:00+00:00"), lab("HBA1C", 7.2, None, [4, 6])])
        self.assertEqual(EV.flat(r, fixed=False)["MM:T2D"], "CRITERIA_MET")
        self.assertEqual(EV.flat(r, fixed=True)["MM:T2D"], "CRITERIA_NOT_MET")
        src = (ROOT / "tools" / "eval_mimic_demo_b10b.py").read_text(encoding="utf-8")
        self.assertNotIn("else unit,", src)

    def test_d2_freeze_fail_blocks_before_answer(self):
        with mock.patch.object(EV, "_freeze_check", return_value=(False, {"changed": ["x"]}, "")), \
                mock.patch("pandas.read_csv", side_effect=AssertionError("정답 접근")) as rc:
            with self.assertRaises(SystemExit) as cm:
                EV.score("no_such_run")
            self.assertEqual(cm.exception.code, 2)
            rc.assert_not_called()

    def test_d6_score_requires_all_methods_in_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(EV, "OUTD", Path(d)), \
                mock.patch.object(EV, "_freeze_check", return_value=(True, {"digest": "x"}, "")):
            (Path(d) / "r1").mkdir()
            with self.assertRaises(SystemExit) as cm:
                EV.score("r1")
            self.assertIn("재사용하지 않음", str(cm.exception.code))

    @staticmethod
    def _pkg(f):                                                   # 개발 폴더 package_files/ 또는 재현 패키지 루트
        for d in (ROOT / "package_files", ROOT.parents[1]):
            if (d / f).is_file():
                return (d / f).read_text(encoding="utf-8")
        raise FileNotFoundError(f)

    def test_d5_test_scripts_propagate_failure(self):
        for f in ("run_all_tests.sh", "run_public_eval.sh"):
            s = self._pkg(f)
            self.assertIn("set -euo pipefail", s, f)
        for f in ("mutation_b09.py", "capability_b10b.py"):
            self.assertIn("sys.exit(", (ROOT / "tools" / f).read_text(encoding="utf-8"), f)

    def test_d6_public_eval_runs_all_methods(self):
        s = self._pkg("run_public_eval.sh")
        for m in EV.REQUIRED + EV.OPTIONAL:
            self.assertIn(f"--method {m}", s, m)

    def test_forced_failure_hook(self):
        if os.environ.get("BASE10B_FORCE_FAIL") == "1":            # 종료 코드 전달 확인용(run_all_tests.sh 가 0 이 아닌 코드로 끝나야 함)
            self.fail("강제 실패(종료 코드 전달 확인)")


class TestConfirmUnchanged(unittest.TestCase):
    """확정 진단 판정 무변경: BASE-10A 대표·경계 사례의 존재 상태가 BASE-10A 서비스와 같다(서로 다른 프로세스)."""

    def test_existence_same_as_b10a(self):
        code = ("import sys,json,copy; sys.path.insert(0,sys.argv[1]); sys.path.insert(0,sys.argv[1]+'/tests'); import b09paths, service_b09 as S, scenarios_b10a as SC;"
                "out={}\nfor k,v in SC.S.items():\n r=v[1] if isinstance(v,tuple) else v\n o=S.review(copy.deepcopy(r))\n out[str(k)]=[(b['concept'],b['existence']['status']) for b in o.get('reviews',[])]\n"
                "print(json.dumps(out))")
        res = {}
        for d in (ROOT.parent / "base10a_general", ROOT):
            p = subprocess.run([sys.executable, "-I", "-B", "-W", "ignore", "-c", code, str(d)], capture_output=True, text=True, timeout=1200)
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            res[d.name] = json.loads(p.stdout.strip().splitlines()[-1])
        a, b = res["base10a_general"], res[ROOT.name]
        self.assertEqual(len(a), len(b))
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
