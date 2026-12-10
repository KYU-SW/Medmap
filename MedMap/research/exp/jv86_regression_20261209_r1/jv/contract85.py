"""85회차 공통 출력 계약 검사(지시 2·3절). bidir.analyze · acquire.plan · run2 출력에 의미 규칙을 적용해 위반 목록을 돌려준다.
평가 도구·통합 시험이 모든 사례 출력에 호출한다(위반 = 해당 사례 전체 과정 실패). 규칙 기호는 지시 3절 A–T.
검사 가능한 규칙만 코드로 강제하고, 나머지(G·R·S·T 등)는 평가 설계·보고 규칙으로 따로 둔다(이 함수가 '전부 검사했다'고 하지 않음)."""
from __future__ import annotations

STRONG_BASIS = {"VERIFIED_FAVORS_CURRENT", "VERIFIED_FAVORS_ALT", "EXCLUDES_CURRENT", "EXCLUDES_ALT"}
MODERATE_BASIS = STRONG_BASIS | {"REFUTES_CURRENT", "REFUTES_ALT"}
COMORB_BASIS = {"ALT_INDEPENDENT_SUPPORT", "VERIFIED_FAVORS_ALT", "EXCLUDES_ALT", "COEXISTENCE_REVIEW"}
TEST_STATUS = {"RESULT_CHECK", "ORDER_STATUS_CHECK", "CURRENT_REVIEW", "APPLICABILITY_UNKNOWN", "CONDITIONAL", "AFTER_QUESTIONS",
               "NOT_SUPPORTED_NOW", "UNJUDGEABLE", "NOT_APPLICABLE"}
CHECKED_RULES = {
    "C": "진단 기준 불충족(전이)만으로 반박·배제 생성 금지",
    "B": "관계 미확인(한쪽 지식만)으로 강한·중간 구별 금지",
    "H": "한 질환 독립 지지만으로 구별 가치 주장 금지",
    "I": "대안 지지 증가를 현재 질환 반박으로 자동 처리 금지(반박은 출처 반박·배제 필드로만)",
    "J": "동반 질환 문제는 그 질환의 독립 근거로만 다룸(공통 소견 금지)",
    "K": "결과 확인(RESULT_CHECK)은 시행됨·결과 대기 관측이 있을 때만",
    "L": "주문·미시행 검사를 결과 대기로 표시 금지",
    "P": "상황 C(모든 경로 검사 필수)는 모든 경로가 검사 필수로 증명될 때만",
    "Q": "새 검사 활성 제안은 출처 있는 검사 항목(info_items)에서만",
    "ENUM": "검사 상태 값은 정의된 목록 안",
}


def check_analysis(an):
    v = []
    for it in an.get("items") or []:
        for dz, effs in (it.get("effects") or {}).items():
            for ans, e in effs.items():
                if e.get("refute") and not (e.get("exclude") or e.get("med_refute")):
                    v.append(("C", it["key"], dz, ans, "refute 가 배제·의학적 반박 없이 참"))
        for pr in it.get("pairs") or []:
            for D in ("D1", "D3"):
                d = pr.get(D) or {}
                lab = set(d.get("labels") or [])
                if d.get("discrimination") == "STRONG" and not lab & STRONG_BASIS:
                    v.append(("B", it["key"], pr["alt"], D, f"STRONG 근거 없음 {sorted(lab)}"))
                if d.get("discrimination") == "MODERATE" and not lab & MODERATE_BASIS:
                    v.append(("B", it["key"], pr["alt"], D, f"MODERATE 근거 없음 {sorted(lab)}"))
                if d.get("discriminates") and not lab & MODERATE_BASIS:
                    v.append(("H", it["key"], pr["alt"], D, "구별 가치 주장 근거가 개별 지지뿐"))
                if lab & {"REFUTES_CURRENT"} and not any((e.get("med_refute")) for e in (it["effects"].get(an.get("current")) or {}).values()):
                    v.append(("I", it["key"], pr["alt"], D, "현재 질환 반박 표시에 의학적 반박 근거 없음"))
    return v


def check_plan(pl, an=None, case=None, ledger=None):
    v = []
    from vcore import record as REC
    from vcore import mds
    awaited = set()   # 시행됨·결과 대기 관측의 검사 개념(정확 대조)
    if ledger is not None:
        for o in ledger["V_validated"]["pending"]:
            if o.get("b09_test") and REC.canonical_test_state(o) in REC.TS_RESULT_AWAITED:
                awaited |= set(mds.concept_of_short(o["b09_test"]))
    for t in (pl.get("tests") or []) + (pl.get("not_applicable_tests") or []):
        if t.get("test_status") not in TEST_STATUS:
            v.append(("ENUM", t.get("key"), t.get("test_status")))
        if t.get("test_status") == "RESULT_CHECK" and ledger is not None:
            kc = {cc for k in (t.get("keys") or [t.get("key")]) if str(k).startswith("LAB:") for cc in str(k)[4:].split("|")}
            if not (kc & awaited):
                v.append(("K", t.get("key"), "결과 확인인데 시행됨·결과 대기 관측 없음"))
        if t.get("test_status") in ("CURRENT_REVIEW", "CONDITIONAL", "APPLICABILITY_UNKNOWN") and not t.get("info_items"):
            v.append(("Q", t.get("key"), "활성 새 검사인데 출처 검사 항목 없음"))
    cp = pl.get("current_paths") or {}
    if cp.get("situation") == "C" and any(r.get("class") != "TEST_REQUIRED" for r in cp.get("paths") or []):
        v.append(("P", "CURRENT", "C 인데 검사 필수 아닌 경로 존재"))
    if an is not None:
        bykey = {it["key"]: it for it in an.get("items") or []}
        for q in (pl.get("questions") or []) + (pl.get("tests") or []):
            for pid in q.get("addresses") or []:
                if pid.startswith("COMORB:"):
                    alt = pid[7:]
                    ks = q.get("keys") or [q.get("key")]
                    ok = False
                    for k in ks:
                        for pr in (bykey.get(k) or {}).get("pairs") or []:
                            if pr["alt"] == alt and set((pr.get("D3") or pr["D1"]).get("labels") or []) & COMORB_BASIS:
                                ok = True
                    if not ok:
                        v.append(("J", q.get("key"), pid, "동반 문제를 독립 근거 없는 항목이 다룸"))
    return v


def check_all(case, o, pl, an=None):
    """사례 1개 → 위반 목록(빈 목록 = 계약 통과). 규칙별 집계는 호출자가."""
    v = check_analysis(an) if an is not None else []
    v += check_plan(pl, an, case, o.get("_ledger"))
    return v
