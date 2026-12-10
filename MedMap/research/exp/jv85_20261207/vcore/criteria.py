"""[v0.2 사용 중단] v0.1 기준 연결(criteria_b09_bridge.build_request 경유 — 합성 시각·질환 언급 전달 결함). core 는 b10_adapter + criteria_logic 을 쓴다. 기록 보존용으로만 남김.

기존 진단 기준 판정(BASE-09/10B 지침 묶음 10질환, BASE-11 service 경유)의 재사용 — 무수정 호출(criteria_b09_bridge).
판정 결과는 기록만 하고(충족·미충족·미확인·반박 규칙) 검증 코어의 지지/반대 분류를 바꾸지 않는다.
한계(기존 bridge 그대로): 관찰 시각을 고정 합성 시각으로 보냄 · 범주형 관찰(CTPA 결과·임상 확률 등)은 대응 없음 → 미확인."""
from __future__ import annotations

from . import ENG  # noqa: F401
from .judgment import ts


def assess(judgment, obs):
    dcid = judgment.get("disease_cid")
    if not dcid:
        return {"called": False, "reason": "판단 질환 연결 실패"}
    import criteria_b09_bridge as CB
    labels = CB.pack_of(dcid)
    if not labels:
        return {"called": False, "reason": "이 질환의 출처 확인 진단 기준 묶음 없음(BASE-09/10B 10질환 밖)"}
    jt = ts(judgment.get("at"))
    st = {"present_all": {}, "absent": {}, "history": set(), "labs": {}}
    for o in obs:
        at = ts(o.get("available_at") or o.get("observed_at"))
        if o.get("excluded") or o.get("subject") != "PATIENT" or (jt and at and at > jt):
            continue
        if o.get("obs_type") in ("lab", "test"):
            if o.get("lab_group") and o.get("value") is not None and o.get("test_status") == "RESULTED":
                st["labs"][o["lab_group"]] = (o.get("result_state"), o.get("value"), o.get("unit"), o["oid"])
        elif o.get("temporality") == "PAST" and o.get("polarity") == "PRESENT":
            st["history"].add(o["cid"])
        elif o.get("polarity") == "PRESENT":
            st["present_all"][o["cid"]] = o["oid"]
        elif o.get("polarity") == "ABSENT":
            st["absent"][o["cid"]] = o["oid"]
    try:
        req = CB.build_request(st, list(labels))
        out = CB._review(req)
    except Exception as e:  # noqa: BLE001 — 실패를 숨기지 않고 기록
        return {"called": True, "packs": list(labels), "error": f"{type(e).__name__}: {str(e)[:200]}"}
    rev = []
    for rv in out.get("reviews", []):
        cert = rv.get("certainty") or {}
        rev.append({"pack": rv.get("label"), "existence": rv.get("existence"), "support_level": rv.get("support_level"),
                    "criteria_met": cert.get("criteria_met") or [], "criteria_not_met_observed": cert.get("criteria_not_met_observed") or [],
                    "criteria_unconfirmed": cert.get("criteria_unconfirmed") or [],
                    "contradicting": (rv.get("contradicting") or []) + (rv.get("contradicting_rules") or [])})
    return {"called": True, "service": "BASE-11 service_b11.review → BASE-10B", "packs": list(labels),
            "request_counts": {"observations": len(req["observations"]), "labs": len(req["labs"]), "known": len(req["known_conditions"])},
            "reviews": rev, "note": "기존 bridge 는 관찰 시각을 고정 합성 시각으로 보냄 — 시간 조건 평가는 이 경로로 검증 안 됨"}
