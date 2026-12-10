"""BASE-10A 지원 수준 산정(실행 결과 기준 — docs/PREREG_B10A.md §1). 12질환 × 대표 사례 7종을 실제 서비스로 실행해 기대값(expected_b10a.yaml)과 대조하고
기능 F1~F10 을 출력에서 확인한다. 결과: outputs/capability_b10a.json(서비스 support_table 이 읽음). L4 는 독립 평가 결과가 있어야 함(여기서는 판정하지 않음)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import b09paths  # noqa: E402,F401
import cases_b09 as CB  # noqa: E402
import scenarios_b10a as SC  # noqa: E402
import service_b09 as S9  # noqa: E402

EXP = yaml.safe_load((HERE / "tests" / "expected_b10a.yaml").read_text(encoding="utf-8"))
for _dz, _x in EXP.pop("EXTRA_DIFF").items():
    EXP[_dz].update(_x)
CONCEPT = {"COPD": "MM:COPD", "COPD_EXAC": "MM:COPD_EXACERBATION", "PE": "MM:PE", "T2D": "MM:T2D", "HF": "MM:HEART_FAILURE", "PNA": "MM:PNEUMONIA",
           "ID": "MM:IRON_DEFICIENCY", "IDA": "MM:IRON_DEFICIENCY_ANEMIA", "MI": "MM:MYOCARDIAL_INFARCTION", "LCA": "MM:LUNG_CANCER", "AKI": "MM:AKI", "CKD": "MM:CKD"}
SAFETY_CASE = {   # 안전성 규칙 적용 질환의 안전성 사례(지침 손 계산: PE — ESC III A, AKI — 조영 예정 + 크레아티닌 없음 → 신장 안전성 확인 항목)
    "PE": CB.req("폐색전증", obs=[CB.o("OBS:PE_CLINICAL_PROBABILITY", "HIGH"), CB.o("OBS:DDIMER_INTERPRETATION", "NEGATIVE")]),
    "AKI": CB.req("급성 신손상", flags=[{"flag": "IODINATED_CONTRAST_PLANNED", "at": "2150-03-10T09:00:00+00:00"}]),
    "CKD": {**CB.req("만성 신장병", labs=[CB.lab("SCR", 2.6, "mg/dL", "2149-11-10T08:00:00+00:00", "2149-11-10T12:00:00+00:00"),
                                     CB.lab("SCR", 2.6, "mg/dL", "2150-01-09T08:00:00+00:00", "2150-01-09T12:00:00+00:00"), CB.lab("SCR", 2.6, "mg/dL")],
                    flags=[{"flag": "ON_METFORMIN", "at": "2150-03-10T07:00:00+00:00"}]), "demographics": {"age": 70, "sex": "M"}},
}


def block(out, concept):
    return next((b for b in out.get("reviews", []) if b["concept"] == concept), None)


def starts(s, exp):
    exp = exp if isinstance(exp, list) else [exp]
    return any(str(s).startswith(e) for e in exp)


def run_dz(dz):
    con = CONCEPT[dz]
    res, outs = {}, {}
    for typ, e in EXP[dz].items():
        if "na" in e:
            res[typ] = {"status": "NA", "reason": e["na"]}
            continue
        o = S9.review(copy.deepcopy(SC.S[(dz, typ)]))
        outs[typ] = o
        b = block(o, con)
        chk = {}
        if typ == "REEVAL":
            ch = [c for c in (o.get("changes_from_previous") or {}).get("changes", []) if c["item"] == b["label"]] if b else []
            before = (ch[0]["before"] or {}).get("existence") if ch else None
            after = (ch[0]["after"] or {}).get("existence") if ch else None
            chk["change"] = bool(ch) and starts(before, e["change"][0]) and starts(after, e["change"][1])
            got = f"{before} → {after}"
        else:
            got = b["existence"]["status"] if b else None
            chk["existence"] = bool(b) and starts(got, e["existence"])
            for cat, key in (("A", "supporting"), ("B", "compatible"), ("C", "weakening"), ("D", "contradicting"), ("E", "unexplained")):
                if e.get(f"cat_{cat}"):
                    chk[f"cat_{cat}"] = bool(b and b[key])
            if e.get("diff_has"):
                cands = {x["candidate"] for x in (b["differential"] or {}).get("candidates", [])} | {x["candidate"] for x in (b["differential"] or {}).get("coexistence_reviews", [])}
                chk["diff_has"] = set(e["diff_has"]) <= cands
            if e.get("tier1_has"):
                t1 = " | ".join(x["item"] for k in ("criteria", "severity", "interpretation", "differential") for x in (b["info_needs"] or {}).get(k, []) if x.get("tier") == 1)
                chk["tier1_has"] = all(s in t1 for s in e["tier1_has"])
            if e.get("next_has"):
                ni = o.get("next_information") or {}
                items = {x.get("item") for x in ni.get("top") or [] if isinstance(x, dict)} | {str(x) for x in json.dumps(ni.get("top_groups"), default=str).replace('"', ' ').split()}
                chk["next_has"] = any(s in items for s in e["next_has"])
        res[typ] = {"status": "PASS" if all(chk.values()) else "FAIL", "got": got, "checks": chk}
    return res, outs


def functions(dz, res, outs):
    con = CONCEPT[dz]
    bs = {t: block(o, con) for t, o in outs.items()}
    met = bs.get("MET")
    pack = met.get("pack") if met else None
    f = {}
    f["F1_interpretation"] = bool(met and (outs["MET"].get("finding_literals") or outs["MET"].get("evidence_index")))
    f["F2_criteria"] = all(v["status"] in ("PASS", "NA") for t, v in res.items() if t != "REEVAL")
    wk = any(bs.get(t) and (bs[t]["weakening"] or bs[t]["contradicting"]) for t in ("NOT_MET", "WRONG", "INFO", "INSUF", "CONFLICT"))
    if met and met["supporting"] and not wk and res.get("NOT_MET", {}).get("status") == "NA":
        f["F3_support_weaken_contradict"] = "NA"
        f["F3_reason"] = "지지 근거 확인. 약화·모순: " + res["NOT_MET"]["reason"]
    else:
        f["F3_support_weaken_contradict"] = bool(met and met["supporting"]) and wk
    f["F4_finding_relations"] = res.get("EXTRA", {}).get("status") == "PASS" and any(b and (b.get("compatible") or b.get("unexplained")) for b in bs.values())
    ins = bs.get("INSUF")
    f["F5_knowledge_vs_info_gap"] = bool(ins and "gaps" in ins and ("knowledge_gap" in ins["gaps"]) and ins["gaps"]["information_gap"] is not None)
    # 질환 자체의 등록 감별(미설명 소견에서 파생된 후보 제외)이 출력돼야 인정
    f["F6_differential"] = any(b and any(x.get("origin") != "UNEXPLAINED_FINDING" for x in (b["differential"] or {}).get("candidates", []) + (b["differential"] or {}).get("coexistence_reviews", []))
                               for b in bs.values())
    f["F7_info_selection"] = res.get("INFO", {}).get("status") == "PASS"
    scope = (met or {}).get("safety_scope") or {}
    if scope.get("status") == "NA" and scope.get("reason_ko"):
        f["F8_safety"] = "NA"
        f["F8_safety_reason"] = scope["reason_ko"]
    else:
        o = S9.review(copy.deepcopy(SAFETY_CASE[dz])) if dz in SAFETY_CASE else None
        b = block(o, con) if o else None
        f["F8_safety"] = bool(o and ((b and b.get("pack_safety")) or (o["safety_review"].get("items")) or (o["next_information"] or {}).get("safety")
                                     or o["safety_review"].get("pack_items")))
    f["F9_reassessment"] = res.get("REEVAL", {}).get("status") == "PASS"
    f["F10_traceability"] = bool(met and met.get("rule_sources") and all(x.get("source_input") for x in met["supporting"]))
    ok = [v for k, v in f.items() if k.startswith("F") and not k.endswith("_reason")]
    f["F6_note"] = "DIFF 경계 사례 또는 다른 사례에서 감별·공존 후보 출력" + (f" · 지식 부족 표시: {(met or {}).get('differential_gap')}" if (met or {}).get("differential_gap") else "")
    l3 = all(v is True or v == "NA" for v in ok)
    level = "L3" if l3 else ("L2" if f["F2_criteria"] and f["F10_traceability"] else "L1")
    return f, level, pack


def main():
    out = {"prereg": "docs/PREREG_B10A.md §1", "diseases": {}}
    for dz in CONCEPT:
        res, outs = run_dz(dz)
        f, level, pack = functions(dz, res, outs)
        failed = [k for k, v in f.items() if v is False]
        out["diseases"][CONCEPT[dz]] = {"key": dz, "level": level, "level_basis": "실행 결과(tools/capability_b10a.py)", "functions": f, "failed_functions": failed,
                                       "scenarios": res, "declared_target_level": (pack or {}).get("target_level_declared")}
        print(dz, level, "failed:", failed, {t: v["status"] for t, v in res.items()})
    out["summary"] = {k: v["level"] for k, v in out["diseases"].items()}
    out["n_scenarios"] = sum(len(v["scenarios"]) for v in out["diseases"].values())
    out["n_scenario_pass"] = sum(1 for v in out["diseases"].values() for s in v["scenarios"].values() if s["status"] == "PASS")
    out["n_scenario_na"] = sum(1 for v in out["diseases"].values() for s in v["scenarios"].values() if s["status"] == "NA")
    (HERE / "outputs" / "capability_b10a.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(out["summary"], out["n_scenario_pass"], "/", out["n_scenarios"], "NA", out["n_scenario_na"])


if __name__ == "__main__":
    main()
