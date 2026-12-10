"""b19fr DiagBench 공개 DEV 평가(80회차 최종 수정 실험). 원본 base19_eval/tools/s8_diagbench.py 를 바탕으로:
 - 엔진 = exp/b19fq_engine_20261206(사본) 만 사용(경로 확인 후 시작)
 - 입력·정답·채점(comp_hit = 동의 집합 ∩ 정답 CUI 또는 dx_match_v3 문자열) 원본과 동일
 - 무결성: 사례 오류 1건 이상 → 종료 코드 3, 행 수 ≠ 기대 535 → 4 (errors.json·completeness.json 기록)
 - 변형(B19FR_SET)마다 같은 준비(prepare) 결과로 마무리(finish)만 바꿔 비교. 추적(fr_trace) 변형은 정답 사후 분석(엔진 판단에 정답 미사용).
출력: <b19_final_repair>/outputs/<B19FR_OUT>/rows.jsonl · errors.json · completeness.json · run_info.json"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

A = Path(__file__).resolve().parents[1]
EXP = A.parent
ENG_DIR = EXP / "b19fp_engine_20261206"
sys.path.insert(0, str(ENG_DIR))
sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
sys.path.insert(0, str(ENG_DIR / "extract"))
TRUTH = EXP / "base18_eval" / "outputs" / "g" / "multidx_truth_public.jsonl"
_ENG = {}
L0 = dict(use_prior=True, rank_mode="weighted", lit="exclude", dedup="exact")   # 엔진 기본값(ENGINE_CONFIG 기본: 문헌 exclude·중복 exact·λ .25·indep)
SETS = {
    "base": {"BASE": dict(L0)},
    "trace": {"BASE": dict(L0), "BASE_T": dict(L0, attrs={"fr_trace": True})},
    "exp_finish": {"BASE_T": dict(L0, attrs={"fr_trace": True}),
                   "NUMSUP_T": dict(L0, attrs={"fr_trace": True, "fr_numeric_support": True}),
                   "HIERC_T": dict(L0, attrs={"fr_trace": True, "fr_hier_mode": "C"}),
                   "HIERD_T": dict(L0, attrs={"fr_trace": True, "fr_hier_mode": "D"})},
    "rankic": {"BASE_T": dict(L0, attrs={"fr_trace": True}), "RANKIC_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic"})},
    "combo": {"BASE_T": dict(L0, attrs={"fr_trace": True}), "HIERC_T": dict(L0, attrs={"fr_trace": True, "fr_hier_mode": "C"}),
              "RANKIC_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic"}),
              "RANKIC_HIERC_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic", "fr_hier_mode": "C"})},
    "fq_main": {"F0_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic", "fr_hier_mode": "C"}),
                "F1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_cont": True}),
                "F2": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_pair": True}),
                "F4": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_nohier": True}),
                "F12": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_cont": True, "fq_pair": True})},
    "fp_main": {"F0_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic", "fr_hier_mode": "C"}),
                "P1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_profnorm": True})},
    "combo2": {"F0": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C"}),
               "F4": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_nohier": True}),
               "P1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_profnorm": True}),
               "F4P1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_nohier": True, "fq_profnorm": True})},
    "mention": {"F0": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C"}),
                "M1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_mention_once": True}),
                "M1F4P1": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_mention_once": True, "fq_nohier": True, "fq_profnorm": True})},
    "fq_shrink": {"F3_T": dict(L0, attrs={"fr_trace": True, "fr_rank_variant": "ic", "fr_hier_mode": "C"}),
                  "F31": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_cont": True}),
                  "F32": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_pair": True}),
                  "F312": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C", "fq_cont": True, "fq_pair": True})},
    "pair_notrace": {"BASE": dict(L0), "HIERC": dict(L0, attrs={"fr_hier_mode": "C"}), "RANKIC_HIERC": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C"})},
    "combo_notrace": {"BASE": dict(L0), "HIERC": dict(L0, attrs={"fr_hier_mode": "C"}), "RANKIC": dict(L0, attrs={"fr_rank_variant": "ic"}),
                      "RANKIC_HIERC": dict(L0, attrs={"fr_rank_variant": "ic", "fr_hier_mode": "C"})},
}
if os.environ.get("B19FR_SET_JSON"):
    SETS["custom"] = {k: dict(L0, **v) for k, v in json.loads(os.environ["B19FR_SET_JSON"]).items()}
VARIANTS = SETS[os.environ.get("B19FR_SET", "base")]
ATTR_DEFAULTS = {"fr_trace": False, "fr_numeric_support": False, "fr_hier_mode": "A", "fr_rank_variant": None, "fq_cont": False, "fq_pair": False, "fq_nohier": False, "fq_profnorm": False, "fq_mention_once": False}


def _init():
    import engine_b19 as EN
    assert Path(EN.__file__).resolve().parent == ENG_DIR, f"엔진 경로 불일치: {EN.__file__}"
    _ENG["eng"] = EN.MedMapEngine(cand_limit=60, use_prior=True)
    if os.environ.get("B19_DOCLINK"):   # 원본 s8_diagbench 와 같은 설정 경로(의사 판단 연결 방식)
        _ENG["eng"].doctor_link = os.environ["B19_DOCLINK"]
    _ENG["EN"] = EN


def comp_hit(cids, comp, K, J):
    for i, c in enumerate(cids):
        if set(comp["dis"]) & set(K.equiv(c)):
            return i
        if J.dx_match_v3(K.name(c), comp["text"]):
            return i
    return None


def h16(x):
    return hashlib.sha1(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


def route_class(d, routes, why):
    r = set(routes.get(d, ()))
    w = why.get(d, []) if why else []
    out = set()
    if any(rk != "LIT" and m == "EXACT" and rk != "DATA_CC" for _f, rk, m in w):
        out.add("DIRECT")
    if any(rk != "LIT" and m == "HIER" for _f, rk, m in w):
        out.add("HIER")
    if "K_LIT" in r:
        out.add("LIT")
    if r & {"H_DATA_CC", "H_DATA_LAB"}:
        out.add("STAT")
    if "C_LAB" in r:
        out.add("LAB")
    if r & {"E_DOCTOR"}:
        out.add("DOCTOR")
    if "E_DIFFERENTIAL" in r:
        out.add("DIFF")
    if "A_MENTIONED_DISEASE" in r:
        out.add("MENTION")
    if r & {"D_HISTORY", "D_DRUG_INDICATION"}:
        out.add("HIST_DRUG")
    if r & {"I_B11_COMBO", "I_B11_SUSPICION"}:
        out.add("B11")
    return sorted(out)


def pair_terms(EN, eng, a, b, comp, lp):
    """rank() weighted 와 같은 산술(읽기 전용 재계산): (서열 차, 수치 로그비 합, λ·기록 빈도 차, 공통 수치 키 수)."""
    ca, cb = comp[a], comp[b]
    common = set(ca["numeric"]) & set(cb["numeric"])
    obs = {}
    for f in common:
        v = math.log(max(ca["numeric"][f], EN.EPS) / max(cb["numeric"][f], EN.EPS))
        obs.setdefault(EN._dep_key(f), []).append(v)
    dnum = sum(max(v, key=abs) for v in obs.values())
    dprior = (lp[a] - lp[b]) if (lp.get(a) is not None and lp.get(b) is not None) else 0.0

    def ordinal(d):
        c = comp[d]
        return sum(g for _, g, _, _ in c["support"]) - 3 * len(c["oppose"])
    return ordinal(a) - ordinal(b), dnum, eng.prior_lambda * dprior, len(common)


def build_addl_lists(full, comp, doctor, h, present_all, kind_fn):
    """추가 질환 시제품(평가 전용): A = 전체 소견 기반 독립 순위(의사 판단만 목록에서 뺌, 공유 소견 유지)
    B = 의사 판단 h 가 설명 못 하는 소견을 지지하는 후보(설명 소견 수 → 기존 순위) · C = A·B 교차 결합. 반환 (A, B, C, U)."""
    listA = [d for d in full if d not in doctor]
    listB, U = [], set()
    if h is not None and doctor:
        hc = comp.get(h) or {"support": []}
        expl = {f for f, *_ in hc["support"]}
        U = {f for f in present_all if f not in expl and kind_fn(f) == "finding"}
        pos = {d: i for i, d in enumerate(full)}
        cov = []
        for d, c in comp.items():
            if d in doctor:
                continue
            n = len({f for f, *_ in c["support"]} & U)
            if n:
                cov.append((-n, pos.get(d, 10 ** 6), d))
        listB = [d for _, _, d in sorted(cov)]
    listC, seen = [], set()
    for i in range(max(len(listA), len(listB))):
        for L in (listA, listB):
            if i < len(L) and L[i] not in seen:
                seen.add(L[i])
                listC.append(L[i])
    return listA, listB, listC, U


def fr_analysis(out, comps, gold_rows, K, J, EN, eng):
    fr = out["fr"]
    comp, routes, why = fr["comp"], fr["routes"], fr["why"] or {}
    full, pre, scored = fr["order_full"], fr["order_pre_dedup"], fr["scored"]
    sset, strong = set(scored), set(fr["strong"])
    lp = {d: (eng.prior.logr(fr["cohort"], d) if eng.prior else None) for d in scored}

    def ordv(d):
        c = comp[d]
        return sum(g for _, g, _, _ in c["support"]) - 3 * len(c["oppose"])
    case = {"n_strong": len(strong), "n_scored": len(scored), "n_full": len(full), "n_lit_only": len(fr["lit_only"]), "n_numsup": len(fr["numsup"]),
            "n_hier_aux": len(fr["hier_aux"]), "seed_excluded": fr["seed_excluded"], "n_dedup_removed": len(pre) - len(full)}
    if scored:
        ov = sorted(ordv(d) for d in scored)
        case["ordinal_min_med_max"] = [ov[0], ov[len(ov) // 2], ov[-1]]
        top = full[0] if full else None
        if top is not None and top in comp:
            case["top1_ordinal"] = ordv(top)
            case["top1_nsup"] = len(comp[top]["support"])
    cls_full = {}
    for d in full[:60]:
        for c in route_class(d, routes, why):
            cls_full[c] = cls_full.get(c, 0) + 1
    case["route_class_top60"] = cls_full
    # 추가 질환 시제품(평가 전용, 엔진 판단 불변): A 전체 소견 독립 순위(의사 판단 제외) · B 의사 판단이 설명 못 하는 소견을 지지하는 후보 · C 교차 결합
    doctor = set(out["doctor_cids"])
    h = fr["h"]
    st = fr["st"]
    listA, listB, listC, U = build_addl_lists(full, comp, doctor, h, st["present_all"], K.kind)
    if h is not None and doctor:
        case["n_unexplained"] = len(U)
    case["n_listB"] = len(listB)
    golds = []
    for c in comps:
        g = {"full_rank": comp_hit(full, c, K, J), "pre_dedup_rank": comp_hit(pre, c, K, J), "in_strong": comp_hit(list(strong), c, K, J) is not None,
             "in_scored": comp_hit(scored, c, K, J) is not None, "in_lit_only": comp_hit(fr["lit_only"], c, K, J) is not None,
             "in_numsup": comp_hit(fr["numsup"], c, K, J) is not None, "in_hier_aux": comp_hit(fr["hier_aux"], c, K, J) is not None,
             "addA": comp_hit(listA, c, K, J), "addB": comp_hit(listB, c, K, J), "addC": comp_hit(listC, c, K, J)}
        # 정답에 맞는 후보(정렬 목록 첫 일치, 없으면 근거 비교 대상 첫 일치)
        cand = None
        if g["full_rank"] is not None:
            cand = full[g["full_rank"]]
        else:
            i = comp_hit(list(fr["strong"]), c, K, J)
            cand = fr["strong"][i] if i is not None else None
        if cand is not None and cand in comp:
            cc = comp[cand]
            g.update({"route_class": route_class(cand, routes, why), "n_sup": len(cc["support"]), "n_opp": len(cc["oppose"]), "n_num": len(cc["numeric"]),
                      "ordinal": ordv(cand), "max_grade": max([x[1] for x in cc["support"]] or [0]),
                      "sup_sources": sorted({x[2] for x in cc["support"]}), "num_kinds": sorted({k.split(":")[0] for k in cc["numeric"]}),
                      "lab_dir_pos": sum(1 for v in cc.get("lab_dir", {}).values() if v > 1.0)})
            if cand in sset:
                w = fr["wins"].get(cand, 0)
                t = fr["ties"].get(cand, 0)
                n_inc = 0
                for o in scored:
                    if o != cand and not (set(cc["numeric"]) & set(comp[o]["numeric"])):
                        n_inc += 1
                g.update({"wins": w, "ties": t, "losses": len(scored) - 1 - w - t, "pairs_no_common_numeric": n_inc, "n_pairs": len(scored) - 1})
                for lab, ref in (("vs_top1", full[0] if full and full[0] != cand else None), ("vs_rank20", full[19] if len(full) > 19 and full[19] != cand else None)):
                    if ref is not None and ref in sset:
                        dord, dnum, dpr, ncom = pair_terms(EN, eng, cand, ref, comp, lp)
                        g[lab] = [dord, round(dnum, 3), round(dpr, 3), ncom]
        if cand is not None and cand in comp:
            kb = {f for f in comp[cand]["numeric"] if ":" not in f}
            anyk = set(comp[cand]["numeric"])
            rivals = [o for o in full[:20] if o != cand and o in comp]
            g["n_kbfreq"] = len(kb)
            g["n_numeric_by_kind"] = {k: sum(1 for f in comp[cand]["numeric"] if (f.split(":")[0] if ":" in f else "KBFREQ") == k) for k in ("KBFREQ", "NOT", "CC", "LAB", "SC", "SCNOT", "LABQ")}
            g["rivals20_share_common_kbfreq"] = round(sum(1 for o in rivals if kb & {f for f in comp[o]["numeric"] if ":" not in f}) / len(rivals), 4) if rivals else None
            g["rivals20_share_common_any"] = round(sum(1 for o in rivals if anyk & set(comp[o]["numeric"])) / len(rivals), 4) if rivals else None
        golds.append(g)
    sc = [d for d in scored if d in comp]
    case["share_scored_with_kbfreq"] = round(sum(1 for d in sc if any(":" not in f for f in comp[d]["numeric"])) / len(sc), 4) if sc else None
    t60 = [d for d in full[:60] if d in comp]
    case["share_top60_with_kbfreq"] = round(sum(1 for d in t60 if any(":" not in f for f in comp[d]["numeric"])) / len(t60), 4) if t60 else None
    return case, golds


def one(args):
    try:
        return _one(args)
    except Exception as e:  # noqa: BLE001 — 공개 자료: 사례 ID·예외 기록(종료 코드로 실패 반환)
        import traceback
        return {"id": args[0], "split": args[1]["split"], "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1500:]}


def _one(args):
    nid, t, case = args
    if os.environ.get("B19FR_TEST_FAIL_N") and args[0] in _ENG.setdefault("_fail_ids", set()):
        raise RuntimeError("TEST_FAIL(시험용 강제 실패)")
    import d2_judge as J
    import knowledge_b19 as K
    EN, eng = _ENG["EN"], _ENG["eng"]
    steps = J.D1.steps_of(case)
    if len(steps) < 2:
        return {"id": nid, "split": t["split"], "error": "SKIP: steps<2"}
    Dt = steps[-2]["dx"]
    docs = [{"text": case.get("case_summary", "")}] + [{"text": s["result"]} for s in steps[:-1]]
    inp = {"case_id": nid, "documents": docs, "doctor": {"hypotheses": [{"text": Dt}]}, "setting": "INPT"}
    row = {"id": nid, "split": t["split"], "multi": t["is_multi"], "consistent": bool(J.dx_match_v3(Dt, case.get("diagnosis_results", "")))}
    comps = [x for x in t["components"] if x["dis"]] or [{"text": t["final"], "dis": []}]
    row["comp_idx"] = [i for i, x in enumerate(t["components"]) if x["dis"]] or ["FINAL"]
    t0 = time.time()
    prep = eng.prepare(inp)
    row["prep_sec"] = round(time.time() - t0, 2)
    pr = prep["routes"]
    row["comp_cand_routes"] = []
    for c in comps:
        hits = [d for d in pr if (set(c["dis"]) & set(K.equiv(d))) or J.dx_match_v3(K.name(d), c["text"])]
        row["comp_cand_routes"].append(None if not hits else ("LIT_ONLY" if all(pr[d] == {"K_LIT"} for d in hits) else "OTHER"))
    for tag, V in VARIANTS.items():
        for k, v in ATTR_DEFAULTS.items():
            setattr(eng, k, v)
        for k, v in (V.get("attrs") or {}).items():
            setattr(eng, k, v)
        t0 = time.time()
        out = eng.finish(prep, inp, rank_mode=V["rank_mode"], use_prior=V["use_prior"], lit_mode=V.get("lit"), dedup_mode=V.get("dedup"))
        ranked = out["ranked"]
        row[f"{tag}_sec"] = round(time.time() - t0, 2)
        row[f"{tag}_n_cand_ranked"] = len(ranked)
        row[f"{tag}_n_cand_all"] = len(out["all_candidates"])
        row[f"{tag}_comp_rank"] = [comp_hit(ranked, c, K, J) for c in comps]
        row[f"{tag}_comp_in_all"] = [comp_hit(out["all_candidates"], c, K, J) is not None for c in comps]
        dset = out["doctor_cids"]
        row[f"{tag}_comp_in_doctor"] = [comp_hit(dset, c, K, J) is not None for c in comps]
        row[f"{tag}_comp_cui_in_doctor"] = [bool(set().union(*[set(K.equiv(g)) for g in c["dis"]]) & set(dset)) if c["dis"] else None for c in comps]
        row[f"{tag}_review"] = out["review"].get("state")
        row[f"{tag}_alert_new"] = bool(out["alert_new"])
        row[f"{tag}_confirm"] = bool(out["confirm"])
        row[f"{tag}_doctor_rank"] = ranked.index(dset[0]) if dset and dset[0] in ranked else None
        row[f"{tag}_top10"] = ranked[:10]
        row[f"{tag}_sig"] = {"cand": h16(sorted(out["all_candidates"])), "ranked": h16(ranked), "review": h16(out["review"]), "q": h16(out["questions"]),
                             "hyps": h16(out["hypotheses"]), "alert": [bool(out["alert_new"]), h16(out["confirm"])]}
        row[f"{tag}_trace"] = [(s["step"], s["n_out"]) for s in out["trace"]]
        if "time_status" in out:
            row[f"{tag}_time_status"] = out["time_status"]
        if "fr" in out:
            case_, golds = fr_analysis(out, comps, None, K, J, EN, eng)
            row[f"{tag}_fr_case"] = case_
            row[f"{tag}_fr_gold"] = golds
            row[f"{tag}_sig"]["full_order"] = h16(out["fr"]["order_full"])
    for k, v in ATTR_DEFAULTS.items():
        setattr(eng, k, v)
    return row


def main(workers=4):
    import d2_judge as J
    truth = [json.loads(x) for x in TRUTH.read_text().splitlines()]
    raw = {}
    for src in ("PMCOA", "MTSamples"):
        raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
    jobs = [(t["note_id"], t, raw[t["note_id"]]) for t in truth if t["note_id"] in raw and t["split"] == "DEV"]
    lim = int(os.environ.get("B19FR_LIMIT", "0"))
    if lim:
        jobs = jobs[:lim]
    if os.environ.get("B19FR_TEST_FAIL_N"):   # 시험 전용: 앞 N 사례를 강제 실패(종료 코드 검증)
        _ENG["_fail_ids"] = {j[0] for j in jobs[: int(os.environ["B19FR_TEST_FAIL_N"])]}
    out_dir = A / "outputs" / os.environ["B19FR_OUT"]
    if out_dir.exists() and any(out_dir.iterdir()):
        sys.exit(f"출력 폴더가 이미 있음(덮어쓰기 금지): {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.startswith("B19")}
    (out_dir / "run_info.json").write_text(json.dumps({"start": time.strftime("%F %T"), "env": env, "variants": {k: {kk: vv for kk, vv in v.items()} for k, v in VARIANTS.items()},
                                                       "n_jobs": len(jobs), "workers": workers, "engine_dir": str(ENG_DIR)}, ensure_ascii=False, indent=1, default=str))
    import extractor_b19 as X
    X.lexicon()
    import labs_b19 as LBm
    LBm.text_lexicon()
    n_ok, errs = 0, []
    with Pool(workers, initializer=_init) as pool, open(out_dir / "rows.jsonl", "w") as fo:
        for i, r in enumerate(pool.imap_unordered(one, jobs, chunksize=2)):
            fo.write(json.dumps(r, default=str) + "\n")
            if "error" in r:
                errs.append({"id": r["id"], "error": r["error"]})
            else:
                n_ok += 1
            if i % 50 == 0:
                print("done", i, time.strftime("%H:%M:%S"), flush=True)
    (out_dir / "errors.json").write_text(json.dumps({"n_errors": len(errs), "errors": errs}, ensure_ascii=False, indent=1))
    complete = (n_ok == len(jobs)) and not errs
    (out_dir / "completeness.json").write_text(json.dumps({"expected": len(jobs), "ok_rows": n_ok, "errors": len(errs), "complete": complete, "end": time.strftime("%F %T")}))
    print(json.dumps({"expected": len(jobs), "ok": n_ok, "errors": len(errs), "complete": complete}))
    if errs:
        sys.exit(3)
    if n_ok != len(jobs):
        sys.exit(4)


if __name__ == "__main__":
    main(workers=int(sys.argv[1]) if len(sys.argv) > 1 else 4)
