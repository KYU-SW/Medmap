"""BASE-03 합성 사례 A~J(합성 입력만 — 실제 환자 아님). 입력 dict(fixtures/cases_b03.json 으로 저장) → 통합 근거·사건으로 변환해 실행.

시각 기준 T0 = 2150-03-10 10:00 UTC. 성인(나이·성별은 eGFR 계산용). 검사 결과 가용 시각 = 채취 + 40분(따로 적힌 경우 제외).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import b03paths  # noqa: F401
import adapter_lab as AL
import adapter_renal as AR
import hypothesis as H
from hybrid.schema import DxStatus

UTC = timezone.utc
T0 = datetime(2150, 3, 10, 10, 0, tzinfo=UTC)
HERE = Path(__file__).resolve().parent
LOOKUP = {"급성 신손상": "MM:AKI", "aki": "MM:AKI", "만성 신장병": "MM:CKD", "ckd": "MM:CKD"}


def iso(h=0.0, d=0.0):
    return (T0 - timedelta(hours=h, days=d)).isoformat()


def scr(rid, v, h=0.0, d=0.0, unit="mg/dL", avail_after_min=40, **kw):
    c = T0 - timedelta(hours=h, days=d)
    x = {"kind": "LAB", "rid": rid, "obs": {"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": v, "unit": unit, "collected_at": c.isoformat(),
                                            "result_available_at": (c + timedelta(minutes=avail_after_min)).isoformat(), "source": "EHR_LAB"}}
    x["obs"].update(kw.pop("obs_extra", {}))
    x.update(kw)
    return x


def uacr(rid, v, d, unit="mg/g"):
    c = T0 - timedelta(days=d)
    return {"kind": "LAB", "rid": rid, "obs": {"test_code": "LOINC:9318-7", "state": "INDETERMINATE", "value": v, "unit": unit, "collected_at": c.isoformat(),
                                               "result_available_at": (c + timedelta(hours=2)).isoformat(), "source": "EHR_LAB"}}


def uo_block(prefix, start_h_before, hours, ml_per_h):
    """시간당 기록 1칸씩(연속). start_h_before: T0 기준 시작 시각(시간 전)."""
    out = []
    for i in range(int(hours)):
        s = T0 - timedelta(hours=start_h_before - i)
        out.append({"kind": "UO", "rid": f"{prefix}{i}", "d": {"interval_start": s.isoformat(), "interval_end": (s + timedelta(hours=1)).isoformat(), "volume_ml": ml_per_h}})
    return out


def wt(rid, kg, d=1.0):
    return {"kind": "WT", "rid": rid, "d": {"measured_at": iso(d=d), "value": kg, "unit": "kg"}}


def wd(iid, label, h_before, action="SET", sup=None):
    return {"input_id": iid, "label": label, "entered_at": iso(h=h_before), "action": action, "supersedes": sup}


DEMO = {"age": 65, "sex": "M"}
CASES = {
    "A": {"title": "의사 AKI 의심, AKI 기준 충족(48시간 0.4 상승)", "demo": DEMO, "wd": [wd("A_w1", "급성 신손상", 1)],
          "items": [scr("A_c1", 1.0, h=30), scr("A_c2", 1.4, h=4)], "T": [0]},
    "B": {"title": "의사 AKI 의심, 관측 기준 미충족(크레아티닌 변화 작음·소변량 정상 기록 8시간)", "demo": DEMO, "wd": [wd("B_w1", "급성 신손상", 1)],
          "items": [scr("B_c1", 1.0, d=6), scr("B_c2", 1.1, h=30), scr("B_c3", 1.2, h=4), wt("B_wt", 70)] + uo_block("B_uo", 8, 8, 60), "T": [0]},
    "C": {"title": "의사 AKI 의심, 과거 크레아티닌·소변량 없음", "demo": DEMO, "wd": [wd("C_w1", "급성 신손상", 1)], "items": [scr("C_c1", 2.1, h=3)], "T": [0]},
    "D": {"title": "의사 CKD 의심, 만성성 확인(eGFR <60 120일 지속 + ACR 30–300 97일 지속)", "demo": {"age": 70, "sex": "M"}, "wd": [wd("D_w1", "만성 신장병", 1)],
          "items": [scr("D_c1", 1.6, d=120), scr("D_c2", 1.7, d=60), scr("D_c3", 1.65, d=2), uacr("D_u1", 45, 100), uacr("D_u2", 50, 3)], "T": [0]},
    "E": {"title": "의사 CKD 의심, 일회성 eGFR 감소", "demo": {"age": 70, "sex": "M"}, "wd": [wd("E_w1", "만성 신장병", 1)], "items": [scr("E_c1", 1.8, d=1)], "T": [0]},
    "F": {"title": "의사 CKD 의심, 단기간 크레아티닌 상승(0.9 → 1.5, 37시간)", "demo": DEMO, "wd": [wd("F_w1", "만성 신장병", 1)],
          "items": [scr("F_c1", 0.9, h=40), scr("F_c2", 1.5, h=3)], "T": [0]},
    "G": {"title": "AKI 와 CKD 동시 존재(1.6 안정 200일 → 2.5 급상승)", "demo": {"age": 70, "sex": "M"}, "wd": [wd("G_w1", "급성 신손상", 1), wd("G_w2", "만성 신장병", 1)],
          "items": [scr("G_c1", 1.6, d=200), scr("G_c2", 1.6, d=100), scr("G_c3", 1.6, h=30), scr("G_c4", 2.5, h=3)], "T": [0]},
    "H": {"title": "크레아티닌 1단계 vs 소변량 3단계(<0.3 mL/kg/h 26시간)", "demo": DEMO, "wd": [wd("H_w1", "급성 신손상", 1)],
          "items": [scr("H_c1", 1.0, h=30), scr("H_c2", 1.4, h=2), wt("H_wt", 70)] + uo_block("H_uo", 26, 26, 14), "T": [0]},
    "I": {"title": "검사 단위·가용 시각 문제(μmol/L 환산, 단위 오류 값, T 이후 가용 결과)", "demo": DEMO, "wd": [wd("I_w1", "급성 신손상", 1)],
          "items": [scr("I_c1", 1.0, h=30), scr("I_c2", 120, h=20, unit="umol/L"), scr("I_c3", 1.5, h=10, unit="mmol/L"),
                    scr("I_c4", 2.0, h=2, avail_after_min=180)], "T": [0, -3]},
    "J": {"title": "검사 결과 정정(T+1h 가용) + 의사 가설 철회(T+1.5h)", "demo": DEMO, "wd": [wd("J_w1", "급성 신손상", 2), wd("J_w2", "급성 신손상", -1.5, action="WITHDRAW", sup="J_w1")],
          "items": [scr("J_c1", 1.0, h=30), scr("J_c2", 1.4, h=4),
                    dict(scr("J_c2corr", 1.1, h=4, avail_after_min=300), corrects="J_c2")], "T": [0, -2]},
}


def build(case: dict, pk: str, enc: str):
    """사례 dict → (근거 목록, 사건 목록, WorkingDiagnosis 목록)."""
    from dataclasses import replace
    evs, labs = [], []
    for it in case["items"]:
        if it["kind"] == "LAB":
            e, ev = AL.convert(it["obs"], patient_key=pk, encounter_key=enc, record_id=it["rid"])
            if it.get("corrects"):
                e = replace(e, provenance={**e.provenance, "corrects": it["corrects"]})
        elif it["kind"] == "UO":
            e, ev = AR.urine_output(it["d"], patient_key=pk, encounter_key=enc, record_id=it["rid"])
        elif it["kind"] == "WT":
            e, ev = AR.weight(it["d"], patient_key=pk, encounter_key=enc, record_id=it["rid"])
        else:
            e, ev = AR.flag(it["flag"], it["d"], patient_key=pk, encounter_key=enc, record_id=it["rid"])
        evs.append(e)
        if ev is not None:
            labs.append(ev)
    ws = [H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=w["input_id"], label=w["label"], entered_at=datetime.fromisoformat(w["entered_at"]),
                              concept_lookup=LOOKUP, status=DxStatus.WORKING_DIAGNOSIS, action=w.get("action", "SET"), supersedes=w.get("supersedes"))
          for w in case.get("wd", [])]
    return evs, labs, ws


def save_fixtures(path: Path = HERE / "fixtures" / "cases_b03.json"):
    path.write_text(json.dumps({"T0": T0.isoformat(), "cases": CASES}, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
