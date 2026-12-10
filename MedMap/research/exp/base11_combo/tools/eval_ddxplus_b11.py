"""BASE-11 과제 2 — 감별진단 공통 과제(DDXPlus holdout B, 합성 개발 자료). 사전 등록 docs/PREREG_B11.md §3.
  predict --run RUN : MedMap(D·E·F, 대응 증거) · MODEL_k10(공식 입력 = 전체 증거 / 공통 입력 = 대응 증거) 예측 → outputs/ddxplus/RUN/pred_*.jsonl
  score --run RUN --basd-full npz --basd-common npz : BASD 포획 결과(infer_basd_capture.py) 와 합쳐 채점 → score_ddx_b11.json
표본 파일: $B11_EXTERNAL/data/compare_sample.csv · compare_common_rows.csv (prep_compare.py)."""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
EXT = Path(os.environ.get("B11_EXTERNAL", str(Path.home() / "medmap_b11_external")))
PRODUCT = Path(os.environ.get("MEDMAP_PRODUCT_ROOT", str(Path.home() / "medmap")))
OUTD = HERE / "outputs" / "ddxplus"
TARGET = {"Pulmonary embolism": "MM:PE", "Pneumonia": "MM:PNEUMONIA", "Acute COPD exacerbation / infection": "MM:COPD_EXACERBATION",
          "Possible NSTEMI / STEMI": "MM:MYOCARDIAL_INFARCTION", "Pulmonary neoplasm": "MM:LUNG_CANCER", "Anemia": "MM:IRON_DEFICIENCY_ANEMIA",
          "Acute pulmonary edema": "MM:HEART_FAILURE"}
C2N = {v: k for k, v in TARGET.items()}


def _evmap():
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    import eval_ddxplus_b10a as E10
    return E10.EVMAP


def predict(run):
    import pandas as pd
    sys.path.insert(0, str(HERE))
    import b11paths  # noqa: F401
    import service_b11 as S
    import suspicion_b10b as Q10
    import suspicion_b11 as Q11
    sys.path.insert(0, str(PRODUCT))
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    import eval_ddxplus_b10a as E10
    ev = E10.EVMAP
    s = pd.read_csv(EXT / "data" / "compare_sample.csv")
    common_rows = set(pd.read_csv(EXT / "data" / "compare_common_rows.csv").ROW)
    cat = EvidenceCatalog()
    eng = DiagnosisEngine(cat, "k10")
    od = OUTD / run
    od.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, r in enumerate(s.itertuples()):
        toks = ast.literal_eval(r.EVIDENCES)
        mapped = [t for t in toks if t.split("_@_")[0] in ev]
        out = {"ROW": int(r.ROW), "pathology": r.PATHOLOGY, "in_common": int(r.ROW) in common_rows, "n_mapped": len(mapped)}
        for cond, tk in (("full", toks), ("common", mapped)):
            if cond == "common" and not out["in_common"]:
                continue
            init = r.INITIAL_EVIDENCE if (cond == "full" or r.INITIAL_EVIDENCE in {t.split("_@_")[0] for t in tk}) else (sorted({t.split("_@_")[0] for t in tk})[0] if tk else None)
            row2 = type("R", (), {"AGE": r.AGE, "SEX": r.SEX, "EVIDENCES": str(tk).replace('"', "'"), "INITIAL_EVIDENCE": init})
            st, _ = E10.to_state(row2, cat)
            try:
                rank = [c for c, _ in eng.diagnose(st).ranking]
            except Exception as ex:  # noqa: BLE001
                rank = [f"ERROR:{type(ex).__name__}"]
            out[f"MODEL_{cond}"] = rank
        obs = sorted({ev[t.split("_@_")[0]] for t in mapped})
        req = {"patient_id": "DDX", "as_of": "2150-03-10T10:00:00+00:00", "demographics": {"age": int(r.AGE), "sex": r.SEX},
               "observations": [{"code": c, "at": "2150-03-10T09:00:00+00:00"} for c in obs], "labs": [], "working_diagnoses": []}
        req = S.eval_request(req)
        case = S.S.to_case(req)
        v, rr, _ = S.S._run(case)
        ex = S._existence(v, rr)
        sd, _ = S.analyze(v, rr, case, req, fix=False, info=False)
        se, cf = S.analyze(v, rr, case, req, fix=True, info=False)
        out["D"] = [[z["concept"], z["tier"]] for z in Q10.candidates(sd, ex)]
        out["E"] = [[z["concept"], z["tier"]] for z in Q11.candidates(se, ex)]
        out["F"] = [[z["concept"], z["tier"]] for z in cf["candidates"]]
        out["F_existing"] = [e["concept"] for e in cf["existing"]]
        rows.append(out)
        if i % 200 == 0:
            print("ddx", i, len(s), flush=True)
    p = od / "pred_medmap_model.jsonl"
    p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    print("written", len(rows))


