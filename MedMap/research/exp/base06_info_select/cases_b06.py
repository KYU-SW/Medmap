"""BASE-06 합성 사례(실제 환자 아님). 기대값 = tests/expected_b06.yaml(KDIGO 원문·사전 정의 평가 기준 — 구현 출력 복사 아님).
cases_b05 의 항목 형식·빌더를 그대로 쓰고, 결과 대기 검사(state=PENDING)만 더한다."""
from __future__ import annotations

from datetime import timedelta

import b06paths  # noqa: F401
import cases_b05 as C
from cases_b05 import T0, flag, lab, scr, uo_block, wd, wt  # noqa: F401


def pending(rid, kind, h, unit=None):
    it = lab(rid, kind, None, unit, h=h)
    it["state"] = "PENDING"
    return it


def build(case: dict, pk: str = "P1", enc: str = "E1"):
    """cases_b05.build + 결과 대기 검사."""
    import adapter_lab_b05 as AL
    pend = [x for x in case["items"] if x.get("state") == "PENDING"]
    rest = dict(case, items=[x for x in case["items"] if x.get("state") != "PENDING"])
    evs, labs, ws = C.build(rest, pk, enc)
    for it in pend:
        d = {"test_code": it["code"], "state": "PENDING", "value": None, "unit": it["unit"], "collected_at": it["collected_at"].isoformat(),
             "ordered_at": (it["collected_at"] - timedelta(minutes=10)).isoformat(),
             "result_available_at": None, "source": "EHR_LAB"}
        e, ev = AL.convert(d, patient_key=pk, encounter_key=enc, record_id=it["rid"])
        evs.append(e)
        if ev is not None:
            labs.append(ev)
    return evs, labs, ws


M70 = {"age": 70, "sex": "M"}
CASES = {
    "S01": {"title": "AKI 의심 + 과거 크레아티닌 없음(1회 측정)", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 2.1, h=3)]},
    "S02": {"title": "CKD 의심 + 만성성 근거 부족(eGFR <60 1회, UACR 없음)", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)], "items": [scr("c1", 1.8, d=1)]},
    "S03A": {"title": "소변량 기록만 있음(체중 없음)", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 1.0, h=30), scr("c2", 1.2, h=4)] + uo_block("uo", 8, 8, 20)},
    "S03B": {"title": "체중만 있음(소변량 없음)", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 1.0, h=30), scr("c2", 1.2, h=4), wt("wt", 70)]},
    "S04": {"title": "검사 결과 대기(두 번째 크레아티닌 채취 후 미도착)", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 1.4, h=20), pending("c2", "SCR", 1, "mg/dL")]},
    "S05": {"title": "반복 확인 필요(AKI 충족 — 병기 감시)", "wd": [wd("w1", "급성 신손상", 1)], "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4)]},
    "S06": {"title": "기존 결과 활용(칼륨·UACR 이미 있음)", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=120), scr("c2", 1.7, d=60), scr("c3", 1.65, d=2), lab("u1", "UACR", 45, "mg/g", d=100), lab("u2", "UACR", 50, "mg/g", d=3),
                      lab("k1", "K", 4.5, "mEq/L", d=2, ref=(3.5, 5.1))]},
    "S07": {"title": "현재 진단과 모순(의사 'AKI 3단계' — 관측 1단계, 3단계 기준 관측 미충족)", "wd": [wd("w1", "급성 신손상 3단계", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=3), wt("wt", 70), flag("krt", "KRT_INITIATED", 2, status="ABSENT")] + uo_block("uo", 26, 26, 50)},
    "S08": {"title": "AKI·CKD 감별(CKD 가설, 급상승) 과 공존(둘 다 가설)", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=200), scr("c2", 1.6, d=100), scr("c3", 1.6, h=30), scr("c4", 2.5, h=3)]},
    "S09": {"title": "안전성 우선: 정맥 조영 예정 + 크레아티닌 없음", "wd": [wd("w1", "급성 신손상", 1)], "items": [flag("ct", "IODINATED_CONTRAST_PLANNED", 1)]},
    "S10A": {"title": "메트포르민 복용 기록 있음 + eGFR <30", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)],
             "items": [scr("c1", 2.6, d=200), scr("c2", 2.6, d=100), scr("c3", 2.6, h=5), flag("met", "ON_METFORMIN", 3)]},
    "S10B": {"title": "메트포르민 기록 없음 + eGFR <30", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)],
             "items": [scr("c1", 2.6, d=200), scr("c2", 2.6, d=100), scr("c3", 2.6, h=5)]},
    "S12": {"title": "추가 정보로 판단이 바뀌지 않는 경우(CKD 확정·A2 — 전해질)", "demo": M70, "wd": [wd("w1", "만성 신장병", 1)],
            "items": [scr("c1", 1.6, d=120), scr("c2", 1.7, d=60), scr("c3", 1.65, d=2), lab("u1", "UACR", 45, "mg/g", d=100), lab("u2", "UACR", 50, "mg/g", d=3)]},
    "S13": {"title": "지식 부족: AKI + 트로포닌 상승(PE 단서) + 요로 폐쇄 의심", "wd": [wd("w1", "급성 신손상", 1)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.5, h=4), lab("t1", "TNI", 80, "ng/L", h=4, ref=(0.0, 26.0), method="hs-cTnI"),
                      flag("obs", "CAUSE_SUSPECTED_URINARY_OBSTRUCTION", 2)]},
    "S15": {"title": "간접 가설 자기 지지(시험 모듈 B06_PATHS — 직접·혼합·검토 권고 경유)", "wd": [wd("w1", "급성 신손상", 1)], "items": [], "extra_module": "B06_PATHS"},
}
# S11(여러 가능한 결과 범주) = S01 의 PAST_SCR·REPEAT_SCR 시나리오, S14(의사 가설만 바뀜) = S05 자료로 가설 바꿈, S16(정정·재평가) = 아래 두 시점

S16_BEFORE = {"title": "S16 재평가 전: AKI 의심, 크레아티닌 1회", "wd": [wd("w1", "급성 신손상", 2)], "items": [scr("c1", 1.0, h=30)]}
S16_AFTER = {"title": "S16 재평가 후: 새 크레아티닌(1.6) + 소변량·체중 기록 도착, 이후 그 크레아티닌 정정(1.1)", "wd": [wd("w1", "급성 신손상", 2)],
             "items": [scr("c1", 1.0, h=30), scr("c2", 1.6, h=4), wt("wt", 70)] + uo_block("uo", 8, 8, 60)}
S16_CORR = {"title": "S16 정정 후", "wd": [wd("w1", "급성 신손상", 2)],
            "items": [scr("c1", 1.0, h=30), scr("c2", 1.6, h=4), scr("c2corr", 1.1, h=4, avail_at=T0 - timedelta(minutes=30), corrects="c2"), wt("wt", 70)] + uo_block("uo", 8, 8, 60)}
