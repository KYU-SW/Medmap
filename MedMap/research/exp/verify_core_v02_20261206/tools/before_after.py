"""수정 전(v0.1 verify_core_20261206) ↔ 수정 후(v0.2) 같은 반례 입력 비교 → outputs/before_after.json · docs/BEFORE_AFTER.md (기준 평가 끔 — v0.1 기준 경로는 결함 경로라 별도 B1 에서 요청만 비교)."""
import json, sys, traceback
from pathlib import Path
A = Path(__file__).resolve().parents[1]; EXP = A.parent
T0, T1, T2, J, LATER = "2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T09:30:00+00:00", "2026-01-01T10:00:00+00:00", "2026-01-01T11:00:00+00:00"
PE = {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J}
T2D = {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J}


def load(folder):
    for m in [k for k in list(sys.modules) if k == "vcore" or k.startswith("vcore.")]:
        del sys.modules[m]
    sys.path.insert(0, str(EXP / folder))
    import vcore.core as C
    sys.path.pop(0)
    return C


def so(cid, pol, t, av=None, subject="PATIENT"):
    return {"cid": cid, "obs_type": "symptom_finding", "polarity": pol, "observed_at": t, "available_at": av, "subject": subject}


def lb(name, v, unit, t=T0, av=T1, **kw):
    return {"obs_type": "lab", "name": name, "value": v, "unit": unit, "observed_at": t, "available_at": av, **kw}


lg_a1c = None
CASES = [
    ("1-1a 환자 양성 09:00 + 가족 양성 09:30", {"judgment": dict(PE), "observations": [so("CUI_REDACTED", "PRESENT", T1, T1), so("CUI_REDACTED", "PRESENT", T2, T2, "FAMILY")]},
     lambda L: [(e["name"], e.get("representative_oid"), e["category"]) for e in sum(L["C_independent_evidence"].values(), []) if e["name"] == "Syncope"]),
    ("1-1b 환자 양성 + 가족 음성(같은 시각)", {"judgment": dict(PE), "observations": [so("CUI_REDACTED", "PRESENT", T1, T1), so("CUI_REDACTED", "ABSENT", T1, T1, "FAMILY")]},
     lambda L: {"flags": L["status_flags"], "conflict": [e["name"] for e in sum(L["C_independent_evidence"].values(), []) if e.get("record_conflict")]}),
    ("1-2a 확인 시각 없는 관측(판단 시점 있음)", {"judgment": dict(PE), "observations": [so("CUI_REDACTED", "PRESENT", T1, None)]},
     lambda L: {"flags": L["status_flags"], "direct": L["counts"].get("independent_direct")}),
    ("1-2b 시간대 혼합(판단 +09:00 · 관측 naive)", {"judgment": dict(PE, at="2026-01-01T10:00:00+09:00"), "observations": [so("CUI_REDACTED", "PRESENT", "2026-01-01T09:00:00", "2026-01-01T09:30:00")]},
     lambda L: {"flags": L["status_flags"]}),
    ("1-3 같은 검체 100 vs 120 · 인용 120", {"judgment": dict(T2D, reasons=[{"text": "glucose", "value": 120, "unit": "mg/dL", "lab_group": "LGX"}]),
                                         "observations": [lb("glucose", 100, "mg/dL", lab_group="LGX", specimen_id="S1"), lb("glucose", 120, "mg/dL", lab_group="LGX", specimen_id="S1")]},
     lambda L: [(f["status"], f["why"][:60]) for f in L["B_cited_reason_check"]]),
    ("1-4a 단위 없는 기록 · 같은 수치", {"judgment": dict(T2D, reasons=[{"text": "a1c", "value": 7.0, "unit": "%", "lab_group": "LGA"}]), "observations": [lb("hba1c", 7.0, None, lab_group="LGA")]},
     lambda L: [(f["status"], f["why"][:60]) for f in L["B_cited_reason_check"]]),
    ("1-4b 음성 ↔ 정상", {"judgment": dict(PE, reasons=[{"text": "troponin negative", "lab_group": "LGT"}]),
                       "observations": [{"obs_type": "lab", "name": "troponin", "lab_group": "LGT", "result_state": "NORMAL", "test_status": "RESULTED", "observed_at": T0, "available_at": T1}]},
     lambda L: [(f["status"], f["why"][:60]) for f in L["B_cited_reason_check"]]),
    ("1-4c 불확실 개념 연결(HPO↔UMLS 호흡곤란)", {"judgment": dict(PE, reasons=[{"text": "dyspnea", "cid": "HP:0002094"}]), "observations": [so("CUI_REDACTED", "PRESENT", T1, T1)]},
     lambda L: [(f["status"], f["why"][:60]) for f in L["B_cited_reason_check"]]),
    ("1-5 같은 근거·배제 단계", {"judgment": dict(PE, stage="RULED_OUT"), "records": [{"record_id": "N1", "text": "Tachypnea noted.", "observed_at": T1, "available_at": T1}]},
     lambda L: {"flags": L["status_flags"], "stage_review": [i["type"] for i in (L.get("judgment_stage_review") or {}).get("items", [])] or "출력 없음"}),
    ("1-6a 'Family history of DVT in her father'", {"judgment": dict(PE), "records": [{"record_id": "N1", "text": "Family history of deep vein thrombosis in her father.", "observed_at": T1, "available_at": T1}]},
     lambda L: [(o["name"], o["subject"]) for o in L["E_trace"]["observations"]]),
    ("1-6b 'CT pending'", {"judgment": dict(PE), "records": [{"record_id": "N1", "text": "Tachypnea noted. CT pending.", "observed_at": T1, "available_at": T1}]},
     lambda L: [p.get("name") for p in L["D_information_gaps"]["pending_tests"]]),
]


