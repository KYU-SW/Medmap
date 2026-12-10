"""BASE-18 트랙 5·6 — 후보 생성(DiagAgent-7B, 같은 단계 조건 A 출력) + 의료 지식·그래프 검증으로 복합질환(H1/H2/H3/H5) 판단(DiagBench 공개, 2026-12-04).

배경: g1 에서 지식 후보(소견→DisMech 표현형)가 빠진 질환에 닿는 경우가 복합질환 418건 중 20건 → 후보 생성이 병목.
설계: 학습 모델(DiagAgent)이 후보를 만들고, 의료 지식(DisMech 표현형·빈도·기전)이 '의사 판단과 함께 존재(H3)'를 검증.
같은 단계 = 마지막 진단 직전 단계(의사 판단 D_t 와 DiagAgent 현재 진단 A_t 가 같은 관측에서 나옴). 정답(최종 진단)은 평가에만.
방법:
  H1_DOCTOR      : 의사 판단만
  H2_DIAGAGENT   : DiagAgent 현재 진단으로 교체(독립 CDSS)
  MERGE          : 의사 판단 + DiagAgent 성분 중 의사 판단과 다른 것 전부 추가(단순 결합)
  KG_VERIFY      : DiagAgent 성분 c 를 추가하려면 c 가 DisMech 질환이고, 의사 판단 질환으로 설명 안 되는 양성 소견을 c 의 표현형이 λ개 이상 설명하며,
                   c 의 필수/매우 흔함 표현형이 음성으로 확인되지 않아야 함. c 가 지식에 없으면 추가 보류(H5).
  KG_VERIFY_OPEN : 위와 같되 c 가 지식에 없으면 추가(지식 없음 ≠ 반대 근거 — 비교용)
  MECH_VERIFY    : KG_VERIFY + c 의 기전(GO) 이 의사 판단 기전과 겹침 ≤ θ(다른 기전 = 동시 존재 근거)
λ·θ 는 사전 고정(λ=1, θ=0.3) — DiagAgent DEV 출력이 생기면 DEV 로 재선정해 별도 보고.
지표(v3 엄격 판정, 성분 단위): 복합질환 추가 질환 정확 제시 · 기존(의사) 유지 · 조합 완전 일치 · 다중 P/R/F1 · 단일 질환 사례 잘못된 추가율.
출력: outputs/g/hybrid_compare.json
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
sys.path.insert(0, str(HERE.parent / "base17_eval" / "tools"))
import d2_judge as J  # noqa: E402
import d4_dismech_kb as DK  # noqa: E402
import g0_multidx_truth as G0  # noqa: E402
import g1_graph_compare as G1  # noqa: E402

DA = HERE.parent / "base17_eval" / "outputs" / "diagagent"
OUT = HERE / "outputs" / "g"
LAM, THETA = 1, 0.3


def main():
    V = J.V()
    KB = DK.build()
    kb, c2k = KB["kb"], KB["cui2dis"]
    MI = G1.mech_index()
    anc = V["hp_anc"]
    hp_rel = lambda a, b: a == b or b in anc.get(a, ()) or a in anc.get(b, ())
    truth = {json.loads(x)["note_id"]: json.loads(x) for x in (OUT / "multidx_truth_public.jsonl").read_text().splitlines()}
    raw = {}
    for s in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{s}.json").read_text(encoding="utf-8")))
    res = {"doc": __doc__.split("출력:")[0].strip(), "splits": {}}
    for split in ("EVAL", "DEV"):
        f = DA / f"diagagent_EXAM_{split}.jsonl"
        if not f.exists():
            continue
        ex = {}
        for x in f.read_text().splitlines():
            o = json.loads(x)
            if o.get("step") is not None:
                ex[(o["note_id"], o["step"])] = o
        rows = []
        for nid, t in truth.items():
            if t["split"] != split:
                continue
            c = raw[nid]
            steps = J.D1.steps_of(c)
            if len(steps) < 2:
                continue
            e = ex.get((nid, len(steps) - 2))
            if e is None:
                continue
            A = (e["parsed"] or {}).get("current_dx") or (e["parsed"] or {}).get("final_dx") or ""
            Dt = steps[-2]["dx"]
            gcomps = [x["text"] for x in t["components"] if x["dis"]]
            if not gcomps:
                continue
            if not t["is_multi"]:
                gcomps = gcomps[:1]
            a_parts = [p for p in G0.components(A)[0] if p]
            new = [p for p in a_parts if not J.dx_match_v3(p, Dt) and not J.dx_match_v3(Dt, p)]
            pos, neg, posc = None, None, None
            cum = J.D1.extract(c.get("case_summary", ""), V)
            for st in steps[:-1]:
                cum += J.D1.extract(st["result"], V) + J.D1.lab_findings(st["result"], V)
            pos = {h for cs, n, u in cum for cc in cs if cc in V["find"] and not n and not u for h in V["cui2hp"].get(cc, ())}
            neg = {h for cs, n, u in cum for cc in cs if cc in V["find"] and n for h in V["cui2hp"].get(cc, ())}

            def keys_of(text):
                cs = {cc for cs_, n, u in J.D1.extract(text, V) for cc in cs_ if cc in V["dis"] and not n}
                return {k for cc in cs for k in c2k.get(cc, ())}
            Dk = keys_of(Dt)
            Dgo = set().union(*[MI.get(k, {}).get("go", set()) for k in Dk]) if Dk else set()
            unexpl = {h for h in pos if not any(hp_rel(p["hp"], h) for k in Dk for p in kb[k]["phenotypes"])}
            verdict = {}
            for p in new:
                ks = keys_of(p)
                if not ks:
                    verdict[p] = {"known": False}
                    continue
                cov = max(sum(any(hp_rel(ph["hp"], h) for ph in kb[k]["phenotypes"]) for h in unexpl) for k in ks)
                opp = max(sum(any(hp_rel(ph["hp"], h) for h in neg) for ph in kb[k]["phenotypes"] if ph["freq"] in G1.STRONG) for k in ks)
                kgo = set().union(*[MI.get(k, {}).get("go", set()) for k in ks])
                jac = len(kgo & Dgo) / len(kgo | Dgo) if (kgo | Dgo) else 1.0
                verdict[p] = {"known": True, "cov": cov, "opp": opp, "jac": jac}
            rows.append({"id": nid, "multi": t["is_multi"], "Dt": Dt, "A": A, "new": new, "verdict": verdict, "gcomps": gcomps})

        def evaluate(pick):
            tp = fp = fn = 0
            add_ok, keep, exact, single_fa, added_any = [], [], [], [], []
            for r in rows:
                out = pick(r)
                m = [any(J.dx_match_v3(o, g) for o in out) for g in r["gcomps"]]
                extra = [o for o in out if not any(J.dx_match_v3(o, g) for g in r["gcomps"])]
                tp += sum(m)
                fn += len(m) - sum(m)
                fp += len(extra)
                adds = [o for o in out if o != r["Dt"]]
                d_m = [J.dx_match_v3(r["Dt"], g) for g in r["gcomps"]]
                if r["multi"]:
                    need = [g for g, ok in zip(r["gcomps"], d_m) if not ok]
                    add_ok.append(bool(need) and any(J.dx_match_v3(a, g) for a in adds for g in need))
                    keep.append(any(d_m) and r["Dt"] in out)
                    exact.append(all(m) and not extra)
                    added_any.append(bool(adds))
                else:
                    single_fa.append(bool(adds) and r["Dt"] in out)
            pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
            return {"additional_exact(multi)": float(np.mean(add_ok)) if add_ok else None, "added_any(multi)": float(np.mean(added_any)) if added_any else None,
                    "keep_doctor_when_correct(multi)": float(np.mean(keep)) if keep else None, "combination_exact(multi)": float(np.mean(exact)) if exact else None,
                    "false_add_single": float(np.mean(single_fa)) if single_fa else None, "multi_P": pr, "multi_R": rc, "multi_F1": 2 * pr * rc / max(pr + rc, 1e-9)}
        ok = lambda v, open_=False: (v["known"] and v["cov"] >= LAM and v["opp"] == 0) or (open_ and not v["known"])
        M = {
            "H1_DOCTOR": lambda r: [r["Dt"]],
            "H2_DIAGAGENT": lambda r: [p for p in G0.components(r["A"])[0] if p] or [r["Dt"]],
            "MERGE": lambda r: [r["Dt"]] + r["new"],
            "KG_VERIFY": lambda r: [r["Dt"]] + [p for p in r["new"] if ok(r["verdict"][p])],
            "KG_VERIFY_OPEN": lambda r: [r["Dt"]] + [p for p in r["new"] if ok(r["verdict"][p], True)],
            "MECH_VERIFY": lambda r: [r["Dt"]] + [p for p in r["new"] if ok(r["verdict"][p]) and r["verdict"][p]["jac"] <= THETA],
        }
        sp = {"n_cases": len(rows), "n_multi": sum(r["multi"] for r in rows), "frac_DiagAgent_new_component": float(np.mean([bool(r["new"]) for r in rows])),
              "frac_new_component_in_knowledge": float(np.mean([v["known"] for r in rows for v in r["verdict"].values()])) if any(r["verdict"] for r in rows) else None,
              "methods": {k: evaluate(f_) for k, f_ in M.items()}}
        res["splits"][split] = sp
        print(split, sp["n_cases"], sp["n_multi"], {k: (round(v["additional_exact(multi)"] or 0, 3), round(v["false_add_single"] or 0, 3), round(v["multi_F1"], 3)) for k, v in sp["methods"].items()}, flush=True)
    (OUT / "hybrid_compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
