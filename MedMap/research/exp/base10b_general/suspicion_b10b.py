"""BASE-10B 의심 질환 검토(확정 진단 기준 평가와 분리된 보고 층). 새 추론 엔진 없음.

입력 = 기존 엔진 결과(r: engine_b09.run) 의 literal 상태(review_b09.lit_status) + 기존 신장 경로 출력(aki_state) + 원본 검사 항목(case items)에서 만든 파생 literal 4개.
지식 = knowledge/suspicion_b10b.yaml(질환별 의심 근거·반대 근거·추가 행동, 출처 인용 — registry_b09.verify_quote 로 원문 대조).

상태(B — 의심 질환 검토):
  SUPPORTED       추가 검토를 뒷받침하는 근거 있음(등록 규칙 하나 이상 충족)
  INFO_NEEDED     구별에 필요한 정보 부족(어떤 규칙의 항목 일부만 관측·나머지 미확인)
  WEAK            현재 확인된 근거가 약함(관련 정보는 관측됐으나 규칙 충족·부분 충족 없음, 또는 반대 근거만)
  NOT_ASSESSABLE  검토 필요성을 평가할 수 없음(관련 정보 없음)
진단 기준 상태(A — existence)와 독립: 의심 상태는 양성 확정 진단이 아니며 확률·가중치를 쓰지 않는다. 의사 잠정 진단(hyp:*)은 근거로 쓰지 않는다."""
from __future__ import annotations

from datetime import timedelta
from functools import lru_cache

import yaml

import b09paths  # noqa: F401
import registry_b09 as R

KNOW = b09paths.KNOW / "suspicion_b10b.yaml"
STATES = ("SUPPORTED", "INFO_NEEDED", "WEAK", "NOT_ASSESSABLE")
STATE_KO = {"SUPPORTED": "추가 검토를 뒷받침하는 근거 있음", "INFO_NEEDED": "구별에 필요한 정보 부족", "WEAK": "현재 확인된 근거가 약함",
            "NOT_ASSESSABLE": "검토 필요성을 평가할 수 없음"}
KINDS = ("RECORD_REVIEW", "ASK", "TEST", "AWAIT_RESULT", "REPEAT_TEST", "SAFETY_REVIEW")
KIND_KO = {"RECORD_REVIEW": "기존 의료기록 확인", "ASK": "추가 질문", "TEST": "필요한 검사 검토", "AWAIT_RESULT": "결과 대기", "REPEAT_TEST": "반복 검사",
           "SAFETY_REVIEW": "별도 안전성 검토"}
DERIVED = ("DERIVED:SCR_ABOVE_LAB_REF", "DERIVED:SCR_BASELINE_UNAVAILABLE", "DERIVED:AKI_CURRENT_OR_RECENT", "DERIVED:AKI_PAST_EPISODE_NOT_CURRENT")
DERIVED_KO = {"DERIVED:SCR_ABOVE_LAB_REF": "SCr 참고범위 초과", "DERIVED:SCR_BASELINE_UNAVAILABLE": "비교할 기저 SCr 없음",
              "DERIVED:AKI_CURRENT_OR_RECENT": "현재 또는 7일 안 AKI 사건", "DERIVED:AKI_PAST_EPISODE_NOT_CURRENT": "과거 AKI 사건(현재 아님)", "PACK_REFUTED": "지침 기각 조합"}
SCR_UNITS = ("mg/dl",)                 # 단위 확인: 원본 단위가 이 목록이 아니면(없음 포함) 파생 literal 에 쓰지 않는다(기본 단위 가정 금지)


class SuspicionKnowledgeError(ValueError):
    pass


def _items(rule):
    return [x if isinstance(x, list) else [x] for x in rule["all_of"]]


@lru_cache(maxsize=1)
def knowledge() -> dict:
    k = yaml.safe_load(KNOW.read_text(encoding="utf-8"))
    validate(k)
    return k


