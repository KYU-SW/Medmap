"""BASE-11 공통 결함 수정 효과(D BASE-10B 원본 → E 수정판) — 전체 입원(기존 질환 구분 없이)·12질환 후보 포함·경고. 채점(score_b11.json) 뒤에만, 동결 대조 후.
(과제 1 의 새 질환 평가와 별개 — 복합질환 효과로 계산하지 않음.) 결과 outputs/mimic/RUN/fix_effect_b11.json"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import eval_mimic_combo_b11 as EB  # noqa: E402

EV = EB.EV


def main(run):
    od = EB.OUTD / run
    if not (od / "score_b11.json").exists():
        raise SystemExit("채점 뒤에만")
    import pandas as pd
    dx = pd.read_csv(EV.DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    rows = [json.loads(x) for x in (od / "pred_B11.jsonl").read_text(encoding="utf-8").splitlines()]
    out = {}
    for tn in ("T24", "TD"):
        res = {}
        for m in ("D", "E"):
            per = defaultdict(lambda: {"pos": 0, "tp": 0, "neg": 0, "fp": 0})
            for r in rows:
                if r["time"] != tn:
                    continue
                cs = {c[0] for c in r["cands"][m]}
                for c in EV.LABELS:
                    y = any(z.startswith(p) for z in codes[r["hadm_id"]] for p in EV.ICD[c])
                    d = per[c]
                    d["pos" if y else "neg"] += 1
                    d["tp" if y else "fp"] += (c in cs)
            res[m] = {c: {**v, "inclusion": v["tp"] / v["pos"] if v["pos"] else None, "alert_rate": v["fp"] / v["neg"] if v["neg"] else None} for c, v in per.items()}
            tot = {k: sum(v[k] for v in per.values()) for k in ("pos", "tp", "neg", "fp")}
            res[m]["ALL12"] = {**tot, "inclusion": tot["tp"] / tot["pos"], "alert_rate": tot["fp"] / tot["neg"]}
        out[tn] = res
    (od / "fix_effect_b11.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for tn in out:
        for c in ("ALL12", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA", "MM:PE"):
            print(tn, c, {m: (round(out[tn][m][c]["inclusion"] or 0, 3), round(out[tn][m][c]["alert_rate"] or 0, 3)) for m in ("D", "E")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
