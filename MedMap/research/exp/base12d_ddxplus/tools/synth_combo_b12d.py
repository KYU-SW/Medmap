"""BASE-12D 복합질환 합성 평가(사전 등록 docs/PREREG_B12D.md §5 — 생성 규칙은 의심 규칙 작성과 독립, 채점 전 고정).
  generate : holdout B 풀(BASE-11 비교 표본 제외)에서 '기존 질환 K + 새 질환 N' 양성·음성 사례 → outputs/synth/synth_cases_b12d.csv
  predict  : D·E·F(BASE-10A 12개 증거) · R1·F1(대응표 v1) → outputs/synth/pred_synth_b12d.jsonl
  score    : 탐지율·잘못된 경고율 → outputs/synth/score_synth_b12d.json
합성 자료(DDXPlus 생성기 환자 + 기록된 기존 질환을 붙인 사례) — 실제 환자 성능 아님."""
from __future__ import annotations

import argparse
import ast
import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
EXT = Path(os.environ.get("B11_EXTERNAL", str(Path.home() / "medmap_b11_external")))
OUT = HERE / "outputs" / "synth"
SEED = 20261204
KNOWN = {"MM:COPD": "E_123", "MM:HEART_FAILURE": "E_106", "MM:CKD": "E_113", "MM:T2D": "E_69"}     # 기존 질환 → DDXPlus 병력 증거(토큰에 추가)
EXCLUDE = {("MM:COPD", "Acute COPD exacerbation / infection"), ("MM:HEART_FAILURE", "Acute pulmonary edema")}   # 기존 질환 악화(새 질환 아님)
N_POS, N_NEG_OTHER, N_NEG_EXAC = 25, 100, 50
KNOWN_EXAC = {"MM:COPD": "MM:COPD_EXACERBATION"}   # 채점 정의: 기존 질환의 악화 개념은 '새 질환 경고'로 세지 않음


def generate():
    import pandas as pd
    import eval_ddxplus_b12d as EV
    pool = pd.read_csv(EXT / "data" / "compare_pool_holdoutB.csv")
    used = set(pd.read_csv(EXT / "data" / "compare_sample.csv").ROW)
    pool = pool[~pool.ROW.isin(used)]
    rnd = random.Random(SEED)
    taken, rows = set(), []

    def draw(mask, n):
        idx = [i for i in sorted(pool.index[mask]) if i not in taken]
        pick = rnd.sample(idx, n)
        taken.update(pick)
        return pick
    for k in KNOWN:
        for n in EV.TARGET:
            if (k, n) in EXCLUDE:
                continue
            for i in draw(pool.PATHOLOGY == n, N_POS):
                rows.append({"kind": "POS", "known": k, "truth": n, "idx": i})
        for i in draw(~pool.PATHOLOGY.isin(list(EV.TARGET)), N_NEG_OTHER):
            rows.append({"kind": "NEG_OTHER", "known": k, "truth": "-", "idx": i})
    for k, n in sorted(EXCLUDE):
        for i in draw(pool.PATHOLOGY == n, N_NEG_EXAC):
            rows.append({"kind": "NEG_EXACERBATION", "known": k, "truth": n, "idx": i})
    out = []
    for x in rows:
        r = pool.loc[x["idx"]]
        toks = ast.literal_eval(r.EVIDENCES)
        if KNOWN[x["known"]] not in toks:
            toks = toks + [KNOWN[x["known"]]]
        out.append({**x, "ROW": int(r.ROW), "AGE": r.AGE, "SEX": r.SEX, "PATHOLOGY": r.PATHOLOGY, "EVIDENCES": str(toks)})
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(out).to_csv(OUT / "synth_cases_b12d.csv", index=False)
    print(len(out), pd.DataFrame(out).kind.value_counts().to_dict())


