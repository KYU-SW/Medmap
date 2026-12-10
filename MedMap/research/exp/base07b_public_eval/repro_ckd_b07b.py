"""BASE-07B CKD 판정 차이 합성 재현(실제 환자 아님). A(BASE-07A 독립) vs C(MedMap 엔진 라벨) vs D(ckd_status_b07b) vs A′(baselines_b07b).
실행: ~/ai_env/bin/python -I -W ignore repro_ckd_b07b.py"""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07bpaths  # noqa: E402,F401
import baselines_b07a as BL  # noqa: E402
import baselines_b07b as BL2  # noqa: E402
import cases_b05 as C  # noqa: E402
import ckd_status_b07b as CK  # noqa: E402
import runner_b06 as RN  # noqa: E402

M70 = {"age": 70, "sex": "M"}
CASES = {
    "K1_egfr_ge60_single_no_uacr": {"items": [C.scr("c1", 0.9, d=1)]},
    "K2_egfr_ge60_two_no_uacr": {"items": [C.scr("c1", 0.9, d=120), C.scr("c2", 0.95, d=1)]},
    "K3_egfr_ge60_uacr_a1": {"items": [C.scr("c1", 0.9, d=1), C.lab("u1", "UACR", 10, "mg/g", d=1)]},
    "K4_egfr_ge60_uacr_a2_single": {"items": [C.scr("c1", 0.9, d=1), C.lab("u1", "UACR", 60, "mg/g", d=1)]},
    "K5_egfr_lt60_persistent": {"items": [C.scr("c1", 1.6, d=120), C.scr("c2", 1.7, d=60), C.scr("c3", 1.65, d=2)]},
    "K6_egfr_lt60_single": {"items": [C.scr("c1", 1.8, d=1)]},
    "K7_no_renal_data": {"items": [C.lab("k1", "K", 4.0, "mEq/L", d=1, ref=(3.5, 5.1))]},
    # 실데이터 1,124명 후보 원인(K1 은 재현 안 됨 — 엔진이 eGFR ≥60 단독은 관측 미충족으로 표시):
    "K8_blank_reported_egfr_same_time": {"items": [C.scr("c1", 0.9, d=1), C.lab("e1", "EGFR_MDRD", None, None, d=1)]},
    "K8b_reported_egfr_gt60_no_unit": {"items": [C.scr("c1", 0.9, d=1), C.lab("e1", "EGFR_MDRD", ">60", None, d=1)]},
    "K8c_reported_egfr_gt60_with_unit": {"items": [C.scr("c1", 0.9, d=1), C.lab("e1", "EGFR_MDRD", ">60", "mL/min/1.73m2", d=1)]},
    "K9_umol_latest": {"items": [C.scr("c0", 0.9, d=30), C.scr("c1", 80, d=1, unit="umol/L")]},
    "K10_same_time_two_values_both_ge60": {"items": [C.scr("c1", 0.9, d=1), C.scr("c2", 0.95, d=1)]},
    "K10b_same_time_straddles_60": {"items": [C.scr("c1", 1.0, d=1), C.scr("c2", 1.4, d=1)]},
    "K11_latest_pending": {"items": [C.scr("c1", 0.9, d=1), C.scr("c2", 0.9, h=2, avail_at=C.T0 + timedelta(hours=3))]},
    "K12_blank_unit_space": {"items": [C.scr("c1", 0.9, d=1, unit=" ")]},
}


def scr_tuples(items):
    """BASE-07A subject_b07a.scr_series 와 같은 단위 처리(mg/dL 그대로, μmol/L ÷88.4, 그 밖 단위·공백 단위 제외) — 1차 재현은 환산 없이 넘겨 K9·K12 의 A 가 무효였음."""
    out = []
    for i in items:
        if i["kind"] != "LAB" or i["code"] != C.CODES["SCR"] or not isinstance(i["value"], (int, float)):
            continue
        u = (i["unit"] or "").strip()
        mg = i["value"] if u in ("mg/dL", "mg/dl") else (i["value"] / 88.4 if u in ("umol/L", "µmol/L", "μmol/L") else None)
        if mg is not None and mg > 0:
            out.append((i["collected_at"], i["available_at"], mg, "50912"))
    return out


def uacr_tuples(items):
    return [(i["collected_at"], i["available_at"], i["value"]) for i in items if i["kind"] == "LAB" and i["code"] == C.CODES["UACR"]]


def run():
    T = C.T0
    out = {}
    for k, c in CASES.items():
        case = {"title": k, "wd": [], "items": c["items"], "demo": M70}
        v, r = RN.run_case(case, T)
        a = r["assessment"]
        d = CK.assess(a)
        A = BL.simple_kdigo_ckd(scr_tuples(c["items"]), uacr_tuples(c["items"]), T, M70)
        A2 = BL2.simple_kdigo_ckd_v2(scr_tuples(c["items"]), uacr_tuples(c["items"]), T, M70)
        out[k] = {"A": A["status"], "C_engine": d["engine_label_unchanged"], "D_overall": d["overall"], "D_criteria": d["criteria"],
                  "A2_overall": A2["overall"], "A2_criteria": A2["criteria"]}
    return out


if __name__ == "__main__":
    res = run()
    (Path(__file__).resolve().parent / "outputs" / "repro_ckd_b07b.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for k, v in res.items():
        print(k, "| A", v["A"], "| C", v["C_engine"][:40], "| D", v["D_overall"], "| A2", v["A2_overall"], "| crit eq", v["D_criteria"]["gfr_lt_60_ge_3mo"] == v["A2_criteria"]["gfr_lt_60_ge_3mo"], v["D_criteria"]["albuminuria_ge_30_ge_3mo"] == v["A2_criteria"]["albuminuria_ge_30_ge_3mo"])
