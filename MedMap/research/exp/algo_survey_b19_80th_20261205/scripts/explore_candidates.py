"""80회차 알고리즘 조사(탐색) — 현재 추출기·지식 DB 기준 후보 확장 구조 분해. R0 재현·과거 성능 원인 확정에 쓰지 않는다.
실행 범위: 추출(extractor_b19) + 상태 정리(evidence_view) + 의사 판단 연결 + 후보 생성(MedMapEngine.candidates) 만.
  - 근거 비교(compare)는 이 스크립트의 엔진 객체에서만 빈 값을 돌려주는 함수로 바꿔 점수 계산을 하지 않는다(엔진 파일 무수정).
  - finish()(순위·진단 기준·검토·질문·경고)는 호출하지 않는다.
입력: DiagBench 공개 DEV(PMC·MTSamples) 535 사례 — s8_diagbench._one 과 같은 입력 구성(마지막 진단 직전 단계, setting=INPT).
DB: kb.sqlite·prior.sqlite 모두 mode=ro. 주호소 통계(H_DATA_CC, MIMIC 유래 집계)로 들어온 후보는 개수만 기록(개념 목록 미출력).
출력: <survey>/work/cand_cases.jsonl(사례별 숫자) · cand_findings.json(소견별 집계) · cand_summary.json · gold_reach.jsonl(성분별 경로 — 탐색값)."""
import json
import os
import statistics as S
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("B19_QUAL", "0")
os.environ.setdefault("B19_SC", "0")
A = Path(__file__).resolve().parents[1]
EXP = A.parent
for p in ("base19_engine", "base19_engine/extract", "base17_eval/tools"):
    sys.path.insert(0, str(EXP / p))
import engine_b19 as EN  # noqa: E402
import knowledge_b19 as K  # noqa: E402
import d2_judge as J  # noqa: E402

W = A / "work"
W.mkdir(exist_ok=True)
truth = [json.loads(x) for x in (EXP / "base18_eval/outputs/g/multidx_truth_public.jsonl").read_text().splitlines()]
raw = {}
for src in ("PMCOA", "MTSamples"):
    raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
dev = [t for t in truth if t["split"] == "DEV" and t["note_id"] in raw]
if os.environ.get("LIM"):
    dev = dev[: int(os.environ["LIM"])]

eng = EN.MedMapEngine(cand_limit=60, use_prior=True)
eng.compare = lambda d, st: {"support": [], "oppose": [], "unrelated": [], "numeric": {}, "n_prof": 0}   # 점수 계산 차단(이 객체만)

ROUTES = ("A_MENTIONED_DISEASE", "A_FINDING", "C_LAB", "K_LIT", "H_DATA_CC", "H_DATA_LAB", "D_HISTORY", "D_DRUG_INDICATION", "E_DOCTOR", "E_DIFFERENTIAL")


