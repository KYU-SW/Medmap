"""BASE-05 합성 사례(실제 환자 아님). 기대값 = tests/expected_b05.yaml(KDIGO 원문 기준 손 계산 — 엔진 출력 복사 아님).

시각 기준 T0 = 2150-03-10 10:00 UTC. 검사 결과 가용 = 채취 + 40분(따로 적힌 경우 제외). 성인 65세 남(eGFR 계산용, 따로 적힌 경우 제외).
항목 종류: LAB(adapter_lab_b04.convert — 04A·BASE-04 카탈로그 경로) · UO · WT · FLAG(adapter_renal) · LIT(시험용 해석 literal 직접 사건 — 가설 차단 시험 전용).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import b05paths  # noqa: F401
import adapter_lab_b05 as AL
import adapter_renal as AR
import hypothesis as H
from hybrid.schema import DxStatus

UTC = timezone.utc
T0 = datetime(2150, 3, 10, 10, 0, tzinfo=UTC)
DEMO = {"age": 65, "sex": "M"}
CODES = {"SCR": "LOINC:2160-0", "UACR": "LOINC:9318-7", "BUN": "LOINC:3094-0", "K": "LOINC:2823-3", "HCO3": "LOINC:1963-8", "HB": "LOINC:718-7",
         "ALT": "LOINC:1742-6", "TNI": "LOINC:89579-7", "EGFR_MDRD": "LOINC:33914-3", "UPRO": "LOINC:5804-0", "UBLD": "LOINC:5794-3"}


def at(h=0.0, d=0.0):
    return T0 - timedelta(hours=h, days=d)


def lab(rid, kind, v, unit=None, h=0.0, d=0.0, avail_min=40, ref=None, method=None, avail_at=None, specimen_id=None, corrects=None, patient=None):
    c = at(h, d)
    return {"kind": "LAB", "rid": rid, "code": CODES[kind], "value": v, "unit": unit, "collected_at": c,
            "available_at": avail_at or (c + timedelta(minutes=avail_min)), "ref": ref, "method": method, "specimen_id": specimen_id, "corrects": corrects, "patient": patient}


def scr(rid, v, h=0.0, d=0.0, unit="mg/dL", **kw):
    return lab(rid, "SCR", v, unit, h, d, **kw)


def uo_block(prefix, start_h_before, hours, ml_per_h):
    out = []
    for i in range(int(hours)):
        s = T0 - timedelta(hours=start_h_before - i)
        out.append({"kind": "UO", "rid": f"{prefix}{i}", "d": {"interval_start": s.isoformat(), "interval_end": (s + timedelta(hours=1)).isoformat(), "volume_ml": ml_per_h}})
    return out


def wt(rid, kg, d=1.0):
    return {"kind": "WT", "rid": rid, "d": {"measured_at": at(d=d).isoformat(), "value": kg, "unit": "kg"}}


def flag(rid, kind, h, status="PRESENT"):
    return {"kind": "FLAG", "rid": rid, "flag": kind, "d": {"at": at(h).isoformat(), "status": status}}


def wd(iid, label, h_before, action="SET", sup=None):
    return {"input_id": iid, "label": label, "entered_at": at(h_before), "action": action, "supersedes": sup}


LOOKUP = {"급성 신손상": "MM:AKI", "급성 신손상 1단계": "MM:AKI", "급성 신손상 2단계": "MM:AKI", "급성 신손상 3단계": "MM:AKI", "만성 신장병": "MM:CKD",
          "만성 신장병 g3a": "MM:CKD", "만성 신장병 g3b": "MM:CKD", "만성 신장병 g4": "MM:CKD", "copd 악화": "MM:COPD_EXACERBATION", "횡문근융해증": "MM:RHABDOMYOLYSIS"}

K_REF, BUN_REF, HCO3_REF, HB_REF, ALT_REF = (3.5, 5.1), (6.0, 20.0), (22.0, 32.0), (13.5, 17.5), (0.0, 40.0)

CASES = {
    "C01": {"title": "일치: 의사 AKI, 48시간 0.5 상승(1단계) + 칼륨 상승", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), lab("k1", "K", 5.8, "mEq/L", h=4, ref=K_REF)]},
    "C02": {"title": "기준 미충족: 크레아티닌 변화 작음 + 소변량 정상 8시간", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, d=6), scr("c2", 1.1, h=30), scr("c3", 1.15, h=4), wt("wt", 70)] + uo_block("uo", 8, 8, 60)},
    "C03": {"title": "정보 부족: 크레아티닌 1회", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 2.1, h=3)]},
    "C04": {"title": "모순: 의사 'AKI 3단계' 주장 — 관측 1단계, 3단계 기준 모두 관측 미충족", "wd": [wd("w1", "급성 신손상 3단계", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=3), wt("wt", 70), flag("krt", "KRT_INITIATED", 2, status="ABSENT")] + uo_block("uo", 26, 26, 50)},
    "C05": {"title": "양립 비특이: AKI 충족 + BUN 상승·중탄산 감소(양립) + 헤모글로빈 감소(AKI 지식 없음)", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.6, h=4), lab("b1", "BUN", 38, "mg/dL", h=4, ref=BUN_REF),
                      lab("h1", "HCO3", 17, "mmol/L", h=4, ref=HCO3_REF, method="chemistry"), lab("hb", "HB", 11.0, "g/dL", h=4, ref=HB_REF)]},
    "C06": {"title": "CKD 의심 + 급격한 크레아티닌 상승(1.6 안정 200일 → 2.5)", "demo": {"age": 70, "sex": "M"}, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=200), scr("c2", 1.6, d=100), scr("c3", 1.6, h=30), scr("c4", 2.5, h=3)]},
    "C07": {"title": "AKI 와 CKD 공존(둘 다 의사 가설)", "demo": {"age": 70, "sex": "M"}, "wd": [wd("w1", "급성 신손상", 1), wd("w2", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=200), scr("c2", 1.6, d=100), scr("c3", 1.6, h=30), scr("c4", 2.5, h=3)]},
    "C08": {"title": "계산 eGFR(CKD-EPI 2021) 과 검사실 보고값(MDRD) 범주 충돌 — 같은 채취 시각", "demo": {"age": 60, "sex": "M"}, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.3, d=120), lab("e1", "EGFR_MDRD", 55, "mL/min/1.73m2", d=120, method="MDRD"),
                      scr("c2", 1.3, h=5), lab("e2", "EGFR_MDRD", 55, "mL/min/1.73m2", h=5, method="MDRD")]},
    "C09": {"title": "다른 단위·해석 불가 단위(μmol/L 환산 + mmol/L 크레아티닌 + 단위 없는 보고 eGFR)", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 88.4, h=30, unit="umol/L"), scr("c2", 1.5, h=4), scr("c3", 0.12, h=10, unit="mmol/L"),
                      lab("e1", "EGFR_MDRD", 48, None, h=4, method="MDRD")]},
    "C09B": {"title": "보고 eGFR '>60'(단위 있음)만 — <60 아님, G1·G2 구분 불가", "wd": [wd("w1", "만성 신장병", 1)],
             "items": [lab("e1", "EGFR_MDRD", ">60", "mL/min/1.73m2", h=5, method="MDRD")]},
    "C10": {"title": "중복 근거: 같은 크레아티닌 쌍에서 48시간·7일 기준 둘 다 + 같은 검체 중복 기록", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30, specimen_id="S1"), scr("c2", 1.6, h=4, specimen_id="S2"), scr("c2dup", 1.6, h=4, specimen_id="S2")]},
    "C11": {"title": "검사 정정(T+1h 가용) + 의사 가설 철회(T+1.5h)", "wd": [wd("w1", "급성 신손상", 2), wd("w2", "급성 신손상", -1.5, action="WITHDRAW", sup="w1")],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.4, h=4), scr("c2corr", 1.1, h=4, avail_at=T0 + timedelta(hours=1), corrects="c2")], "T": [0, -2]},
    "C12": {"title": "환자 간 정보 혼입: 다른 환자의 근거가 섞인 입력", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), scr("x1", 3.0, h=2, patient="OTHER")]},
    "C13": {"title": "등록되지 않은 질환(횡문근융해증) + 등록 안 된 소견(ALT 상승)", "wd": [wd("w1", "횡문근융해증", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), lab("a1", "ALT", 120, "U/L", h=4, ref=ALT_REF)]},
    "C13B": {"title": "AKI 가설에서 등록 안 된 소견(ALT 상승) — 미설명 아님(F)", "wd": [wd("w1", "급성 신손상", 1)],
             "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), lab("a1", "ALT", 120, "U/L", h=4, ref=ALT_REF)]},
    "C14": {"title": "가설 자기 지지(직접): 의사 'COPD 악화' 가설만 — 중증도(CX06)·PE 위험(CX08)·설명 규칙 차단", "wd": [wd("w1", "copd 악화", 1)],
            "items": [{"kind": "LIT", "rid": "rome", "lit": "rome_moderate_criteria_met", "h": 2}]},
    "C15": {"title": "간접 자기 지지(여러 규칙): 시험용 모듈 hyp:MM:AKI → state:TX → state:TY → sup:MM:AKI·sev:TEST", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30)], "extra_module": "INDIRECT_SELF_SUPPORT"},
    "C16": {"title": "이미 확보된 정보 재권고 금지: CKD 의심 + UACR 2회(100일) 확보", "demo": {"age": 70, "sex": "M"}, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=120), scr("c2", 1.7, d=60), scr("c3", 1.65, d=2), lab("u1", "UACR", 45, "mg/g", d=100), lab("u2", "UACR", 50, "mg/g", d=3)]},
    "C17": {"title": "현재 진단만으로 설명 어려운 소견: AKI 가설 + hs-트로포닌 I 상승(PE 단서 규칙 PX04 등록)", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), lab("t1", "TNI", 80, "ng/L", h=4, ref=(0.0, 26.0), method="hs-cTnI")]},
}

# 시간 재검토(요구 §7): 같은 환자, 정보 순차 도착
TL_STEPS = [
    {"T_h": 0, "label": "T1 잠정 진단 AKI, 크레아티닌 1회"},
    {"T_h": 4, "label": "T2 새 크레아티닌(2.1) → 48시간 0.5 상승"},
    {"T_h": 6, "label": "T3 요검사(딥스틱 단백 2+) 도착"},
    {"T_h": 8, "label": "T4 과거 검사값(200일·100일 전 1.5) 늦게 도착"},
    {"T_h": 10, "label": "T5 T2 크레아티닌 정정(2.1 → 1.7)"},
    {"T_h": 12, "label": "T6 서로 충돌하는 결과(같은 채취 시각 1.7·2.3)"},
    {"T_h": 14, "label": "T7 의사 잠정 진단 변경(AKI → CKD)"},
    {"T_h": 16, "label": "T8 의사 잠정 진단 철회"},
]


def timeline_case():
    def L(rid, kind, v, unit, c_h, a_h, **kw):
        c = T0 + timedelta(hours=c_h)
        return {"kind": "LAB", "rid": rid, "code": CODES[kind], "value": v, "unit": unit, "collected_at": c, "available_at": T0 + timedelta(hours=a_h),
                "ref": kw.get("ref"), "method": kw.get("method"), "specimen_id": kw.get("specimen_id"), "corrects": kw.get("corrects"), "patient": None}
    items = [L("t_c1", "SCR", 1.6, "mg/dL", -3, -2.3), L("t_c2", "SCR", 2.1, "mg/dL", 2, 3),
             L("t_u1", "UPRO", "2+", None, 5, 5.5),
             L("t_old1", "SCR", 1.5, "mg/dL", -24 * 200, 7), L("t_old2", "SCR", 1.5, "mg/dL", -24 * 100, 7),
             L("t_c2corr", "SCR", 1.7, "mg/dL", 2, 9, corrects="t_c2"),
             L("t_c3a", "SCR", 1.7, "mg/dL", 11, 11.5, specimen_id="SA"), L("t_c3b", "SCR", 2.3, "mg/dL", 11, 11.6, specimen_id="SB")]
    wds = [{"input_id": "tw1", "label": "급성 신손상", "entered_at": T0 - timedelta(hours=1), "action": "SET", "supersedes": None},
           {"input_id": "tw2", "label": "만성 신장병", "entered_at": T0 + timedelta(hours=13), "action": "REVISE", "supersedes": "tw1"},
           {"input_id": "tw3", "label": "만성 신장병", "entered_at": T0 + timedelta(hours=15), "action": "WITHDRAW", "supersedes": "tw2"}]
    return {"title": "시간 재검토 TL", "wd": wds, "items": items, "demo": {"age": 65, "sex": "M"}}


def build(case: dict, pk: str = "P1", enc: str = "E1"):
    """사례 → (근거 목록, 사건 목록, WorkingDiagnosis 목록). 참고범위는 어댑터가 문자열로만 보존 → 사건에 수치로(run_flow_b04 와 같은 방식)."""
    from md04.patient import Event
    evs, labs = [], []
    for it in case["items"]:
        k = it["kind"]
        p = it.get("patient") or pk
        if k == "LAB":
            d = {"test_code": it["code"], "state": "INDETERMINATE", "value": it["value"], "unit": it["unit"], "collected_at": it["collected_at"].isoformat(),
                 "result_available_at": it["available_at"].isoformat(), "source": "EHR_LAB"}
            if it.get("method"):
                d["method"] = it["method"]
            if it.get("specimen_id"):
                d["specimen_id"] = it["specimen_id"]
            e, ev = AL.convert(d, patient_key=p, encounter_key=enc, record_id=it["rid"], specimen_key=it.get("specimen_id"))
            if it.get("corrects"):
                e = replace(e, provenance={**e.provenance, "corrects": it["corrects"]})
            if ev is not None and it.get("ref"):
                ev = replace(ev, ref_low=it["ref"][0], ref_high=it["ref"][1])
        elif k == "UO":
            e, ev = AR.urine_output(it["d"], patient_key=p, encounter_key=enc, record_id=it["rid"])
        elif k == "WT":
            e, ev = AR.weight(it["d"], patient_key=p, encounter_key=enc, record_id=it["rid"])
        elif k == "FLAG":
            e, ev = AR.flag(it["flag"], it["d"], patient_key=p, encounter_key=enc, record_id=it["rid"])
        elif k == "LIT":
            t = at(it.get("h", 0))
            e, ev = None, Event(f"{it['rid']}:lit", p, it["lit"], "PRESENT", kind="LAB", observed_at=t, available_at=t, source_doc="SYNTHETIC_LITERAL",
                                source_event_key=it["rid"], provenance=(("evidence_id", it["rid"]), ("note", "가설 차단 시험용 합성 literal")))
        else:
            raise ValueError(k)
        if e is not None:
            evs.append(e)
        if ev is not None:
            labs.append(ev)
    ws = [H.from_doctor_input(patient_key=pk, encounter_key=enc, input_id=w["input_id"], label=w["label"], entered_at=w["entered_at"],
                              concept_lookup=LOOKUP, status=DxStatus.WORKING_DIAGNOSIS, action=w.get("action", "SET"), supersedes=w.get("supersedes"))
          for w in case.get("wd", [])]
    return evs, labs, ws


def indirect_module():
    """C15 시험용 모듈(실제 의학 지식 아님): 가설이 두 단계 상태를 거쳐 지지·중증도로 가는 경로. BASE-04 차단은 직접 경로만 잡는다."""
    from md04.model import module_from_dict
    return module_from_dict({"module_id": "test_indirect", "version": "0", "disease_concept": "MM:AKI", "rules": [
        {"id": "T1", "kind": "STRICT", "premises": ["hyp:MM:AKI"], "conclusion": "state:TX", "status": "ACTIVE", "source": {"id": "TEST", "location": "-"}},
        {"id": "T2", "kind": "STRICT", "premises": ["state:TX"], "conclusion": "state:TY", "status": "ACTIVE", "source": {"id": "TEST", "location": "-"}},
        {"id": "T3", "kind": "DEFEASIBLE", "premises": ["state:TY"], "conclusion": "sup:MM:AKI", "status": "ACTIVE", "source": {"id": "TEST", "location": "-"}},
        {"id": "T4", "kind": "DEFEASIBLE", "premises": ["state:TY"], "conclusion": "sev:TEST_SEVERITY", "status": "ACTIVE", "source": {"id": "TEST", "location": "-"}},
        {"id": "T5", "kind": "DEFEASIBLE", "premises": ["state:TX"], "conclusion": "do:CONSIDER:test_review", "status": "ACTIVE", "source": {"id": "TEST", "location": "-"}}]})
