"""BASE-07B 결함 원인 합성 탐침 ④⑤ — '검사 소견 해석 불가(G) 26.1%' 와 '안전성 출력 0건'. 실제 환자 아님(cases_b05 형식).
실행: ~/ai_env/bin/python -I -W ignore fixes/probe_g_safety_b07b.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import b07bpaths as P  # noqa: E402
import cases_b05 as C  # noqa: E402
import runner_b06 as RN  # noqa: E402

M70 = {"age": 70, "sex": "M"}
H = [C.wd("w1", "급성 신손상", 1), C.wd("w2", "만성 신장병", 1)]
CASES = {
    "G1_scr_only": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.6, h=3)],
    "G2_scr_plus_blank_egfr_each": [C.scr("c1", 1.0, h=30), C.lab("e1", "EGFR_MDRD", None, None, h=30), C.scr("c2", 1.6, h=3), C.lab("e2", "EGFR_MDRD", None, None, h=3)],
    "G3_scr_plus_gt60_nounit": [C.scr("c1", 1.0, h=30), C.lab("e1", "EGFR_MDRD", ">60", None, h=30), C.scr("c2", 1.6, h=3)],
    "G4_blank_unit_urine_sg": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.6, h=3), C.lab("u1", "UPRO", "NEG", " ", h=3)],
    "S1_aki_met_k_high": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.6, h=3), C.lab("k1", "K", 6.2, "mEq/L", h=3, ref=(3.5, 5.1))],
    "S2_aki_met_contrast_planned": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.6, h=3), C.flag("ct", "IODINATED_CONTRAST_PLANNED", 1)],
    "S3_ckd_egfr_lt30_metformin": [C.scr("c1", 2.6, d=200), C.scr("c2", 2.6, d=100), C.scr("c3", 2.6, h=5), C.flag("met", "ON_METFORMIN", 3)],
    "S4_aki_met_no_flags": [C.scr("c1", 1.0, h=30), C.scr("c2", 1.6, h=3)],
}


def run():
    out = {}
    for k, items in CASES.items():
        v, r = RN.run_case({"title": k, "wd": H, "items": items, "demo": M70}, C.T0)
        cats = {}
        for b in v["reviews"]:
            for x in b["findings"]:
                cats[x["category"]] = cats.get(x["category"], 0) + 1
        out[k] = {"findings_by_category": cats, "G_share": round(cats.get("G", 0) / max(1, sum(cats.values())), 3),
                  "safety_items": [x["action"] for x in v["safety"]["items"]], "aki": r["assessment"]["diseases"]["MM:AKI"]["assessment"]}
    return out


if __name__ == "__main__":
    res = run()
    (P.OUT / "probe_g_safety_b07b.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for k, v in res.items():
        print(k, v["aki"][:14], "G", v["findings_by_category"].get("G", 0), "/", sum(v["findings_by_category"].values()), "saf", v["safety_items"])
