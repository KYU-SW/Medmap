"""BASE-19 S0-a — BASE-18 후보 도달 집계(411·111·74·20) 재계산 + 포함 관계 확인 (DiagBench 공개 PMC·MTSamples 만, 2026-12-04).

배경: outputs/g/candidate_reachability.json 을 만든 코드가 저장돼 있지 않아 네 숫자의 포함 관계를 확인할 수 없었다.
정의는 base18_eval/tools/g1_graph_compare.py 의 사례 준비·후보 함수(cands = 양성 소견 HP → DisMech 표현형 일치 수)·match_comp 를
그대로 옮겼다(함수가 main() 안에 있어 import 불가 — 동작 동일하게 복사, 수정 없음).

집합(사례 단위, 복합 사례만):
  MISS  : 성분 중 의사 판단 D(마지막 진단 직전 단계)로 맞지 않는 성분이 1개 이상
  REPR  : 빠진 성분 중 1개 이상이 DisMech 질환으로 표현 가능(CUI 공유 또는 이름 일치)
  ANY   : 빠진 성분 중 1개 이상이 지식 후보(cands 전체)에 있음
  TOP20 : 빠진 성분 중 1개 이상이 지식 후보 상위 20(D 제외 안 함 — 원 집계와 같은지 두 방식 모두 계산)
성분별 원인 표지(복수 가능): 정답 성분 CUI 없음(정답 쪽 개념 연결 실패) / DisMech 표현 불가 / 양성 소견 0 / 후보에 없음 / 후보 순위 20 밖.
출력: outputs/s0/reachability_recalc.json (집계만), local 아님(공개 자료).
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
import d2_judge as J  # noqa: E402
import d4_dismech_kb as DK  # noqa: E402

OUT = HERE / "outputs" / "s0"
TRUTH = EXP / "base18_eval" / "outputs" / "g" / "multidx_truth_public.jsonl"
OLD = EXP / "base18_eval" / "outputs" / "g" / "candidate_reachability.json"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    V = J.V()
    KB = DK.build()
    kb, c2k = KB["kb"], KB["cui2dis"]
    anc = V["hp_anc"]
    hp_rel = lambda a, b: a == b or b in anc.get(a, ()) or a in anc.get(b, ())  # noqa: E731
    hp2k = defaultdict(set)
    for k, v in kb.items():
        for p in v["phenotypes"]:
            for h in anc.get(p["hp"], {p["hp"]}) | {p["hp"]}:
                hp2k[h].add(k)
    truth = {json.loads(x)["note_id"]: json.loads(x) for x in TRUTH.read_text().splitlines()}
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
        return {h for cs, n, u in cum for c in cs if c in V["find"] and not n and not u for h in V["cui2hp"].get(c, ())}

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

    allkeys = list(kb)
    sets = {n: set() for n in ("MULTI", "MISS", "REPR", "ANY", "TOP20_all", "TOP20_exD", "D_in_DisMech")}
    comp_causes = Counter()
    n_multi_all = sum(1 for t in truth.values() if t["is_multi"])
    n_missing_comps = 0
    per_split = defaultdict(Counter)
    for nid, t in truth.items():
        if not t["is_multi"]:
            continue
        c = raw.get(nid)
        steps = J.D1.steps_of(c) if c else []
        if len(steps) < 2:
            comp_causes["case_dropped_lt2_steps"] += 1
            continue
        comps_all = t["components"]
        comps = [x for x in comps_all if x["dis"]]
        comp_causes["truth_components_total"] += len(comps_all)
        comp_causes["truth_component_without_cui(dropped_in_g1)"] += sum(1 for x in comps_all if not x["dis"])
        if not comps:
            continue
        sets["MULTI"].add(nid)
        D = keys_of(steps[-2]["dx"])
        if D:
            sets["D_in_DisMech"].add(nid)
        pos = evidence(c, len(steps) - 1)
        cc = cands(pos)
        top_all = [k for k, _ in cc.most_common(20)]
        top_ex = [k for k, _ in cc.most_common() if k not in D][:20]
        miss = [x for x in comps if not match_comp(D, x["text"], x["dis"])]
        if not miss:
            continue
        sets["MISS"].add(nid)
        per_split[t["split"]]["MISS"] += 1
        flags = {"REPR": False, "ANY": False, "TOP20_all": False, "TOP20_exD": False}
        for x in miss:
            n_missing_comps += 1
            repr_keys = [k for k in allkeys if (set(kb[k]["cuis"]) & set(x["dis"]))]
            if not repr_keys:  # 이름 일치(느림) — CUI 로 못 찾을 때만
                repr_keys = [k for k in allkeys if any(J.dx_match_v3(n, x["text"]) for n in kb[k]["names"][:3])]
            r = bool(repr_keys)
            a = match_comp(list(cc), x["text"], x["dis"]) if cc else False
            ta = match_comp(top_all, x["text"], x["dis"]) if top_all else False
            te = match_comp(top_ex, x["text"], x["dis"]) if top_ex else False
            flags["REPR"] |= r
            flags["ANY"] |= a
            flags["TOP20_all"] |= ta
            flags["TOP20_exD"] |= te
            if not r:
                comp_causes["missing_comp_not_in_DisMech"] += 1
            elif not pos:
                comp_causes["missing_comp_no_positive_findings_extracted"] += 1
            elif not a:
                comp_causes["missing_comp_in_DisMech_but_not_candidate"] += 1
            elif not te:
                comp_causes["missing_comp_candidate_but_rank_gt20"] += 1
            else:
                comp_causes["missing_comp_in_top20"] += 1
        for f, v in flags.items():
            if v:
                sets[f].add(nid)
                per_split[t["split"]][f] += 1
    S = sets
    nest = {
        "ANY_subset_REPR": S["ANY"] <= S["REPR"], "TOP20_all_subset_ANY": S["TOP20_all"] <= S["ANY"],
        "TOP20_exD_subset_ANY": S["TOP20_exD"] <= S["ANY"], "REPR_subset_MISS": S["REPR"] <= S["MISS"],
        "ANY_minus_REPR": len(S["ANY"] - S["REPR"]), "TOP20_all_minus_ANY": len(S["TOP20_all"] - S["ANY"]),
    }
    old = json.loads(OLD.read_text()) if OLD.exists() else {}
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_multi_truth": n_multi_all,
           "counts": {k: len(v) for k, v in S.items()}, "n_missing_components": n_missing_comps,
           "nesting": nest, "component_causes(first_failing_stage)": dict(comp_causes),
           "per_split": {k: dict(v) for k, v in per_split.items()},
           "old_reported": {k: old.get(k) for k in ("multi_cases", "doctor_hypothesis_in_DisMech", "missing_component_exists",
                                                    "missing_component_representable_in_DisMech", "missing_component_in_any_knowledge_candidate",
                                                    "missing_component_in_top20_knowledge_candidates")}}
    (OUT / "reachability_recalc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "doc"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