def _topk_tiers(groups, pos, k):
    """groups = [[이름들(동률)], ...] 순서대로. (낙관, 비관, 기대) — pos 가 상위 k 에 드는지."""
    from math import comb
    slots, pn, opt, pes = k, 1.0, False, False
    for g in groups:
        if slots <= 0:
            break
        npos = sum(c in pos for c in g)
        if len(g) <= slots:
            if npos:
                return 1.0, 1.0, 1.0
            slots -= len(g)
            continue
        opt = opt or npos > 0
        pes = pes or (len(g) - npos) < slots
        pn *= comb(len(g) - npos, slots) / comb(len(g), slots)
        slots = 0
    return float(opt), float(pes), 1.0 - pn


def score(run, basd_full, basd_common):
    import numpy as np
    od = OUTD / run
    rows = [json.loads(x) for x in (od / "pred_medmap_model.jsonl").read_text(encoding="utf-8").splitlines()]
    basd = {}
    for cond, f in (("full", basd_full), ("common", basd_common)):
        if not f:
            continue
        z = np.load(f, allow_pickle=False)
        keys = list(z["patho_keys"])
        sub = [r for r in rows if cond == "full" or r["in_common"]]
        if len(sub) != len(z["final"]):
            raise SystemExit(f"BASD {cond} 행 수 불일치 {len(sub)} vs {len(z['final'])}")
        for r, fin, t in zip(sub, z["final"], z["true"]):
            if keys[int(t)] != r["pathology"]:
                raise SystemExit(f"BASD {cond} 순서 불일치: {keys[int(t)]} vs {r['pathology']}")
            order = np.argsort(-fin, kind="stable")
            r[f"BASD_{cond}"] = [keys[i] for i in order]
    names = list(TARGET)

    def groups_model(rank):                     # 49질환 전체 순위(동률 없음) — 같은 후보 개수 k 비교는 전체 순위 상위 k
        return [[x] for x in rank]

    def groups_mm(cands):                       # MedMap 후보(묶음 동률) — 공통 7조건은 DDXPlus 이름, 그 밖 지원 질환은 개념 id 로 자리 차지
        g = defaultdict(list)
        for c, t in cands:
            g[str(t)].append(C2N.get(c, c))
        return [sorted(g[t]) for t in sorted(g)]
    res = {}
    for cond in ("full", "common"):
        sub = [r for r in rows if cond == "full" or r["in_common"]]
        meth = {"B_BASD": lambda r, c=cond: groups_model(r.get(f"BASD_{c}") or []), "MODEL_k10": lambda r, c=cond: groups_model(r.get(f"MODEL_{c}") or []),
                "D": lambda r: groups_mm(r["D"]), "E": lambda r: groups_mm(r["E"]), "F": lambda r: groups_mm(r["F"])}
        rc = {}
        for m, gf in meth.items():
            if m == "B_BASD" and not any(f"BASD_{cond}" in r for r in sub):
                rc[m] = "NOT_RUN"
                continue
            tgt = [r for r in sub if r["pathology"] in TARGET]
            oth = [r for r in sub if r["pathology"] not in TARGET]
            d = {"n_target": len(tgt), "n_other": len(oth)}
            for k in (1, 2, 3):
                h = [_topk_tiers(gf(r), {r["pathology"]}, k) for r in tgt]
                d[f"top{k}_expected"] = sum(x[2] for x in h) / len(h)
                d[f"top{k}_pessimistic"] = sum(x[1] for x in h) / len(h)
                d[f"other_alert_any_k{k}"] = sum(_topk_tiers(gf(r), set(TARGET), k)[2] for r in oth) / len(oth) if oth else None
                d[f"target_wrong_common_alert_k{k}"] = sum(_topk_tiers(gf(r), set(TARGET) - {r["pathology"]}, k)[2] for r in tgt) / len(tgt)
            d["abstain_target"] = sum(1 for r in tgt if not gf(r)) / len(tgt)
            d["candidates_per_patient"] = sum(sum(len(g) for g in gf(r)) for r in sub) / len(sub) if m in ("D", "E", "F") else "전체 순위(49)"
            d["per_condition_top3"] = {t: (lambda xs: sum(xs) / len(xs) if xs else None)([_topk_tiers(gf(r), {t}, 3)[2] for r in tgt if r["pathology"] == t]) for t in names}
            rc[m] = d
        res[cond] = rc
    out = {"run": run, "data": "DDXPlus release_train holdout B(합성, 개발 자료)", "common_conditions": names,
           "note": "같은 후보 개수 k: 모델(BASD·MODEL_k10) = 49질환 순위 상위 k, MedMap = 후보 묶음 상위 k(동률 기대값·비관값, 후보 0 = 보류). 그 밖 환자 경고 = 상위 k 에 공통 7조건이 하나라도.",
           "results": res}
    (od / "score_ddx_b11.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for cond, rc in res.items():
        for m, d in rc.items():
            print(cond, m, d if isinstance(d, str) else {k: round(v, 3) for k, v in d.items() if isinstance(v, float)})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["predict", "score"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--basd-full")
    ap.add_argument("--basd-common")
    a = ap.parse_args()
    predict(a.run) if a.mode == "predict" else score(a.run, a.basd_full, a.basd_common)
