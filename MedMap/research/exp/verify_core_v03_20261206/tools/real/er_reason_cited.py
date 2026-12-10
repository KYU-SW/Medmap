"""ER-REASON sct_test: 임상가가 적은 감별 질환(differential_i)·근거(evidence_i) → 검증 코어 인용 근거 사실 대조(시점 미검증 모드).
기록 = 같은 encounter 의 ED 의사 기록 + H&P(작성 연도만 — 시각 없음 → 판단 시점 없음, TIME_UNVERIFIED). 근거는 ';' 로 나눈 각 항목.
이 근거는 사례를 읽고 작성한 추론 설명(진료 당시 실시간 기록 아님) — 그렇게 표시. 출력: 건수만 outputs/real/er_reason_cited.json."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import polars as pl

A = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(A))
from vcore import core  # noqa: E402

D = Path(__import__("os").path.expanduser("~/medmap_ext_data/er-reason-1.1.0"))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10**9
er = pl.read_csv(D / "er_reason.csv", columns=["encounterkey", "ED_Provider_Notes_Text", "HP_Note_Text"], infer_schema_length=0)
notes = {r["encounterkey"]: [x for x in (r["ED_Provider_Notes_Text"], r["HP_Note_Text"]) if x] for r in er.iter_rows(named=True)}
st = pl.read_csv(D / "sct_test.csv", infer_schema_length=0)
c = Counter()
jl, n_pairs, n_reasons = Counter(), 0, 0
for r in list(st.iter_rows(named=True))[:N]:
    recs = notes.get(r["encounterkey"]) or []
    if not recs:
        c["no_notes"] += 1
        continue
    for i in range(1, 6):
        dx, ev = r.get(f"differential_{i}"), r.get(f"evidence_{i}")
        if not dx or not ev:
            continue
        n_pairs += 1
        reasons = [{"text": x.strip()} for x in re.split(r"[;\n]|, (?=[A-Za-z])", ev) if x.strip()][:12]
        n_reasons += len(reasons)
        try:
            L = core.verify({"case_id": "er", "judgment": {"disease_text": dx, "stage": "SUSPECTED", "at": None, "reasons": reasons},
                             "records": [{"record_id": f"n{k}", "text": t[:20000]} for k, t in enumerate(recs)]}, use_criteria=False)
        except Exception as e:  # noqa: BLE001
            c["error_" + type(e).__name__] += 1
            continue
        jl["linked" if L["A_judgment"]["disease_cid"] else "link_failed"] += 1
        for f in L["B_cited_reason_check"]:
            c["status_" + f["status"]] += 1
            if f.get("record_comparison"):
                c["record_" + f["record_comparison"]] += 1
        for fl in L["status_flags"]:
            c["flag_" + fl] += 1
out = {"note": "임상가 추론 설명(교육용·사례 검토) — 실시간 판단 기록 아님 · 시각 없음 → TIME_UNVERIFIED", "pairs": n_pairs, "reasons": n_reasons,
       "judgment_link": dict(jl), "counts": dict(c)}
(A / "outputs/real/er_reason_cited.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("ok")
