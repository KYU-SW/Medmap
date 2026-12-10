"""BASD 공식 추론(main.py --run_mode test → inference.asd_test → dataset.evaluate) 을 그대로 실행하면서, 공식 지표 함수(compute_metrics)에 넘어오는
환자별 최종 감별 분포·참 질환·문진한 증거를 그대로 기록한다(계산 무변경). Python 3.12 호환 보정(run_basd.py 와 같음) 포함.
사용: python infer_basd_capture.py <capture.npz> <main.py> <공식 인자...>"""
import random
import runpy
import sys

import numpy as np

_orig = random.Random.sample


def _sample(self, population, k, *a, **kw):
    if isinstance(population, (set, frozenset)):
        population = sorted(population)
    return _orig(self, population, k, *a, **kw)


random.Random.sample = _sample
random.sample = random._inst.sample
OUT = sys.argv[1]
main_py = sys.argv[2]
sys.argv = [main_py] + sys.argv[3:]
sys.path.insert(0, __import__("os").path.dirname(main_py))
import dataset  # noqa: E402  (공식 모듈)

CAP = {"final": [], "true": [], "inquired": [], "all_state": []}
_cm = dataset.compute_metrics


def _capture(target_differential, true_disease, final_diagnosis, all_diags, valid_timesteps, all_state, inquired, *a, **kw):
    CAP["final"].append(np.array(final_diagnosis, dtype=np.float32))
    CAP["true"].append(np.array(true_disease))
    CAP["inquired"].append(np.array(inquired, dtype=np.int8))
    CAP["all_state"].append(np.array(all_state, dtype=np.int8))
    return _cm(target_differential, true_disease, final_diagnosis, all_diags, valid_timesteps, all_state, inquired, *a, **kw)


dataset.compute_metrics = _capture
_env_init = dataset.ASDPatientInteractionSimulator.__init__


def _env(self, *a, **kw):
    _env_init(self, *a, **kw)
    CAP["patho_keys"] = list(self.pathology_index_2_key)
    CAP["symptom_keys"] = list(self.symptom_index_2_key)


dataset.ASDPatientInteractionSimulator.__init__ = _env
try:
    runpy.run_path(main_py, run_name="__main__")
finally:
    if CAP["final"]:
        np.savez_compressed(OUT, final=np.concatenate(CAP["final"]), true=np.concatenate(CAP["true"]), inquired=np.concatenate(CAP["inquired"]),
                            all_state=np.concatenate(CAP["all_state"]), patho_keys=np.array(CAP.get("patho_keys", [])), symptom_keys=np.array(CAP.get("symptom_keys", [])))
        print("captured", sum(len(x) for x in CAP["final"]))
