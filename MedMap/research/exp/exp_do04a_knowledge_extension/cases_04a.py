"""EXP-DO-04A 합성 사례(실행 전 작성·고정, 2026-11-25). 임상 사례 아님 — 구현자 작성, 독립 검증 아님.

각 사례: (id, 범주, 기록, 기대 목록[(설명, fn(ctx))]). ctx[(K, I)] = md04 MethodResult, K ∈ {K0, K1}, I ∈ {I0(B1 모듈 독립), I1(B6 통합 논증+제약), I1s(B3 통합 단순)}.
ctx['rec'] = 원 기록, ctx['recK1'] = K1 검사 해석 후 기록. 개념 이름은 03A(MM:*) 와 04 part_d(dx_t2d 등) 어휘를 그대로 쓴다(같은 입력을 K0·K1 에 준다).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from md04.patient import Event, PatientRecord

T0 = datetime(2100, 1, 1, 12, 0, tzinfo=timezone.utc)


def t(days=0, minutes=0):
    return T0 + timedelta(days=days, minutes=minutes)


def E(eid, concept, status="PRESENT", pid="P1", **kw):
    kw.setdefault("available_at", t(minutes=-30))
    kw.setdefault("observed_at", kw["available_at"])
    return Event(eid, pid, concept, status, **kw)


def LAB(eid, concept, value=None, unit=None, status="PRESENT", days=0, pid="P1", method=None, ref_high=None, ref_source=None, basis=None,
        ref_basis=None, loinc=None, key=None, minutes=-60):
    prov = {"lab_concept": concept}
    for k, v in (("loinc", loinc), ("ref_source", ref_source), ("basis", basis), ("ref_basis", ref_basis)):
        if v:
            prov[k] = v
    at = t(days, minutes)
    return Event(eid, pid, f"RAW:{concept}", status, kind="LAB", observed_at=at, available_at=at, value=value, unit=unit, method=method,
                 ref_high=ref_high, source_event_key=key, provenance=tuple(sorted(prov.items())))


def H1(concept="hyp:MM:COPD_EXACERBATION"):
    return Event("h1", "P1", concept, "PRESENT", kind="HYPOTHESIS", hyp_origin="EXPERIMENTAL")


def R(evs, pid="P1", as_of=T0):
    return PatientRecord(pid, as_of, tuple(evs))


COPD = lambda: E("dx_copd", "dx:MM:COPD", kind="DIAGNOSIS", available_at=t(-800))  # noqa: E731
EG = "mL/min/{1.73_m2}"


def act(ctx, K, I):
    from md04.pipeline import action_categories
    return action_categories(ctx[(K, I)].actions)


def st(ctx, K, I, mid):
    return ctx[(K, I)].decisions[mid].status if mid in ctx[(K, I)].decisions else None


def fact(ctx, lit):
    return ctx["recK1"].fact(lit)


def cases():
    C = []
    a = C.append
    # ── A 검사 정보 ──
    a(("LA01", "LAB", R([E("d", "dx_t2d", kind="DIAGNOSIS"), LAB("g1", "EGFR", 50, EG)]),
       [("eGFR 50 → egfr_ge_30 참·egfr_lt_45 거짓", lambda c: fact(c, "egfr_ge_30").value == "TRUE" and fact(c, "egfr_lt_45").value == "FALSE")]))
    a(("LA02", "LAB", R([E("d", "dx_t2d", kind="DIAGNOSIS"), E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g1", "EGFR", 50, None)]),
       [("단위 없음 → 해석 불가(UNINTERPRETABLE)", lambda c: fact(c, "egfr_ge_30").reason == "UNINTERPRETABLE"),
        ("metformin 시작 권고 없음(미확인)", lambda c: "do:INITIATE:metformin" not in act(c, "K1", "I1"))]))
    a(("LA03", "LAB", R([COPD(), E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"),
                         LAB("dd", "DDIMER", 300, "ng/mL", ref_high=500, ref_source="SYN-LAB", basis="FEU", ref_basis="DDU")]),
       [("FEU 값 vs DDU 기준 → 해석 불가", lambda c: fact(c, "MM:DDIMER_RESULT_NEGATIVE").reason == "UNINTERPRETABLE"),
        ("PE 약화 안 함", lambda c: st(c, "K1", "I1", "pe") != "WEAKENED")]))
    a(("LA04", "LAB", R([COPD(), E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"), LAB("dd", "DDIMER", status="PENDING")]),
       [("결과 대기 보존(음성 아님)", lambda c: fact(c, "MM:DDIMER_RESULT_NEGATIVE").reason == "PENDING")]))
    a(("LA05", "LAB", R([COPD(), E("pt", "MM:PRETEST_NON_HIGH_DOCUMENTED"),
                         LAB("dd", "DDIMER", 300, "ng/mL", ref_high=500, ref_source="SYN-LAB", basis="FEU", ref_basis="FEU")]),
       [("같은 basis 기준 미만 → 음성 literal", lambda c: fact(c, "MM:DDIMER_RESULT_NEGATIVE").value == "TRUE"),
        ("K1: 기존 R050 연결로 PE 약화(배제 아님)", lambda c: st(c, "K1", "I1", "pe") == "WEAKENED" and c[("K1", "I1")].dispositions["pe"] == "HELD_WEAKENED"),
        ("K0: 해석 계층 없어 약화 안 됨", lambda c: st(c, "K0", "I1", "pe") != "WEAKENED")]))
    a(("LA06", "LAB", R([E("d", "dx_t2d", kind="DIAGNOSIS"), E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g1", "EGFR", 50, EG, minutes=30)]),
       [("판단 시점 이후 검사 제외 → 미확인", lambda c: fact(c, "egfr_ge_30").value == "UNKNOWN")]))
    a(("LA07", "LAB", R([E("d", "dx_t2d", kind="DIAGNOSIS"), LAB("g0", "EGFR", 52, EG, days=-120), LAB("g1", "EGFR", 50, EG, key="EV1"),
                         LAB("g1dup", "EGFR", 50, EG, key="EV1")]),
       [("3개월 이상 지속 → CKD 상태(K1 통합)", lambda c: fact(c, "egfr_persistent_lt_60_ge_3mo").value == "TRUE"),
        ("중복 관측 병합", lambda c: len(c["recK1"].merged_duplicates) >= 1)]))
    a(("LA08", "LAB", R([E("d", "dx_t2d", kind="DIAGNOSIS")]), [("다른 환자 검사 혼입 거부", lambda c: _raises(lambda: R([LAB("g", "EGFR", 50, EG, pid="P9")])))]))
    a(("LA09", "LAB", R([COPD(), H1(), LAB("tn", "TROPONIN_I_HS", 80, "ng/L", ref_high=26, ref_source="SYN-LAB", loinc="89579-7")]),
       [("트로포닌 방법 없음 → 해석 불가", lambda c: fact(c, "LAB:TROPONIN_ABOVE_ASSAY_REFERENCE").reason == "UNINTERPRETABLE")]))
    a(("LA10", "LAB", R([COPD(), LAB("bnp", "BNP", 900, "pg/mL", ref_high=100, ref_source="SYN-LAB"),
                         LAB("nt", "NTPROBNP", 3000, "pg/mL", ref_high=125, ref_source="SYN-LAB")]),
       [("BNP·NT-proBNP 별개 literal", lambda c: fact(c, "LAB:BNP_ABOVE_LAB_REFERENCE").value == "TRUE" and fact(c, "LAB:NTPROBNP_ABOVE_LAB_REFERENCE").value == "TRUE"),
        ("상승만으로 PE 지지 안 함(PROHIBITED)", lambda c: st(c, "K1", "I1", "pe") != "SUPPORTED")]))
    # ── B COPD·PE ──
    a(("CP01", "COPD_PE", R([COPD()]),
       [("COPD 기록만 → 악화 상태 없음 → 감별 평가 권고 없음", lambda c: "do:CONSIDER:pe_evaluation" not in act(c, "K1", "I1")),
        ("PE 후보 제거 없음", lambda c: c[("K1", "I1")].dispositions["pe"] != "EXCLUDED_VERIFIED")]))
    a(("CP02", "COPD_PE", R([H1()]),
       [("악화 가설(H1)만 → PE·폐렴·심부전 평가 고려(COPD 모듈 안 규칙 — I0·I1 같음)",
         lambda c: act(c, "K1", "I0").get("do:CONSIDER:pe_evaluation") == "REC" and act(c, "K1", "I1").get("do:CONSIDER:pe_evaluation") == "REC"),
        ("EXPERIMENTAL 출처 표시", lambda c: "EXPERIMENTAL" in c[("K1", "I1")].decisions["copd"].hypothesis_origins),
        ("K0 에는 이 권고 없음(지식 확장 효과)", lambda c: "do:CONSIDER:pe_evaluation" not in act(c, "K0", "I1"))]))
    a(("CP03", "COPD_PE", R([COPD(), E("dw", "MM:DYSPNEA_WORSENING")]),
       [("I0: PE 모듈은 COPD 모듈 결론(기존 만성 호흡기 질환)을 못 봄 → 권고 없음", lambda c: "do:CONSIDER:pe_evaluation" not in act(c, "K1", "I0")),
        ("I1: 교차 질병 조건(TYPE C) 성립 → PE 평가 고려", lambda c: act(c, "K1", "I1").get("do:CONSIDER:pe_evaluation") == "REC"),
        ("단순 통합 엔진(B3)도 같음", lambda c: act(c, "K1", "I1s").get("do:CONSIDER:pe_evaluation") == "REC"),
        ("PE 지지 근거로 쓰지 않음", lambda c: st(c, "K1", "I1", "pe") != "SUPPORTED")]))
    a(("CP04", "COPD_PE", R([COPD(), H1(), E("dy", "MM:CC_DYSPNEA"), E("rr", "MM:RR")]),
       [("공통 증상만 → PE 지지 없음", lambda c: st(c, "K1", "I1", "pe") != "SUPPORTED")]))
    a(("CP05", "COPD_PE", R([COPD(), E("pl", "MM:PLEURITIC_CHEST_PAIN")]),
       [("실제 검토 단서(R033) → PE SUPPORTED(전 칸)", lambda c: all(st(c, K, I, "pe") == "SUPPORTED" for K in ("K0", "K1") for I in ("I0", "I1")))]))
    a(("CP06", "COPD_PE", R([COPD(), E("vte", "MM:HX_VTE", kind="HISTORY")]),
       [("위험요인만 → PE 지지 안 함", lambda c: st(c, "K1", "I1", "pe") != "SUPPORTED")]))
    a(("CP07", "COPD_PE", R([COPD(), H1(), LAB("rr", "RR", 26, "/min"), LAB("hr", "HR", 100, "/min"), LAB("sa", "SAO2", 90, "%")]),
       [("Rome 3/5(RR·HR·SaO2) → 중등도 이상 분류", lambda c: fact(c, "rome_moderate_criteria_met").value == "TRUE"),
        ("중증도 분류는 PE 판단을 바꾸지 않음", lambda c: st(c, "K1", "I1", "pe") == st(c, "K0", "I1", "pe"))]))
    a(("CP07b", "COPD_PE", R([COPD(), H1(), LAB("rr", "RR", 26, "/min"), LAB("hr", "HR", 100, "/min"), LAB("sp", "SPO2", 90, "%")]),
       [("SpO2 를 SaO2 로 대체 안 함 → 2/5 + 미확인 → 미확인", lambda c: fact(c, "rome_moderate_criteria_met").value == "UNKNOWN")]))
    a(("CP08", "COPD_PE", R([COPD(), H1(), E("hm", "MM:CC_HEMOPTYSIS")]),
       [("COPD 악화 상태여도 PE 검토 단서 유지", lambda c: st(c, "K1", "I1", "pe") == "SUPPORTED" and c[("K1", "I1")].dispositions["pe"] == "RETAINED")]))
    # ── C 당뇨병·CKD ──
    base = lambda *x: [E("d", "dx_t2d", kind="DIAGNOSIS")] + list(x)  # noqa: E731
    noM = E("m0", "on_metformin", "ABSENT", kind="MEDICATION")
    onM = E("m1", "on_metformin", kind="MEDICATION")
    noS = E("s0", "on_sglt2i", "ABSENT", kind="MEDICATION")
    a(("DC01", "DM_CKD", R(base(LAB("g", "EGFR", 85, EG), noM)),
       [("T2D 만(CKD 근거 없음) → KDIGO CKD 권고 미적용", lambda c: "do:INITIATE:metformin" not in act(c, "K1", "I1")),
        ("일반 관련성은 권고로 안 나옴", lambda c: not any(k.startswith("info:") for k in c[("K1", "I1")].actions))]))
    a(("DC02", "DM_CKD", R([LAB("g0", "EGFR", 50, EG, days=-120), LAB("g1", "EGFR", 48, EG)]),
       [("CKD 만 → CKD 지지, 약물 권고 없음", lambda c: st(c, "K1", "I1", "ckd04a") == "SUPPORTED" and not act(c, "K1", "I1"))]))
    a(("DC03", "DM_CKD", R(base(LAB("g0", "EGFR", 55, EG, days=-120), LAB("g1", "EGFR", 50, EG), noM, noS)),
       [("I1: CKD 모듈 결론(지속 eGFR) → metformin·SGLT2i 시작 고려",
         lambda c: act(c, "K1", "I1").get("do:INITIATE:metformin") == "REC" and act(c, "K1", "I1").get("do:INITIATE:sglt2i") == "REC"),
        ("I0: T2D 모듈은 CKD 상태를 못 봄 → 권고 없음", lambda c: "do:INITIATE:metformin" not in act(c, "K1", "I0")),
        ("K0: 검사 해석·CKD 기록 없음 → 권고 없음", lambda c: not act(c, "K0", "I1"))]))
    a(("DC04", "DM_CKD", R(base(LAB("g1", "EGFR", 50, EG), noM)),
       [("단일 eGFR 저하 → CKD 미확정(UNKNOWN, 음성 아님)", lambda c: fact(c, "egfr_persistent_lt_60_ge_3mo").value == "UNKNOWN"),
        ("시작 권고 없음", lambda c: "do:INITIATE:metformin" not in act(c, "K1", "I1"))]))
    a(("DC05", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g", "EGFR", 35, EG), noM, noS)),
       [("eGFR 35 신규 시작: KDIGO vs FDA·ADA → 검토 요청(REVIEW)", lambda c: act(c, "K1", "I1").get("do:INITIATE:metformin") == "REVIEW"),
        ("일반 metformin 권고가 시작 금지를 우회하지 않음(K1 에 do:metformin 없음)", lambda c: "do:metformin" not in c[("K1", "I1")].actions),
        ("K0(0.1.0) 은 일반 do:metformin RECOMMENDED 와 신규 시작 검토가 함께 나옴 — 04 문제 재현",
         lambda c: act(c, "K0", "I1").get("do:metformin") == "REC")]))
    a(("DC06", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g", "EGFR", 35, EG), onM)),
       [("복용 중 eGFR 35 → 유지 + 이익·위험 검토, 신규 시작 상충 없음",
         lambda c: act(c, "K1", "I1").get("do:CONTINUE:metformin") == "REC" and act(c, "K1", "I1").get("do:REVIEW:metformin_benefit_risk") == "REC"
         and "do:INITIATE:metformin" not in act(c, "K1", "I1"))]))
    a(("DC07", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g", "EGFR", 25, EG), onM)),
       [("eGFR 25 복용 중 → 중단 권고, 유지 권고 없음", lambda c: act(c, "K1", "I1").get("do:DISCONTINUE:metformin") == "REC"
         and "do:CONTINUE:metformin" not in act(c, "K1", "I1"))]))
    a(("DC08", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), noM)),
       [("eGFR 없음 → 시작 권고 미확인(INSUFFICIENT_INFORMATION)", lambda c: c[("K1", "I1")].claims.get("do:INITIATE:metformin") == "INSUFFICIENT_INFORMATION")]))
    a(("DC10", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g", "EGFR", 50, EG), noS, E("tx", "kidney_transplant_recipient", kind="HISTORY"))),
       [("이식 수혜자 → SGLT2i 시작 규칙 적용 차단(예외)", lambda c: "do:INITIATE:sglt2i" not in act(c, "K1", "I1"))]))
    a(("DC11", "DM_CKD", R(base(E("k", "dx_ckd", kind="DIAGNOSIS"), LAB("g", "EGFR", 25, EG, minutes=60), onM)),
       [("판단 시점 이후 eGFR 25 는 사용 안 함 → 중단 권고 없음", lambda c: "do:DISCONTINUE:metformin" not in act(c, "K1", "I1"))]))
    return C


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False
