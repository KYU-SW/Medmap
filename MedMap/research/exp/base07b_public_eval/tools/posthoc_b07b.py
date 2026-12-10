"""BASE-07B 사후 분석(채점 후 — 사전 등록 지표 아님, 시스템·정의 무변경). MedMap(C) 시간 단위 위양성(C≥1·참조=0)이 어디서 나오는지 분해.
분류: AFTER_REF_POSITIVE_WITHIN_7D(같은 체류에서 참조가 이전 7일 안 양성 → MedMap 평가 창 '지속 표시' 의미 차이 후보)
      / BEFORE_ANY_REF_POSITIVE / OTHER. 실행: ~/ai_env/bin/python -I tools/posthoc_b07b.py RUN_ID"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07bpaths as P  # noqa: E402
import score_b07b as S  # noqa: E402


def main(run):
    excl = S.excluded_keys()
    _, R2, _, _ = S.refs(excl)
    C = {}
    for r in csv.DictReader(open(P.OUT / run / "predictions.csv")):
        if r["system"] == "C" and r["case_key"] not in excl:
            C[(r["case_key"], int(r["hour_index"]))] = r
    out = {}
    for c in ("stage", "uo", "abs", "rel"):
        cls = {"AFTER_REF_POSITIVE_WITHIN_7D": 0, "BEFORE_ANY_REF_POSITIVE": 0, "OTHER": 0}
        for k, r in C.items():
            s, ref = S.num(r[c]), R2[c].get(k)
            if s is None or ref is None or not (s >= 1 and ref == 0):
                continue
            prev = [h for (kk, h), v in R2[c].items() if kk == k[0] and h < k[1] and (v or 0) >= 1]
            if any(k[1] - h <= 168 for h in prev):
                cls["AFTER_REF_POSITIVE_WITHIN_7D"] += 1
            elif not prev:
                cls["BEFORE_ANY_REF_POSITIVE"] += 1
            else:
                cls["OTHER"] += 1
        out[c] = cls
    (P.OUT / run / "posthoc_fp_location_b07b.json").write_text(json.dumps({"label": "POST_HOC(사전 등록 밖)", "reference": "R2", "system": "C", "fp_hours": out}, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
