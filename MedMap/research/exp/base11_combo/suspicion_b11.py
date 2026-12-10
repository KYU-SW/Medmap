"""BASE-11 공통 판단 결함 수정판 의심 질환 검토(호환 계층). 원본 suspicion_b10b.py·지식은 그대로 보존 — 이 파일은 같은 규칙 의미 + 아래 두 수정만 다르다.

수정 A(반박 근거 반영): 반박 규칙(against)에 강도 strength. STRONG(지침의 진단 기각 권고 조합) 이 관측되면 지지 규칙이 충족돼도 상태 = WEAK(refuted=True).
        WEAK 강도는 상태를 바꾸지 않고 표시만(BASE-10B 와 같음). '-literal' 항목 = 그 literal 이 ABSENT 로 관측돼야 충족.
수정 B(정보 계기와 지지 근거 분리): info_triggers — 조건이 관측되고 지정 literal 이 미확인이면 상태를 INFO_NEEDED 로(지지 근거로 세지 않음).
        예: 빈혈 → 철 상태 확인 필요(철결핍 지지 근거 아님).
추가: override = {literal: 상태} — 가정 입력 판단 변화 분석(복합질환 정보 선택)에서 엔진 재실행 없이 literal 상태만 바꿔 다시 평가한다(실제 환자 자료 아님)."""
from __future__ import annotations

from functools import lru_cache

import yaml

import b11paths
import suspicion_b10b as Q10   # 원본(보존) — 파생 literal·출처 대조·상수 재사용

KNOW = b11paths.KNOW / "suspicion_b11.yaml"
STATES, STATE_KO, KIND_KO = Q10.STATES, Q10.STATE_KO, Q10.KIND_KO


def _items(rule):
    return [x if isinstance(x, list) else [x] for x in rule["all_of"]]


@lru_cache(maxsize=1)
def knowledge() -> dict:
    k = yaml.safe_load(KNOW.read_text(encoding="utf-8"))
    validate(k)
    return k


def validate(k) -> dict:
    """BASE-10B 등록 검사 + 반박 강도·정보 계기 검사."""
    base = {"diseases": {dz: {kk: vv for kk, vv in d.items() if kk != "info_triggers"} for dz, d in k["diseases"].items()}}
    for d in base["diseases"].values():                     # '-literal' 은 원본 검사기가 모르는 표기 → 부호 뗀 사본으로 검사
        d["against"] = [dict(a, all_of=[[x.lstrip("-") for x in g] if isinstance(g, list) else g.lstrip("-") for g in a["all_of"]]) for a in d.get("against") or []]
    rep = Q10.validate(base)
    err = []
    for dz, d in k["diseases"].items():
        for a in d.get("against") or []:
            if a.get("strength") not in ("STRONG", "WEAK"):
                err.append(f"{dz}.{a['id']}: strength 누락")
        for t in d.get("info_triggers") or []:
            q = Q10.R.verify_quote(t["source"])
            rep["quotes"][f"{dz}.info_triggers.{t['id']}"] = q
            if q in ("NOT_FOUND", "UNKNOWN_SOURCE"):
                err.append(f"{dz}.{t['id']}: 출처 {q}")
            for lit in t["all_of"]:
                if lit.startswith(("hyp:", "state:")):
                    err.append(f"{dz}.{t['id']}: 가설 literal 금지")
    if err:
        raise Q10.SuspicionKnowledgeError("; ".join(err))
    return rep


