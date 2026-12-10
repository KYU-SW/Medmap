"""EXP-02 단계 3: 실제 MIMIC ED 체류 → T0/T1/T2 환자 그래프 → EXP-01b 추론 → 경로 상태 변화.

입력 : SEALED/<extract>/{cohort,labs,ecg,radiology}.parquet (extract_cohort.py)
출력 : SEALED/timeline_<시각>/ 환자 단위(체류별 JSON, 표본 한국어 보고, 영상 문장 검토표) — 세션 비열람
       outputs/timeline_<시각>/ 공개 집계(timeline_public.json, timeline_public_ko.md) — '<10' 가림
성능·정확도 계산 없음. ED 진단 코드는 코호트 묶음 이름으로만 쓰고 근거·정답으로 쓰지 않는다.
working diagnosis 는 자료에 없으므로 만들지 않는다(assess_working_dx 미실행).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd

import mimic_adapter as A
from cohort import DISEASE_ICD
from mimic_paths import SEALED, cell

from graph_engine import PatientRecord, ReasoningSession, Status, infer  # noqa: E402  (mimic_adapter 가 경로 추가)
from knowledge_real_kg import build_real_graph  # noqa: E402
from report_ko import render_ko, to_json  # noqa: E402

N_SAMPLE = 5                                   # 질환별 상세 보고 표본(sha256 순, 사전 고정)
N_REVIEW = 80                                  # 영상 문장 검토표 표본
RULE_KO = {"SUPPORTS": "SATISFIED", "UNMET": "NOT_SATISFIED", "UNKNOWN": "UNKNOWN", "DISABLED": "DISABLED"}


def rule_label(p) -> str:
    """규칙 경로 상태 → 보고 어휘. 본문 충족 + 적용 조건 미확정은 SATISFIED 와 분리(예: HIV 상태 모름 + 증상 → 선별 규칙)."""
    if p.state == "SUPPORTS" and "[적용 조건 미확정]" in p.detail:
        return "BODY_SATISFIED_GATE_UNKNOWN"
    return RULE_KO.get(p.state, p.state)


def h(x) -> str:
    return hashlib.sha256(f"EXP02|{x}".encode()).hexdigest()


def tsv(x):
    return None if pd.isna(x) else A.ts(pd.Timestamp(x))


def stay_records(st: dict, labs: pd.DataFrame, ecg: pd.DataFrame, rad: pd.DataFrame) -> dict:
    pid = f"S{h(st['stay_id'])[:10]}"
    T = A.timepoints(pd.Timestamp(st["intime"]), pd.Timestamp(st["outtime"]))
    t0, t1, t2 = T
    now = A.triage_records(pid, st, t0)
    future, review = [], []
    stats = Counter()
    # 검사
    lrows = []
    for r in labs.itertuples(index=False):
        d = r._asdict()
        if not pd.isna(d["hadm_id"]) and not pd.isna(st["hadm_id"]) and d["hadm_id"] != st["hadm_id"] \
                and t0 <= (tsv(d["charttime"]) or -1) <= t2:
            stats["lab_hadm_mismatch_in_window"] += 1
        d["charttime"], d["storetime"] = tsv(d["charttime"]), tsv(d["storetime"])
        lrows.append(d)
    ln, lf, ls = A.lab_records(pid, lrows, t0, t2)
    now += ln
    future += lf
    stats["lab_no_storetime_in_window"] += ls["no_storetime"]
    pend = ls["pending_rows"]
    stats["lab_pending_at_T1"] = sum(1 for c, s in pend if c <= t1 < s)
    stats["lab_pending_at_T2"] = sum(1 for c, s in pend if c <= t2 < s)
    # ECG(ed_stay_id 로 연결)
    for r in ecg.itertuples(index=False):
        d = r._asdict()
        if d["subject_id_ext"] != st["subject_id"]:
            stats["ecg_subject_mismatch"] += 1
            continue
        et = tsv(d["ecg_time_ext"])
        if et is None or not (t0 <= et <= t2):
            stats["ecg_outside_window"] += 1
            continue
        now += A.ecg_records(pid, d["study_id"], et, [d[f"report_{i}"] for i in range(18)])
        stats["ecg_used"] += 1
    # 영상(같은 subject, ED 체류 중 검사)
    for r in rad.itertuples(index=False):
        d = r._asdict()
        ct = tsv(d["charttime"])
        if ct is None or not (t0 <= ct <= t2):
            continue
        if not pd.isna(d["hadm_id"]) and not pd.isna(st["hadm_id"]) and d["hadm_id"] != st["hadm_id"]:
            stats["rad_hadm_mismatch_in_window"] += 1
        stt = tsv(d["storetime"])
        cls = A.classify_exam(d["exam_name"])
        stats[f"exam_{cls}"] += 1
        if stt is None:
            stats["rad_no_storetime"] += 1
            continue
        recs, rv = A.radiology_records(pid, d["note_id"], d["exam_name"], d["text"], ct, stt)
        review += [(pid, *x) for x in rv]
        (now if stt <= t2 else future).extend(recs)
        if cls == "CTA_CHEST" and re.search(A.RAD_TERMS["CONCEPT:ctpa_filling_defect"][0], A.indication_section(d["text"]), re.I):
            stats["cta_indication_mentions_pe"] += 1
    return {"pid": pid, "T": T, "now": now, "future": future, "review": review, "stats": stats}


def run_stay(g, x: dict, sex) -> dict:
    t0, t1, t2 = x["T"]
    pr = PatientRecord(x["pid"], sex=sex)
    for r in x["now"]:
        if r.recorded_at <= t0:
            pr.add(r)
    sess = ReasoningSession(g, pr, t0)
    infs = [sess.current]
    steps = []
    for lo, hi in ((t0, t1), (t1, t2)):
        batch = [r for r in x["now"] if lo < r.recorded_at <= hi]
        inf, tr, aff = sess.update(batch, hi)
        infs.append(inf)
        steps.append({"n_new": len(batch), "changed": sorted({r.node_id for r in batch}), "recomputed": sorted(aff),
                      "transitions": tr})
    return {"pr": pr, "infs": infs, "steps": steps, "checks": consistency_checks(g, x, infs, sex)}


def consistency_checks(g, x: dict, infs: list, sex=None) -> dict:
    """미래 기록까지 모두 넣은 기록부로 각 시점 전체 재계산 → 세션(증분) 결과와 같아야 함(미래 누출 없음 + 증분=전체)."""
    pr_all = PatientRecord(x["pid"] + "-all", sex=sex)
    for r in x["now"] + x["future"]:
        pr_all.add(r)
    checks = {"leak_or_incremental_mismatch": 0, "future_records_excluded": 0, "dx_node_in_evidence": 0}
    for T, inf in zip(x["T"], infs):
        full = infer(g, pr_all, T)
        if json.dumps(to_json(full), sort_keys=True) != json.dumps(to_json(inf), sort_keys=True):
            checks["leak_or_incremental_mismatch"] += 1
        checks["future_records_excluded"] += sum(1 for r in pr_all.all_records() if r.recorded_at > T)
        if any(o.recorded_at > T for o in pr_all.view(T).values()):
            checks["leak_or_incremental_mismatch"] += 1
    checks["dx_node_in_evidence"] = sum(1 for r in x["now"] + x["future"] if r.node_id.startswith("DX:"))
    return checks


def summarize(g, res_by_disease: dict) -> dict:
    out = {}
    rules = sorted(n for n, v in g.nodes.items() if v.kind == "RULE")
    for D, items in res_by_disease.items():
        s = {"n_stays": cell(len(items))}
        src_any = Counter()
        node_status = {k: Counter() for k in ("T0", "T1", "T2")}
        supports = {k: Counter() for k in ("T0", "T1", "T2")}
        trans = Counter()
        rule_state = {k: {r: Counter() for r in rules} for k in ("T0", "T1", "T2")}
        evaluated_paths = Counter()
        no_edge_pos = Counter()
        out_graph = Counter()
        n_pos_in_graph = {k: 0 for k in ("T0", "T1", "T2")}
        st_counts = Counter()
        why = Counter()
        checks = Counter()
        for x, rr in items:
            for k, v in x["stats"].items():
                if v:
                    st_counts[k] += 1                 # 해당 사건이 1번 이상 있었던 체류 수
            for k, v in rr["checks"].items():
                checks[k] += v
            st_counts["any_future_record"] += bool(x["future"])
            for r in x["now"]:
                if r.source_type in ("lab", "radiology_report"):
                    why[(r.node_id, r.status.value, r.provenance.split(" · ")[1])] += 1
            for typ in {r.source_type for r in x["now"]}:
                src_any[typ] += 1
            for k, T, inf in zip(("T0", "T1", "T2"), x["T"], rr["infs"]):
                view = rr["pr"].view(T)
                for n, o in view.items():
                    node_status[k][(n, o.status.value)] += 1
                n_pos_in_graph[k] += bool(inf.positive_in_graph)
                for d, de in inf.diseases.items():
                    if any(p.state == "SUPPORTS" for p in de.paths):
                        supports[k][d] += 1
                    for p in de.paths:
                        if p.rel == "RULE":
                            rule_state[k][p.path_id.split("->")[0]][rule_label(p)] += 1
                        if k == "T2" and p.state != "UNKNOWN":
                            evaluated_paths[p.path_id] += 1
                if k == "T2":
                    for n in inf.positive_out_of_graph:
                        out_graph[n] += 1
                    for n in inf.positive_in_graph:
                        if not any(e.rel in ("SUGGESTS", "RISK_FACTOR_FOR", "PART_OF", "GATES", "IS_A")
                                   for e in g.out_edges(n)):
                            no_edge_pos[n] += 1
            for si, step in enumerate(rr["steps"], 1):
                for t in step["transitions"]:
                    trans[(f"T{si-1}->T{si}", t.path_id, t.before, t.after)] += 1
        s["stays_with_source"] = {k: cell(v) for k, v in sorted(src_any.items())}
        s["stays_with_positive_in_graph"] = {k: cell(v) for k, v in n_pos_in_graph.items()}
        s["node_status_counts"] = {k: {f"{n}|{g.nodes[n].label if n in g.nodes else '그래프 밖'}|{stt}": cell(c)
                                       for (n, stt), c in sorted(v.items())} for k, v in node_status.items()}
        s["stays_with_supporting_path_by_disease"] = {k: {d: cell(v.get(d, 0)) for d in g.diseases()}
                                                      for k, v in supports.items()}
        s["rule_states"] = {k: {r: {a: cell(b) for a, b in sorted(c.items())} for r, c in v.items()}
                            for k, v in rule_state.items()}
        s["transitions"] = [{"step": a, "path_id": b, "before": c, "after": d_, "n": cell(n)}
                            for (a, b, c, d_), n in sorted(trans.items(), key=lambda z: (-z[1], z[0]))]
        s["paths_evaluated_at_T2"] = {"distinct_paths_any": len(evaluated_paths),
                                      "distinct_paths_ge10_stays": sum(1 for v in evaluated_paths.values() if v >= 10),
                                      "by_path": {k: cell(v) for k, v in sorted(evaluated_paths.items())}}
        s["positive_without_disease_edge_T2"] = {f"{n}|{g.nodes[n].label}": cell(v) for n, v in sorted(no_edge_pos.items())}
        s["positive_out_of_graph_T2"] = {n: cell(v) for n, v in sorted(out_graph.items())}
        s["stays_with_event"] = {k: cell(v) for k, v in sorted(st_counts.items())}
        s["checks_total"] = dict(checks)
        s["lab_radiology_status_reason_records"] = {f"{a}|{b}|{c}": cell(v) for (a, b, c), v in sorted(why.items())}
        out[D] = s
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extract", required=True, help="SEALED 아래 extract_* 폴더 이름")
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    t_start = time.time()
    src = SEALED / a.extract
    ts_ = datetime.now().strftime("%Y%m%d_%H%M")
    sdir = SEALED / f"timeline_{ts_}"
    (sdir / "stays").mkdir(parents=True, exist_ok=False)
    pub = Path(a.public_out)
    pub.mkdir(parents=True, exist_ok=False)
    co = pd.read_parquet(src / "cohort.parquet")
    labs = pd.read_parquet(src / "labs.parquet")
    ecg = pd.read_parquet(src / "ecg.parquet")
    rad = pd.read_parquet(src / "radiology.parquet")
    labs_by = dict(tuple(labs.groupby("subject_id")))
    ecg_by = dict(tuple(ecg.groupby("ed_stay_id")))
    rad_by = dict(tuple(rad.groupby("subject_id")))
    empty_l, empty_e, empty_r = labs.iloc[0:0], ecg.iloc[0:0], rad.iloc[0:0]
    g, meta = build_real_graph(extra_hp_nodes=A.EXTRA_HP_NODES, discriminators=True)
    res_by = defaultdict(list)
    review_all = []
    samples = {D: sorted(co[co["cohort_diseases"].str.contains(D, regex=False)]["stay_id"], key=h)[:N_SAMPLE]
               for D in DISEASE_ICD}
    sample_set = {s for v in samples.values() for s in v}
    for st in co.to_dict("records"):
        x = stay_records(st, labs_by.get(st["subject_id"], empty_l), ecg_by.get(st["stay_id"], empty_e),
                         rad_by.get(st["subject_id"], empty_r))
        rr = run_stay(g, x, st.get("gender"))
        for D in st["cohort_diseases"].split("|"):
            res_by[D].append((x, rr))
        review_all += x["review"]
        rec = {"stay_id": int(st["stay_id"]), "subject_id": int(st["subject_id"]), "pid": x["pid"],
               "cohort_diseases_posthoc": st["cohort_diseases"], "T": x["T"],
               "records": [{**{k: getattr(r, k) for k in ("node_id", "source_id", "observed_at", "recorded_at",
                                                          "source_type", "value", "provenance", "evidence_id", "unit")},
                            "status": r.status.value} for r in x["now"]],
               "future_records": [{"node_id": r.node_id, "status": r.status.value, "recorded_at": r.recorded_at,
                                   "source_type": r.source_type} for r in x["future"]],
               "inference": [to_json(inf) for inf in rr["infs"]],
               "steps": [{**{k: v for k, v in s.items() if k != "transitions"},
                          "transitions": [{"path_id": t.path_id, "before": t.before, "after": t.after, "kind": t.kind}
                                          for t in s["transitions"]]} for s in rr["steps"]],
               "stats": dict(x["stats"]), "checks": rr["checks"]}
        (sdir / "stays" / f"{x['pid']}.json").write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
        if st["stay_id"] in sample_set:
            L = [f"# 사례 {x['pid']} (코호트 묶음, 사후 진단: {st['cohort_diseases']}) — working diagnosis 기록 없음",
                 "실제 MIMIC 환자. 세션·외부 공유 금지."]
            for k, (T, inf) in enumerate(zip(x["T"], rr["infs"])):
                trs = rr["steps"][k - 1]["transitions"] if k else None
                L.append(render_ko(g, inf, transitions=trs, title=f"T{k}", compact=True))
            (sdir / f"sample_{x['pid']}.md").write_text("\n\n".join(L), encoding="utf-8")
    review_all.sort(key=lambda z: h(z[0] + z[1] + z[4][:40]))
    with open(sdir / "radiology_sentence_review.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pid", "node", "extracted_status", "exam_class", "sentence", "rule_category", "사람 판정(POS/NEG/UNC/오류)"])
        for row in review_all[:N_REVIEW]:
            w.writerow([*row, ""])
    summ = summarize(g, res_by)
    rev_counts = Counter((r[1], r[2]) for r in review_all)
    cat_counts = Counter((r[1], r[5]) for r in review_all)
    pub_res = {"created": datetime.now().isoformat(timespec="seconds"), "seconds": round(time.time() - t_start, 1),
               "extract": a.extract, "sealed_dir_name": sdir.name, "graph": g.name,
               "graph_counts": meta["counts"], "timepoints": "T0=ED intime(triage) · T1=min(intime+3h, outtime) · T2=ED outtime",
               "working_diagnosis_records": "없음(ED 의사 기록·discharge note 미보유) — 만들지 않음, assess_working_dx 미실행",
               "radiology_mentions_by_node_status": {f"{n}|{s}": cell(c) for (n, s), c in sorted(rev_counts.items())},
               "radiology_mentions_by_node_category": {f"{n}|{c_}": cell(c) for (n, c_), c in sorted(cat_counts.items())},
               "n_samples_sealed": {D: len(v) for D, v in samples.items()},
               "by_cohort_disease": summ}
    (pub / "timeline_public.json").write_text(json.dumps(pub_res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE {time.time() - t_start:.1f}s sealed={sdir.name} public={pub}", flush=True)


if __name__ == "__main__":
    main()
