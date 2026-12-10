"""BASE-04 변이 시험: 핵심 결함을 하나씩 하위 프로세스 안 monkeypatch 로 다시 넣고(원본 파일 수정 없음) BASE-04 시험 + 가용성 v2 시험을 돌린다.
출력 outputs/mutation_b04.json. 실패 0 = 시험이 그 결함을 못 잡음."""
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
sys.path.insert(0, {str(HERE)!r}); sys.path.insert(0, {str(HERE / 'tests')!r}); sys.path.insert(0, {str(HERE / 'avail')!r}); sys.path.insert(0, {str(HERE / 'avail' / 'tests')!r})
import b04paths, labresult_b04 as LR, renal_interp as RI, lab_interp_b04 as LI, lab_trend_b04 as TR, egfr_b04 as EG, engine_b04 as E4, bridge as B, kmod_v2 as KM
import avail_core_b04 as A2
LR.catalog()
def cat_patch(fn):
    c = LR.catalog(); fn(c)
"""
POST = """
import test_base04 as T4, test_avail_b04 as TA
s = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(T4), unittest.defaultTestLoader.loadTestsFromModule(TA)])
r = unittest.TextTestRunner(stream=open(os.devnull,'w'), verbosity=0).run(s)
fails = sorted({str(t[0]).split(' ')[0] for t in r.failures + r.errors})
print('RESULT', r.testsRun, len(r.failures), len(r.errors), ';'.join(fails))
"""
MUT = {
    "M01_umol_conversion_dropped": "cat_patch(lambda c: c['concepts']['CREATININE']['units']['umol/L'].update(factor=1.0))",
    "M02_zero_creatinine_accepted": "cat_patch(lambda c: c['concepts']['CREATININE']['value_rules'].update(invalid='value < 0'))",
    "M03_egfr_prefer_calculated(BASE-03_G1)": "_S = RI.select_egfr\ndef s(evs, audit=None):\n    calc = [e for e in evs if dict(e.provenance or ()).get('derived') and e.status=='PRESENT']\n    return (max(calc, key=lambda e: e.observed_at), 'MUT', []) if calc else _S(evs, audit)\nRI.select_egfr = s",
    "M04_acr_single_threshold(BASE-03_G2)": "RI._acr_abnormal = lambda e: e.value >= 30",
    "M05_hypothesis_untimed(BASE-03_G4)": "_R = B.run_engine\ndef ru(*a, **k):\n    k['time_hypotheses'] = False; return _R(*a, **k)\nB.run_engine = ru",
    "M06_cause_tests_unconditional(BASE-03_G5)": "_D = E4.E3.KM.doc\ndef d():\n    x = copy.deepcopy(_D())\n    for m in x['modules']:\n        for r in m['rules']:\n            if r['id'] in ('A21','A22','A23'): r.pop('conditions', None)\n    return x\nE4.E3.KM.doc = d",
    "M07_egfr_mgdl_only(BASE-03_G6)": "import run_07 as R7\nEG.egfr_events = R7.egfr_events\nE4.EG.egfr_events = R7.egfr_events",
    "M08_dipstick_trace_positive": "cat_patch(lambda c: c['concepts']['URINE_PROTEIN_DIPSTICK']['positive_for_rules'].update(categories=['TRACE','POS_1','POS_2','POS_3','POS_4','POS_UNSPEC'], uncertain=[]))",
    "M09_bicarbonate_threshold_18_to_19": "cat_patch(lambda c: c['concepts']['BICARBONATE']['criteria']['hco3_lt_18_mmol_l'].update(value=19))",
    "M10_blood_gas_co2_as_chemistry": "_I = LI.interpret\nfrom dataclasses import replace as _rp\nclass W:\n    def __init__(s, rv): s.rv = rv; s.patient_id = rv.patient_id; s.events = rv.events\n    def usable(s): return [_rp(e, method=None, provenance=tuple(x for x in (e.provenance or ()) if x[0] != 'method')) if e.concept == 'RAW:BICARBONATE' else e for e in s.rv.usable()]\nLI.interpret = lambda rv, T, demo=None: _I(W(rv), T, demo)\nE4.LI.interpret = LI.interpret",
    "M11_retro_uses_unavailable_values": "_I = LI.interpret\nclass W:\n    def __init__(s, rv): s.rv = rv; s.patient_id = rv.patient_id; s.events = rv.events\n    def usable(s): return list(s.rv.events)\nLI.interpret = lambda rv, T, demo=None: _I(W(rv), T, demo)\nE4.LI.interpret = LI.interpret",
    "M12_trend_no_dedupe": "_SE = TR.series\ndef se(evs, unit=None):\n    from dataclasses import replace\n    return _SE([replace(e, source_event_key=f'{e.event_id}#') for e in evs], unit)\nTR.series = se",
    "M13_method_mismatch_ignored": "TR.comparable = lambda a, b: True",
    "M14_no_value_as_zero": "_PV = LR.parse_value\nLR.parse_value = lambda raw: (0.0, None, None, None) if raw in (None, '') else _PV(raw)",
    "M15_extreme_value_deleted": "_N = LR.normalize\ndef n(raw):\n    r = _N(raw)\n    return LR.replace(r, status='INVALID_INPUT') if 'EXTREME_VALUE_REVIEW' in r.flags else r\nLR.normalize = n",
    "M16_unit_unknown_assumed_canonical": "_N = LR.normalize\ndef n(raw):\n    if raw.get('unit') is None and raw.get('value') not in (None, ''):\n        raw = dict(raw, unit='mg/dL')\n    return _N(raw)\nLR.normalize = n",
    "M17_code_name_mismatch_ignored": "_C = LR.concept_of\nLR.concept_of = lambda code=None, name=None, itemid=None: _C(code, None, itemid)",
    "M18_avail_future_storetime_counted": "A2._in_frame = lambda v, end: v['t'] is not None and v['t'] <= end",
    "M19_avail_empty_value_counted": "_LV = A2.lab_view\ndef lv(row):\n    v = _LV(row)\n    if v: v['B'] = True\n    return v\nA2.lab_view = lv",
    "M21_hypothesis_state_explains_findings(MIG-R010)": "E4.separate_hypothesis_states = lambda mods: (mods, {})",
    "M20_persistence_ignores_interim_normal": "_P = TR.persistence\nTR.persistence = lambda pts, test, d, gap_note_days=None: _P(pts, lambda p: True if test(pts[-1]) else test(p), d, gap_note_days)",
}


def main():
    out = {}
    b = subprocess.run([PY, "-I", "-W", "ignore", "-c", PRE + POST], capture_output=True, text=True, timeout=1200)
    out["BASELINE_NO_MUTATION"] = (b.stdout.strip().splitlines() or [b.stderr[-300:]])[-1]
    for k, code in MUT.items():
        p = subprocess.run([PY, "-I", "-W", "ignore", "-c", PRE + code + "\n" + POST], capture_output=True, text=True, timeout=1200)
        line = next((x for x in p.stdout.splitlines() if x.startswith("RESULT")), None)
        if line is None:
            out[k] = {"detected": True, "how": "CRASH", "stderr_tail": p.stderr[-300:]}
            continue
        _r, n, f, e, which = (line.split(" ", 4) + [""])[:5]
        out[k] = {"detected": int(f) + int(e) > 0, "tests_run": int(n), "failures": int(f), "errors": int(e), "failing_tests": which.split(";") if which else []}
    (HERE / "outputs" / "mutation_b04.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    ks = [k for k in out if k.startswith("M")]
    print("baseline", out["BASELINE_NO_MUTATION"], "detected", sum(out[k]["detected"] for k in ks), "/", len(ks))
    for k in ks:
        print(k, out[k]["detected"], out[k].get("failing_tests", out[k].get("how"))[:3] if isinstance(out[k].get("failing_tests", []), list) else out[k].get("how"))


if __name__ == "__main__":
    main()
