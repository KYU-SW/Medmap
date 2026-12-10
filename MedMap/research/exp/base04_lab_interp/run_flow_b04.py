"""전체 흐름 합성 사례(BASE-04 §14): 혼합 단위 크레아티닌·UACR·딥스틱·중탄산·칼륨·정맥 조영 예정·의사 AKI 가설 → 근거 출력 + 원본 사건 추적.
입력 = fixtures/flow_case_b04.json(이 스크립트가 만든 합성 입력), 출력 = outputs/flow_case_b04.json."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b04paths  # noqa: E402,F401
import adapter_lab_b04 as AL  # noqa: E402
import adapter_renal as AR  # noqa: E402
import engine_b04 as E  # noqa: E402
import hypothesis as H  # noqa: E402

UTC = timezone.utc
T = datetime(2150, 3, 10, 10, tzinfo=UTC)
PK, ENC = "synFlow", "enc:synFlow"


def iso(h):
    return (T - timedelta(hours=h)).isoformat()


LABS = [("s1", "LOINC:2160-0", 141.4, "umol/L", 24 * 150), ("s2", "LOINC:2160-0", 1.6, "mg/dL", 24 * 60), ("s3", "LOINC:2160-0", 1.6, "mg/dL", 30),
        ("s4", "LOINC:2160-0", 2.4, "mg/dL", 3), ("u1", "LOINC:9318-7", 250, "mg/g", 24 * 100), ("u2", "LOINC:9318-7", 30, "mg/mmol", 4),
        ("d1", "LOINC:5794-3", "Large", None, 4.5), ("d2", "LOINC:5804-0", "2+", None, 4.5), ("b1", "LOINC:1963-8", 16, "mmol/L", 3), ("k1", "LOINC:2823-3", 5.8, "mEq/L", 3)]


def main():
    fx = {"T": T.isoformat(), "labs": [], "flags": [{"kind": "IODINATED_CONTRAST_PLANNED_IV", "at": iso(1)}], "wd": {"label": "급성 신손상", "entered_at": iso(2)},
          "demographics": {"age": 72, "sex": "M"}}
    items = []
    for rid, code, v, u, h in LABS:
        d = {"test_code": code, "state": "INDETERMINATE", "value": v, "unit": u, "collected_at": iso(h), "result_available_at": iso(h - 0.75), "source": "EHR_LAB"}
        if code == "LOINC:1963-8":
            d["method"] = "chemistry"
        if code == "LOINC:2823-3":
            d["reference_range"] = "3.5-5.1"
        fx["labs"].append({"record_id": rid, **d})
        items.append(AL.convert({k: x for k, x in d.items() if k != "method"} | ({"method": d["method"]} if "method" in d else {}), patient_key=PK, encounter_key=ENC, record_id=rid))
    fl = [AR.flag(f["kind"], {"at": f["at"]}, patient_key=PK, encounter_key=ENC, record_id=f"fl{i}") for i, f in enumerate(fx["flags"])]
    wd = H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id="wd1", label=fx["wd"]["label"], entered_at=datetime.fromisoformat(fx["wd"]["entered_at"]),
                             concept_lookup={"급성 신손상": "MM:AKI"})
    (HERE / "fixtures" / "flow_case_b04.json").write_text(json.dumps(fx, ensure_ascii=False, indent=1), encoding="utf-8")
    from dataclasses import replace
    k = [x for x in items if x[0].evidence_id == "k1"][0]
    labs_ev = [v for _, v in items if v is not None]
    labs_ev = [replace(v, ref_low=3.5, ref_high=5.1) if v.event_id == "k1:raw" else v for v in labs_ev]   # 검사실 참고범위(문자열 3.5-5.1)를 수치로 — 어댑터는 문자열만 보존
    cx = E.context()
    r = E.run(cx, patient_key=PK, T=T, evidences=[e for e, _ in items] + [e for e, _ in fl], lab_events=labs_ev + [v for _, v in fl], working_diagnoses=[wd],
              demographics=fx["demographics"], encounter_key=ENC)
    a = r["assessment"]
    out = {"T": T.isoformat(), "summary": a["b04"]["evidence_layer_summary"], "layers": a["b04"]["evidence_layers"], "lab_normalization": a["b04"]["lab_normalization"],
           "egfr_selection": a["b04"]["egfr_selection"], "hypothesis_engine_facts": a["b04"]["hypothesis_engine_facts"],
           "AKI": {k2: a["diseases"]["MM:AKI"][k2] for k2 in ("assessment", "criteria_applied", "supporting", "unknown", "severity", "further_info", "cause_evaluation_candidates", "rule_sources")},
           "CKD": {k2: a["diseases"]["MM:CKD"][k2] for k2 in ("assessment", "gfr_category", "albuminuria_category", "staging_withheld", "unknown", "further_info", "rule_sources")},
           "safety": a["safety"], "b04_actions": a["b04"]["b04_actions"], "b04_literals": a["b04"]["b04_literals"], "decisions": r["decisions"]}
    (HERE / "outputs" / "flow_case_b04.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out["summary"]), out["AKI"]["assessment"], out["CKD"]["assessment"], out["b04_actions"], list(out["safety"]["actions"]))


if __name__ == "__main__":
    main()
