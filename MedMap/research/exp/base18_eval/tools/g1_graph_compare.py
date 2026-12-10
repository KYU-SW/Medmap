"""BASE-18 트랙 5·6 — 환자별 그래프 복합질환 알고리즘 G0~G8 비교(DiagBench 공개 PMC·MTSamples, 2026-12-04).

같은 지식(DisMech 표현형·빈도 범주·감별·기전(GO)·방향 관계 + HSDN 문헌 연관)·같은 환자 정보(사례 요약 + 마지막 진단 직전까지 기록된 검사 결과)·
같은 의사 판단(기록된 마지막 'Current diagnosis')으로 질환 집합을 출력한다. 최종 진단은 평가 정답으로만 사용(g0 복합질환 정답 r2).
질환 단위 = DisMech 질환(UMLS 문자열 완전 일치로 연결). 의사 판단이 DisMech 에 없으면 그 사례는 '지식 없음'(판단 보류) 으로 집계.
알고리즘:
  G0  그래프 없음: 의사 판단만 유지(추가 없음) / G0b 표현형 일치 수 1위 단일 질환
  G1  활성 부분 그래프 단순 결합(EXP-DO-04 구조 축약): 의사 판단 + 표현형 일치 ≥ m 인 질환 상위 1개 결합(합치기만, 경쟁·제약 없음)
  G2  가중 최소 설명 집합(탐욕): 의사 판단으로 설명 안 되는 양성 소견을 가장 많이 새로 설명하는 질환을 이득 ≥ λ 일 때만 추가(질환당 비용 1)
  G3  Noisy-OR(BASE-17 H1 대 H3): 빈도 범주가 있는 표현형만 사용, 범주 확률 = HPO 공식 구간 중앙값(가정, 명시) · 누출 ε · 크기 벌점 λ, {의사}·{의사+c} 비교
  G4  관계 종류·방향 그래프 탐색: 소견→표현형(지지)·소견→HSDN(연관)·의사 판단→DisMech 감별(감별) 점수 전파, 차수 정규화 유무 비교
  G5  병태생리 경로: 질환→기전→표현형 경로로 '설명 안 되는 소견'을 설명하는 후보 중 의사 판단과 기전(GO) 겹침이 적은 후보(다른 기전) 추가
  G6  인자 그래프 + 명시 제약: DisMech 에 상호 배제 등 명시 제약 없음 → 공유 소견 1회 계산 Noisy-OR 와 수학적으로 같음(G3 와 동일, 별도 효과 주장 안 함)
  G7  시간 동적 그래프: 단계마다 새 검사 결과로 갱신, 추가된 질환은 반대 근거(필수/매우 흔함 표현형 음성)가 나오면 철회 — 같은 정보의 단순 누적(G2 마지막 단계)과 비교
  G8  효과 확인된 구성 결합(DEV 결과로 선택, EVAL 에서 단독과 비교)
문턱·매개변수(m, λ, ε, θ, τ)는 DEV 에서만(복합질환 F1 최대). 같은 '추가 비율'(경고량) 곡선도 보고.
출력: outputs/g/graph_compare.json
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base17_eval" / "tools"))
import d2_judge as J  # noqa: E402
import d4_dismech_kb as DK  # noqa: E402

OUT = HERE / "outputs" / "g"
DMD = Path.home() / "medmap" / "data" / "dismech" / "raw" / "dismech" / "kb" / "disorders"
BAND = {"OBLIGATE": 1.0, "VERY_FREQUENT": 0.895, "FREQUENT": 0.545, "OCCASIONAL": 0.17, "VERY_RARE": 0.025}
STRONG = {"OBLIGATE", "VERY_FREQUENT"}


def mech_index():
    """질환 키 → {GO 집합, 표현형 이름 → 그 표현형에 닿는 기전 노드들의 GO 집합}."""
    out = {}
    for f in sorted(DMD.glob("*.yaml")):
        try:
            d = yaml.safe_load(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(d, dict):
            continue
        nodes = {(n or {}).get("name", "").lower(): n for n in d.get("pathophysiology") or [] if isinstance(n, dict)}
        go = {}
        for nm, n in nodes.items():
            go[nm] = {(b.get("term") or {}).get("id") for b in (n.get("biological_processes") or []) if isinstance(b, dict) and (b.get("term") or {}).get("id")}
        # 역방향: 표현형 이름 → 상류 기전 노드(최대 4단계)
        parents = defaultdict(set)
        for nm, n in nodes.items():
            for t in n.get("downstream") or []:
                if isinstance(t, dict) and t.get("target"):
                    parents[t["target"].lower()].add(nm)
        ph2go = {}
        for p in d.get("phenotypes") or []:
            pn = (p or {}).get("name", "").lower()
            seen, fr = set(), {pn}
            for _ in range(4):
                nx = set()
                for x in fr:
                    nx |= parents.get(x, set())
                nx -= seen
                seen |= nx
                fr = nx
            ph2go[pn] = set().union(*[go.get(s, set()) for s in seen]) if seen else set()
        out[f.stem] = {"go": set().union(*go.values()) if go else set(), "ph2go": ph2go}
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    V = J.V()
    KB = DK.build()
    kb, c2k = KB["kb"], KB["cui2dis"]
    MI = mech_index()
    anc = V["hp_anc"]
    hp_rel = lambda a, b: a == b or b in anc.get(a, ()) or a in anc.get(b, ())
    # HP → 질환 키 색인(표현형 HP 와 그 상위 3단계)
    hp2k = defaultdict(set)
    for k, v in kb.items():
        for p in v["phenotypes"]:
            for h in anc.get(p["hp"], {p["hp"]}) | {p["hp"]}:
                hp2k[h].add(k)
    truth = {json.loads(x)["note_id"]: json.loads(x) for x in (OUT / "multidx_truth_public.jsonl").read_text().splitlines()}
    raw = {}
    for src in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))

    def keys_of(text):
        cs = {c for cs_, n, u in J.D1.extract(text, V) for c in cs_ if c in V["dis"] and not n}
        return {k for c in cs for k in c2k.get(c, ())}

    def evidence(case, upto):
        steps = J.D1.steps_of(case)
        cum = J.D1.extract(case.get("case_summary", ""), V)
        for st in steps[:upto]:
            cum += J.D1.extract(st["result"], V) + J.D1.lab_findings(st["result"], V)
        pos = {h for cs, n, u in cum for c in cs if c in V["find"] and not n and not u for h in V["cui2hp"].get(c, ())}
        neg = {h for cs, n, u in cum for c in cs if c in V["find"] and n for h in V["cui2hp"].get(c, ())}
        posc = {c for cs, n, u in cum for c in cs if c in V["find"] and not n and not u}
        return pos, neg, posc

    def explains(k, h):
        return any(hp_rel(p["hp"], h) for p in kb[k]["phenotypes"])

    def oppose(k, neg):
        return sum(any(hp_rel(p["hp"], h) for h in neg) for p in kb[k]["phenotypes"] if p["freq"] in STRONG)

    def cands(pos):
        c = Counter()
        for h in pos:
            for k in hp2k.get(h, ()):
                c[k] += 1
        return c

    def match_comp(keys, comp_text, comp_cuis):
        for k in keys:
            if set(kb[k]["cuis"]) & set(comp_cuis):
                return True
            if any(J.dx_match_v3(n, comp_text) for n in kb[k]["names"][:3]):
                return True
        return False

    # 사례 준비
    cases = []
    for nid, t in truth.items():
        c = raw.get(nid)
        steps = J.D1.steps_of(c)
        if len(steps) < 2:
            continue
        D = keys_of(steps[-2]["dx"])                       # 마지막 진단 직전 단계의 기록된 판단(의사 판단)
        comps = [x for x in t["components"] if x["dis"]] if t["is_multi"] else [x for x in t["components"] if x["dis"]][:1]
        if not comps:
            continue
        pos, neg, posc = evidence(c, len(steps) - 1)
        cases.append({"id": nid, "split": t["split"], "multi": t["is_multi"], "D": D, "comps": comps, "pos": pos, "neg": neg, "posc": posc, "steps": len(steps), "case": c})
    print("cases", len(cases), "with doctor in DisMech", sum(bool(x["D"]) for x in cases), flush=True)

    def g_union(x, m):
        cc = cands(x["pos"])
        add = [k for k, v in cc.most_common(20) if k not in x["D"] and v >= m][:1]
        return set(x["D"]) | set(add), add

    def g_cover(x, lam, pos=None, D=None):
        pos = x["pos"] if pos is None else pos
        D = set(x["D"]) if D is None else set(D)
        unexpl = {h for h in pos if not any(explains(k, h) for k in D)}
        added = []
        for _ in range(2):
            cc = Counter()
            for h in unexpl:
                for k in hp2k.get(h, ()):
                    if k not in D:
                        cc[k] += 1
            if not cc:
                break
            k, g = cc.most_common(1)[0]
            if g < lam:
                break
            D.add(k)
            added.append(k)
            unexpl = {h for h in unexpl if not explains(k, h)}
        return D, added

    def ll(keys, pos, neg, eps):
        s = 0.0
        hs = [(h, True) for h in pos] + [(h, False) for h in neg]
        for h, y in hs:
            q = 1 - eps
            for k in keys:
                for p in kb[k]["phenotypes"]:
                    if p["freq"] in BAND and hp_rel(p["hp"], h):
                        q *= (1 - BAND[p["freq"]])
                        break
            pr = 1 - q
            s += math.log(max(pr if y else 1 - pr, 1e-6))
        return s

    def g_noisyor(x, eps, lam):
        base = ll(x["D"], x["pos"], x["neg"], eps)
        best, bk = base, None
        for k, _ in cands(x["pos"]).most_common(15):
            if k in x["D"]:
                continue
            v = ll(set(x["D"]) | {k}, x["pos"], x["neg"], eps) - lam
            if v > best:
                best, bk = v, k
        return (set(x["D"]) | ({bk} if bk else set())), ([bk] if bk else [])

    def g_search(x, alpha, tau, norm):
        sc = Counter()
        for h in x["pos"]:
            for k in hp2k.get(h, ()):
                sc[k] += 1.0
        for d, syms in V["hsdn"].items():
            n = len(syms & x["posc"])
            if n:
                for k in c2k.get(d, ()):
                    sc[k] += alpha * n
        for k0 in x["D"]:
            for dn in kb[k0]["differentials"]:
                for c in V["lex"].get(tuple(J.D1.TOK.findall(str(dn).lower()))) or ():
                    for k in c2k.get(c, ()):
                        sc[k] += 1.0
        if norm:
            sc = Counter({k: v / math.sqrt(max(len(kb[k]["phenotypes"]), 1)) for k, v in sc.items()})
        add = [k for k, v in sc.most_common(10) if k not in x["D"] and v >= tau][:1]
        return set(x["D"]) | set(add), add

    def g_mech(x, theta, lam):
        Dgo = set().union(*[MI.get(k, {}).get("go", set()) for k in x["D"]]) if x["D"] else set()
        unexpl = {h for h in x["pos"] if not any(explains(k, h) for k in x["D"])}
        cc = Counter()
        for h in unexpl:
            for k in hp2k.get(h, ()):
                if k not in x["D"]:
                    cc[k] += 1
        for k, g in cc.most_common(10):
            if g < lam:
                break
            kgo = MI.get(k, {}).get("go", set())
            jac = len(kgo & Dgo) / len(kgo | Dgo) if (kgo | Dgo) else 1.0
            if jac <= theta:                               # 의사 판단과 다른 기전 → 동시 존재(H3) 후보
                return set(x["D"]) | {k}, [k]
        return set(x["D"]), []

    def g_temporal(x, lam):
        c, D, added = x["case"], set(x["D"]), []
        for t in range(1, x["steps"]):
            pos, neg, _ = evidence(c, t)
            Dn, add = g_cover({"pos": pos, "D": D}, lam)
            for k in add:
                added.append(k)
            D = Dn
            for k in list(added):                        # 정정·철회: 반대 근거 생기면 추가 질환 철회
                if oppose(k, neg):
                    D.discard(k)
                    added.remove(k)
        return D, added

    def score(sel, cs):
        tp = fp = fn = 0
        add_ok, add_any, keep, exact, single_fa = [], [], [], [], []
        for x, (S, add) in zip(cs, sel):
            comps = x["comps"]
            m = [match_comp(S, c["text"], c["dis"]) for c in comps]
            d_m = [match_comp(x["D"], c["text"], c["dis"]) for c in comps]
            extra = [k for k in S if not any(match_comp([k], c["text"], c["dis"]) for c in comps)]
            tp += sum(m)
            fn += len(m) - sum(m)
            fp += len(extra)
            if x["multi"]:
                need = [i for i, ok in enumerate(d_m) if not ok]
                add_ok.append(bool(need) and any(match_comp(add, comps[i]["text"], comps[i]["dis"]) for i in need))
                add_any.append(bool(add))
                keep.append(any(d_m) and any(m[i] for i, ok in enumerate(d_m) if ok))
                exact.append(all(m) and not extra)
            else:
                single_fa.append(bool(add))
        pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        return {"additional_exact(multi)": float(np.mean(add_ok)) if add_ok else None, "added_any(multi)": float(np.mean(add_any)) if add_any else None,
                "keep_existing(multi, doctor matched)": float(np.mean(keep)) if keep else None, "combination_exact(multi)": float(np.mean(exact)) if exact else None,
                "false_add_single": float(np.mean(single_fa)) if single_fa else None, "multi_P": pr, "multi_R": rc, "multi_F1": 2 * pr * rc / max(pr + rc, 1e-9)}

    dev = [x for x in cases if x["split"] == "DEV" and x["D"]]
    ev = [x for x in cases if x["split"] == "EVAL" and x["D"]]
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_cases": len(cases), "n_doctor_in_dismech": {"DEV": len(dev), "EVAL": len(ev)},
           "n_multi_EVAL": sum(x["multi"] for x in ev), "algorithms": {}, "tuned": {}}
    ALG = {
        "G1_union": (g_union, [{"m": m} for m in (1, 2, 3, 4, 6)]),
        "G2_mincover": (g_cover, [{"lam": l} for l in (1, 2, 3, 4)]),
        "G3_noisyor": (g_noisyor, [{"eps": e, "lam": l} for e in (0.01, 0.05) for l in (0.5, 1.0, 2.0, 4.0)]),
        "G4_search_raw": (lambda x, alpha, tau: g_search(x, alpha, tau, False), [{"alpha": a, "tau": t} for a in (0.0, 0.2) for t in (2, 3, 5, 8)]),
        "G4_search_degnorm": (lambda x, alpha, tau: g_search(x, alpha, tau, True), [{"alpha": a, "tau": t} for a in (0.0, 0.2) for t in (0.5, 0.8, 1.2, 2.0)]),
        "G5_mechanism": (g_mech, [{"theta": th, "lam": l} for th in (0.1, 0.3, 0.6) for l in (1, 2, 3)]),
        "G7_temporal": (g_temporal, [{"lam": l} for l in (1, 2, 3)]),
    }
    res["algorithms"]["G0_doctor_only"] = {"EVAL": score([(set(x["D"]), []) for x in ev], ev)}
    best_cfg = {}
    for name, (fn, grid) in ALG.items():
        curve = []
        best = None
        for g in grid:
            sd = score([fn(x, **g) for x in dev], dev)
            if best is None or sd["multi_F1"] > best[1]["multi_F1"]:
                best = (g, sd)
        se = score([fn(x, **best[0]) for x in ev], ev)
        for g in grid:                                     # 같은 추가 비율 비교용 곡선(EVAL, 매개변수별)
            s = score([fn(x, **g) for x in ev], ev)
            curve.append({"param": g, "added_any(multi)": s["added_any(multi)"], "false_add_single": s["false_add_single"], "additional_exact(multi)": s["additional_exact(multi)"]})
        res["algorithms"][name] = {"param_DEV": best[0], "DEV": best[1], "EVAL": se, "curve_EVAL": curve}
        best_cfg[name] = best[0]
        print(name, best[0], {k: (round(v, 3) if isinstance(v, float) else v) for k, v in se.items()}, flush=True)
        (OUT / "graph_compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=list))
    res["algorithms"]["G6_factor_graph"] = {"note": "명시 제약(상호 배제 등)이 DisMech 에 없어 공유 소견 1회 계산 Noisy-OR(G3)와 수학적으로 동일 — G3 결과로 대체, 별도 효과 주장 안 함"}
    # G8: DEV 에서 F1 이 가장 높은 두 단독 알고리즘의 합집합(추가 후보 중 둘 다 동의할 때만 = 교집합, 둘 중 하나 = 합집합) 비교
    order = sorted(ALG, key=lambda n: -res["algorithms"][n]["DEV"]["multi_F1"])[:2]
    a, b = order
    for mode in ("AND", "OR"):
        def comb(x, mode=mode):
            Sa, aa = ALG[a][0](x, **best_cfg[a])
            Sb, ab = ALG[b][0](x, **best_cfg[b])
            add = [k for k in aa if k in ab] if mode == "AND" else list(dict.fromkeys(aa + ab))[:1]
            return set(x["D"]) | set(add), add
        res["algorithms"][f"G8_{a}+{b}_{mode}"] = {"DEV": score([comb(x) for x in dev], dev), "EVAL": score([comb(x) for x in ev], ev)}
    # G0b: 의사 판단 없이 표현형 일치 1위 단일 질환(그래프 없는 지식 단일 진단) — 다른 과제(정답 단일 질환 맞히기)
    sel = []
    for x in ev:
        top = [k for k, _ in cands(x["pos"]).most_common(1)]
        sel.append((set(top), top))
    res["algorithms"]["G0b_knowledge_top1_no_doctor"] = {"EVAL": score(sel, ev)}
    (OUT / "graph_compare.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=list))
    print("DONE")


if __name__ == "__main__":
    main()
