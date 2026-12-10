"""BASE-11 실제 환자 평가 — MIMIC-IV Demo 2.2(공개, 개발 자료). 사전 등록 docs/PREREG_B11.md.

단계(서로 다른 프로세스):
  inputs  --run RUN : 입력 생성. 기존 질환 = 같은 환자의 '이전 입원'(퇴원 시각 < 현재 입원 시각) 퇴원 진단 ICD(판단 시점에 이미 있는 기록)만.
                      현재 입원 진단은 읽지 않는다(이전 입원 행만 걸러 읽음). 결과 outputs/mimic/RUN/inputs.jsonl(+sha256)
  predict --run RUN --method M : 예측(정답 파일 열람 차단 · inputs 파일만 읽음 · 동결 대조 실패 시 중단). M = FLAT | M10A | B11(D·E·F·제거 실험 한 프로세스)
  score   --run RUN : 동결 대조 → 정답(현재 입원 ICD) 읽어 채점. 새 질환 = 현재 입원 참조 질환 중 기존 질환이 아닌 것.
판단 시점 T24 = 입원 + 24시간(퇴원이 먼저면 퇴원), 보조 TD = 퇴원 시각. 입력 = 가용 시각(storetime) ≤ 판단 시점 검사(사전 고정 8종)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import defaultdict
from datetime import timedelta
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base10b_general" / "tools"))
import eval_mimic_demo_b10b as EV  # noqa: E402  (BASE-10B 평가 도구 — 입력 규칙·ICD 표·단순 기준 재사용, 무수정)

OUTD = HERE / "outputs" / "mimic"
PROFILE_E = ("MM:COPD", "MM:HEART_FAILURE", "MM:CKD", "MM:T2D")        # 기존 질환 = 복합질환 지식 프로필이 있는 질환(combo_b11.yaml) — 사전 고정
LABELS = EV.LABELS
ABL = ("scope", "contra", "temporal", "refute", "relation")
TIMES = ("T24", "TD")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _freeze_check():
    import subprocess
    p = subprocess.run([sys.executable, "-I", str(HERE / "tools" / "freeze_b11.py"), "--check"], capture_output=True, text=True)
    return p.returncode == 0, json.loads(p.stdout or "{}")


def build_inputs(run):
    import pandas as pd
    ad = pd.read_csv(EV.DATA / "admissions.csv.gz")
    prot = EV.protected_subjects(set(ad.subject_id))
    ad = ad[~ad.subject_id.isin(prot)]
    adm_time = {int(r.hadm_id): (int(r.subject_id), EV._ts(r.admittime), EV._ts(r.dischtime)) for r in ad.itertuples()}
    # 이전 입원 진단만: 각 입원 h 에 대해, 같은 환자의 퇴원 < h 입원 시각 인 입원들의 ICD
    dx = pd.read_csv(EV.DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    reqs10, _, _ = EV.build_requests()                                  # BASE-10B 입력 규칙(퇴원 시점) — 검사 목록 재사용 후 시점별로 다시 자름
    out = []
    for x in reqs10:
        h = x["hadm_id"]
        s, t_adm, t_dis = adm_time[h]
        prior = [h2 for h2, (s2, a2, d2) in adm_time.items() if s2 == s and d2 < t_adm]
        hist = sorted({c for h2 in prior for c in EV.LABELS if any(z.startswith(p) for z in codes[h2] for p in EV.ICD[c])})
        known = [{"concept": c, "since": max(adm_time[h2][2] for h2 in prior if any(z.startswith(p) for z in codes[h2] for p in EV.ICD[c])).isoformat()}
                 for c in hist if c in PROFILE_E]
        for tn, T in (("T24", min(t_adm + timedelta(hours=24), t_dis)), ("TD", t_dis)):
            labs = [lb for lb in x["req"]["labs"] if EV._ts(lb["available_at"]) <= T and EV._ts(lb["collected_at"]) <= T]
            out.append({"hadm_id": h, "subject_id": s, "time": tn, "history_concepts": hist, "n_prior_admissions": len(prior),
                        "req": {**x["req"], "as_of": T.isoformat(), "labs": labs, "known_conditions": known, "working_diagnoses": []}})
    od = OUTD / run
    od.mkdir(parents=True, exist_ok=True)
    p = od / "inputs.jsonl"
    if p.exists():
        raise SystemExit("이미 있음(덮어쓰지 않음)")
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n", encoding="utf-8")
    (od / "inputs.sha256").write_text(_sha(p.read_bytes()), encoding="utf-8")
    print("inputs", len(out), "with_existing", sum(1 for r in out if r["req"]["known_conditions"] and r["time"] == "T24"))


def predict(run, method):
    import builtins
    real_open = builtins.open

    def guard(event, args):
        if event == "open" and args and "diagnoses_icd" in str(args[0]):
            raise PermissionError("정답 파일 열람 차단(예측 단계)")
    sys.addaudithook(guard)
    ok, fz = _freeze_check()
    if not ok:
        print("FREEZE_CHECK_FAILED", fz, file=sys.stderr)
        raise SystemExit(2)
    od = OUTD / run
    inp = od / "inputs.jsonl"
    if _sha(inp.read_bytes()) != (od / "inputs.sha256").read_text().strip():
        raise SystemExit("입력 파일 변경됨")
    rows_in = [json.loads(x) for x in inp.read_text(encoding="utf-8").splitlines()]
    rows = []
    if method == "FLAT":
        for x in rows_in:
            p = EV.flat({**x["req"], "encounter_start": x["req"]["encounter_start"]}, fixed=True)
            rows.append({"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "time": x["time"],
                         "cands": {"A": [[c, 1] for c in sorted(LABELS) if p[c] == "CRITERIA_MET"]}})
    elif method == "M10A":
        sys.path.insert(0, str(EXP / "base10a_general"))
        import b09paths  # noqa: F401
        import service_b09 as S
        for i, x in enumerate(rows_in):
            rq = {k: v for k, v in x["req"].items() if k != "known_conditions"}
            rq["working_diagnoses"] = [{"label": v, "entered_at": rq["as_of"]} for v in LABELS.values()]
            v, r, blocked = S._run(S.to_case(json.loads(json.dumps(rq))))
            lab2c = {lb: c for c, lb in LABELS.items()}
            met = sorted(lab2c[b["label"]] for b in (v or {}).get("reviews", []) if b["label"] in lab2c and str(b["existence"]["status"]).startswith(("CRITERIA_MET", "CHRONICITY_CRITERIA_MET")))
            rows.append({"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "time": x["time"], "cands": {"C": [[c, 1] for c in met]}})
            if i % 100 == 0:
                print(method, i, len(rows_in), flush=True)
    elif method == "B11":
        sys.path.insert(0, str(HERE))
        import b11paths  # noqa: F401
        import service_b11 as S
        import suspicion_b10b as Q10
        import suspicion_b11 as Q11
        for i, x in enumerate(rows_in):
            req = S.eval_request(json.loads(json.dumps(x["req"])))
            case = S.S.to_case(req)
            v, r, blocked = S.S._run(case)
            ex = S._existence(v, r)
            sd, _ = S.analyze(v, r, case, req, fix=False, info=False)
            se, cf = S.analyze(v, r, case, req, fix=True, info=True)
            c = {"D": [[z["concept"], z["tier"]] for z in Q10.candidates(sd, ex)], "E": [[z["concept"], z["tier"]] for z in Q11.candidates(se, ex)],
                 "F": [[z["concept"], z["tier"], z["rank"]] for z in cf["candidates"]]}
            for a in ABL:
                _, ca = S.analyze(v, r, case, req, fix=True, ablate=(a,), info=False)
                c[f"F-{a}"] = [[z["concept"], z["tier"], z["rank"]] for z in ca["candidates"]]
            rows.append({"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "time": x["time"], "existing": [e["concept"] for e in cf["existing"]],
                         "cands": c, "n_info_F": len(cf.get("information") or []), "n_info_changes_F": sum(z["changes_decision"] for z in cf.get("information") or []),
                         "n_actions_E": sum(len(s["actions"]) for s in se.values()), "tiers_F": {z["concept"]: z["tier"] for z in cf["candidates"] + cf["not_candidates"]},
                         "susp_E": {k: s["state"] for k, s in se.items()}})
            if i % 100 == 0:
                print(method, i, len(rows_in), flush=True)
    else:
        raise SystemExit(f"방법 {method} 없음")
    p = od / f"pred_{method}.jsonl"
    if p.exists():
        raise SystemExit("이미 있음(덮어쓰지 않음)")
    with real_open(p, "w", encoding="utf-8") as f:
        for r_ in rows:
            f.write(json.dumps(r_, ensure_ascii=False) + "\n")
    (od / f"pred_{method}.meta.json").write_text(json.dumps({"sha256": _sha(p.read_bytes()), "freeze": fz.get("digest"), "inputs_sha256": _sha(inp.read_bytes()),
                                                             "n": len(rows)}, ensure_ascii=False), encoding="utf-8")
    print("written", method, len(rows))


def _topk(cands, pos, k):
    """묶음 순위(낙관·비관·기대). cands = [(concept, tier_rank)] — tier 값이 같으면 동률."""
    tiers = defaultdict(list)
    for c in cands:
        tiers[c[1]].append(c[0])
    slots, pn, opt, pes = k, 1.0, False, False
    for t in sorted(tiers, key=str):
        g = tiers[t]
        npos = sum(c in pos for c in g)
        if slots <= 0:
            break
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


def _boot(by_s, fn, n=2000, seed=20261202):
    rnd = random.Random(seed)
    subs = sorted(by_s)
    vals = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by_s[s]]
        v = fn(smp)
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)]


def _norm_tier(m, c):
    """후보 순위 키 = 묶음(tier)만 — F 는 T1<T2<T3, 그 밖은 1(기준 충족)<2(의심 근거). 묶음 안은 모든 방법에서 동률(기대값·비관·낙관)로 같게 처리."""
    return (c[0], str(c[1]))


def score(run):
    ok, fz = _freeze_check()
    if not ok:
        print("FREEZE_CHECK_FAILED — 정답 읽기 전 중단", fz, file=sys.stderr)
        raise SystemExit(2)
    od = OUTD / run
    preds = {}
    for m in ("FLAT", "M10A", "B11"):
        p, mp = od / f"pred_{m}.jsonl", od / f"pred_{m}.meta.json"
        if not p.exists():
            raise SystemExit(f"예측 없음 {m}")
        meta = json.loads(mp.read_text())
        if meta["sha256"] != _sha(p.read_bytes()) or meta["freeze"] != fz.get("digest") or meta["inputs_sha256"] != _sha((od / "inputs.jsonl").read_bytes()):
            raise SystemExit(f"예측 검증 실패 {m}")
        for r in map(json.loads, p.read_text(encoding="utf-8").splitlines()):
            preds.setdefault((r["hadm_id"], r["time"]), {}).update({"_s": r["subject_id"], **{k: v for k, v in r["cands"].items()},
                                                                   **({"_existing": r["existing"], "_info": r["n_info_F"], "_info_ch": r["n_info_changes_F"],
                                                                       "_actE": r["n_actions_E"]} if m == "B11" else {})})
    inputs = {(r["hadm_id"], r["time"]): r for r in map(json.loads, (od / "inputs.jsonl").read_text(encoding="utf-8").splitlines())}
    import pandas as pd
    dx = pd.read_csv(EV.DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    methods = ["A", "C", "D", "E", "F"] + [f"F-{a}" for a in ABL]
    out = {"run": run, "freeze": fz.get("digest"), "data_status": "개발 자료(MIMIC Demo — 이전 단계에서 노출)", "reference": "현재 입원 퇴원 진단 ICD 중 이전 입원 기록에 없던 질환(코드 기반 — 의사 확정 진단 아님)",
           "results": {}}
    for tn in TIMES:
        keys = [k for k in inputs if k[1] == tn and inputs[k]["req"]["known_conditions"]]       # 평가 대상: 기존 질환(프로필 질환) 이 있는 입원
        res = {}
        for m in methods:
            pairs, per = [], []
            for k in keys:
                p, x = preds[k], inputs[k]
                ex = set(x["history_concepts"]) | set(p.get("_existing") or [])
                pos = {c for c in LABELS if c not in ex and any(z.startswith(q) for z in codes[k[0]] for q in EV.ICD[c])}
                cl = [_norm_tier(m, c) for c in p.get(m, []) if c[0] not in ex]
                cs = {c[0] for c in cl}
                elig = [c for c in LABELS if c not in ex]
                per.append({"s": p["_s"], "pos": pos, "cands": cl, "n": len(cl), "elig": elig})
                for c in elig:
                    pairs.append((p["_s"], c in pos, c in cs))
            byS = defaultdict(list)
            for s, y, c in pairs:
                byS[s].append((y, c))

            def sens(xs):
                d = [c for y, c in xs if y]
                return sum(d) / len(d) if d else None

            def fa(xs):
                d = [c for y, c in xs if not y]
                return sum(d) / len(d) if d else None

            def prec(xs):
                d = [y for y, c in xs if c]
                return sum(d) / len(d) if d else None
            xs = [(y, c) for _, y, c in pairs]
            withpos = [q for q in per if q["pos"]]
            tk = {}
            for kk in (1, 3):
                hits = [_topk(q["cands"], q["pos"], kk) for q in withpos]
                tk[f"top{kk}"] = {"expected": sum(h[2] for h in hits) / len(hits) if hits else None, "pessimistic": sum(h[1] for h in hits) / len(hits) if hits else None,
                                  "optimistic": sum(h[0] for h in hits) / len(hits) if hits else None}
            # 같은 후보 개수(k=1,2) 에서 새 질환 탐지(입원별 상위 k 후보 — 동률은 기대값)
            same_k = {}
            for kk in (1, 2):
                hits = []
                for q in per:
                    for c in q["pos"]:
                        o = _topk(q["cands"], {c}, kk)
                        hits.append(o[2])
                same_k[f"k{kk}"] = sum(hits) / len(hits) if hits else None
            res[m] = {"n_admissions": len(keys), "n_patients": len({p["s"] for p in per}), "n_new_disease_pairs": sum(y for y in (y for _, y, _ in pairs)),
                      "new_disease_inclusion": sens(xs), "ci95_inclusion": _boot(byS, sens), "miss_rate": (lambda v: None if v is None else 1 - v)(sens(xs)),
                      "ref_negative_alert_rate": fa(xs), "ci95_alert": _boot(byS, fa), "candidate_precision": prec(xs),
                      "candidates_per_admission": sum(q["n"] for q in per) / len(per) if per else None, **tk, "same_k_detection": same_k,
                      "info_items_per_admission": (sum(preds[k].get("_info", 0) for k in keys) / len(keys)) if m == "F" else None,
                      "info_items_changing_decision_per_admission": (sum(preds[k].get("_info_ch", 0) for k in keys) / len(keys)) if m == "F" else None,
                      "suspicion_actions_per_admission_E": (sum(preds[k].get("_actE", 0) for k in keys) / len(keys)) if m == "E" else None}
        res["applicability"] = {"admissions_total": len([k for k in inputs if k[1] == tn]), "with_existing_profile_disease": len(keys)}
        out["results"][tn] = res
    (od / "score_b11.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for tn in TIMES:
        r = out["results"][tn]
        print(tn, r["applicability"])
        for m in methods:
            x = r[m]
            print(f"  {m:10s} incl {x['new_disease_inclusion'] if x['new_disease_inclusion'] is None else round(x['new_disease_inclusion'], 3)} "
                  f"FA {round(x['ref_negative_alert_rate'] or 0, 3)} prec {x['candidate_precision'] if x['candidate_precision'] is None else round(x['candidate_precision'], 3)} "
                  f"cand/adm {round(x['candidates_per_admission'], 2)} k1 {x['same_k_detection']['k1']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["inputs", "predict", "score"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--method", default="B11")
    a = ap.parse_args()
    {"inputs": lambda: build_inputs(a.run), "predict": lambda: predict(a.run, a.method), "score": lambda: score(a.run)}[a.mode]()
