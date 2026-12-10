"""BASE-11 시험: ① 공통 결함 A·B 재현(BASE-10B 원본) → 수정판 해소 ② 복합질환 검증 사례 45개(5조합 × 8 + 일반화) ③ 공통 코드 질병 이름 하드코딩 없음
④ 같은 입력의 순서(사건 순서·질병 등록 순서)만 바꿔도 결과 같음 ⑤ 의사 잠정 진단·기존 질환 기록이 새 질환 근거가 되지 않음 ⑥ 동결 기준선 BASE-10B 무수정."""
from __future__ import annotations

import copy
import json
import random
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import b11paths  # noqa: E402,F401
import scenarios_b11 as SC  # noqa: E402
import service_b11 as S  # noqa: E402

LBL = ["급성 신손상", "만성 신장병", "제2형 당뇨병", "철결핍", "철결핍성 빈혈", "심부전", "급성 심근경색", "폐색전증", "폐렴", "COPD", "COPD 급성 악화", "폐암"]


def tiers(c):
    return {x["concept"]: x["tier"] for x in c["candidates"] + c["not_candidates"]}


class TestCommonDefects(unittest.TestCase):
    def test_A_strong_refutation(self):
        r = SC.req([], observations=[SC.obs("MM:CC_DYSPNEA"), SC.obs("MM:HX_VTE"), SC.obs("OBS:VQ_SCAN_RESULT", val="NORMAL_PERFUSION", h=2)])
        d, _, _, _ = S.run(copy.deepcopy(r), fix=False, info=False)
        e, _, _, _ = S.run(copy.deepcopy(r), fix=True, info=False)
        self.assertEqual(d["MM:PE"]["state"], "SUPPORTED")                # 결함 재현(BASE-10B 원본)
        self.assertEqual(e["MM:PE"]["state"], "WEAK")
        self.assertTrue(e["MM:PE"]["refuted"])

    def test_B_anemia_not_iron_support(self):
        r = SC.req([], labs=[SC.HB(10.0)])
        d, _, _, _ = S.run(copy.deepcopy(r), fix=False, info=False)
        e, _, _, _ = S.run(copy.deepcopy(r), fix=True, info=False)
        self.assertEqual(d["MM:IRON_DEFICIENCY"]["state"], "SUPPORTED")    # 결함 재현
        self.assertEqual(e["MM:IRON_DEFICIENCY"]["state"], "INFO_NEEDED")
        self.assertEqual([t["id"] for t in e["MM:IRON_DEFICIENCY"]["info_triggers"]], ["T1"])

    def test_B_normal_ferritin_not_exclusion(self):
        e, _, _, _ = S.run(SC.req([], labs=[SC.HB(10.0), SC.FER(300)]), fix=True, info=False)
        self.assertEqual(e["MM:IRON_DEFICIENCY"]["state"], "WEAK")             # 근거 약함 — 배제 아님
        self.assertNotIn("EXCLUDED", json.dumps(e["MM:IRON_DEFICIENCY"]))

    def test_ferritin_low_still_supported(self):
        e, _, _, _ = S.run(SC.req([], labs=[SC.HB(10.0), SC.FER(50)]), fix=True, info=False)
        self.assertEqual(e["MM:IRON_DEFICIENCY"]["state"], "SUPPORTED")


class TestScenarios(unittest.TestCase):
    def test_all_scenarios(self):
        p = subprocess.run([sys.executable, "-I", "-B", "-W", "ignore", str(ROOT / "tools" / "run_scenarios_b11.py")], capture_output=True, text=True, timeout=1800)
        self.assertEqual(p.returncode, 0, p.stdout[-1500:] + p.stderr[-800:])


class TestNoHardcode(unittest.TestCase):
    def test_common_code_has_no_disease_names(self):
        for f in ("combo_b11.py", "suspicion_b11.py"):
            code = re.sub(r'""".*?"""', "", (ROOT / f).read_text(encoding="utf-8"), flags=re.S)
            code = "\n".join(l.split("#")[0] for l in code.splitlines())
            self.assertIsNone(re.search(r"MM:[A-Z_]+", code), f)
            for w in ("COPD", "AKI", "CKD", "PE\"", "폐색전", "신손상", "당뇨", "심부전", "폐렴", "철결핍", "심근경색"):
                self.assertNotIn(w, code, f"{f}: {w}")


class TestOrderInvariance(unittest.TestCase):
    def test_shuffle_events_and_registration(self):
        r = SC.S["COPD_PE/DISTINCT"] | {}
        r = copy.deepcopy(r)
        r["observations"] += [SC.obs("MM:CC_DYSPNEA", h=5)]
        r["labs"] = [SC.HB(10.0), SC.FER(50), SC.SCR(2.6, 4)]
        _, c0, _, _ = S.run(copy.deepcopy(r))
        rnd = random.Random(7)
        for _ in range(3):
            r2 = copy.deepcopy(r)
            rnd.shuffle(r2["observations"])
            rnd.shuffle(r2["labs"])
            r2["known_conditions"] = list(reversed(r2["known_conditions"]))
            _, c1, _, _ = S.run(r2)
            self.assertEqual([(x["concept"], x["tier"]) for x in c0["candidates"]], [(x["concept"], x["tier"]) for x in c1["candidates"]])
            self.assertEqual(tiers(c0), tiers(c1))

    def test_registration_order(self):
        import combo_b11 as C
        import registry_b09 as R
        r = SC.S["COPD_PE/ALL_SHARED"]
        _, c0, _, _ = S.run(copy.deepcopy(r))
        orig = R.packs
        try:
            R.packs = lambda: tuple(reversed(orig()))
            C.knowledge.cache_clear()
            _, c1, _, _ = S.run(copy.deepcopy(r))
        finally:
            R.packs = orig
        self.assertEqual([(x["concept"], x["tier"]) for x in c0["candidates"]], [(x["concept"], x["tier"]) for x in c1["candidates"]])


class TestNoSelfSupport(unittest.TestCase):
    def test_working_dx_only(self):
        r = SC.req([], wd=LBL)
        _, c, _, _ = S.run(r)
        self.assertEqual(c["candidates"], [])

    def test_known_condition_only(self):
        r = SC.req(["COPD", "만성 신장병", "심부전", "제2형 당뇨병"])
        _, c, _, _ = S.run(r)
        self.assertEqual(c["candidates"], [])
        self.assertEqual(sorted(x["concept"] for x in c["existing"]), ["MM:CKD", "MM:COPD", "MM:HEART_FAILURE", "MM:T2D"])


class TestBaselineFrozen(unittest.TestCase):
    def test_b10b_freeze_unchanged(self):
        f = ROOT.parent / "base10b_general" / "tools" / "freeze_b10b.py"
        if not (ROOT.parent / "base10b_general" / "outputs" / "freeze_b10b.json").exists():
            self.skipTest("BASE-10B 동결 기록 없음(패키지)")
        p = subprocess.run([sys.executable, "-I", str(f), "--check"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout[:300])


if __name__ == "__main__":
    unittest.main()
