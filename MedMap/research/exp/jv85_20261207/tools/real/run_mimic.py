"""JV v0.2 재평가(3-4): v0.3 run_mimic 사본 — 검체 번호를 원본 labevents 추출본(t2d_id_labs_raw)에서 전달하고, 같은 사례를
후속 연결 규칙 v03(수정 전) · v2(공통 함수) 두 가지로 평가해 비교한다. 사용: python run_mimic.py <T2D|ID> <N> <이름>  — safe_run 경유.
(원 설명) MIMIC-IV 실제 환자 후향 평가(v0.3). 사용: python run_mimic.py <T2D|ID|PE> <N> <이름>  — safe_run 경유.
출력: local_protected/real_<이름>.jsonl(사례별 — 해시 ID, 환자 원문 없음) · outputs/real/agg_<이름>.json(집계 숫자만).
- T2D·ID: DEV2(BASE-12C DEV − TEST2) 환자만(split_guard 검사), 모의 가설(SIMULATED_HYPOTHESIS) — 실제 의료진 판단 아님.
- PE: MIMIC-IV-Ext-PE(이전 개발에 쓰인 제외 집합 — 봉인 아님, 독립 평가 아님), CTPA 판독 시각 = 간접 기준 시점(INDIRECT_TEST_DECISION).
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import os

import polars as pl

A = Path(__file__).resolve().parents[2]
EXP = A.parent
sys.path.insert(0, str(A / "tools" / "real"))
sys.path.insert(0, str(EXP / "base12_eval_design" / "tools"))
import realcases as RC  # noqa: E402

LAB = str(A / "local_protected/t2d_id_labs_raw.parquet")   # v0.2: 원본 추출(검체 번호 포함), 같은 DEV2 환자
CTPA_MAP = {"negative": "NORMAL", "acute": "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", "subsegmental": "ISOLATED_SUBSEGMENTAL_DEFECT", "equivocal": "NON_DIAGNOSTIC"}   # chronic = 대응 없음


def dev2_subjects():
    d = pl.read_parquet(EXP / "base12_eval_design/local_protected/split_b12c.parquet")
    t2 = set(pl.read_parquet(EXP / "base12_eval_design/local_protected/split_test2.parquet")["subject_id"].cast(pl.Utf8))
    return {s for s, sp in zip(d["subject_id"].cast(pl.Utf8), d["split"]) if sp == "DEV" and s not in t2}


def build_lab_cohort(kind, n):
    items = {"T2D": {50852: ("HBA1C", "HbA1c"), 50931: ("GLU", "glucose"), 52569: ("GLU", "glucose")},
             "ID": {50924: ("FERRITIN", "ferritin"), 50889: ("CRP", "crp")}}[kind]
    anchor = {"T2D": 50852, "ID": 50924}[kind]
    window_h = {"T2D": 180 * 24, "ID": 30 * 24}[kind]
    dev = dev2_subjects()
    df = (pl.scan_parquet(LAB).filter(pl.col("itemid").is_in(list(items)) & pl.col("storetime").is_not_null() & pl.col("charttime").is_not_null())
          .select(["subject_id", "itemid", "charttime", "storetime", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "specimen_id"]).collect())
    df = df.with_columns(pl.col("subject_id").cast(pl.Utf8)).filter(pl.col("subject_id").is_in(list(dev)))
    anc = df.filter((pl.col("itemid") == anchor) & pl.col("valuenum").is_not_null()).group_by("subject_id").agg(pl.col("storetime").min().alias("t_ref"))
    subs = sorted(anc["subject_id"].to_list(), key=RC.stable_rank)
    stats = {"n_dev2_subjects_with_anchor": len(subs)}
    tref = dict(zip(anc["subject_id"], anc["t_ref"]))
    cases = []
    for s in subs[:n]:
        t = tref[s]
        rows = df.filter((pl.col("subject_id") == s) & (pl.col("storetime") <= t + timedelta(hours=window_h)) & (pl.col("charttime") >= t - timedelta(days=7 if kind == "T2D" else 30)))
        obs = []
        for i, r in enumerate(rows.sort("storetime").iter_rows(named=True)):
            short, name = items[r["itemid"]]
            obs.append(RC.lab_obs(f"L{i:04d}", short, name, r["valuenum"], r["valueuom"], r["charttime"], r["storetime"], (r["ref_range_lower"], r["ref_range_upper"]),
                                  specimen=r["specimen_id"] or None))
        t_iso = RC.iso(t)
        now, fut, _unk = RC.split_time(obs, t_iso)
        cases.append({"cid": RC.stable_rank("C|" + s)[:12], "hyp_type": "SIMULATED_HYPOTHESIS", "window_h": window_h,
                      "case": {"timezone": "UTC", "timezone_basis": "NOMINAL_SINGLE_CLOCK(MIMIC-IV 시각은 시간대 없음·환자별 이동 시계 — BASE-10B 계약(시간대 필수)용 명목 표기, 순서·간격만 보존, 실제 시각 주장 아님)", "case_id": RC.stable_rank("C|" + s)[:12], "judgment": {"disease_text": {"T2D": "type 2 diabetes mellitus", "ID": "iron deficiency"}[kind],
                                                                                    "stage": "SUSPECTED", "at": t_iso, "reasons": None}, "observations": now},
                      "future": fut})
    return cases, stats


def build_pe(n):
    ext = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv"), columns=["note_id", "subject_id", "Type_of_PE", "charttime", "storetime"], infer_schema_length=0)
    labs = pl.read_parquet(A / "local_protected/extpe_labs.parquet")
    labs = labs.with_columns(pl.col("subject_id").cast(pl.Utf8),
                             *[(pl.col(c).str.to_datetime(strict=False) if labs.schema[c] == pl.Utf8 else pl.col(c).cast(pl.Datetime)).alias(c) for c in ("charttime", "storetime")])
    nt = pl.read_parquet(A / "local_protected/extpe_note_times.parquet")   # Ext-PE CSV 시각은 두 자리 연도 → 원본 radiology 판독 시각 사용
    ntm = {r["note_id"]: (r["charttime"], r["storetime"]) for r in nt.iter_rows(named=True)}
    notes = sorted(ext.iter_rows(named=True), key=lambda r: RC.stable_rank(r["note_id"]))
    stats = {"n_extpe_notes": len(notes), "type_unmapped": 0, "lab_time_parse_null": int(labs["charttime"].is_null().sum() + labs["storetime"].is_null().sum())}
    cases = []
    for r in notes[:n]:
        ct, stt = ntm[r["note_id"]]
        t = datetime.fromisoformat(ct.replace(" ", "T")[:19])
        sub = labs.filter((pl.col("subject_id") == r["subject_id"]) & (pl.col("charttime") >= t - timedelta(hours=48)) & (pl.col("storetime") <= t + timedelta(days=7)))
        obs = []
        for i, x in enumerate(sub.sort("storetime").iter_rows(named=True)):
            interp = "POSITIVE" if (x["flag"] or "").lower() == "abnormal" else ("NEGATIVE" if (x["valuenum"] is not None and x["ref_range_upper"] is not None and x["valuenum"] <= x["ref_range_upper"]) else None)
            if interp:   # 검사실 이상 표시·참고범위 기준 판정(연령 보정 아님)
                obs.append(RC.code_obs(f"D{i:03d}", "OBS:DDIMER_INTERPRETATION", interp, x["charttime"], x["storetime"]))
        cat = CTPA_MAP.get((r["Type_of_PE"] or "").strip().lower())
        if cat is None:
            stats["type_unmapped"] += 1
        else:
            obs.append(RC.code_obs("CTPA", "OBS:CTPA_RESULT", cat, ct, stt))
        t_iso = RC.iso(t)
        now, fut, _u = RC.split_time(obs, t_iso)
        cases.append({"cid": RC.stable_rank("P|" + r["note_id"])[:12], "hyp_type": "INDIRECT_TEST_DECISION", "window_h": 7 * 24, "ctpa_label": cat or "UNMAPPED",
                      "case": {"timezone": "UTC", "timezone_basis": "NOMINAL_SINGLE_CLOCK(MIMIC-IV 시각은 시간대 없음·환자별 이동 시계 — BASE-10B 계약(시간대 필수)용 명목 표기, 순서·간격만 보존, 실제 시각 주장 아님)", "case_id": RC.stable_rank("P|" + r["note_id"])[:12], "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": t_iso, "reasons": None},
                               "observations": now}, "future": fut})
    return cases, stats


def aggregate(rows, stats):
    agg = {"n_cases": len(rows), "errors": sum(1 for r in rows if r.get("error")), "build": stats,
           "base_state": dict(Counter(r.get("base_state") for r in rows if not r.get("error"))),
           "base_remaining": dict(Counter(str(r.get("base_remaining")) for r in rows if not r.get("error"))),
           "criteria_run": dict(Counter(r.get("criteria_run") for r in rows if not r.get("error"))),
           "accuracy": dict(Counter(str(r.get("accuracy"))[:20] for r in rows if not r.get("error"))),
           "n_with_candidates": sum(1 for r in rows if r.get("n_candidates")), "methods": {}}
    ok = [r for r in rows if not r.get("error") and r.get("base_state") == "UNDETERMINED" and r.get("n_candidates")]
    common = [r for r in ok if all(r["methods"][m]["followup"] for m in RC.METHODS)]
    agg["n_undetermined_with_candidates"] = len(ok)
    agg["n_common_followup"] = len(common)
    for m in RC.METHODS:
        xs = [r["methods"][m] for r in ok]
        fu = [x for x in xs if x["followup"]]
        cm = [r["methods"][m] for r in common]
        agg["methods"][m] = {"n": len(xs), "picked_kind": dict(Counter(str(x["picked_kind"]) for x in xs)), "followup": len(fu),
                             "decided_all_cases": sum(x["decided"] for x in xs), "decided_among_followup": sum(x["decided"] for x in fu),
                             "pred_decides_any": sum(bool(x["decides_any_pred"]) for x in xs), "pred_decides_all": sum(bool(x["decides_all_pred"]) for x in xs),
                             "matches_actual_first": sum(x["matches_actual_first"] for x in xs),
                             "mean_after_remaining_followup": round(sum(x["after_remaining"] or 0 for x in fu) / len(fu), 3) if fu else None,
                             "median_hours_to_info": sorted(x["hours_to_info"] for x in fu)[len(fu) // 2] if fu else None,
                             "common_decided": sum(x["decided"] for x in cm),
                             "picked_key": dict(Counter(str(x["picked"]).split(":", 1)[-1] for x in xs)),
                             "first_non_safety_key": dict(Counter(str(x.get("first_non_safety")).split(":", 1)[-1] for x in xs)),
                             "k3_any_followup": sum(1 for x in xs if x.get("k3_followups")), "k3_decided": sum(1 for x in xs if x.get("k3_decided")),
                             "k3_mean_after_remaining": round(sum(x.get("k3_after_remaining") or 0 for x in xs if x.get("k3_followups")) / max(1, sum(1 for x in xs if x.get("k3_followups"))), 3)}
    agg["future_keys"] = dict(Counter(k for r in ok for k in r.get("future_keys", [])))
    return agg


def main():
    kind, n, name = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    t0 = time.time()
    if kind == "PE":
        raise SystemExit("PE 는 이번 재평가 범위 밖(검체 번호 추출 대상 아님)")
    cases, stats = build_lab_cohort(kind, n)
    stats["build_sec"] = round(time.time() - t0, 1)
    rule = os.environ.get("JV_FOLLOWUP_RULE", "v2")
    RC.FOLLOWUP_RULE = rule
    rows = []
    for c in cases:
        try:
            r = RC.evaluate_case(c["case"], c["future"], c["window_h"], c["cid"])
        except Exception as e:  # noqa: BLE001
            import traceback
            r = {"error": f"{type(e).__name__}", "tb": traceback.format_exc()[-800:]}
        r.update({"cid": c["cid"], "hyp_type": c["hyp_type"], "n_obs_now": len(c["case"]["observations"]), "n_future": len(c["future"]), "ctpa_label": c.get("ctpa_label"),
                  "half": "STATS" if c["cid"][0] in "01234567" else "EVAL"})
        rows.append(r)
    # B 방식 통계: STATS 절반 환자에서 후보 정보의 실제 확보 비율(관측 수·표본 수) → EVAL 절반에서 NEW_STATS 평가(같은 환자 미사용)
    avail = {}
    for r in rows:
        if r.get("error") or r["half"] != "STATS":
            continue
        for k, v in (r.get("cand_followup") or {}).items():
            a = avail.setdefault(k, {"n": 0, "obtained": 0})
            a["n"] += 1
            a["obtained"] += int(v)
    for a in avail.values():
        a["rate"] = a["obtained"] / a["n"] if a["n"] else None
    for c, r in zip(cases, rows):
        if r.get("error") or r["half"] != "EVAL" or r.get("base_state") != "UNDETERMINED" or not r.get("n_candidates"):
            continue
        r["methods"]["NEW_STATS"] = RC.eval_new_stats(c["case"], c["future"], c["window_h"], r, avail)
    with open(A / f"local_protected/real_{name}.jsonl", "w") as fo:
        for r in rows:
            r.pop("_sel", None)
            r.pop("_led", None)
            fo.write(json.dumps(r, default=str) + "\n")
    agg = aggregate(rows, stats)
    agg["availability_stats_half"] = {k: v for k, v in sorted(avail.items(), key=lambda kv: -kv[1]["n"])[:30]}
    ev = [r for r in rows if r.get("half") == "EVAL" and "NEW_STATS" in (r.get("methods") or {})]
    agg["eval_half"] = {"n": len(ev), "methods": {m: {"followup": sum(r["methods"][m]["followup"] for r in ev), "decided": sum(r["methods"][m]["decided"] for r in ev),
                                                      "k3_any_followup": sum(1 for r in ev if r["methods"][m].get("k3_followups")),
                                                      "k3_decided": sum(1 for r in ev if r["methods"][m].get("k3_decided")),
                                                      "matches_actual_first": sum(r["methods"][m]["matches_actual_first"] for r in ev),
                                                      "picked_key": dict(Counter(str(r["methods"][m]["picked"]).split(":", 1)[-1] for r in ev))}
                                                  for m in RC.METHODS + ["NEW_STATS"]}}
    agg["sec"] = round(time.time() - t0, 1)
    agg["followup_rule"] = rule
    agg["link_audit"] = {"n": len(RC.LINK_AUDIT), "linked": sum(a["linked"] for a in RC.LINK_AUDIT),
                         "by_kind_linked": dict(Counter(f"{a['kind']}|{a['linked']}" for a in RC.LINK_AUDIT)),
                         "reject_codes": dict(Counter(c for a in RC.LINK_AUDIT if not a["linked"] for c in a["codes"]))}
    agg["hyp_type"] = dict(Counter(r["hyp_type"] for r in rows))
    agg["n_obs_now_zero"] = sum(1 for r in rows if r["n_obs_now"] == 0)
    agg["ctpa_label"] = dict(Counter(str(r.get("ctpa_label")) for r in rows))
    (A / f"outputs/real/agg_{name}.json").write_text(json.dumps(agg, ensure_ascii=False, indent=1, default=str))
    print("done", agg["n_cases"], agg["errors"], agg["sec"])
    sys.exit(3 if agg["errors"] else 0)


if __name__ == "__main__":
    main()