def evaluate(r, case, T, existence: dict, *, aki_state=None, deps=None, lab_codes=None, override=None) -> dict:
    import engine_b03 as E3
    import review_b09 as RV
    k = knowledge()
    lab_codes = lab_codes or {}
    override = override or {}
    dv = Q10.derived(case, T, aki_state, lab_codes.get("SCR"))
    pending = {it.get("code") for it in case["items"] if it.get("kind") == "LAB" and (it.get("state") == "PENDING" or it.get("value") is None)}

    def st(dz, lit):
        if lit in override:
            return override[lit]
        if lit.startswith("DERIVED:"):
            return dv["status"].get(lit, "UNKNOWN")
        if lit == "PACK_REFUTED":
            e = str(existence.get(dz) or "")
            return "PRESENT" if e.startswith(("GUIDELINE_REJECTION", "CONFLICTING_EVIDENCE")) else "UNKNOWN"
        s = RV.lit_status(r, lit)
        return s if s in ("PRESENT", "ABSENT") else "UNKNOWN"

    def st_signed(dz, lit):                                   # '-x' = x 가 ABSENT 로 관측되면 PRESENT
        if lit.startswith("-"):
            s = st(dz, lit[1:])
            return "PRESENT" if s == "ABSENT" else ("ABSENT" if s == "PRESENT" else "UNKNOWN")
        return st(dz, lit)

    def evid(lit):
        if lit.startswith("DERIVED:"):
            return dv["evidence"].get(lit)
        out = {"why": RV._why(r, lit.lstrip("-"))}
        if deps is not None:
            try:
                out["source_events"] = sorted(deps.summary_for(lit.lstrip("-"))["original_events"])
            except Exception:  # noqa: BLE001 — 파생 literal 등 추적 없는 경우 이유만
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
            rs = ("SATISFIED" if all(x == "PRESENT" for x in gst) else "NOT_SATISFIED" if "ABSENT" in gst else "PARTIAL" if "PRESENT" in gst else "UNKNOWN")
            rules.append({"id": rl["id"], "label": rl["label_ko"], "status": rs, "groups": groups, "evidence_grade": rl["evidence_grade"], "source": rl["source"],
                          "evidence": {l: evid(l) for g in groups for l, v in g["literals"].items() if v == "PRESENT"}})
        against = []
        for rl in d.get("against") or []:
            ss = {l: st_signed(dz, l) for g in _items(rl) for l in g}
            relevant_known |= any(v in ("PRESENT", "ABSENT") for v in ss.values())
            if all(v == "PRESENT" for v in ss.values()):
                against.append({"id": rl["id"], "label": rl["label_ko"], "strength": rl["strength"], "source": rl["source"], "evidence": {l: evid(l) for l in ss}})
        triggers = []
        for tr in d.get("info_triggers") or []:
            ss = {l: st(dz, l) for l in tr["all_of"]}
            unk = [l for l in tr.get("requires_unknown") or [] if st(dz, l) == "UNKNOWN"]
            relevant_known |= any(v in ("PRESENT", "ABSENT") for v in ss.values())
            if all(v == "PRESENT" for v in ss.values()) and len(unk) == len(tr.get("requires_unknown") or []):
                triggers.append({"id": tr["id"], "label": tr["label_ko"], "missing": unk, "source": tr["source"]})
        rs = [x["status"] for x in rules]
        strong = [a for a in against if a["strength"] == "STRONG"]
        if "SATISFIED" in rs and not strong:
            state = "SUPPORTED"
        elif strong:
            state = "WEAK"                                                     # 수정 A: 강한 반박 근거 = 지지 규칙이 있어도 근거 약함
        elif "PARTIAL" in rs or triggers:
            state = "INFO_NEEDED"                                              # 수정 B: 정보 계기는 지지 근거가 아니라 정보 부족
        elif relevant_known or against:
            state = "WEAK"
        else:
            state = "NOT_ASSESSABLE"
        missing = sorted({l for x in rules if x["status"] == "PARTIAL" for g in x["groups"] if g["status"] == "UNKNOWN" for l in g["any_of"]} |
                         {l for t in triggers for l in t["missing"]})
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
                   "rules": rules, "against": against, "refuted": bool(strong), "info_triggers": triggers, "missing_for_distinction": missing,
                   "missing_for_distinction_labels": [Q10.DERIVED_KO.get(l) or E3.CRIT_LABEL.get(l, l) for l in missing],
                   "actions": actions, "safety_actions": safety, "dropped_already_available": dropped,
                   "note": "의심 검토는 확정 진단이 아님 — 진단 기준 상태와 별도. 확률·가중치 없음. 의사 잠정 진단은 근거로 쓰지 않음"}
    return res


candidates = Q10.candidates
