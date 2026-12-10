import json, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import os; os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
import b02paths  # noqa
import adapter_team as AT, adapter_product as AP, adapter_lab as AL, hypothesis as H, bridge as B
from hybrid.schema import DxStatus
F = Path(__file__).resolve().parent / "fixtures"
T = datetime.fromisoformat("2150-03-01T10:00:00+00:00")
pk = "synP1"
team = AT.convert(json.loads((F / "team_records.json").read_text())[0])
prod = AP.convert(json.loads((F / "product_sessions.json").read_text())["session_A"], patient_key=pk, encounter_key="enc:synP1", session_id="prod:s1",
                  received_at=datetime.fromisoformat("2150-03-01T08:30:00+00:00"))
labs = [AL.convert(d, patient_key=pk, encounter_key="enc:synP1", record_id=f"lab:{i}") for i, d in enumerate(json.loads((F / "lab_v0.json").read_text()))]
lookup = {"폐색전증": "MM:PE"}
wds = [H.from_doctor_input(patient_key=pk, encounter_key="enc:synP1", input_id=w["input_id"], label=w["label"], entered_at=datetime.fromisoformat(w["entered_at"]),
                           concept_lookup=lookup, certainty=w["certainty"], action=w.get("action", "SET"), supersedes=w.get("supersedes"))
       for w in json.loads((F / "wd_inputs.json").read_text())[:2]]
cx = B.context()
r = B.run_engine(cx, patient_key=pk, T=T, evidences=team + prod + [e for e, _ in labs], lab_events=[ev for _, ev in labs if ev], working_diagnoses=wds,
                 demographics_for_egfr={"age": 72, "sex": "F"})
print(json.dumps({k: v for k, v in r.items() if k not in ("merge_report",)}, ensure_ascii=False, default=str)[:3000])
print("merge", {k: (v if isinstance(v, int) else len(v)) for k, v in r["merge_report"].items()})