def predict():
    import pandas as pd
    import eval_ddxplus_b12d as EV
    import service_b12d as SV
    import suspicion_b12d as B
    s = pd.read_csv(OUT / "synth_cases_b12d.csv")
    res = []
    for i, r in enumerate(s.itertuples()):
        toks = ast.literal_eval(r.EVIDENCES)
        mm12 = {EV.EV12[t.split("_@_")[0]] for t in toks if t.split("_@_")[0] in EV.EV12}
        o = {"i": i, "kind": r.kind, "known": r.known, "truth": r.truth}
        o.update(SV.run_b11(r.AGE, r.SEX, mm12, known=[r.known]))
        m = B.map_tokens(toks)
        b = SV.run_b12d(r.AGE, r.SEX, m["mm"], m["b12d"], known=[r.known])
        o.update({k: b[k] for k in ("R1", "F1", "F1_existing")})
        res.append(o)
        if i % 200 == 0:
            print("synth", i, len(s), flush=True)
    (OUT / "pred_synth_b12d.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in res) + "\n", encoding="utf-8")
    print("written", len(res), json.dumps(B.fingerprint()))


def score():
    import eval_ddxplus_b12d as EV
    sys.path.insert(0, str(HERE.parent / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    rows = [json.loads(x) for x in (OUT / "pred_synth_b12d.jsonl").read_text(encoding="utf-8").splitlines()]
    tconc = set(EV.TARGET.values())

    def groups(cands, known):
        g = defaultdict(list)
        for c, t in cands:
            if c != known:                                   # 기존 질환은 후보에서 제외(모든 방법)
                g[str(t)].append(c)
        return [sorted(g[t]) for t in sorted(g)]
    out = {}
    for m in ("D", "E", "F", "R1", "F1"):
        d = {}
        pos = [r for r in rows if r["kind"] == "POS"]
        for subset, rs in [("all", pos)] + [(f"known={k}", [r for r in pos if r["known"] == k]) for k in sorted({r["known"] for r in pos})] + \
                          [(f"new={n}", [r for r in pos if r["truth"] == n]) for n in EV.TARGET]:
            if not rs:
                continue
            det = [EV.TARGET[r["truth"]] in {c for g in groups(r[m], r["known"]) for c in g} for r in rs]
            top3 = [E11._topk_tiers(groups(r[m], r["known"]), {EV.TARGET[r["truth"]]}, 3)[2] for r in rs]
            fa = [bool((tconc - {EV.TARGET[r["truth"]], r["known"], KNOWN_EXAC.get(r["known"])}) & {c for g in groups(r[m], r["known"]) for c in g}) for r in rs]
            d[subset] = {"n": len(rs), "detect_any": sum(det) / len(rs), "detect_top3_expected": sum(top3) / len(rs), "other_common_alert": sum(fa) / len(rs)}
        for kind in ("NEG_OTHER", "NEG_EXACERBATION"):
            rs = [r for r in rows if r["kind"] == kind]
            excl = (lambda r: {r["known"], KNOWN_EXAC.get(r["known"])} | ({EV.TARGET[r["truth"]]} if r["truth"] in EV.TARGET else set()))
            fa = [bool((tconc - excl(r)) & {c for g in groups(r[m], r["known"]) for c in g}) for r in rs]
            d[kind] = {"n": len(rs), "false_new_alert": sum(fa) / len(rs), "candidates_per_case": sum(sum(len(g) for g in groups(r[m], r["known"])) for r in rs) / len(rs)}
        d["candidates_per_case_pos"] = sum(sum(len(g) for g in groups(r[m], r["known"])) for r in pos) / len(pos)
        out[m] = d
    res = {"data": "합성 — DDXPlus holdout B 풀(BASE-11 비교 표본 제외) 환자 + 기록된 기존 질환(known_conditions)·병력 증거 추가. 실제 환자 아님.", "seed": SEED,
           "definitions": {"detect_any": "정답 새 질환 개념이 후보(어느 tier)에", "other_common_alert": "양성 사례에서 정답·기존 질환 밖 공통 7조건 개념 후보",
                           "false_new_alert": "음성 사례에서 기존 질환(·그 악화 라벨 개념) 밖 공통 7조건 개념 후보"},
           "note": "부분 대응: Anemia↔철결핍성 빈혈, Acute pulmonary edema↔심부전. NEG_EXACERBATION 에서 COPD 악화·심부전 개념 후보는 경고로 세지 않음(기존 질환 악화).",
           "results": out}
    (OUT / "score_synth_b12d.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for m, d in out.items():
        print(m, {k: v for k, v in d["all"].items() if k != "n"}, "| NEG_OTHER", d["NEG_OTHER"], "| NEG_EXAC", d["NEG_EXACERBATION"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["generate", "predict", "score"])
    a = ap.parse_args()
    {"generate": generate, "predict": predict, "score": score}[a.mode]()
