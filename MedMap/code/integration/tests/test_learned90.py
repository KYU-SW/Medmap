"""판단 검증 학습판 실행 모듈(learned90) — 실제 모델 파일 없이 작은 합성 모델로 동작·안전성 확인."""
import os
import pickle
import tempfile
import unittest

import helpers  # noqa: F401  (경로 설정)
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from medmap_integration import learned90 as L

DZS = ["MM:PNEUMONIA", "MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION", "MM:COPD_EXACERBATION", "MM:PE"]


def fake_art():
    """특징: DDIMER 값이 높을수록 '판단이 바뀜' — 정보가치 후보 검사 DDIMER 이 추천돼야 함."""
    rng = np.random.default_rng(0)
    keys = ["DDIMER|last", "DDIMER|max", "DDIMER|min", "DDIMER|present", "HR|last", "HR|max", "HR|min", "HR|present"]
    med = {"DDIMER|last": 0.5, "DDIMER|max": 0.5, "DDIMER|min": 0.5, "HR|last": 90.0, "HR|max": 90.0, "HR|min": 90.0}
    ekeys = sorted(L.mm_feats({}, DZS))
    P1 = {"keys": keys, "med": med, "ekeys": ekeys, "add_dz": True, "dzs": DZS}
    rows, y = [], []
    for _ in range(400):
        d = float(rng.uniform(0, 3))
        f = {"DDIMER|last": d, "DDIMER|max": d, "DDIMER|min": d, "DDIMER|present": 1.0, "HR|last": 90.0, "HR|max": 90.0, "HR|min": 90.0, "HR|present": 1.0}
        rows.append(L._vec(dict(P1, mu=0.0, sd=1.0), f, {}, "MM:PE"))
        y.append(int(d > 1.5))
    X = np.array(rows)
    P1["mu"], P1["sd"] = X.mean(0), np.where(X.std(0) == 0, 1.0, X.std(0))
    Xs = (X - P1["mu"]) / P1["sd"]
    j1 = HistGradientBoostingClassifier(max_iter=50, random_state=0).fit(Xs, y)
    P0 = dict(P1, ekeys=[], add_dz=False)
    X0 = np.array([L._vec(dict(P0, mu=0.0, sd=1.0), {"HR|last": 90.0}, {}, "MM:PE") for _ in range(10)] * 2)
    P0["mu"], P0["sd"] = X0.mean(0), np.ones(X0.shape[1])
    yy = [0, 1] * 10
    j0s = {X_: HistGradientBoostingClassifier(max_iter=10, random_state=0).fit(X0 + np.arange(20)[:, None] * 0.01, yy) for X_ in DZS}
    q = {f"{d}|{c}": [0.2, 0.6, 1.0, 1.8, 2.6] for d in DZS for c in ["DDIMER", "NTPROBNP"]}
    return {"version": "test", "J1": {"params": P1, "model": j1}, "J0s": {"params": P0, "models": j0s},
            "dev_scores_sorted": np.sort(j1.predict_proba(Xs)[:, 1]), "alert_threshold": 0.5, "alert_rate": 0.3,
            "voi": {"cand": ["DDIMER", "NTPROBNP"], "quantiles": q}, "dzs": DZS, "str_fields": ["value", "polarity"]}


RESULT_PE = {"claims": [{"disease": "MM:PE"}], "axes": {"STAGE": {"verdict": "INSUFFICIENT", "criteria_state": "UNDETERMINED"}, "SUPPORT": {"refuting_present": False}},
             "run": {"alternatives": [{"disease": "MM:PNEUMONIA"}]}, "plan": {"questions": [], "tests": [{}]}}


class Learned90Test(unittest.TestCase):
    def test_no_model_file_attaches_nothing(self):
        os.environ.pop("MEDMAP_LEARNED90", None)
        self.assertEqual(L.attach({"observations": []}, RESULT_PE), {})

    def test_high_ddimer_raises_risk_and_missing_test_recommended(self):
        art = fake_art()
        hi = L.attach({"observations": [{"b09_test": "DDIMER", "value": 2.8}]}, RESULT_PE, art)
        lo = L.attach({"observations": [{"b09_test": "DDIMER", "value": 0.2}]}, RESULT_PE, art)
        self.assertTrue(hi["applicable"])
        self.assertGreater(hi["risk"], lo["risk"])
        self.assertTrue(hi["alert"])
        self.assertFalse(lo["alert"])
        none = L.attach({"observations": [{"b09_test": "HR", "value": 95}]}, RESULT_PE, art)
        self.assertEqual(none["tests"][0]["test"], "DDIMER")         # 결과 없는 검사 중 위험도를 가장 크게 바꾸는 것
        self.assertNotIn("DDIMER", [t["test"] for t in hi["tests"]])  # 이미 결과 있는 검사는 추천하지 않음
        self.assertNotIn("MM:PE", [a["disease"] for a in hi["alternatives"]])
        qual = L.attach({"observations": [{"b09_test": "DDIMER", "value": "POSITIVE"}]}, RESULT_PE, art)
        self.assertNotIn("DDIMER", [t["test"] for t in qual["tests"]])   # 정성 결과('양성')도 이미 한 검사
        interp = L.attach({"observations": [{"b09_code": "OBS:DDIMER_INTERPRETATION", "value": "POSITIVE", "polarity": "PRESENT"}]}, RESULT_PE, art)
        self.assertNotIn("DDIMER", [t["test"] for t in interp["tests"]])   # 발화 해석기의 정성 판정 코드
        ct = L.attach({"observations": [{"b09_code": "OBS:CTPA_RESULT", "value": "NORMAL", "polarity": "PRESENT"}]}, RESULT_PE, art)
        self.assertNotIn("DDIMER", [t["test"] for t in ct["tests"]])   # CT 혈관조영 결과가 있으면 D-dimer 추천 안 함(지침)
        f = L.featurize_case({"observations": [{"b09_code": "OBS:DDIMER_INTERPRETATION", "value": "POSITIVE"}]}, ["value"])
        self.assertEqual((f.get("DDIMER|present"), f.get("DDIMER|lab_flag=abnormal")), (1.0, 1.0))

    def test_not_target_disease_and_bad_input_safe(self):
        art = fake_art()
        r = L.attach({"observations": []}, {"claims": [{"disease": "MM:T2D"}]}, art)
        self.assertFalse(r["applicable"])
        self.assertEqual(L.attach({"observations": "x"}, RESULT_PE, art), {})   # 깨진 입력 → 아무것도 안 붙임(예외 없음)

    def test_loads_from_env_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.pkl")
            with open(p, "wb") as fh:
                pickle.dump(fake_art(), fh)
            os.environ["MEDMAP_LEARNED90"] = p
            try:
                self.assertTrue(L.attach({"observations": [{"b09_test": "DDIMER", "value": 2.5}]}, RESULT_PE)["applicable"])
            finally:
                os.environ.pop("MEDMAP_LEARNED90", None)


if __name__ == "__main__":
    unittest.main()
