"""BASE-04 잔여 결함 재현(합성 입력만): 같은 입력을 수정 전 코드와 수정 후 코드에 넣어 결과를 나란히 기록.
출력: outputs/repro_b05.json. 수정 전 = avail_core_b04(v2, 동결) · outputs/base04_before_fix/engine_b04.py(부분 문자열) · engine_b04.separate_hypothesis_states ·
adapter_lab_b04. 수정 후 = avail_core_b05(v3) · engine_b04(정확 ID) · hyp_guard_b05 · adapter_lab_b05."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "avail"))
import b05paths  # noqa: E402,F401
import avail_core_b05 as AV  # noqa: E402
import cases_b05 as C  # noqa: E402
import runner_b05 as RN  # noqa: E402

UTC = timezone.utc
ARR = datetime(2150, 1, 1, 10, tzinfo=UTC)


def v(concept, h, val=1.0, status="RESULTED", unit="mg/dL"):
    t = ARR + timedelta(hours=h)
    return {"concept": concept, "t": t, "s": t + timedelta(hours=1), "status": status, "B": status != "NO_VALUE", "C": True, "D": True, "value_std": val, "unit_std": unit}


DEMO = {"age": 60, "sex": "M", "capped": False}


def avail_defects():
    out = {}
    labs = [v("CREATININE", 1, 1.0), v("CREATININE", 60, 1.0), v("CREATININE", 70, 1.5)]
    o = AV.subject_stages_v3(ARR, ARR + timedelta(hours=100), labs, DEMO, [])
    out["D1_first_index_only"] = {"input": "RETRO 틀: +1h 1.0, +60h 1.0, +70h 1.5", "before_v2_RETRO_48H": o["v2_same_rows"]["RETRO"]["AKI_DETAIL"]["48H_CRITERION"],
                                  "after_v3_RETRO_48H": o["RETRO"]["AKI_DETAIL"]["48H_CRITERION"], "expected": True}
    labs = [v("CREATININE", -24 * 200, 1.0), v("CREATININE", -24 * 100, 1.0), v("CREATININE", -10, 1.0), v("CREATININE", 5, 2.0)]
    o = AV.subject_stages_v3(ARR, ARR + timedelta(hours=30), labs, DEMO, [])
    out["D2_g_category_during_rapid_change"] = {"input": "1.0 안정 200일 → +5h 2.0(10h 전 1.0 대비 +1.0)", "before_v2_G": o["v2_same_rows"]["ED24"]["CKD_DETAIL"]["G_CATEGORY"],
                                                "after_v3_G": o["ED24"]["CKD_DETAIL"]["G_CATEGORY"], "expected": False}
    labs = [v("UACR", 24 * 5, 30.0, unit="mg/g")]
    o = AV.subject_stages_v3(ARR, ARR + timedelta(hours=30), labs, DEMO, [])
    out["D3_all_records_vs_frame"] = {"input": "퇴실(틀 끝) 이후 UACR 1건만", "before_v2_ED24_A": o["v2_same_rows"]["ED24"]["UACR"]["A"],
                                      "after_v3_ED24_A": o["ED24"]["UACR"]["A"], "after_v3_ALLREC_A": o["ED24"]["UACR"]["ALLREC_A"], "expected_frame_A": False}
    labs = [v("SODIUM", 2, 140.0, unit="mmol/L")]
    o = AV.subject_stages_v3(ARR, ARR + timedelta(hours=30), labs, DEMO, [])
    out["D4_electrolytes_any_vs_all"] = {"input": "나트륨 1종만", "before_v2_F": o["v2_same_rows"]["ED24"]["ELECTROLYTES"]["F"],
                                         "after_v3_F_ANY": o["ED24"]["ELECTROLYTES"]["F_ANY"], "after_v3_F_ALL4": o["ED24"]["ELECTROLYTES"]["F_ALL4"], "expected_all4": False}
    labs = [v("EGFR", 2, None, status="UNIT_UNKNOWN", unit=None), v("EGFR", 3, None, status="ABOVE_DETECTION", unit="mL/min/{1.73_m2}")]
    o = AV.subject_stages_v3(ARR, ARR + timedelta(hours=30), labs, DEMO, [])
    out["D5_egfr_record_vs_interpretable"] = {"input": "보고 eGFR: 단위 없음 1 + '>60' 1", "before_v2_EGFR_REPORTED_group_E": o["v2_same_rows"]["ED24"]["EGFR_REPORTED"]["E"],
                                              "before_v2_CKD_DETAIL_EGFR_REPORTED": o["v2_same_rows"]["ED24"]["CKD_DETAIL"]["EGFR_REPORTED"],
                                              "after_v3": o["ED24"]["EGFR_REPORTED_DETAIL"]}
    return out


def d6_exact_id():
    old_pred = lambda eid, ps: eid in ps or any(eid in str(x) for x in ps)      # noqa: E731 — 수정 전 engine_b04 109행 그대로
    import engine_b04 as E4
    case = {"title": "ID 부분 문자열", "wd": [C.wd("w1", "급성 신손상", 1)],
            "items": [C.scr("K_c2", 1.0, d=200), C.scr("KK_c1", 1.0, h=30), C.scr("KK_c2", 1.5, h=4)]}
    v_, r = RN.run_case(case, C.T0)
    layers_after = r["assessment"]["b04"]["evidence_layers"]
    spec = importlib.util.spec_from_file_location("engine_b04_before", HERE / "outputs" / "base04_before_fix" / "engine_b04.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    layers_before = m.assess_b04(RN.cx_for(case), r, [], C.T0)["evidence_layers"]
    return {"input": "원본 사건 K_c2:raw(200일 전) 와 KK_c2:raw(−4h) — 'K_c2:raw' 는 'KK_c2:raw' 의 부분 문자열",
            "predicate_before": old_pred("K_c2:raw", ["KK_c1:raw", "KK_c2:raw"]), "predicate_after": "K_c2:raw" in E4._exact_ancestors(["KK_c1:raw", "KK_c2:raw"], {}),
            "before_K_c2_interp_literals": layers_before["K_c2:raw"]["interp_literals"], "after_K_c2_interp_literals": layers_after["K_c2:raw"]["interp_literals"],
            "after_KK_c2_interp_literals": layers_after["KK_c2:raw"]["interp_literals"]}


def d7_guard():
    out = {}
    for cid in ("C14", "C15"):
        res = {}
        for kb in ("K_B04", "K_B05"):
            v_, r = RN.run_case(C.CASES[cid], C.T0, kb_key=kb)
            fired = sorted(f"{k[0]}:{k[1]}" for k, e in (r["_result"].rule_evals or {}).items() if e.firing == "FIRED" and k[0] in ("copd", "pe", "test_indirect"))
            res[kb] = {"fired": fired, "self_support_violations": [(x["rule"], x["conclusion"]) for x in v_["self_support_violations"]]}
        out[cid] = res
    cx = RN.cx_for(C.CASES["C15"])
    out["b04_separation_changed"] = [x[1] for x in cx.hyp_state_separation["rules_changed"]]
    out["b05_guard_changed"] = [f"{x['module']}:{x['rule']}" for x in cx.hyp_guard_b05["rules_changed"]]
    return out


def d8_bound_text():
    import adapter_lab_b04 as A4
    import adapter_lab_b05 as A5
    d = {"test_code": "LOINC:33914-3", "state": "INDETERMINATE", "value": ">60", "unit": "mL/min/1.73m2", "collected_at": C.T0.isoformat(),
         "result_available_at": C.T0.isoformat(), "source": "EHR_LAB", "method": "MDRD"}
    _, e4 = A4.convert(d, patient_key="P", encounter_key="E", record_id="e1")
    _, e5 = A5.convert(d, patient_key="P", encounter_key="E", record_id="e1")
    import labresult_b04 as LR
    return {"input": "보고 eGFR '>60' mL/min/1.73m2", "before_event_value": e4.value, "before_contract_status": LR.normalize(LR.from_event(e4)).status,
            "after_contract_status": LR.normalize(LR.from_event(e5)).status}


def main():
    out = {"note": "합성 입력만. before = 수정 전 코드 경로, after = BASE-05 수정", "avail_v2_vs_v3": avail_defects(), "D6_exact_event_id": d6_exact_id(),
           "D7_hypothesis_guard": d7_guard(), "D8_bound_text_lost_at_adapter": d8_bound_text()}
    p = HERE / "outputs" / "repro_b05.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, default=str)[:3000])


if __name__ == "__main__":
    main()
