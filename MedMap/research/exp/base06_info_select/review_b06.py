"""BASE-06 진단 검토(= BASE-05 dx_review_b05.review 그대로 + 잔여 결함 수정 세 가지 + 가설 누출 검사·잠재 충족 규칙).
  R4 미설명 소견(E)의 '다른 질환 등록 관계'를 감별 후보로 연결(최대 3개 유지, 지식 범위 표시)
  R5 안전성 결론 맥락 확인: 복용 기록 없이 메트포르민 '계속 금지'·'시작 금지'를 표시하지 않음 → '맥락 확인 필요'(약물 기록 확인 항목)로 바꿈
  R1~R3 은 지식 묶음 K_B06(hyp_guard_b06)이 막고, 여기서는 hypothesis_leaks(경로 추적 검증기)로 확인만 한다.
실제 충족(FIRED) 규칙과 잠재 충족 가능 규칙(전제가 미확인이라 아직 발화 안 함)을 구분해 둔다."""
from __future__ import annotations

from functools import lru_cache

import yaml

import b06paths  # noqa: F401
import dx_review_b05 as DR
import engine_b06 as E6
import hyp_guard_b06 as HG6

KNOW = b06paths.HERE / "knowledge" / "info_items_b06.yaml"


@lru_cache(maxsize=1)
def items_kb() -> dict:
    return yaml.safe_load(KNOW.read_text(encoding="utf-8"))


def _fact(r, lit):
    return r["_record"].fact(lit).value


def _gate_safety(r, safety: dict) -> dict:
    ctx = items_kb()["safety_context"]
    shown, held = [], []
    for it in safety["items"]:
        rid = it["rule"]
        if it["action"].endswith(HG6.HYP):
            it = dict(it, note="의사 가설로 선택된 검토 권고(근거 아님)")
        c = ctx.get(rid)
        if c and not any(_fact(r, x) == "TRUE" for x in c["requires_true_any"]):
            held.append({**it, "status": "CONTEXT_UNCONFIRMED", "why": f"{c['label']} — 맥락({' 또는 '.join(c['requires_true_any'])}) 기록 없음 → 결론 대신 확인 항목",
                         "missing_item": c["missing_item"]})
            continue
        shown.append(it)
    return {**safety, "items": shown, "held_for_context": held}


def _potential_rules(cx, r, concept):
    mod = DR.DISEASE.get(concept, {}).get("module")
    out = []
    for k, ev in sorted((r["_result"].rule_evals or {}).items()):
        if k[0] != mod or ev.firing == "FIRED" or not ev.missing or ev.unmet:
            continue
        rr = r["_rules"].get(k)
        if rr is None or rr.conclusion.endswith(HG6.HYP) or rr.conclusion.startswith("blocked:"):
            continue
        out.append({"rule": f"{k[0]}:{k[1]}", "conclusion": rr.conclusion, "missing": [m for m in ev.missing if not m.endswith(HG6.HYP)]})
    return out


def _augment_differential(b):
    """R4: E 소견의 다른 질환 등록 관계 → 감별 후보(이미 후보·활성 가설이면 추가 안 함)."""
    d = b["differential"]
    have = {x["candidate"] for x in d["candidates"]} | {x["candidate"] for x in d["coexistence_reviews"]} | {b["concept"]}
    add = {}
    for f in b["unexplained"]:
        for rel in f["relations"]:
            if rel["cat"] != "E":
                continue
            for dis in rel.get("other_registered", []):
                if dis and dis not in have:
                    add.setdefault(dis, {"candidate": dis, "status": "CANDIDATE", "why": "현재 진단만으로 설명되지 않는 소견에 이 질환의 등록 관계(설명·단서 규칙)가 있음",
                                         "supporting_findings": [], "rules": [], "distinguishing": "등록 규칙 기준 — 질환 확률·존재 판정 아님",
                                         "unknown_information": ["이 질환의 진단 기준 검토 표 미구현(BASE-05 검토 표는 AKI·CKD 만)"],
                                         "coexistence_possible": "UNKNOWN(공존 관계 지식 미등록)", "evaluable_scope": "MODULE_RULES_ONLY",
                                         "source": "기존 모듈 규칙(rule 참조)", "origin": "UNEXPLAINED_FINDING"})
                    add[dis]["supporting_findings"].append(f["event_id"])
                    add[dis]["rules"] += [x for x in str(rel.get("rule", "")).split(",") if x]
    allc = d["candidates"] + list(add.values())
    d = dict(d, candidates=allc[:3], limit=(f"후보 {len(allc)}개 중 3개만 표시" if len(allc) > 3 else d.get("limit")),
             from_unexplained=sorted(add))
    return d


def review(cx, r, wds, T) -> dict:
    v = DR.review(cx, r, wds, T)
    v["hypothesis_leaks"] = E6.hypothesis_leaks(cx, r)
    v["safety"] = _gate_safety(r, v["safety"])
    v["hypothesis_selected_reviews"] = sorted(a for a in r["final_actions"] if a.endswith(HG6.HYP))
    for b in v["reviews"]:
        # 결과 대기 검사는 '해석 불가(G)'가 아니라 아직 확인되지 않은 정보 — 소견 목록에서 분리(BASE-05 는 G 로 분류)
        pend = [x for x in b["findings"] if x.get("contract_status") == "PENDING" or str(x.get("relations", [{}])[0].get("why", "")).startswith("계약 상태 PENDING")]
        b["pending_information"] = [{"event_id": x["event_id"], "concept": x["concept"], "observed_at": x["observed_at"]} for x in pend]
        b["findings"] = [x for x in b["findings"] if x not in pend]
        for c in b["findings_by_category"]:
            b["findings_by_category"][c] = [e for e in b["findings_by_category"][c] if e not in {x["event_id"] for x in pend}]
        b["not_evaluable"] = [x for x in b["not_evaluable"] if x not in pend]
        b["differential"] = _augment_differential(b)
        b["potential_rules"] = _potential_rules(cx, r, b["concept"])
        b["fired_support_rules"] = [s["fired_rules"] for s in b.get("supporting", [])]
    return v
