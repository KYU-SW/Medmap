"""BASE-03 결함 재현(GPT 검토 지적 7건 + 가용성 집계 5건 + 로더 열). 합성 입력만. 사용: python -I repro_base03_defects.py [before|after]
before: outputs/base03_before_fix/ 의 수정 전 사본을 import 해서 실행(원본 경로 대신 사본을 앞에 둔다). after: 현재(수정 후) 코드."""
import json
import os
import sys
import importlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
MODE = sys.argv[1] if len(sys.argv) > 1 else "after"
H4 = Path(__file__).resolve().parents[1]
EXP = H4.parent
B3 = EXP / "base03_renal_knowledge"
sys.path.insert(0, str(B3))
sys.path.insert(0, str(B3 / "avail"))
import b03paths  # noqa: E402,F401
if MODE == "before":
    sys.path.insert(0, str(H4 / "outputs" / "base03_before_fix"))
    for m in ("renal_interp", "engine_b03", "bridge", "avail_core", "run_avail"):
        sys.modules.pop(m, None)
    import kmod_v2 as _KM                                   # 수정 전 지식 파일(사본)을 읽게 한다
    _KM.KNOW = H4 / "outputs" / "base03_before_fix" / "knowledge"
import renal_interp as RI  # noqa: E402
if MODE == "after":
    sys.path.insert(0, str(H4))
    import b04paths  # noqa: E402,F401
    import engine_b04 as E  # noqa: E402  (수정 후 = BASE-04 전체 경로)
    import adapter_lab_b04 as AL  # noqa: E402
else:
    import engine_b03 as E  # noqa: E402
import bridge as B  # noqa: E402
import avail_core as AC  # noqa: E402
if MODE != "after":
    import adapter_lab as AL  # noqa: E402
import hypothesis as H  # noqa: E402
from md04.patient import Event  # noqa: E402

UTC = timezone.utc
T = datetime(2150, 3, 10, 10, tzinfo=UTC)
PK, ENC = "repP", "enc:repP"
out = {"mode": MODE, "files": {m: getattr(sys.modules[m], "__file__", "").replace(str(EXP), "exp") for m in ("renal_interp", "engine_b03", "bridge", "avail_core") if m in sys.modules}}
cx = E.context()


def scr(rid, v, h, unit="mg/dL"):
    c = T - timedelta(hours=h)
    return AL.convert({"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": v, "unit": unit, "collected_at": c.isoformat(),
                       "result_available_at": (c + timedelta(minutes=30)).isoformat(), "source": "EHR_LAB"}, patient_key=PK, encounter_key=ENC, record_id=rid)


def run(items, extra=(), wds=(), demo=None):
    return E.run(cx, patient_key=PK, T=T, evidences=[e for e, _ in items], lab_events=[v for _, v in items] + list(extra), working_diagnoses=list(wds),
                 demographics=demo or {"age": 65, "sex": "M"}, encounter_key=ENC)


def safe(name, fn):
    try:
        out[name] = fn()
    except Exception as ex:  # noqa: BLE001
        out[name] = {"status": "OBSERVED_CRASH", "error": f"{type(ex).__name__}: {str(ex)[:120]}"}


# G1 최신 검사실 eGFR(20 — G4) 대 오래된 계산 eGFR(SCr 1.0, 5일 전 — G2)
def g1():
    rep = Event("rep1", PK, "RAW:EGFR", "PRESENT", kind="LAB", observed_at=T - timedelta(hours=2), available_at=T - timedelta(hours=1), value=20.0,
                unit="mL/min/{1.73_m2}", provenance=(("lab_concept", "EGFR"), ("method", "CKD-EPI 2021 (lab reported)")))
    r = run([scr("g1c", 1.0, 120)], extra=[rep])
    src = r["assessment"]["interp_literals"]
    g = [k for k, v in src.items() if k.startswith("egfr_cat_") and v[0] == "PRESENT"]
    return {"selected_category": g, "expected": ["egfr_cat_G4"], "status": "OBSERVED" if g != ["egfr_cat_G4"] else "NOT_OBSERVED"}