def validate(k) -> dict:
    """등록 검사: 상태·행동 종류, 의사 가설 literal 금지, 출처 인용 원문 대조(NOT_FOUND·UNKNOWN_SOURCE 는 거부)."""
    report = {"quotes": {}, "errors": []}
    for dz, d in k["diseases"].items():
        for sec in ("supporting", "against"):
            for rl in d.get(sec) or []:
                for grp in _items(rl):
                    for lit in grp:
                        if lit.startswith(("hyp:", "WD:", "state:")) or "HYPOTHESIS" in lit:
                            report["errors"].append(f"{dz}.{rl['id']}: 의사 가설·진단 상태 literal 금지 {lit}")
                        if lit.startswith("DERIVED:") and lit not in DERIVED:
                            report["errors"].append(f"{dz}.{rl['id']}: 미정의 파생 literal {lit}")
                if rl.get("evidence_grade") not in ("SOURCED", "OPERATIONAL"):
                    report["errors"].append(f"{dz}.{rl['id']}: evidence_grade 누락")
                q = R.verify_quote(rl["source"])
                report["quotes"][f"{dz}.{sec}.{rl['id']}"] = q
                if q in ("NOT_FOUND", "UNKNOWN_SOURCE"):
                    report["errors"].append(f"{dz}.{rl['id']}: 출처 인용 {q}")
                if rl.get("evidence_grade") == "SOURCED" and q == "NO_QUOTE":
                    report["errors"].append(f"{dz}.{rl['id']}: SOURCED 인데 인용 없음")
        for i, a in enumerate(d.get("actions") or []):
            if a["kind"] not in KINDS:
                report["errors"].append(f"{dz}.actions[{i}]: 종류 {a['kind']}")
            if not set(a.get("when") or []) <= set(STATES):
                report["errors"].append(f"{dz}.actions[{i}]: when {a.get('when')}")
            q = R.verify_quote(a["source"])
            report["quotes"][f"{dz}.actions[{i}]"] = q
            if q in ("NOT_FOUND", "UNKNOWN_SOURCE"):
                report["errors"].append(f"{dz}.actions[{i}]: 출처 인용 {q}")
    if report["errors"]:
        raise SuspicionKnowledgeError("; ".join(report["errors"]))
    return report


def _usable_scr(case, T, code):
    out = []
    for it in case["items"]:
        if it.get("kind") != "LAB" or it.get("code") != code or it.get("state") == "PENDING" or it.get("value") is None:
            continue
        a = it.get("available_at")
        if a is None or a > T or it["collected_at"] > T:
            continue
        if str(it.get("unit") or "").strip().lower() not in SCR_UNITS:
            continue
        out.append(it)
    return sorted(out, key=lambda x: x["collected_at"])


def derived(case, T, aki_state, scr_code) -> dict:
    """파생 literal(계산 규칙 고정 — PREREG_B10B §3). 값 없음 = UNKNOWN(음성 아님)."""
    out = {k: "UNKNOWN" for k in DERIVED}
    ev = {}
    scr = _usable_scr(case, T, scr_code)
    if scr:
        last = scr[-1]
        if last.get("ref") and last["ref"][1] is not None:
            out["DERIVED:SCR_ABOVE_LAB_REF"] = "PRESENT" if float(last["value"]) > float(last["ref"][1]) else "ABSENT"
            ev["DERIVED:SCR_ABOVE_LAB_REF"] = [{"rid": last.get("rid"), "value": last["value"], "unit": last.get("unit"), "ref": list(last["ref"]),
                                                "collected_at": last["collected_at"].isoformat()}]
        times = {x["collected_at"] for x in scr if x["collected_at"] >= T - timedelta(days=365)}
        out["DERIVED:SCR_BASELINE_UNAVAILABLE"] = "PRESENT" if len(times) <= 1 else "ABSENT"
        ev["DERIVED:SCR_BASELINE_UNAVAILABLE"] = [{"n_scr_results_365d": len(times)}]
    if aki_state is not None and scr:
        cur = aki_state.get("current_stage") is not None or bool(aki_state.get("history_7d"))
        out["DERIVED:AKI_CURRENT_OR_RECENT"] = "PRESENT" if cur else ("ABSENT" if len(scr) >= 2 else "UNKNOWN")
        past = (aki_state.get("n_episodes") or 0) >= 1 and not cur
        out["DERIVED:AKI_PAST_EPISODE_NOT_CURRENT"] = "PRESENT" if past else ("ABSENT" if len(scr) >= 2 else "UNKNOWN")
        ev["DERIVED:AKI_CURRENT_OR_RECENT"] = ev["DERIVED:AKI_PAST_EPISODE_NOT_CURRENT"] = [
            {k: aki_state.get(k) for k in ("current_stage", "history_7d", "n_episodes", "onset_time", "status", "peak_stage_observed")}]
    return {"status": out, "evidence": ev}


