"""87회차: 어휘(영어 이름) → B19 개념 번호(cid) 대응표 생성. 결과는 speech/cids87.json(생성물, 사람이 검토). 링크 실패·모호는 null 과 사유로 남김."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import judgment as J, kbx
from speech import lexicon87 as L

CAT_EN = {"OBS:CTPA_RESULT": "computed tomography pulmonary angiography", "OBS:VQ_SCAN_RESULT": "ventilation perfusion scan", "OBS:DDIMER_INTERPRETATION": "d-dimer",
          "OBS:PE_CLINICAL_PROBABILITY": "pretest probability", "OBS:CHEST_IMAGING_PNEUMONIA": "chest x-ray", "OBS:CTN_RISE_FALL": "troponin",
          "OBS:LUNG_PATHOLOGY": "lung biopsy", "OBS:LVEF": "left ventricular ejection fraction", "OBS:SPIRO_POSTBD_FEV1_FVC": "fev1/fvc ratio", "OBS:SPIRO_PREBD_FEV1_FVC": "fev1/fvc ratio"}
out = {}
items = [("disease", k, v["en"]) for k, v in L.DISEASES.items()] + [("finding", k, v["en"]) for k, v in L.FINDINGS.items()] + [("category", k, v) for k, v in CAT_EN.items()]
for kind, code, en in items:
    kinds = ("disease",) if kind == "disease" else ("finding", "lab", "test", "disease")
    cid, st, cands = J.link_text(en, kinds=kinds)
    out[code] = {"en": en, "cid": cid, "name": kbx.name(cid) if cid else None, "status": st, "candidates": [(c["cid"], c["name"]) for c in cands][:4]}
json.dump(out, open(H / "speech/cids87.json", "w"), ensure_ascii=False, indent=1)
for k, v in out.items():
    print(f"{k:<55} {v['en']:<40} {v['cid'] or '-':<10} {v['name'] or ''} | {v['status'][:40]} {'' if v['cid'] else v['candidates']}")
