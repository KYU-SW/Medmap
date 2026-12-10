"""80회차 감사(읽기 전용) — 정답 성분·상위 후보의 진료 기록 빈도(prior.sqlite, MIMIC-IV 유래 집계) 구간화.
제한 자료 유래 → tools/safe_run.py 경유 실행. 출력은 구간 문자열·집계 숫자만(원 개수 미출력, 1~10 은 '1-10' 구간으로만).
입력: base18 정답(공개) · outputs/s8_factor_R0_cur/diagbench_rows.jsonl(공개 사례 ID·CUI) · prior.sqlite(mode=ro) · kb.sqlite(knowledge_b19, mode=ro)
출력: <audit>/work/prior_bins.json (성분별 구간) · <audit>/work/prior_summary.json (집계)
엔진 실행 없음. 쓰기는 audit 폴더만."""
import json
import math
import sqlite3
import statistics as S
import sys
from pathlib import Path

A = Path(__file__).resolve().parents[1]
EXP = A.parent
sys.path.insert(0, str(EXP / "base19_engine"))
import knowledge_b19 as K  # noqa: E402  (kb.sqlite mode=ro)

STATS = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
db = sqlite3.connect(f"file:{STATS}?mode=ro", uri=True)
N = {c: n for c, n in db.execute("SELECT cohort, n_visit FROM cohort")}
COH = "MIMIC4_INPT"   # DiagBench setting=INPT → COHORT_OF_SETTING['INPT'] (engine_b19.py:135)
LAM = 0.25
cache = {}


def count(d):
    if d not in cache:
        ids = list(K.equiv(d))
        q = ",".join("?" * len(ids))
        r = db.execute(f"SELECT max(n_visit) FROM prior WHERE cohort=? AND cid IN ({q})", [COH, *ids]).fetchone()
        cache[d] = (r[0] or 0) if r else 0
    return cache[d]


def logr(nv):
    return math.log((nv + 0.5) / N[COH])


def cbin(n):
    return "0" if n == 0 else "1-10" if n <= 10 else "11-100" if n <= 100 else "101-1000" if n <= 1000 else ">1000"


def pbin(x):
    return None if x is None else "<-2" if x < -2 else "-2~-1" if x < -1 else "-1~0" if x < 0 else ">=0"


truth = {}
for l in (EXP / "base18_eval/outputs/g/multidx_truth_public.jsonl").read_text().splitlines():
    t = json.loads(l)
    truth[t["note_id"]] = t
rows = [json.loads(l) for l in open(EXP / "base19_eval/outputs/s8_factor_R0_cur/diagbench_rows.jsonl")]
out, pen, gz, tz = {}, [], [], []
for r in rows:
    t = truth[r["id"]]
    comps = [(i, c) for i, c in enumerate(t["components"]) if c["dis"]] or [("FINAL", {"dis": []})]
    top = r["F_base_top10"]
    top1 = count(top[0]) if top else None
    tz += [count(x) == 0 for x in top]
    for (i, c) in comps:
        gid = f"{r['id']}#c{i}" if i != "FINAL" else f"{r['id']}#FINAL"
        n = max([count(d) for d in c["dis"]], default=None)
        p = (LAM * (logr(n) - logr(top1))) if (n is not None and top1 is not None) else None
        out[gid] = {"gold_prior_bin": cbin(n) if n is not None else "NO_CUI", "prior_term_vs_top1_bin": pbin(p)}
        if n is not None:
            gz.append(n == 0)
        if p is not None:
            pen.append(p)
(A / "work").mkdir(exist_ok=True)
(A / "work/prior_bins.json").write_text(json.dumps(out))
summ = {"cohort": COH, "lambda": LAM, "n_components": len(out),
        "gold_prior_zero_rate": round(sum(gz) / len(gz), 4), "n_gold_with_cui": len(gz),
        "top10_prior_zero_rate": round(sum(tz) / len(tz), 4), "n_top10_slots": len(tz),
        "prior_term_vs_top1": {"n": len(pen), "median": round(S.median(pen), 3), "q1": round(S.quantiles(pen, n=4)[0], 3), "q3": round(S.quantiles(pen, n=4)[2], 3),
                               "share_below_-1": round(sum(x < -1 for x in pen) / len(pen), 4), "share_below_-2": round(sum(x < -2 for x in pen) / len(pen), 4)},
        "gold_bin_counts": {b: sum(1 for v in out.values() if v["gold_prior_bin"] == b) for b in ("NO_CUI", "0", "1-10", "11-100", "101-1000", ">1000")}}
(A / "work/prior_summary.json").write_text(json.dumps(summ, indent=1))
print("ok", len(out))
