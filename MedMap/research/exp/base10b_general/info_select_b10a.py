"""BASE-10A 추가 정보 선택 공통화 — BASE-06 선택 원리(info_select_b06)를 질병 지식 묶음 질환에 그대로 적용. 새 알고리즘 아님.

BASE-06 과 같은 원칙: 정보 상태(이미 확보·판정 보류·미확인) → 제외(이미 확보한 정보 재요청 금지) → 조건부 판단 변화(가능한 결과 범주마다 같은 엔진을
가정 입력으로 다시 실행 — 확률 없음) → 명시 규칙 등급(S 안전성 · 1 진단 기준 판단 변화 · 2 중증도·세부 유형 변화 · 3 감별·원인 · 4 판단 변화 없음) → 순위.
'판단이 바뀔 수 있음' ≠ 기대 정보이득(결과 확률이 없어 계산하지 않음). 가정 입력은 실제 환자 정보로 쓰지 않는다(별도 실행, 결과에만 표시).
가정 입력 방식: 미확인 소견 literal 을 PRESENT / ABSENT 사건으로 직접 넣어 같은 엔진(engine_b09.run)·같은 판정 정리(review_b09.assess_pack)를 다시 돌린다."""
from __future__ import annotations

import b09paths  # noqa: F401

TIER_LABEL = {"S": "안전성(개수 제한 없음)", 1: "진단 기준 판단 변화 가능", 2: "중증도·세부 유형 변화 가능", 3: "감별·원인 확인", 4: "판단 변화 없음(목록에만)"}
ORDER = {"S": 0, 1: 1, 2: 2, 3: 3, 4: 4}


def _cat(s):
    for c in ("CONFLICTING", "CRITERIA_MET", "GUIDELINE_REJECTION", "CRITERIA_NOT_MET", "OBSERVED_CRITERIA_NOT_MET", "INSUFFICIENT_DATA"):
        if str(s).startswith(c):
            return c
    return str(s)


def _sev(a):
    return sorted(x["id"] for x in a.get("subtypes_or_severity") or [] if x["status"] == "PRESENT")


def select(p, a_now, lit_status, findings_audit, rerun, *, max_core=3):
    """p 묶음, a_now 현재 판정(assess_pack), lit_status(lit)→상태, findings_audit 해석 감사, rerun(extra=[(lit, status)])→assess_pack 결과."""
    now_cat, now_sev = _cat(a_now["assessment"]), _sev(a_now)
    rows, dropped = [], []
    for it in p.get("info_items") or []:
        res = [l for l in it.get("resolves") or []]
        if it.get("requires_true") and not all(lit_status(l) == "PRESENT" for l in it["requires_true"]):
            continue
        st = {l: lit_status(l) for l in res}
        unc = [l for l in it.get("requires_uncertain") or [] if (findings_audit.get(l) or [None])[0] == "UNCERTAIN"]
        if it.get("requires_uncertain") and not unc:
            continue
        unresolved = [l for l, v in st.items() if v not in ("PRESENT", "ABSENT")] or unc
        if res and not unresolved and not unc:
            dropped.append({"id": it["id"], "item": it["item_ko"], "reason": "이미 확보(관련 소견 결정됨) — 재요청하지 않음"})
            continue
        change, sev_change = {}, set()
        sim = [l for l in unresolved if not l.startswith("state:")]
        for l in sim:
            for outcome in ("PRESENT", "ABSENT"):
                a2 = rerun([(l, outcome)])
                change[f"{l}={outcome}"] = _cat(a2["assessment"])
                if _sev(a2) != now_sev:
                    sev_change.add(f"{l}={outcome}")
        exist_change = sorted({k for k, v in change.items() if v != now_cat})
        if it["purpose"] == "SAFETY":
            tier = "S"
        elif exist_change:
            tier = 1
        elif sev_change or it["purpose"] == "SEVERITY":
            tier = 2 if sev_change else 4
        elif it["purpose"] in ("DIFFERENTIAL", "CAUSE"):
            tier = 3
        else:
            tier = 4
        rows.append({"id": it["id"], "item": it["item_ko"], "purpose": it["purpose"], "tier": tier, "tier_label": TIER_LABEL[tier],
                     "info_state": {l: ("판정 보류: " + findings_audit[l][1] if (findings_audit.get(l) or [None])[0] == "UNCERTAIN" else "미확인") for l in unresolved},
                     "judgment_change": {"current": now_cat, "if_result": change, "existence_changes_on": exist_change, "severity_changes_on": sorted(sev_change),
                                         "not_simulated": [l for l in unresolved if l.startswith("state:")]},
                     "source": it["source"]})
    rows.sort(key=lambda x: (ORDER[x["tier"]], x["id"]))
    for i, x in enumerate(rows, 1):
        x["rank"] = i
    core = [x for x in rows if x["tier"] == "S"] + [x for x in rows if x["tier"] in (1, 2, 3)][:max_core]
    return {"ranked": rows, "core": [x["id"] for x in core], "dropped_already_available": dropped, "n_items": len(rows),
            "policy": "BASE-06 원리 공통화 — 결과 범주별 가정 입력 재실행으로 판단 변화만 평가(확률·비용·가중치 없음). 안전성 전부 + 핵심 최대 3개"}