def groups(cands, fn):
    par = {c: c for c in cands}

    def f(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    cs = set(cands)
    for c in cands:
        for y in fn(c):
            if y in cs and y != c:
                a, b = f(c), f(y)
                if a != b:
                    par[a] = b
    return len({f(c) for c in cands})


def nname(c):
    return " ".join(K.name(c).lower().split())


fstats = defaultdict(lambda: {"n_occ": 0, "cand_exact": [], "cand_hier": [], "cand_total": [], "kind": None, "by_rk": Counter()})
fo = open(W / "cand_cases.jsonl", "w")
go = open(W / "gold_reach.jsonl", "w")
t0 = time.time()
for ix, t in enumerate(dev):
    case = raw[t["note_id"]]
    steps = J.D1.steps_of(case)
    if len(steps) < 2:
        continue
    docs = [{"text": case.get("case_summary", "")}] + [{"text": s["result"]} for s in steps[:-1]]
    inp = {"case_id": t["note_id"], "documents": docs, "doctor": {"hypotheses": [{"text": steps[-2]["dx"]}]}, "setting": "INPT"}
    P = eng.prepare(inp)
    routes, st, doctor = P["routes"], P["st"], P["doctor"]
    # why 는 candidates() 지역 변수 → 같은 로직으로 소견별 기여만 다시 조회(지식 DB 읽기, 순위 없음)
    present = st["present_all"]
    contrib = defaultdict(set)          # cand -> {finding}
    per_f = {}
    for f in present:
        if K.kind(f) == "disease":
            continue
        ex, hi, rkc = set(), set(), Counter()
        for d, rk, match in K.diseases_with_finding(f):
            if rk == "PHENO_NOT":
                continue
            (ex if match == "EXACT" else hi).add(d)
            rkc[(rk, match)] += 1
            contrib[d].add(f)
        per_f[f] = (ex, hi)
        s_ = fstats[f]
        s_["n_occ"] += 1
        s_["kind"] = K.kind(f)
        s_["cand_exact"].append(len(ex))
        s_["cand_hier"].append(len(hi - ex))
        s_["cand_total"].append(len(ex | hi))
        for (rk, m), n in rkc.items():
            s_["by_rk"][f"{rk}|{m}"] += n
    cands = list(routes)
    kinds = Counter(K.kind(c) or "UNKNOWN" for c in cands)
    rc = Counter(r for v in routes.values() for r in v)
    only = Counter(next(iter(v)) for v in routes.values() if len(v) == 1)
    nroute = Counter(min(len(v), 4) for v in routes.values())
    fcount = Counter(min(len(contrib.get(c, ())), 5) for c in cands)
    hier_only = sum(1 for c in cands if contrib.get(c) and all(c not in per_f[f][0] for f in contrib[c]) and routes[c] <= {"A_FINDING", "C_LAB", "K_LIT"})
    # 소견 간 후보 중복: 소견 쌍 Jaccard 평균(후보 ≥1 인 소견만)
    fl = [f for f in per_f if per_f[f][0] | per_f[f][1]]
    jac = []
    for i in range(len(fl)):
        a = per_f[fl[i]][0] | per_f[fl[i]][1]
        for j in range(i + 1, len(fl)):
            b = per_f[fl[j]][0] | per_f[fl[j]][1]
            jac.append(len(a & b) / len(a | b))
    dis_c = [c for c in cands if K.kind(c) == "disease"]
    rec = {"id": t["note_id"], "n_evidence": P["tr"].steps[0]["n_out"], "n_present": len(st["present"]), "n_present_all": len(present),
           "n_findings_used": len(per_f), "n_absent": len(st["absent"]), "n_labs": len(st["labs"]), "n_history": len(st["history"]), "n_drugs": len(st["drugs"]),
           "n_doctor": len(doctor), "n_cand_cui": len(cands), "kinds": dict(kinds),
           "n_disease_cui": len(dis_c), "n_disease_groups_exact": groups(dis_c, K.exact_set), "n_disease_groups_equiv": groups(dis_c, K.equiv),
           "n_disease_groups_name": len({nname(c) for c in dis_c}),
           "route_has": {r: rc.get(r, 0) for r in ROUTES}, "route_only": {r: only.get(r, 0) for r in ROUTES},
           "n_routes_per_cand": {str(k): v for k, v in nroute.items()}, "n_findings_per_cand": {str(k): v for k, v in fcount.items()},
           "hier_only_cands": hier_only, "lit_only_cands": sum(1 for v in routes.values() if v == {"K_LIT"}),
           "cc_only_cands": sum(1 for v in routes.values() if v == {"H_DATA_CC"}),
           "pairwise_jaccard_mean": round(S.mean(jac), 4) if jac else None, "n_finding_pairs": len(jac),
           "cand_per_finding": sorted([len(per_f[f][0] | per_f[f][1]) for f in per_f], reverse=True)[:30]}
    # what-if 후보 풀(개수만 — 엔진 동작 아님)
    def keep(c, mode):
        v = routes[c]
        if mode == "drop_lit_only":
            return v != {"K_LIT"}
        if mode == "drop_hier_only":
            return not (contrib.get(c) and all(c not in per_f[f][0] for f in contrib[c]) and v <= {"A_FINDING", "C_LAB", "K_LIT"})
        if mode == "drop_lit_or_hier_only":
            return keep(c, "drop_lit_only") and keep(c, "drop_hier_only")
        if mode == "need2_findings_or_strong_route":
            return len(contrib.get(c, ())) >= 2 or bool(v & {"A_MENTIONED_DISEASE", "E_DOCTOR", "E_DIFFERENTIAL", "D_HISTORY", "D_DRUG_INDICATION"})
        if mode == "disease_kind_only":
            return K.kind(c) == "disease"
        return True
    MODES = ("all", "drop_lit_only", "drop_hier_only", "drop_lit_or_hier_only", "need2_findings_or_strong_route", "disease_kind_only")
    kept = {m: {c for c in cands if keep(c, m)} for m in MODES}
    rec["whatif_pool"] = {m: len(kept[m]) for m in MODES}
    comps = [(f"c{i}", c) for i, c in enumerate(t["components"]) if c["dis"]]
    for ci, c in comps:
        eq = set()
        for g in c["dis"]:
            eq |= set(K.equiv(g))
        hit = [x for x in cands if x in eq]
        rset = set().union(*[routes[x] for x in hit]) if hit else set()
        direct = any(x in per_f[f][0] for x in hit for f in contrib.get(x, ()))
        indoc = any(x in eq for x in doctor)
        go.write(json.dumps({"gid": f"{t['note_id']}#{ci}", "multi": t["is_multi"], "in_pool": bool(hit), "routes": sorted(rset),
                             "via_finding_direct": direct, "n_findings_link": len(set().union(*[contrib.get(x, set()) for x in hit])) if hit else 0,
                             "matches_doctor": indoc, "kept": {m: any(x in kept[m] for x in hit) for m in MODES}}) + "\n")
    fo.write(json.dumps(rec) + "\n")
    if ix % 50 == 0:
        print("done", ix, round(time.time() - t0), flush=True)
fo.close()
go.close()
fs = {}
for f, s_ in fstats.items():
    fs[f] = {"name": K.name(f)[:60], "kind": s_["kind"], "n_occ": s_["n_occ"], "cand_total_mean": round(S.mean(s_["cand_total"]), 1),
             "cand_exact_mean": round(S.mean(s_["cand_exact"]), 1), "cand_hier_extra_mean": round(S.mean(s_["cand_hier"]), 1), "by_rk": dict(s_["by_rk"])}
(W / "cand_findings.json").write_text(json.dumps(fs, ensure_ascii=False))
print("end", len(dev), round(time.time() - t0))
