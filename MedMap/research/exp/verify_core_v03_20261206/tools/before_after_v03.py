"""v0.2 ↔ v0.3 같은 반례 입력 비교 → outputs/before_after_v03.json · docs/BEFORE_AFTER_v03.md"""
import json, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]; EXP = A.parent
J, T0, T1, LATER = "2026-01-01T10:00:00+00:00", "2026-01-01T08:00:00+00:00", "2026-01-01T09:00:00+00:00", "2026-01-01T11:00:00+00:00"


def load(folder):
    for m in [k for k in list(sys.modules) if k == "vcore" or k.startswith("vcore.")]:
        del sys.modules[m]
    sys.path.insert(0, str(EXP / folder))
    import vcore.core as C, vcore.product_adapter as P
    sys.path.pop(0)
    return C, P


def lab(short, v, unit, t=T0, av=T1, **kw):
    return {"obs_type": "lab", "name": short, "b09_test": short, "value": v, "unit": unit, "observed_at": t, "available_at": av, **kw}


T2D = {"disease_text": "type 2 diabetes mellitus", "stage": "SUSPECTED", "at": J}
rows = []
for ver, folder in (("v0.2", "verify_core_v02_20261206"), ("v0.3", "verify_core_v03_20261206")):
    C, P = load(folder)
    L = C.verify({"case_id": "a", "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": None, "reasons": [{"text": "tachypnea"}]},
                  "records": [{"record_id": "d0", "text": "Tachypnea noted."}]}, use_criteria=False)
    rows.append(("1-1 판단 시각 없음 + 직접 관계 + 인용", ver, {"flags": L["status_flags"], "cited": [f["status"] for f in L["B_cited_reason_check"]]}))
    body = {"patient_id": "B", "as_of": J, "labs": [{"test": "HBA1C", "value": 7.0, "unit": "%", "collected_at": "2026-01-01T09:00:00+00:00"}], "observations": [],
            "working_diagnoses": [{"id": "w", "label": "제2형 당뇨병", "entered_at": J}]}
    L = P.review_product_body(body)
    rows.append(("1-2 제품 검사: 09:00 채취·확인 시각 없음·10:00 판단", ver, {"labs_sent_to_BASE10B": len((L.get("criteria_run") or {}).get("request", {}).get("labs", []))}))
    L = C.verify({"case_id": "c", "judgment": T2D, "observations": [lab("HBA1C", 7.0, "%", specimen_id="S1"), lab("HBA1C", 7.2, "%", specimen_id="S2")]})
    rows.append(("1-3 같은 시각 다른 검체 HbA1c 2개(다른 시점 반복 아님)", ver, {"criteria_state": (L.get("criteria") or [{}])[0].get("state")}))
    L = C.verify({"case_id": "c2", "judgment": T2D, "observations": [lab("HBA1C", 7.0, "%", specimen_id="S1"), lab("HBA1C", 7.0, "%", specimen_id="S2")]})
    rows.append(("1-3b 같은 시각 다른 검체 HbA1c 7.0·7.0(값 같음 — 상충 아님, 다른 시점 아님)", ver, {"criteria_state": (L.get("criteria") or [{}])[0].get("state")}))
    body2 = dict(body, labs=[], working_diagnoses=[{"id": "w1", "label": "제2형 당뇨병", "entered_at": J}, {"id": "w2", "label": "폐색전증", "entered_at": J}])
    r = P.review_product_body(body2)
    rows.append(("2-4 가설 2개·대상 미지정", ver, {"status": r.get("status"), "reviewed": (r.get("A_judgment") or {}).get("disease_text")}))
by = {}
for k, v, x in rows:
    by.setdefault(k, {})[v] = json.dumps(x, ensure_ascii=False)
md = ["# v0.2 ↔ v0.3 수정 전후(같은 입력)", "", "| 반례 | v0.2 | v0.3 |", "|---|---|---|"] + [f"| {k} | {v.get('v0.2')} | {v.get('v0.3')} |" for k, v in by.items()]
(A / "docs/BEFORE_AFTER_v03.md").write_text("\n".join(md) + "\n"); (A / "outputs/before_after_v03.json").write_text(json.dumps(by, ensure_ascii=False, indent=1))
print("\n".join(md))