def main():
    rows = []
    for ver, folder in (("v0.1", "verify_core_20261206"), ("v0.2", "verify_core_v02_20261206")):
        C = load(folder)
        for title, case, f in CASES:
            try:
                L = C.verify(dict(case, case_id=title), use_criteria=False)
                rows.append({"case": title, "version": ver, "result": f(L)})
            except Exception as e:  # noqa: BLE001
                rows.append({"case": title, "version": ver, "result": f"오류 {type(e).__name__}: {str(e)[:120]}"})
    # 2절: 기준 연결부 입력 비교(v0.1 = criteria_b09_bridge.build_request, v0.2 = b10_adapter.build_request)
    case = {"judgment": dict(PE), "records": [{"record_id": "N1", "text": "Possible pulmonary embolism. History of deep vein thrombosis in her father. Tachypnea.", "observed_at": T1, "available_at": T1}]}
    C1 = load("verify_core_20261206")
    import vcore.judgment as J1, vcore.record as R1
    sys.path[:0] = [str(EXP / "b19fp_engine_20261206"), str(EXP / "b19fp_engine_20261206" / "extract")]
    import criteria_b09_bridge as CB
    j1 = J1.build(case["judgment"]); o1 = R1.build(case)
    st = {"present_all": {}, "absent": {}, "history": set(), "labs": {}}
    for o in o1:
        if o.get("excluded") or o.get("subject") != "PATIENT":
            continue
        if o.get("temporality") == "PAST" and o.get("polarity") == "PRESENT":
            st["history"].add(o["cid"])
        elif o.get("polarity") == "PRESENT":
            st["present_all"][o["cid"]] = o["oid"]
    req1 = CB.build_request(st, CB.pack_of(j1["disease_cid"]))
    C2 = load("verify_core_v02_20261206")
    import vcore.b10_adapter as B2, vcore.judgment as J2, vcore.record as R2
    j2 = J2.build(case["judgment"]); o2 = R2.build(case)
    req2, info2 = B2.build_request(j2, o2)
    rows.append({"case": "2 기준 연결부 입력(가설 언급·가족력 포함 문장)", "version": "v0.1", "result": {"observations": req1["observations"], "as_of": req1["as_of"]}})
    rows.append({"case": "2 기준 연결부 입력(가설 언급·가족력 포함 문장)", "version": "v0.2", "result": {"observations": req2["observations"], "as_of": req2["as_of"], "withheld": info2["withheld"]}})
    (A / "outputs" / "before_after.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str))
    md = ["# 수정 전후 반례 비교(같은 입력, v0.1 ↔ v0.2) — tools/before_after.py 생성", "", "| 반례 | v0.1 | v0.2 |", "|---|---|---|"]
    by = {}
    for r in rows:
        by.setdefault(r["case"], {})[r["version"]] = json.dumps(r["result"], ensure_ascii=False, default=str)[:300].replace("|", "/")
    md += [f"| {k} | {v.get('v0.1')} | {v.get('v0.2')} |" for k, v in by.items()]
    (A / "docs" / "BEFORE_AFTER.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