# G2 UACR 단위 혼합: 이전 40 mg/mmol(A3) 100일 전, 최신 35 mg/g(A2) → 지속 판단이 단위를 섞어 같은 숫자 기준
def g2():
    from md04.patient import Event as Ev
    u = [Ev("u1", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(days=100), available_at=T - timedelta(days=100), value=2.0, unit="mg/mmol", provenance=(("lab_concept", "UACR"),)),
         Ev("u2", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(hours=3), available_at=T - timedelta(hours=2), value=35.0, unit="mg/g", provenance=(("lab_concept", "UACR"),))]
    r = run([], extra=u)
    lit = r["assessment"]["interp_literals"].get("kidney_marker_abnormal_chronicity_unproven")
    # 2 mg/mmol = A1(<3) → 100일 전은 '정상' — 지속 아님(만성성 미입증이어야 함). 같은 숫자 기준(30)으로 비교하면 2 <30 이라 우연히 맞을 수 있어 반대 사례도 본다
    u2 = [Ev("v1", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(days=100), available_at=T - timedelta(days=100), value=35.0, unit="mg/mmol", provenance=(("lab_concept", "UACR"),)),
          Ev("v2", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(hours=3), available_at=T - timedelta(hours=2), value=10.0, unit="mg/mmol", provenance=(("lab_concept", "UACR"),))]
    r2 = run([], extra=u2)
    lit2 = r2["assessment"]["interp_literals"].get("kidney_marker_abnormal_chronicity_unproven")
    # 기대: 35·10 mg/mmol 모두 ≥3(A2 이상) 100일 지속 → 만성성 입증(ABSENT). 04A K02(acr_ge_30_mg_g_persistent) 는 mg/mmol 값을 30 기준과 비교
    k02 = r2["_record"].fact("acr_ge_30_mg_g_persistent_ge_3mo")
    # 혼합 단위 반례: 100일 전 25 mg/mmol(A2 — 이상), 최신 35 mg/g(A2) → 실제로는 이상이 지속(만성성 입증 = ABSENT 기대)
    u3 = [Ev("w1", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(days=100), available_at=T - timedelta(days=100), value=25.0, unit="mg/mmol", provenance=(("lab_concept", "UACR"),)),
          Ev("w2", PK, "RAW:UACR", "PRESENT", kind="LAB", observed_at=T - timedelta(hours=3), available_at=T - timedelta(hours=2), value=35.0, unit="mg/g", provenance=(("lab_concept", "UACR"),))]
    lit3 = run([], extra=u3)["assessment"]["interp_literals"].get("kidney_marker_abnormal_chronicity_unproven")
    return {"mixed_A1_then_A2": lit, "mg_mmol_only": lit2, "mixed_A2_mgmmol_then_A2_mgg": lit3, "expected_mixed_A2_A2": "ABSENT(만성성 입증)",
            "k02_04a_on_mg_mmol": [k02.value, k02.reason], "status": "OBSERVED" if (lit3 and lit3[0] != "ABSENT") else "NOT_OBSERVED"}


# G3 크레아티닌 0
def g3():
    r = run([scr("z0", 0.0, 30), scr("z1", 1.2, 3)])
    return {"result": r["assessment"]["interp_literals"].get("aki_scr_ge_1_5x_baseline_7d"), "status": "NOT_OBSERVED_NO_CRASH"}


# G4 의사 가설 엔진 내부 값
def g4():
    w = H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id="hw", label="급성 신손상", entered_at=T - timedelta(hours=1), concept_lookup={"급성 신손상": "MM:AKI"})
    r = run([], wds=[w])
    f = r["_record"].fact("hyp:MM:AKI")
    return {"in_record": r["hypotheses_in_record"], "engine_fact": [f.value, f.reason], "status": "OBSERVED" if f.value != "TRUE" else "NOT_OBSERVED"}


# G5 원인 평가·추가 검사 권고 동시 발화(환자 조건 무관)
def g5():
    r = run([scr("c0", 1.0, 30), scr("c1", 1.6, 3)])
    acts = [a for a in r["assessment"]["diseases"]["MM:AKI"]["further_info"] if a.startswith("do:")]
    specific = [a for a in acts if any(x in a for x in ("perfusion", "sediment", "ultrasound"))]
    return {"actions": acts, "cause_specific_without_clue": specific, "status": "OBSERVED" if len(specific) >= 2 else "NOT_OBSERVED"}


# G6 eGFR 계산기 mg/dL 전용(μmol/L)
def g6():
    r = run([scr("m0", 150, 3, unit="umol/L")])
    return {"n_egfr_derived": r["n_egfr_derived"], "status": "OBSERVED" if r["n_egfr_derived"] == 0 else "NOT_OBSERVED"}


# 가용성 집계(avail_core.subject_flags) — GPT 5건 + G7
T0 = datetime(2150, 1, 10, 8)


def lab(i, h, v="1.0", store_h=1, none_store=False):
    c = T0 + timedelta(hours=h)
    return (i, c, None if none_store else c + timedelta(hours=store_h), v)


