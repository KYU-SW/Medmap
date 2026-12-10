"""변이 시험: 핵심 조건을 하나씩 일부러 틀리게 바꾼 뒤(하위 프로세스 안 monkeypatch — 원본 파일 수정 없음) BASE-03 시험을 돌려 실패가 나는지 확인.
실패 0 = 그 변이를 시험이 못 잡음(시험 약점). 출력: outputs/mutation_results.json."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
PRE = f"""
import os, sys, unittest, copy
os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1'
sys.path.insert(0, {str(HERE)!r}); sys.path.insert(0, {str(HERE / 'tests')!r})
import b03paths, renal_interp as RI, kmod_v2 as KM, merge as MG, bridge as B, engine_b03 as E
_P = RI.params
def setp(**kw):
    def f():
        p = _P(); p.update(kw); return p
    RI.params = f
_D = KM.doc
def patch_doc(fn):
    def g():
        d = copy.deepcopy(_D()); fn(d); return d
    KM.doc = g
"""
POST = """
import test_base03 as T
s = unittest.defaultTestLoader.loadTestsFromModule(T)
r = unittest.TextTestRunner(stream=open(os.devnull,'w'), verbosity=0).run(s)
fails = sorted({str(t[0]).split(' ')[0] for t in r.failures + r.errors})
print('RESULT', r.testsRun, len(r.failures), len(r.errors), ';'.join(fails))
"""
MUTATIONS = {
    "M01_abs_rise_0.3_to_0.4": "setp(scr_abs_rise_mg_dl=0.4)",
    "M02_window_48h_to_72h": "setp(scr_abs_rise_window_h=72)",
    "M03_ratio_1.5_to_1.4": "setp(scr_ratio_definition=1.4)",
    "M04_ratio_window_7d_to_365d(old_baseline_as_recent)": "setp(scr_ratio_window_d=365)",
    "M05_stage2_ratio_2.0_to_2.1": "setp(scr_ratio_stage2=2.1)",
    "M06_uo_rate_strict_lt_to_le": "setp(uo_rate_ml_kg_h=0.5000001)",
    "M07_uo_hours_6_to_5": "setp(uo_hours_stage1=5)",
    "M08_boundary_inclusive_to_exclusive(0.3)": "setp(scr_abs_rise_mg_dl=0.3000001)",
    "M09_drop_steady_state_condition_on_G": "patch_doc(lambda d: [r.pop('conditions', None) for e in d['extends'] for r in e['rules'] if r['id'].startswith('C1')])",
    "M10_scr_4_0_without_definition": "patch_doc(lambda d: [r.__setitem__('premises', ['aki_scr_ge_4_0']) for m in d['modules'] for r in m['rules'] if r['id']=='A14'])",
    "M11_bridge_time_unaware(BASE-02 behaviour)": "_R = B.run_engine\ndef ru(*a, **k):\n    k['time_aware']=False; return _R(*a, **k)\nB.run_engine = ru",
    "M12_missing_uo_treated_normal": "_U = RI.uo_criteria\ndef uo(evs, wts, T, p, au):\n    return _U(evs, wts, T, p, au) if evs else {l: ('ABSENT','MUT',()) for l in ('aki_uo_lt_0_5_6h','aki_uo_lt_0_5_12h','aki_uo_lt_0_3_24h','aki_uo_anuria_12h')}\nRI.uo_criteria = uo",
    "M13_acr_300_to_A3": "RI._cat_acr = lambda v, c: 'A1' if v < c['A2'][0] else ('A2' if v < c['A2'][1] else 'A3')",
    "M14_hypothesis_as_support(validator_off)": "KM.validate = lambda d=None: {}\npatch_doc(lambda d: d['modules'][0]['rules'].append({'id':'MUT','kind':'STRICT','premises':['hyp:MM:AKI'],'conclusion':'state:MM:AKI_CRITERIA_MET','review_status':'ACTIVE_RESEARCH','source':{'id':'KDIGO-AKI-2012','location':'x'},'k':{}}))",
    "M15_unit_conversion_88.4_to_100": "setp(umol_per_mg_dl=100.0)",
    "M16_single_scr_chronic(persist_days_0)": "setp(chronicity_days=0)",
    "M19_stale_egfr_used_as_latest": "_C = RI.ckd_literals\ndef cl(e, a, p, au, newest_scr_t=None):\n    return _C(e, a, p, au, None)\nRI.ckd_literals = cl",
    "M20_future_hypothesis_used(active_hypotheses_no_time)": "import hypothesis as H\nH.active_hypotheses_at = lambda items, as_of: (H.active_hypotheses(items), [])",
    "M17_same_time_conflict_take_max": "_S = RI._scr_points\ndef sp(evs, p, au):\n    pts, bad = _S(evs, p, au)\n    for x in pts: x.lo = x.hi\n    return pts, bad\nRI._scr_points = sp",
}


def main():
    out = {}
    base = subprocess.run([PY, "-I", "-W", "ignore", "-c", PRE + POST], capture_output=True, text=True, timeout=900)
    out["BASELINE_NO_MUTATION"] = base.stdout.strip().splitlines()[-1] if base.stdout.strip() else base.stderr[-400:]
    for name, code in MUTATIONS.items():
        p = subprocess.run([PY, "-I", "-W", "ignore", "-c", PRE + code + "\n" + POST], capture_output=True, text=True, timeout=900)
        line = next((x for x in p.stdout.splitlines() if x.startswith("RESULT")), None)
        if line is None:
            out[name] = {"detected": True, "how": "CRASH", "stderr_tail": p.stderr[-300:]}
            continue
        _r, n, f, e, which = (line.split(" ", 4) + [""])[:5]
        out[name] = {"detected": int(f) + int(e) > 0, "tests_run": int(n), "failures": int(f), "errors": int(e), "failing_tests": which.split(";") if which else []}
    # 검증기(verify_quotes) 자체 변이: 인용 수치를 바꾸면 못 찾아야 한다
    sys.path.insert(0, str(HERE))
    import re
    import verify_quotes as VQ
    pat = re.compile(VQ._pattern("Increase in SCr by ≥0.4 mg/dl"))
    pages = VQ._pages(VQ.TXT / VQ.FILES["KDIGO-AKI-2012"])
    out["M18_verifier_altered_quote_0.4"] = {"detected": not VQ._found(pat, pages[11])}
    pat_ok = re.compile(VQ._pattern("Increase in SCr by ≥0.3 mg/dl"))
    out["M18_control_true_quote_found"] = {"found": VQ._found(pat_ok, pages[11])}
    (HERE / "outputs" / "mutation_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    det = [k for k, v in out.items() if k.startswith("M") and isinstance(v, dict) and "detected" in v]
    print("baseline:", out["BASELINE_NO_MUTATION"])
    print("detected", sum(out[k]["detected"] for k in det), "/", len(det))
    for k in det:
        print(k, out[k]["detected"], out[k].get("failing_tests", "")[:4] if isinstance(out[k].get("failing_tests"), list) else "")


if __name__ == "__main__":
    main()
