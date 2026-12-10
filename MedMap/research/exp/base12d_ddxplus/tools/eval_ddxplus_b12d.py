"""BASE-12D DDXPlus 감별 공통 과제(사전 등록 docs/PREREG_B12D.md §2~4). 합성 개발 자료.
  sample-a                 : holdout A 개발 표본(7조건 × 200 + 그 밖 400, seed 20261203) → outputs/ddxplus/devA_sample.csv
  predict --set A|B --run  : D·E·F(12개 증거) + R0·R1·F1(대응표 v1) 예측 → outputs/ddxplus/<set>_<run>/pred_b12d.jsonl
  score   --set A|B --run  : BASD 포획(BASE-11 결과 재사용)과 합쳐 채점(+ H1·H2 혼합) → score_b12d.json
holdout B 의 D·E·F 는 BASE-11 예측 파일과 행마다 대조(불일치 시 종료 코드 3)."""
from __future__ import annotations

import argparse
import ast
import json
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
EXP = HERE.parent
EXT = Path(os.environ.get("B11_EXTERNAL", str(Path.home() / "medmap_b11_external")))
OUTD = HERE / "outputs" / "ddxplus"
B11_PRED = EXP / "base11_combo" / "outputs" / "ddxplus" / "dev_b11a" / "pred_medmap_model.jsonl"
B11_SCORE = EXP / "base11_combo" / "outputs" / "ddxplus" / "dev_b11a" / "score_ddx_b11.json"
TARGET = {"Pulmonary embolism": "MM:PE", "Pneumonia": "MM:PNEUMONIA", "Acute COPD exacerbation / infection": "MM:COPD_EXACERBATION",
          "Possible NSTEMI / STEMI": "MM:MYOCARDIAL_INFARCTION", "Pulmonary neoplasm": "MM:LUNG_CANCER", "Anemia": "MM:IRON_DEFICIENCY_ANEMIA",
          "Acute pulmonary edema": "MM:HEART_FAILURE"}
C2N = {v: k for k, v in TARGET.items()}
MATCH = {"Pulmonary embolism": "완전", "Pneumonia": "완전", "Acute COPD exacerbation / infection": "완전", "Pulmonary neoplasm": "완전",
         "Possible NSTEMI / STEMI": "근접('가능' 라벨 ↔ 급성 심근경색)", "Anemia": "부분(빈혈 전체 ↔ 철결핍성 빈혈)", "Acute pulmonary edema": "부분(급성 폐부종 ↔ 심부전)"}
FULL4 = [t for t, v in MATCH.items() if v == "완전"]
EV12 = {"E_66": "MM:CC_DYSPNEA", "E_64": "MM:CC_DYSPNEA", "E_45": "MM:CC_HEMOPTYSIS", "E_201": "MM:CC_COUGH", "E_14": "MM:CC_CHEST_PAIN", "E_109": "MM:HX_VTE",
        "E_123": "MM:HX_COPD_DIAGNOSED", "E_31": "MM:HX_COPD_DIAGNOSED", "E_79": "MM:HX_RISK_EXPOSURE", "E_191": "MM:HX_RISK_EXPOSURE", "E_159": "MM:CC_SYNCOPE",
        "E_77": "MM:COUGH_SPUTUM_INCREASE"}     # BASE-10A EVMAP(eval_ddxplus_b10a) 그대로 — 시작 시 원본과 대조
H2_TOPK = 3
SEED_A = 20261203


def _check_ev12():
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    import eval_ddxplus_b10a as E10
    if E10.EVMAP != EV12:
        raise SystemExit("EVMAP 불일치")