def av():
    if MODE == "after":
        return av2()
    r = {}
    f = AC.subject_flags(T0, [lab("50912", 2), lab("50912", 30)], [])
    r["A1_future_scr_counted_as_comparable"] = {"aki_delta_evaluable": f["aki_delta_evaluable"], "status": "OBSERVED" if f["aki_delta_evaluable"] else "NOT_OBSERVED"}
    f = AC.subject_flags(T0, [lab("50912", 2), lab("50912", -48, none_store=True)], [])
    r["A2_baseline_without_storetime"] = {"aki_ratio_7d_baseline": f["aki_ratio_7d_baseline"], "status": "OBSERVED" if f["aki_ratio_7d_baseline"] else "NOT_OBSERVED"}
    f = AC.subject_flags(T0, [lab("51070", -24 * 100), lab("51070", 24 * 30)], [])
    r["A3_future_uacr_in_chronicity"] = {"uacr_chronicity_evaluable": f["uacr_chronicity_evaluable"], "status": "OBSERVED" if f["uacr_chronicity_evaluable"] else "NOT_OBSERVED"}
    f = AC.subject_flags(T0, [lab(i, 1, v="") for its in AC.LYTE_ITEMS.values() for i in its], [])
    r["A4_empty_electrolytes_counted"] = {"electrolytes_index_24h": f["electrolytes_index_24h"], "status": "OBSERVED" if f["electrolytes_index_24h"] else "NOT_OBSERVED"}
    f0 = AC.subject_flags(T0, [lab("50912", 2, v="0")], [])
    fn = AC.subject_flags(T0, [lab("50912", 2, v="nan")], [])
    r["A5_zero_nan_scr_valid"] = {"zero": f0["scr_index_24h"], "nan": fn["scr_index_24h"], "status": "OBSERVED" if (f0["scr_index_24h"] or fn["scr_index_24h"]) else "NOT_OBSERVED"}
    import inspect
    src = inspect.getsource(sys.modules["run_avail"]) if "run_avail" in sys.modules else open(B3 / "avail" / "run_avail.py").read()
    r["A6_loader_reads_unit_method_specimen"] = {"reads_valueuom": "valueuom" in src, "reads_d_labitems_fluid": "fluid" in src,
                                                 "status": "OBSERVED" if not ("valueuom" in src and "fluid" in src) else "NOT_OBSERVED"}
    return r


def av2():
    sys.path.insert(0, str(H4 / "avail"))
    import avail_core_b04 as A2
    def L(i, h, v="1.0", store_h=1, none_store=False, unit="mg/dL"):
        c = T0 + timedelta(hours=h)
        return A2.lab_view({"itemid": i, "charttime": c, "storetime": None if none_store else c + timedelta(hours=store_h), "value": v, "valuenum": v, "valueuom": unit})
    S = lambda labs: A2.subject_stages(T0, T0 + timedelta(days=40), labs, {"age": 60, "sex": "M"}, [])   # noqa: E731
    r = {}
    s1 = S([L("50912", 2), L("50912", 30)])
    r["A1_future_scr_counted_as_comparable"] = {"ED24_SCR_G": s1["ED24"]["SCR"]["G"], "RETRO_SCR_G": s1["RETRO"]["SCR"]["G"], "status": "FIXED" if not s1["ED24"]["SCR"]["G"] else "NOT_FIXED"}
    s2 = S([L("50912", 2), L("50912", -48, none_store=True)])
    r["A2_baseline_without_storetime"] = {"ED24_SCR_H": s2["ED24"]["SCR"]["H"], "status": "FIXED" if not s2["ED24"]["SCR"]["H"] else "NOT_FIXED"}
    s3 = S([L("51070", -24 * 100, unit="mg/g"), L("51070", 24 * 30, unit="mg/g")])
    r["A3_future_uacr_in_chronicity"] = {"ED24_UACR_G": s3["ED24"]["UACR"]["G"], "status": "FIXED" if not s3["ED24"]["UACR"]["G"] else "NOT_FIXED"}
    s4 = S([L(i, 1, v="", unit="mEq/L") for i in ("50983", "50971", "50902", "50882")])
    r["A4_empty_electrolytes_counted"] = {"A": s4["ED24"]["ELECTROLYTES"]["A"], "B": s4["ED24"]["ELECTROLYTES"]["B"], "status": "FIXED" if not s4["ED24"]["ELECTROLYTES"]["B"] else "NOT_FIXED"}
    z = [S([L("50912", 2, v=x)])["ED24"]["SCR"]["B"] for x in ("0", "nan")]
    r["A5_zero_nan_scr_valid"] = {"zero_valid": z[0], "nan_valid": z[1], "status": "FIXED" if not any(z) else "NOT_FIXED"}
    src = open(H4 / "avail" / "run_avail_b04.py").read()
    r["A6_loader_reads_unit_method_specimen"] = {"reads_valueuom": "valueuom" in src, "reads_d_labitems_fluid": "fluid" in src, "status": "FIXED" if ("valueuom" in src and "fluid" in src) else "NOT_FIXED"}
    return r


for n, fn in (("G1_old_calculated_over_latest_lab_egfr", g1), ("G2_uacr_units_same_threshold", g2), ("G3_scr_zero_division", g3),
              ("G4_hypothesis_unknown_in_engine", g4), ("G5_cause_tests_fire_without_clue", g5), ("G6_egfr_calc_mgdl_only", g6)):
    safe(n, fn)
import run_avail  # noqa: E402,F401
safe("AVAIL", av)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