def evaluate(r, case, T, existence: dict, *, aki_state=None, deps=None, lab_codes=None) -> dict:
    """질환별 의심 검토(B)와 추가 행동(C). existence = {개념: 진단 기준 상태 문자열(A)}."""
    import engine_b03 as E3
    import review_b09 as RV
    k = knowledge()
    lab_codes = lab_codes or {}
    dv = derived(case, T, aki_state, lab_codes.get("SCR"))
    pending = {it.get("code") for it in case["items"] if it.get("kind") == "LAB" and (it.get("state") == "PENDING" or it.get("value") is None)}   # 결과 대기·결과 미확정(값 없음)

    def st(dz, lit):
        if lit.startswith("DERIVED:"):
            return dv["status"].get(lit, "UNKNOWN")
        if lit == "PACK_REFUTED":
            e = str(existence.get(dz) or "")
            return "PRESENT" if e.startswith(("GUIDELINE_REJECTION", "CONFLICTING_EVIDENCE")) else "UNKNOWN"
        s = RV.lit_status(r, lit)
        return s if s in ("PRESENT", "ABSENT") else "UNKNOWN"          # CONFLICT = 모름(음성 아님)

    def evid(dz, lit):
        if lit.startswith("DERIVED:"):
            return dv["evidence"].get(lit)
        out = {"why": RV._why(r, lit)}
        if deps is not None:
            try:
                out["source_events"] = sorted(deps.summary_for(lit)["original_events"])
            except Exception:  # noqa: BLE001 — 근거 사건 추적이 없는 literal(파생 계산) — 이유 문자열만
                pass
        return out

    res = {}
    for dz, d in k["diseases"].items():
        rules, relevant_known = [], False
        for rl in d.get("supporting") or []:
            groups = []
            for grp in _items(rl):
                ss = {l: st(dz, l) for l in grp}
                gs = "PRESENT" if "PRESENT" in ss.values() else ("ABSENT" if all(v == "ABSENT" for v in ss.values()) else "UNKNOWN")
                relevant_known |= any(v in ("PRESENT", "ABSENT") for v in ss.values())
                groups.append({"any_of": grp, "status": gs, "literals": ss})
            gst = [g["status"] for g in groups]
            rs = ("SATISFIED" if all(x == "PRESENT" for x in gst) else "NOT_SATISFIED" if "ABSENT" in gst
                  else "PARTIAL" if "PRESENT" in gst else "UNKNOWN")
            rules.append({"id": rl["id"], "label": rl["label_ko"], "status": rs, "groups": groups, "evidence_grade": rl["evidence_grade"], "source": rl["source"],
                          "evidence": {l: evid(dz, l) for g in groups for l, v in g["literals"].items() if v == "PRESENT"}})
        against = []
        for rl in d.get("against") or []:
            ss = {l: st(dz, l) for g in _items(rl) for l in g}
            relevant_known |= any(v in ("PRESENT", "ABSENT") for v in ss.values())
            if all(v == "PRESENT" for v in ss.values()):
                against.append({"id": rl["id"], "label": rl["label_ko"], "source": rl["source"], "evidence": {l: evid(dz, l) for l in ss}})
        rs = [x["status"] for x in rules]
        state = ("SUPPORTED" if "SATISFIED" in rs else "INFO_NEEDED" if "PARTIAL" in rs else "WEAK" if (relevant_known or against) else "NOT_ASSESSABLE")
        missing = sorted({l for x in rules if x["status"] == "PARTIAL" for g in x["groups"] if g["status"] == "UNKNOWN" for l in g["any_of"]})
        actions, safety, dropped = [], [], []
        for a in d.get("actions") or []:
            if state not in (a.get("when") or []):
                continue
            if a.get("requires_present") and not all(st(dz, l) == "PRESENT" for l in a["requires_present"]):
                continue
            if a.get("requires_unknown") and any(st(dz, l) != "UNKNOWN" for l in a["requires_unknown"]):
                continue
            if a.get("requires_not_present") and any(st(dz, l) == "PRESENT" for l in a["requires_not_present"]):
                dropped.append({"item": a["item_ko"], "reason": "이미 확보된 정보(다시 요청하지 않음)", "resolves": a["requires_not_present"]})
                continue
            res_l = a.get("resolves") or []
            if res_l and all(st(dz, l) in ("PRESENT", "ABSENT") for l in res_l):
                dropped.append({"item": a["item_ko"], "reason": "이미 확보된 정보(다시 요청하지 않음)", "resolves": res_l})
                continue
            row = {"kind": a["kind"], "kind_ko": KIND_KO[a["kind"]], "item": a["item_ko"], "resolves": res_l, "source": a["source"],
                   "purpose": "DISTINGUISH(의심 질환 구별)" if state == "INFO_NEEDED" else "CONFIRM_REVIEW(확정 검토 준비)"}
            (safety if a["kind"] == "SAFETY_REVIEW" else actions).append(row)
        codes = {lab_codes.get(t, t) for t in (k.get("pending_tests") or {}).get(dz, [])}
        if state in ("SUPPORTED", "INFO_NEEDED") and pending & codes:
            actions.insert(0, {"kind": "AWAIT_RESULT", "kind_ko": KIND_KO["AWAIT_RESULT"], "item": "대기 중 검사 결과 확인 후 재평가", "resolves": sorted(pending & codes),
                               "source": {"id": "B09-POLICY", "location": "결과 미확정 = 모름(BASE-10A)", "quote": ""}, "purpose": "AWAIT"})
        res[dz] = {"concept": dz, "label": d["label_ko"], "state": state, "state_ko": STATE_KO[state], "criteria_status": existence.get(dz),
                   "rules": rules, "against": against, "missing_for_distinction": missing,
                   "missing_for_distinction_labels": [DERIVED_KO.get(l) or E3.CRIT_LABEL.get(l, l) for l in missing], "actions": actions, "safety_actions": safety,
                   "dropped_already_available": dropped,
                   "note": "의심 검토는 확정 진단이 아님 — 진단 기준 상태(criteria_status)와 별도. 확률·가중치 없음. 의사 잠정 진단은 근거로 쓰지 않음"}
    return res


def candidates(susp: dict, existence: dict) -> list:
    """의심 후보 목록(근거 있는 경우만): 1순위 묶음 = 진단 기준 충족(A), 2순위 묶음 = 의심 근거 있음(B=SUPPORTED). 묶음 안 순서는 정하지 않는다(동률)."""
    out = []
    for dz, s in susp.items():
        e = str(existence.get(dz) or "")
        if e.startswith(("CRITERIA_MET", "CHRONICITY_CRITERIA_MET")):
            out.append({"concept": dz, "label": s["label"], "tier": 1, "basis": "CRITERIA_MET"})
        elif s["state"] == "SUPPORTED":
            out.append({"concept": dz, "label": s["label"], "tier": 2, "basis": "SUSPICION_SUPPORTED"})
    return sorted(out, key=lambda x: (x["tier"], x["concept"]))
