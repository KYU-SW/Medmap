"""BASE-17 — 학습 자료(STEP16B 학습 80%)와 환자 정보가 완전히 같은 EVAL16 환자(나이·성별·질환·증거·첫 증상 동일) 제외 민감도 분석(2026-12-04).
BASE-16 예측·문턱(DEV) 그대로, 제외 후 핵심 지표 재계산. 출력: outputs/x6/dup_sensitivity.json"""
import json, sys
import numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, __import__("os").path.expanduser("~/medmap/exp/step16b_next_information_validation"))
import s16b_core as c
HERE = Path(__file__).resolve().parents[1]; B16 = HERE.parent / "base16_eval" / "outputs" / "b16"; OUT = HERE / "outputs" / "x6"; OUT.mkdir(parents=True, exist_ok=True)
ev = pd.read_csv(B16 / "set_EVAL16.csv")
df = pd.read_csv(c.guarded_path(c.TRAIN_PATH), usecols=["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"])
df["row_index"] = np.arange(len(df))
ho = np.array([c.is_holdout(c.split_key(i, a, s, p, e)) for i, a, s, p, e in zip(df.row_index, df.AGE, df.SEX, df.PATHOLOGY, df.EVIDENCES)])
cols = ["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
ts = set(map(tuple, df[~ho][cols].astype(str).values))
dup = np.array([t in ts for t in map(tuple, ev[cols].astype(str).values)])
rows = {}
for ph in ("1", "2"):
    for x in (B16 / f"pred_EVAL16_P{ph}.jsonl").read_text().splitlines():
        o = json.loads(x); rows.setdefault(o["i"], {}).update(o)
R = [rows[k] for k in sorted(rows)]
S = json.loads((B16 / "score_b16.json").read_text()); K = S["kappa"]
keep = [r for r in R if not dup[r["i"]]]
res = {"n_dup": int(dup.sum()), "n_kept": len(keep), "metrics": {}}
for pol in ("MEDMAP", "SW_ADAPT", "IG_ALL", "IG_HALT", "DISC", "MEDMAP_NOHYP"):
    res["metrics"][pol] = {}
    for q in (1, 3, 5, 10):
        for nm, RR in (("all", R), ("no_dup", keep)):
            st = lambda r: r[pol][min(q, len(r[pol]) - 1)]
            wr = np.array([r["type"] == "WRONG" for r in RR]); al = np.array([st(r)["s"] > K[pol][str(q)] for r in RR])
            fix = np.array([st(r)["alt"] == r["ti"] for r in RR]); top1 = np.array([st(r)["top5"][0] == r["ti"] for r in RR])
            res["metrics"][pol].setdefault(str(q), {})[nm] = {"detect_wrong": float(al[wr].mean()), "unnecessary_alert": float(al[~wr].mean()),
                                                               "correct_to_truth": float((al & fix)[wr].mean()), "model_top1": float(top1.mean())}
(OUT / "dup_sensitivity.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(res["n_dup"], res["n_kept"])
for pol, v in res["metrics"].items():
    print(pol, {q: (round(x["all"]["detect_wrong"], 3), round(x["no_dup"]["detect_wrong"], 3), round(x["all"]["model_top1"], 3), round(x["no_dup"]["model_top1"], 3)) for q, x in v.items()})
