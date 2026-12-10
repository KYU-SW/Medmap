"""COVERAGE_MATRIX.csv + 보존·표준화·엔진 사용 집계(합성 입력만). 사용: python -I coverage.py
행 = 통합 근거 1건: 원천·원 항목·개념·매핑 상태·사용 가능성·정보 상태·왕복 무손실·엔진 실제 사용 여부.
'엔진 실제 사용' = 브리지 실행 결과에서 KG 관측으로 쓰였거나(consumed) 검사 사건 개념이 해석 기록에 들어간 경우만(주장 아님, 측정)."""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
import b02paths  # noqa: E402,F401
import adapter_lab as AL  # noqa: E402
import adapter_mimic as AM  # noqa: E402
import adapter_product as AP  # noqa: E402
import adapter_team as AT  # noqa: E402
import bridge as B  # noqa: E402
import hypothesis as H  # noqa: E402
import ucontract as U  # noqa: E402

F, OUT = HERE / "fixtures", HERE / "outputs"
UTC = timezone.utc
T = datetime(2150, 3, 1, 10, 0, tzinfo=UTC)
PK, ENC = "synP1", "enc:synP1"


def lossless(e) -> bool:
    b = U.to_legacy(e)
    return b.evidence is not None and U.from_legacy(b.evidence, b.measurement) == e


def main():
    OUT.mkdir(exist_ok=True)
    team = AT.convert(json.loads((F / "team_records.json").read_text(encoding="utf-8"))[0])
    prod = AP.convert(json.loads((F / "product_sessions.json").read_text())["session_A"], patient_key=PK, encounter_key=ENC, session_id="prod:A",
                      received_at=datetime(2150, 3, 1, 8, 30, tzinfo=UTC))
    labs = [AL.convert(d, patient_key=PK, encounter_key=ENC, record_id=f"lab:{i}") for i, d in enumerate(json.loads((F / "lab_v0.json").read_text()))]
    wds = [H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id=w["input_id"], label=w["label"], entered_at=datetime.fromisoformat(w["entered_at"]),
                               concept_lookup={"폐색전증": "MM:PE"}, certainty=w.get("certainty", "UNKNOWN"), action=w.get("action", "SET"),
                               supersedes=w.get("supersedes")) for w in json.loads((F / "wd_inputs.json").read_text(encoding="utf-8"))]
    import run_06 as R6
    from src import synth_v3 as SV
    p, _e, _c = list(SV.cohort_v3())[0]
    C = R6.V5.assemble(SV.emulate_01a(p), p["tables"], p["subject"], p["stay"])
    mimic = [AM.event_to_r1(ev) for ev in C["extra"]]
    cx = B.context()
    r = B.run_engine(cx, patient_key=PK, T=T, evidences=team + prod + [e for e, _ in labs], lab_events=[ev for _, ev in labs if ev], working_diagnoses=wds,
                     demographics_for_egfr={"age": 72, "sex": "F"})
    consumed, eng_c = set(r["consumed_evidence_ids"]), set(r["engine_concepts"])
    rows = []
    wd_evs = [H.to_engine_inputs(h)[0] for h in H.active_hypotheses(wds)]
    for src, es in (("TEAM_APP", team), ("PRODUCT", prod), ("LAB_V0", [e for e, _ in labs]), ("MIMIC_V3_SYNTH", mimic), ("PHYSICIAN_WD", wd_evs)):
        for e in es:
            u = U.usability_of(e)
            if src == "MIMIC_V3_SYNTH":
                used = "NOT_RUN_IN_THIS_BRIDGE_CALL"
            elif src == "PHYSICIAN_WD":
                used = "HYPOTHESIS_EVENT" if f"hyp:{e.concept_id}|PHYSICIAN" in r["hypotheses_in_record"] else "NOT_USED"
            elif u == "ENGINE_LAB_EVENT":
                used = "LAB_EVENT_IN_RECORD" if f"RAW:{e.concept_id.removeprefix('LAB:')}" in eng_c else "NOT_USED"
            else:
                used = "KG_OBSERVATION" if e.evidence_id in consumed else "NOT_USED"
            rows.append({"source": src, "evidence_id_synthetic": e.evidence_id, "source_raw": json.dumps(e.provenance.get("source_raw"), ensure_ascii=False, default=str)[:80],
                         "concept_id": e.concept_id, "concept_type": e.concept_type, "mapping_status": e.mapping_status.value, "usability": u,
                         "info_state": U.info_state_of(e), "assertion": e.assertion_status.value, "time_availability": e.time_availability.value,
                         "roundtrip_lossless": lossless(e), "semantic_check": "OK" if not U.check_semantics(e) else "|".join(U.check_semantics(e)),
                         "engine_use_measured": used})
    with open(OUT / "COVERAGE_MATRIX.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summ = {}
    for src in sorted({x["source"] for x in rows}):
        rs = [x for x in rows if x["source"] == src]
        n = len(rs)
        summ[src] = {"n": n, "lossless": sum(x["roundtrip_lossless"] for x in rs), "semantic_ok": sum(x["semantic_check"] == "OK" for x in rs),
                     "mapped_any_standard(EXACT/BROAD)": sum(x["mapping_status"] != "UNMAPPED" for x in rs),
                     "engine_concept_or_lab_event": sum(x["usability"] in ("ENGINE_INPUT", "ENGINE_LAB_EVENT") for x in rs),
                     "engine_use_measured": dict(Counter(x["engine_use_measured"] for x in rs)), "usability": dict(Counter(x["usability"] for x in rs)),
                     "info_state": dict(Counter(x["info_state"] for x in rs))}
    res = {"summary_by_source": summ, "engine_run": {k: r[k] for k in ("decisions", "hypotheses_in_record", "kg_excluded", "kg_not_usable", "wd_fact_events_dropped",
                                                                         "wd_skipped", "n_lab_events", "n_egfr_derived", "contract_errors", "roundtrip_field_loss")},
           "merge_report_counts": {k: (v if isinstance(v, int) else len(v)) for k, v in r["merge_report"].items()}, "as_of": T.isoformat()}
    (OUT / "coverage_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("COVERAGE_WRITTEN rows", len(rows))


if __name__ == "__main__":
    main()
