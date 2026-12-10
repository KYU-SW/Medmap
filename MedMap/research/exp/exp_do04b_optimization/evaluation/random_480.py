"""무작위 추상 그래프 확장 검증(8 격자 × seed 0~59 = 480): 04B-B3·B6·B6s·INC 대 B0 의미 비교. 사용: ~/ai_env/bin/python -I evaluation/random_480.py --out <csv>"""
import argparse, csv, json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT.parent / "exp_do04a_knowledge_extension")); sys.path.insert(0, str(ROOT / "evaluation"))
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
from md04a import loader as LD  # noqa: E402,F401
import _common as C  # noqa: E402,F401  (실데이터 차단 가드)
from md04b import engine as EN, compare as CP, incremental as INC  # noqa: E402
import cases_04b as CB  # noqa: E402
import run_04b as RB  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
rows = []
for gi, g in enumerate(RB.GRID):
    for seed in range(60):
        mods, rec = CB.random_graph(seed, **g); kb = EN.build_kb(mods); b0 = EN.evaluate(kb, rec, "04B-B0")
        r = {"grid": gi, "seed": seed}
        for m in ("04B-B3", "04B-B6", "04B-B6s"):
            x, _ = EN.evaluate_safe(kb, rec, m, cache={}); r[m] = sorted(CP.compare(b0, x)); r[m + "_fallback"] = x.fallback
        r["04B-INC"] = sorted(CP.compare(b0, INC.evaluate_inc_safe(kb, rec, INC.IncState())))
        rows.append(r)
with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader()
    for r in rows: w.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in r.items()})
print({m: sum(1 for r in rows if r[m]) for m in ("04B-B3", "04B-B6", "04B-B6s", "04B-INC")}, len(rows))