def _load_set(st):
    import pandas as pd
    if st == "B":
        s = pd.read_csv(EXT / "data" / "compare_sample.csv")
        common = set(pd.read_csv(EXT / "data" / "compare_common_rows.csv").ROW)
        return [dict(ROW=int(r.ROW), AGE=r.AGE, SEX=r.SEX, PATHOLOGY=r.PATHOLOGY, EVIDENCES=r.EVIDENCES, in_common=int(r.ROW) in common) for r in s.itertuples()]
    s = pd.read_csv(OUTD / "devA_sample.csv")
    out = []
    for r in s.itertuples():
        toks = ast.literal_eval(r.EVIDENCES)
        out.append(dict(ROW=int(r.IDX), AGE=r.AGE, SEX=r.SEX, PATHOLOGY=r.PATHOLOGY, EVIDENCES=r.EVIDENCES,
                        in_common=any(t.split("_@_")[0] in EV12 for t in toks)))
    return out


def sample_a():
    import pandas as pd
    a = pd.read_csv(EXT / "data" / "basd_val_holdoutA.zip")
    rnd = random.Random(SEED_A)
    pick = []
    for t in TARGET:
        pick += rnd.sample(sorted(a.index[a.PATHOLOGY == t]), 200)
    pick += rnd.sample(sorted(a.index[~a.PATHOLOGY.isin(list(TARGET))]), 400)
    s = a.loc[pick, ["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]].copy()
    s.insert(0, "IDX", pick)                       # basd_capture_holdoutA.npz 행 번호와 같음(BASE-11 포획 순서 = 파일 순서, 102,532행 라벨 일치 확인됨)
    OUTD.mkdir(parents=True, exist_ok=True)
    s.to_csv(OUTD / "devA_sample.csv", index=False)
    print("devA", len(s))


def predict(st, run):
    import service_b12d as SV
    import suspicion_b12d as B
    _check_ev12()
    rows = _load_set(st)
    od = OUTD / f"{st}_{run}"
    od.mkdir(parents=True, exist_ok=True)
    meta = {"set": st, "run": run, "start": time.strftime("%Y-%m-%d %H:%M:%S"), "knowledge_sha256": B.fingerprint()}
    out = []
    for i, r in enumerate(rows):
        toks = ast.literal_eval(r["EVIDENCES"])
        mm12 = {EV12[t.split("_@_")[0]] for t in toks if t.split("_@_")[0] in EV12}
        o = {"ROW": r["ROW"], "pathology": r["PATHOLOGY"], "in_common": r["in_common"]}
        o.update(SV.run_b11(r["AGE"], r["SEX"], mm12))
        for cond, keys in (("full", None), ("common", set(EV12))):
            if cond == "common" and not r["in_common"]:
                continue
            m = B.map_tokens(toks, keys=keys)
            res = SV.run_b12d(r["AGE"], r["SEX"], m["mm"], m["b12d"])
            o[cond] = {k: res[k] for k in ("R0", "R1", "F1", "R1_state", "R1_fired_b12d")}
            o[cond]["n_used_evidence"] = len(m["used"])
        out.append(o)
        if i % 200 == 0:
            print(st, i, len(rows), flush=True)
    (od / "pred_b12d.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    meta["end"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if st == "B":                                  # D·E·F 재현 대조
        old = [json.loads(x) for x in B11_PRED.read_text(encoding="utf-8").splitlines()]
        bad = [o["ROW"] for o, b in zip(out, old) if o["ROW"] != b["ROW"] or any(o[k] != b[k] for k in ("D", "E", "F"))]
        meta["b11_DEF_reproduced"] = {"n": len(out), "mismatch": len(bad), "rows": bad[:20]}
        (od / "pred_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        if bad or len(old) != len(out):
            print("BASE-11 D·E·F 불일치", len(bad))
            sys.exit(3)
    (od / "pred_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", len(out))


def _basd(st):
    import numpy as np
    files = {"full": EXT / "basd_capture_full.npz", "common": EXT / "basd_capture_common.npz"} if st == "B" else {"full": EXT / "basd_capture_holdoutA.npz"}
    return {c: np.load(f, allow_pickle=False) for c, f in files.items()}


def score(st, run):
    import numpy as np
    sys.path.insert(0, str(EXP / "base11_combo" / "tools"))
    import eval_ddxplus_b11 as E11
    od = OUTD / f"{st}_{run}"
    rows = [json.loads(x) for x in (od / "pred_b12d.jsonl").read_text(encoding="utf-8").splitlines()]
    caps = _basd(st)
    for cond, z in caps.items():
        keys = list(z["patho_keys"])
        if st == "B":
            sub = [r for r in rows if cond == "full" or r["in_common"]]
            idx = range(len(sub))
        else:
            sub, idx = rows, [r["ROW"] for r in rows]
        if len(sub) != len(list(idx)):
            raise SystemExit("BASD 행 수 불일치")
        for r, j in zip(sub, idx):
            if keys[int(z["true"][j])] != r["pathology"]:
                raise SystemExit(f"BASD 순서 불일치 {cond} {r['ROW']}")
            order = np.argsort(-z["final"][j], kind="stable")
            r[f"BASD_{cond}"] = [keys[i] for i in order]
    names = list(TARGET)

    def g_model(rank):
        return [[x] for x in rank]

    def g_mm(cands):
        g = defaultdict(list)
        for c, t in cands:
            g[str(t)].append(C2N.get(c, c))
        return [sorted(g[t]) for t in sorted(g)]

    def g_hybrid(cands, basd, extra=()):
        """H1·H2: tier 순서 유지, tier 안에서 BASD 순위(7조건)로 하나씩, 순위 없는 개념(7조건 밖)은 tier 끝 동률 묶음."""
        pos = {n: i for i, n in enumerate(basd or [])}
        by = defaultdict(list)
        for c, t in list(cands) + [[c, 3] for c in extra]:
            by[int(t)].append(C2N.get(c, c))
        out = []
        for t in sorted(by):
            ranked = sorted([n for n in by[t] if n in pos], key=lambda n: pos[n])
            out += [[n] for n in ranked]
            rest = sorted(n for n in by[t] if n not in pos)
            if rest:
                out.append(rest)
        return out

    def h2_extra(r, cond):
        basd = r.get(f"BASD_{cond}") or []
        have = {c for c, _ in r[cond]["R1"]}
        st_ = r[cond]["R1_state"]
        return [TARGET[n] for n in basd[:H2_TOPK] if n in TARGET and TARGET[n] not in have and st_.get(TARGET[n]) == "INFO_NEEDED"]

    res = {}
    for cond in ("full", "common"):
        sub = [r for r in rows if (cond == "full" or r["in_common"]) and cond in r]
        has_basd = any(f"BASD_{cond}" in r for r in sub)
        meth = {"D": lambda r: g_mm(r["D"]), "E": lambda r: g_mm(r["E"]), "F": lambda r: g_mm(r["F"]),
                "R0": lambda r, c=cond: g_mm(r[c]["R0"]), "R1": lambda r, c=cond: g_mm(r[c]["R1"]), "F1": lambda r, c=cond: g_mm(r[c]["F1"])}
        if has_basd:
            meth.update({"B_BASD": lambda r, c=cond: g_model(r[f"BASD_{c}"]),
                         "H1_R1+BASD순서": lambda r, c=cond: g_hybrid(r[c]["R1"], r[f"BASD_{c}"]),
                         "H2_R1+BASD후보생성": lambda r, c=cond: g_hybrid(r[c]["R1"], r[f"BASD_{c}"], h2_extra(r, c))})
        rc = {}
        for m, gf in meth.items():
            tgt = [r for r in sub if r["pathology"] in TARGET]
            oth = [r for r in sub if r["pathology"] not in TARGET]
            d = {"n_target": len(tgt), "n_other": len(oth)}
            for k in (1, 2, 3):
                h = [E11._topk_tiers(gf(r), {r["pathology"]}, k) for r in tgt]
                d[f"top{k}_expected"] = sum(x[2] for x in h) / len(h)
                d[f"top{k}_pessimistic"] = sum(x[1] for x in h) / len(h)
                d[f"other_alert_any_k{k}"] = sum(E11._topk_tiers(gf(r), set(TARGET), k)[2] for r in oth) / len(oth) if oth else None
            d["target_wrong_common_alert_k3"] = sum(E11._topk_tiers(gf(r), set(TARGET) - {r["pathology"]}, 3)[2] for r in tgt) / len(tgt)
            d["abstain_target"] = sum(1 for r in tgt if not gf(r)) / len(tgt)
            d["abstain_other"] = sum(1 for r in oth if not gf(r)) / len(oth) if oth else None
            d["candidates_per_patient"] = (sum(sum(len(g) for g in gf(r)) for r in sub) / len(sub)) if not m.startswith(("B_",)) else "전체 순위(49)"
            f4 = [r for r in tgt if r["pathology"] in FULL4]
            for k in (1, 3):
                d[f"full4_top{k}_expected"] = sum(E11._topk_tiers(gf(r), {r["pathology"]}, k)[2] for r in f4) / len(f4)
            d["per_condition"] = {t: {"n": len([r for r in tgt if r["pathology"] == t]), "match": MATCH[t],
                                      **{f"top{k}": (lambda xs: sum(xs) / len(xs) if xs else None)([E11._topk_tiers(gf(r), {t}, k)[2] for r in tgt if r["pathology"] == t])
                                         for k in (1, 3)},
                                      "abstain": (lambda xs: sum(xs) / len(xs) if xs else None)([not gf(r) for r in tgt if r["pathology"] == t]),
                                      "false_alert_in_others_k3": (lambda xs: sum(xs) / len(xs) if xs else None)([E11._topk_tiers(gf(r), {t}, 3)[2] for r in oth])}
                                  for t in names}
            rc[m] = d
        fired = defaultdict(int)
        for r in sub:
            for x in r[cond]["R1_fired_b12d"]:
                fired[(x, "target" if r["pathology"] in TARGET else "other", r["pathology"] if r["pathology"] in TARGET else "-")] += 1
        rc["_b12d_rule_fires"] = {f"{a}|{b}|{c}": n for (a, b, c), n in sorted(fired.items())}
        res[cond] = rc
    out = {"set": st, "run": run, "data": ("DDXPlus release_train holdout B(BASE-11 비교 표본, 합성)" if st == "B" else "DDXPlus holdout A 개발 표본(합성)"),
           "match_level": MATCH, "H2_topk": H2_TOPK, "results": res,
           "note": "MedMap 방법은 후보 묶음(tier) 상위 k — 묶음 동률 기대값. H1 = R1 후보 집합에 BASD 순서, H2 = R1 + BASD 상위 3 중 규칙 상태 INFO_NEEDED 질환 tier 3 추가. 부분 대응 질환 숫자는 부분 대응."}
    if st == "B" and B11_SCORE.exists():
        out["b11_reference"] = {c: {m: {k: v for k, v in d.items() if k in ("top1_expected", "top3_expected", "other_alert_any_k3", "abstain_target")}
                                    for m, d in rc.items() if isinstance(d, dict)}
                                for c, rc in json.loads(B11_SCORE.read_text(encoding="utf-8"))["results"].items()}
    (od / "score_b12d.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for cond, rc in res.items():
        for m, d in rc.items():
            if m.startswith("_"):
                continue
            print(cond, m, {k: round(v, 3) for k, v in d.items() if isinstance(v, float) and k in ("top1_expected", "top3_expected", "full4_top3_expected", "abstain_target", "other_alert_any_k3")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sample-a", "predict", "score"])
    ap.add_argument("--set", choices=["A", "B"])
    ap.add_argument("--run")
    a = ap.parse_args()
    if a.mode == "sample-a":
        sample_a()
    elif a.mode == "predict":
        predict(a.set, a.run)
    else:
        score(a.set, a.run)
