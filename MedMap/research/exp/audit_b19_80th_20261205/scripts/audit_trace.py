"""80회차 감사(읽기 전용) — DiagBench 공개 DEV 정답 성분 전수 추적 + 지표 재계산 + 155/380 분리.
엔진 실행 없음(기존 diagbench_rows.jsonl 만 읽음). 공개 자료(PMC·MTSamples)만 사용. 출력은 audit 폴더에만(새 파일).
첫 실패 단계(성공 기준 = 상위 20, 기존 주 지표와 같음):
  PASS      : comp_rank < 20
  F6        : 순위 계산에 들어가 출력 목록(≤60)에 있으나 20위 밖(관측). 앞 단계 F3~F5 해당 여부는 확인 불가(쌍별·근거 사용 기록 미저장)
  F1        : 전체 후보(all_candidates)에 없음 · 정답 CUI 가 지식 DB concept 에 있음
  F0        : 전체 후보에 없음 · (정답 CUI 없음=최종 진단 문자열 대체) 또는 (정답 CUI 가 모두 지식 DB concept 에 없음)
  F2        : 전체 후보에 있으나 출력 목록에 없음 · (문헌 단독 경로) 또는 (정렬 목록 길이 ≤60 → 잘림 불가 → 근거 0 제외 또는 중복 정리)
  F9_F2orF7 : 전체 후보에 있고 문헌 단독 아님 · 정렬 목록 >60 → '근거 0 제외/중복 정리(F2)' 와 '60 잘림(F7)' 분리 불가
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

A = Path(__file__).resolve().parents[1]
EXP = A.parent
O = EXP / "base19_eval/outputs"
sys.path.insert(0, str(EXP / "base19_engine"))
sys.path.insert(0, str(EXP / "base17_eval/tools"))
import knowledge_b19 as K  # noqa: E402  mode=ro
import d2_judge as J  # noqa: E402

KS = (1, 3, 5, 10, 20, 50, 60)
RUNS = {"R0_cur": ("s8_factor_R0_cur", "F_base"), "modabl_base": ("s8_modabl_base", "L0"), "prev_lambda_w0.25": ("s8_lambda_dev", "w0.25"),
        "R4_all_prev": ("s8_factor_R4_all_prev", "F_base"), "litdedup_L0_name": ("s8_litdedup_dev", "L0_name"), "R2_cck10": ("s8_factor_R2_cck10", "F_base"),
        "modabl_no04b": ("s8_modabl_no04b", "L0"), "modabl_b6s": ("s8_modabl_b6s", "L0"), "doclink_first": ("s8_doclink_first_dev", "L0")}
PRIMARY = "R0_cur"
rng = np.random.default_rng(20261205)

truth = {}
for l in (EXP / "base18_eval/outputs/g/multidx_truth_public.jsonl").read_text().splitlines():
    t = json.loads(l)
    truth[t["note_id"]] = t
raw = {}
for src in ("PMCOA", "MTSamples"):
    raw.update(json.loads((J.D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8")))
dev_ids = [k for k, t in truth.items() if t["split"] == "DEV"]


def load(run):
    d, tag = RUNS[run]
    rows, err, order = {}, {}, []
    for i, l in enumerate(open(O / d / "diagbench_rows.jsonl")):
        r = json.loads(l)
        order.append((r["id"], "error" in r))
        if "error" in r:
            err[r["id"]] = r["error"].split(":")[0] + (":locked" if "locked" in r["error"] else "")
        else:
            rows[r["id"]] = r
    return rows, err, order, tag


def comps_of(t):
    """s8_diagbench._one 와 같은 정의(:93) — CUI 있는 성분만, 없으면 최종 진단 문자열 1개. 원 성분 번호 보존."""
    cs = [(f"c{i}", c) for i, c in enumerate(t["components"]) if c["dis"]]
    return cs or [("FINAL", {"text": t["final"], "dis": [], "find_only": None})]


KB_CON = K.con()


def in_kb(cui):
    return KB_CON.execute("SELECT 1 FROM concept WHERE cid=?", (cui,)).fetchone() is not None


def n_children_unlimited(cui):
    q = f"SELECT count(*) FROM uhier WHERE parent=? AND sab IN ({','.join('?' * len(K.HIER_SABS))})"
    return KB_CON.execute(q, (cui, *K.HIER_SABS)).fetchone()[0]


def order_len(trace):
    s5 = [n for s, n in trace if s == 5]
    return s5[-1] if s5 else None


def stage(rank, in_all, route, gold_cuis, kb_any, olen, in_doc=False):
    if rank is not None and rank < 20:
        return "PASS", ""
    if rank is not None:
        return "F6", "F3~F5 확인 불가(쌍별 승패·근거 사용 미저장)"
    if not in_all:
        if not gold_cuis:
            return "F0", "정답 CUI 없음(최종 진단 문자열 대체 매칭)"
        if not kb_any:
            return "F0", "정답 CUI 가 지식 DB concept 에 없음"
        return "F1", ""
    if in_doc:
        return "F7", "의사 판단 연결 개념과 일치 — 의사 판단은 항상 정렬 대상(scored: d in doctor)·중복 정리 제외 → 정렬 목록 60 밖(출력 제한)"
    if route == "LIT_ONLY":
        return "F2", "문헌 단독 경로 제외(lit_mode=exclude)"
    if olen is not None and olen <= 60:
        return "F2", "정렬 목록≤60 → 지지 근거 0 제외 또는 이름 중복 정리(둘 분리 불가)"
    return "F9_F2orF7", "정렬 목록>60 → 근거 0 제외/중복 정리(F2) 대 60 잘림(F7) 분리 불가"


def gold_mention(case, ctext):
    """판단 시점 입력 문서(요약+마지막 전 단계 결과+의사 판단 D_t)와 마지막 단계에 정답 성분 문자열이 그대로(대소문자 무시) 있는지. 근거 존재 판정 아님."""
    steps = J.D1.steps_of(case)
    inp = " ".join([case.get("case_summary", "")] + [s["result"] for s in steps[:-1]] + [steps[-2]["dx"]]).lower() if len(steps) >= 2 else ""
    last = (steps[-1]["result"] + " " + steps[-1]["dx"]).lower() if steps else ""
    c = (ctext or "").lower().strip()
    if len(c) < 4:
        return "판단불가(짧은 문자열)"
    a, b = c in inp, c in last
    return "입력에 문자 그대로 있음" if a else ("마지막 단계에만 있음" if b else "문자 그대로 없음")


data = {r: load(r) for r in RUNS}
prior = json.loads((A / "work/prior_bins.json").read_text())
rows0, _, _, tag0 = data[PRIMARY]
rowsM, _, _, tagM = data["modabl_base"]
rows4, err4, order4, tag4 = data["R4_all_prev"]
rowsP, _, _, tagP = data["prev_lambda_w0.25"]

# ---------- 성분 전수 추적 ----------
recs = []
for nid in dev_ids:
    t = truth[nid]
    r0 = rows0.get(nid)
    cs = comps_of(t)
    for j, (ci, c) in enumerate(cs):
        gid = f"{nid}#{ci}"
        cuis = list(c["dis"])
        kb_flags = [in_kb(x) for x in cuis]
        kb_prof = max([len(K.disease_profile(x)) for x in cuis], default=0)
        kids = max([n_children_unlimited(x) for x in cuis], default=0)
        rec = {"case_id": nid, "gold_component_id": gid, "src": t["src"], "case_multi": t["is_multi"], "n_components_case": len(cs),
               "gold_match_mode": "CUI" if cuis else "TEXT_FALLBACK", "gold_cuis": "|".join(cuis), "gold_find_only": c.get("find_only"),
               "gold_in_kb_concept": any(kb_flags) if cuis else None, "gold_kb_profile_rel_max": kb_prof, "gold_children_count_max": kids,
               "gold_children_over_300": kids > 300,
               "gold_prior_bin_MIMIC4_INPT": prior.get(gid, {}).get("gold_prior_bin"), "prior_term_vs_top1_bin(λ.25)": prior.get(gid, {}).get("prior_term_vs_top1_bin"),
               "assessability_time": "TIME_UNKNOWN(단계 순서만, 시각 없음)",
               "gold_text_mention": gold_mention(raw[nid], c.get("text") or t["final"])}
        for run, (rows, err, _, tag) in data.items():
            if run not in (PRIMARY, "modabl_base"):
                continue
            r = rows.get(nid)
            p = "" if run == PRIMARY else "M_"
            if r is None:
                rec[p + "status"] = "NO_ROW"
                continue
            rank = r[f"{tag}_comp_rank"][j]
            in_all = r[f"{tag}_comp_in_all"][j]
            route = r["comp_cand_routes"][j]
            olen = order_len(r[f"{tag}_trace"])
            in_doc = r[f"{tag}_comp_in_doctor"][j]
            st, why = stage(rank, in_all, route, cuis, any(kb_flags), olen, in_doc)
            rec[p + "doctor_rank_0based(case)"] = r[f"{tag}_doctor_rank"]
            tr = dict()
            for s, n in r[f"{tag}_trace"]:
                tr.setdefault(s, []).append(n)
            rec.update({p + "cand_generated(all_candidates)": in_all, p + "cand_route_class(prepare)": route or ("FINISH_ONLY(I_B11 등)" if in_all else "NONE"),
                        p + "in_doctor_link": r[f"{tag}_comp_in_doctor"][j], p + "rank_0based": rank,
                        p + "n_cand_routes_total": tr.get(3, [None])[0], p + "n_strong_with_support": tr.get(4, [None])[0], p + "sorted_list_len": olen,
                        p + "n_output": r[f"{tag}_n_cand_ranked"], p + "first_fail_stage": st, p + "first_fail_detail": why,
                        p + "case_review_state": r[f"{tag}_review"], p + "case_confirm_pending(step9)": (tr.get(9) or [None])[0],
                        p + "case_alert_new(step10)": (tr.get(10) or [None])[0]})
            for k in KS:
                rec[f"{p}top{k}"] = rank is not None and rank < k
        # 고정 '확인 불가' 열(기존 산출물에 없음)
        for k in ("support_n", "oppose_n", "numeric_evidence_n", "qual_evidence_n", "evidence_ids", "evidence_time", "evidence_used_in_score",
                  "pairwise_compared", "pairwise_wins", "pairwise_losses", "pairwise_ties", "common_numeric_keys", "full_route_set"):
            rec[k] = "확인불가(미저장)"
        rec["in_common380"] = nid in rows4
        rec["R4_excluded_reason"] = err4.get(nid, "")
        recs.append(rec)

# 검증: 개수·중복·원본 일치
ids = [r["gold_component_id"] for r in recs]
expected = sum(len(comps_of(truth[n])) for n in dev_ids)
rows0_ncomp = sum(len(r[f"{tag0}_comp_rank"]) for r in rows0.values())
val = {"n_trace": len(recs), "n_unique": len(set(ids)), "expected_from_truth(s8 정의)": expected, "R0_rows_components": rows0_ncomp,
       "n_cases": len(dev_ids), "R0_rows_cases": len(rows0), "raw_components_DEV(분해 전체)": sum(len(truth[n]["components"]) for n in dev_ids),
       "dropped_no_cui_components_in_cases_with_cui": sum(len([c for c in truth[n]["components"] if not c["dis"]]) for n in dev_ids if any(c["dis"] for c in truth[n]["components"])),
       "fallback_cases": sum(1 for n in dev_ids if not any(c["dis"] for c in truth[n]["components"])),
       "common380_cases": sum(1 for n in dev_ids if n in rows4), "common380_components": sum(1 for r in recs if r["in_common380"])}
val["ok"] = val["n_trace"] == val["n_unique"] == val["expected_from_truth(s8 정의)"] == val["R0_rows_components"]
cols = list(dict.fromkeys(k for r in recs for k in r))
with open(A / "GOLD_COMPONENT_TRACE.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(recs)

# ---------- 첫 실패 단계 요약 ----------
fs_rows = []
for p, label in (("", PRIMARY), ("M_", "modabl_base")):
    for subset, flt in (("ALL535", lambda r: True), ("common380", lambda r: r["in_common380"]), ("excluded155", lambda r: not r["in_common380"])):
        R = [r for r in recs if flt(r)]
        cnt = Counter(r[p + "first_fail_stage"] for r in R)
        for s in ("PASS", "F0", "F1", "F2", "F9_F2orF7", "F3", "F4", "F5", "F6", "F7", "F8"):
            n = cnt.get(s, 0)
            fs_rows.append({"run": label, "subset": subset, "stage": s, "components": n, "cases": len({r["case_id"] for r in R if r[p + "first_fail_stage"] == s}),
                            "rate_of_components": round(n / len(R), 4) if R else None, "denominator_components": len(R),
                            "note": {"F3": "확인 불가 — 근거 연결 기록 미저장(F6·F9 안에 섞여 있을 수 있음)", "F4": "확인 불가 — 근거별 점수 사용 여부 미저장",
                                     "F5": "확인 불가 — 공통 비교 근거·쌍별 결과 미저장", 
                                     "F8": "해당 없음 — 경고는 사례 단위(정답 성분 단위 경고 없음)", "F9_F2orF7": "F2 또는 F7(분리 불가)", "F7": "의사 판단 연결 정답이 60 밖 — 코드 근거로 확정"}.get(s, ""),
                            "assessability_unknown_time": sum(1 for r in R if r[p + "first_fail_stage"] == s)})
with open(A / "FAILURE_STAGE_SUMMARY.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(fs_rows[0]))
    w.writeheader()
    w.writerows(fs_rows)

# ---------- 경로 요약 ----------
cp_rows = []
for p, label in (("", PRIMARY), ("M_", "modabl_base")):
    g = defaultdict(list)
    for r in recs:
        g[r[p + "cand_route_class(prepare)"]].append(r)
    for route, R in sorted(g.items()):
        ranks = [r[p + "rank_0based"] for r in R if r[p + "rank_0based"] is not None]
        cp_rows.append({"run": label, "route_class": route, "components": len(R), "cases": len({r["case_id"] for r in R}),
                        "in_output60": len(ranks), "top10": sum(r[p + "top10"] for r in R), "top20": sum(r[p + "top20"] for r in R),
                        "filtered_or_cut(F2+F9)": sum(r[p + "first_fail_stage"] in ("F2", "F9_F2orF7") for r in R),
                        "median_rank_1based_if_output": float(np.median(ranks)) + 1 if ranks else None,
                        "note": {"OTHER": "문헌 외 경로 1개 이상(A·C·D·E·H 등 — 경로별 분해 미저장)", "LIT_ONLY": "문헌 공출현 단독", "NONE": "후보 없음",
                                 "FINISH_ONLY(I_B11 등)": "준비 단계 경로 없음·마무리 단계(BASE-11 등)에서만 후보"}.get(route, "")})
with open(A / "CANDIDATE_PATH_SUMMARY.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(cp_rows[0]))
    w.writeheader()
    w.writerows(cp_rows)


# ---------- 지표(사례 단위 부트스트랩) ----------
def metrics(rows, tag, case_ids, B=2000):
    per = []
    for n in case_ids:
        rk = rows[n][f"{tag}_comp_rank"]
        per.append(rk)
    nc = np.array([len(x) for x in per], float)
    hit = {k: np.array([sum(x is not None and x < k for x in rk) for rk in per], float) for k in KS}
    rr = np.array([sum(1 / (x + 1) for x in rk if x is not None) for rk in per])
    anyhit = {k: np.array([any(x is not None and x < k for x in rk) for rk in per], float) for k in (1, 5, 10, 20)}
    ndcg = {}
    for k in (5, 10, 20):
        v = []
        for rk in per:
            dcg = sum(1 / np.log2(x + 2) for x in rk if x is not None and x < k)
            idcg = sum(1 / np.log2(i + 2) for i in range(min(len(rk), k)))
            v.append(dcg / idcg)
        ndcg[k] = np.array(v)
    prec = {k: hit[k] / k for k in (1, 5, 10, 20)}
    idx = rng.integers(0, len(per), (B, len(per)))

    def ci(num, den=None):
        if den is None:
            bs = num[idx].mean(1)
            return [round(float(num.mean()), 4), round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]
        bs = num[idx].sum(1) / den[idx].sum(1)
        return [round(float(num.sum() / den.sum()), 4), round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]
    m = {"n_cases": len(per), "n_components": int(nc.sum()),
         "micro_recall@k[est,lo,hi]": {k: ci(hit[k], nc) for k in KS},
         "macro_recall@k(사례 평균)": {k: ci(hit[k] / nc) for k in KS},
         "case_any_hit@k": {k: ci(anyhit[k]) for k in anyhit},
         "MRR_component(60 밖=0)": ci(rr, nc), "NDCG@k(사례 평균, 이진)": {k: ci(ndcg[k]) for k in ndcg},
         "precision@k(사례 평균, 맞힌 성분 수/k)": {k: ci(prec[k]) for k in prec},
         "mean_rank_1based_if_in60": round(float(np.mean([x + 1 for rk in per for x in rk if x is not None])), 2),
         "cand_generated_rate(all_candidates)": round(float(np.mean([x for n in case_ids for x in rows[n][f"{tag}_comp_in_all"]])), 4),
         "n_cand_all": {"mean": round(float(np.mean([rows[n][f"{tag}_n_cand_all"] for n in case_ids])), 1), "median": float(np.median([rows[n][f"{tag}_n_cand_all"] for n in case_ids]))},
         "n_output": {"mean": round(float(np.mean([rows[n][f"{tag}_n_cand_ranked"] for n in case_ids])), 1), "share_full60": round(float(np.mean([rows[n][f"{tag}_n_cand_ranked"] == 60 for n in case_ids])), 4)}}
    return m


def review_alert(rows, tag, case_ids):
    st = Counter(rows[n][f"{tag}_review"] for n in case_ids)
    tr = [dict((s, v) for s, v in rows[n][f"{tag}_trace"]) for n in case_ids]
    flag = [rows[n][f"{tag}_review"] in ("NEEDS_CHECK", "OPPOSE") for n in case_ids]
    conf = [t.get(9) == 1 for t in tr]
    alert = [t.get(10) == 1 for t in tr]
    return {"n": len(case_ids), "states": dict(st), "OPPOSE_rate": round(st["OPPOSE"] / len(case_ids), 4), "NEEDS_CHECK_rate": round(st["NEEDS_CHECK"] / len(case_ids), 4),
            "flag_rate": round(float(np.mean(flag)), 4), "confirm_pending_rate(step9)": round(float(np.mean(conf)), 4), "alert_new_rate(step10)": round(float(np.mean(alert)), 4),
            "flag_but_no_alert_new": int(sum(f and not a for f, a in zip(flag, alert))), "flag_and_confirm_pending": int(sum(f and c for f, c in zip(flag, conf))),
            "alert_new_without_flag": int(sum(a and not f for f, a in zip(flag, alert))), "repeat_suppression_exercised": "아니오(단일 호출·prev 없음 — 구조상 0)"}


M = {"validation": val, "per_run": {}, "common380": {}, "excluded155": {}, "paired": {}, "alerts": {}}
all_ids = [n for n in dev_ids if n in rows0]
c380 = [n for n in dev_ids if n in rows4]
e155 = [n for n in dev_ids if n not in rows4]
for run, (rows, err, _, tag) in data.items():
    ids_ = [n for n in dev_ids if n in rows]
    if len(ids_) == 535:
        M["per_run"][run] = metrics(rows, tag, ids_)
        M["alerts"][run] = review_alert(rows, tag, ids_)
    M["common380"][run] = metrics(rows, tag, c380) if all(n in rows for n in c380) else "행 없음"
for run in (PRIMARY, "prev_lambda_w0.25", "modabl_base"):
    rows, _, _, tag = data[run]
    M["excluded155"][run] = metrics(rows, tag, e155)


def paired(ra, rb, ids_, k=20):
    (rowsA, _, _, ta), (rowsB, _, _, tb) = data[ra], data[rb]
    gain = loss = same_rank = tot = 0
    per = []
    for n in ids_:
        a, b = rowsA[n][f"{ta}_comp_rank"], rowsB[n][f"{tb}_comp_rank"]
        d = 0
        for x, y in zip(a, b):
            tot += 1
            same_rank += x == y
            ha, hb = x is not None and x < k, y is not None and y < k
            gain += (hb and not ha)
            loss += (ha and not hb)
            d += hb - ha
        per.append((d, len(a)))
    d = np.array([x for x, _ in per], float)
    nc = np.array([y for _, y in per], float)
    idx = rng.integers(0, len(per), (2000, len(per)))
    bs = d[idx].sum(1) / nc[idx].sum(1)
    return {"from": ra, "to": rb, "n_cases": len(ids_), "n_components": tot, f"newly_hit@{k}": int(gain), f"lost@{k}": int(loss),
            "identical_rank_components": int(same_rank), "diff_micro": round(float(d.sum() / nc.sum()), 4),
            "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]}


M["paired"]["prev→R4 (380, 재현 확인)"] = paired("prev_lambda_w0.25", "R4_all_prev", c380)
M["paired"]["R4→R0 (380, 설정 3개 동시: 검사 v1→v3·주호소 k·환자군 고정→선택)"] = paired("R4_all_prev", PRIMARY, c380)
M["paired"]["prev→R0 (535, 코드·설정 다수 혼재 — 단일 원인 아님)"] = paired("prev_lambda_w0.25", PRIMARY, all_ids)
M["paired"]["R0→modabl_base (535, 연결 4개 동시 켬 + 코드 변경)"] = paired(PRIMARY, "modabl_base", all_ids)
M["paired"]["R0→litdedup_L0_name (535, 같은 설정 이름·다른 코드 시점 — 재실행 차이 참고)"] = paired(PRIMARY, "litdedup_L0_name", all_ids)
M["paired"]["modabl_base→modabl_no04b (535, 04B 제거)"] = paired("modabl_base", "modabl_no04b", all_ids)
M["paired"]["modabl_base→modabl_b6s (535, B6s + 18:46 엔진 수정 혼재 의심)"] = paired("modabl_base", "modabl_b6s", all_ids)

# 155 제외 사례 특성(메타데이터)
pos = [i for i, (n, e) in enumerate(order4) if e]
M["excluded155_profile"] = {
    "n_cases": len(e155), "n_components": sum(len(comps_of(truth[n])) for n in e155),
    "error_types": dict(Counter(err4.values())),
    "src": {"excluded": dict(Counter(truth[n]["src"] for n in e155)), "common380": dict(Counter(truth[n]["src"] for n in c380))},
    "multi_rate": {"excluded": round(float(np.mean([truth[n]["is_multi"] for n in e155])), 4), "common380": round(float(np.mean([truth[n]["is_multi"] for n in c380])), 4)},
    "R0_consistent_rate": {"excluded": round(float(np.mean([rows0[n]["consistent"] for n in e155])), 4), "common380": round(float(np.mean([rows0[n]["consistent"] for n in c380])), 4)},
    "R4_rows_file_positions_of_errors(완료 순서)": {"first": min(pos), "last": max(pos), "n": len(pos), "n_rows": len(order4),
                                               "longest_consecutive_error_run": max(len(s) for s in "".join("E" if e else "." for _, e in order4).split(".")),
                                               "errors_by_decile_of_file": [sum(1 for p in pos if int(p * 10 / len(order4)) == q) for q in range(10)]}}
M["gold_assessability"] = {"time": dict(Counter(r["assessability_time"] for r in recs)), "text_mention": dict(Counter(r["gold_text_mention"] for r in recs)),
                           "text_mention_by_stage_R0": {s: dict(Counter(r["gold_text_mention"] for r in recs if r["first_fail_stage"] == s)) for s in ("PASS", "F0", "F1", "F2", "F6", "F7", "F9_F2orF7")}}
M["kb"] = {"gold_cui_components": sum(1 for r in recs if r["gold_match_mode"] == "CUI"), "gold_in_kb_concept": sum(1 for r in recs if r["gold_in_kb_concept"]),
           "gold_kb_profile_zero": sum(1 for r in recs if r["gold_match_mode"] == "CUI" and r["gold_kb_profile_rel_max"] == 0),
           "gold_children_over_300": sum(1 for r in recs if r["gold_children_over_300"]),
           "F1_profile_zero": sum(1 for r in recs if r["first_fail_stage"] == "F1" and r["gold_kb_profile_rel_max"] == 0),
           "F1_by_prior_bin": dict(Counter(r["gold_prior_bin_MIMIC4_INPT"] for r in recs if r["first_fail_stage"] == "F1")),
           "F6_by_prior_bin": dict(Counter(r["gold_prior_bin_MIMIC4_INPT"] for r in recs if r["first_fail_stage"] == "F6")),
           "PASS_by_prior_bin": dict(Counter(r["gold_prior_bin_MIMIC4_INPT"] for r in recs if r["first_fail_stage"] == "PASS")),
           "F6_by_prior_term_bin": dict(Counter(r["prior_term_vs_top1_bin(λ.25)"] for r in recs if r["first_fail_stage"] == "F6")),
           "PASS_by_prior_term_bin": dict(Counter(r["prior_term_vs_top1_bin(λ.25)"] for r in recs if r["first_fail_stage"] == "PASS")),
           "stage_by_route_R0": {rt: dict(Counter(r["first_fail_stage"] for r in recs if r["cand_route_class(prepare)"] == rt)) for rt in {r["cand_route_class(prepare)"] for r in recs}},
           "F6_rank_bins_R0": dict(Counter("21-30" if r["rank_0based"] < 30 else "31-40" if r["rank_0based"] < 40 else "41-60" for r in recs if r["first_fail_stage"] == "F6")),
           "doctor_link_hit_R0": {s: sum(1 for r in recs if r["first_fail_stage"] == s and r["in_doctor_link"]) for s in ("PASS", "F6", "F1", "F2", "F7", "F9_F2orF7")},
           "F7_check_doctor_rank_none": sum(1 for r in recs if r["first_fail_stage"] == "F7" and r["doctor_rank_0based(case)"] is None),
           "F7_total": sum(1 for r in recs if r["first_fail_stage"] == "F7"),
           "F7_by_case_review": dict(Counter(r["case_review_state"] for r in recs if r["first_fail_stage"] == "F7")),
           "PASS_by_case_review": dict(Counter(r["case_review_state"] for r in recs if r["first_fail_stage"] == "PASS")),
           "F7_doctor_prof_zero_proxy(INSUFFICIENT)": sum(1 for r in recs if r["first_fail_stage"] == "F7" and r["case_review_state"] == "INSUFFICIENT"),
           "stage_by_text_mention": None}
(A / "work/metrics.json").write_text(json.dumps(M, ensure_ascii=False, indent=1))
print(json.dumps(val, ensure_ascii=False))
