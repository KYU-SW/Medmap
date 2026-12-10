"""85회차 MIMIC-IV-Ext-PE 실제 환자 트랙 B·C·D·E — docs/PREREG_MIMIC85_TRACKS.md 고정 규칙. 제한 자료: safe_run 으로만.
사용: python eval85/real/mimic_tracks85.py <묶음 번호 0|1> <묶음 수 2> <N 환자 60>
출력: local_protected/mimic85_tracks_<k>.jsonl(사례별, 해시 ID · 원문 없음) · outputs/real/mimic85_tracks_<k>.json(집계 숫자만)."""
import json
import sys
import time
import traceback
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

H = Path(__file__).resolve().parents[2]
for p in (H, H / "tools", H / "tools" / "real"):
    sys.path.insert(0, str(p))
import realcases as RC  # noqa: E402
from ctpa_labels86 import CTPA_MAP, interpret_label  # noqa: E402
from jv import pipeline as P  # noqa: E402
from vcore import timepolicy as TP  # noqa: E402

V3 = H.parent / "verify_core_v03_20261206"
HOSP = Path.home() / "medmap_ext_data/mimic4/mimiciv_3.1/hosp"
DD = {50915, 51196, 52551}


def build(n):
    ext = pl.read_csv(Path.home() / "medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv", columns=["note_id", "subject_id", "Type_of_PE"], infer_schema_length=0)
    nt = pl.read_parquet(V3 / "local_protected/extpe_note_times.parquet")
    ntm = {r["note_id"]: (r["charttime"], r["storetime"]) for r in nt.iter_rows(named=True)}
    labs = pl.read_parquet(H / "local_protected/extpe_labs85.parquet").with_columns(pl.col("subject_id").cast(pl.Utf8),
                                                                                  pl.col("charttime").str.to_datetime(strict=False), pl.col("storetime").str.to_datetime(strict=False))
    adm = pl.read_csv(HOSP / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "dischtime"], infer_schema_length=0).with_columns(
        pl.col("admittime").str.to_datetime(strict=False), pl.col("dischtime").str.to_datetime(strict=False))
    dx = pl.read_csv(HOSP / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], infer_schema_length=0)
    seen, cases = set(), []
    for r in sorted(ext.iter_rows(named=True), key=lambda r: RC.stable_rank(r["note_id"])):
        if r["subject_id"] in seen or r["note_id"] not in ntm:
            continue
        seen.add(r["subject_id"])
        ct, stt = ntm[r["note_id"]]
        t = datetime.fromisoformat(ct.replace(" ", "T")[:19])
        sub = labs.filter((pl.col("subject_id") == r["subject_id"]) & (pl.col("charttime") >= t - timedelta(hours=48)) & (pl.col("storetime") <= t + timedelta(days=7)))
        obs, notused = [], Counter()
        for i, x in enumerate(sub.sort("storetime").iter_rows(named=True)):
            it = int(x["itemid"])
            if it in DD:
                interp = "POSITIVE" if (x["flag"] or "").lower() == "abnormal" else ("NEGATIVE" if (x["valuenum"] is not None and x["ref_range_upper"] is not None and x["valuenum"] <= x["ref_range_upper"]) else None)
                if interp:
                    obs.append(RC.code_obs(f"D{i:03d}", "OBS:DDIMER_INTERPRETATION", interp, x["charttime"], x["storetime"]))
            elif it == 50963 and x["valuenum"] is not None:
                obs.append(RC.lab_obs(f"N{i:03d}", "NTPROBNP", "NT-proBNP", x["valuenum"], x["valueuom"], x["charttime"], x["storetime"], (x["ref_range_lower"], x["ref_range_upper"])))
            elif it == 50912 and x["valuenum"] is not None:
                obs.append(RC.lab_obs(f"C{i:03d}", "SCR", "creatinine", x["valuenum"], x["valueuom"], x["charttime"], x["storetime"], (x["ref_range_lower"], x["ref_range_upper"])))
            elif it == 51003:
                notused["TROPONIN_T_CONVENTIONAL_ASSAY"] += 1   # 지식 묶음은 고감도 트로포닌 기준 — 검사법 다름, 입력 안 함(사전 고정)
            elif it == 51301:
                notused["WBC_NOT_IN_KNOWLEDGE"] += 1
        t_iso = RC.iso(t)
        now, fut, unk = RC.split_time(obs, t_iso)
        cat = CTPA_MAP.get((r["Type_of_PE"] or "").strip().lower())
        a = adm.filter((pl.col("subject_id") == r["subject_id"]) & (pl.col("admittime") <= t) & (pl.col("dischtime") >= t))
        codes = set(dx.filter(pl.col("hadm_id").is_in(a["hadm_id"].to_list()))["icd_code"].to_list()) if a.height else set()
        ref = {"HF": any(c.startswith(("I50", "428")) for c in codes), "MI": any(c.startswith(("I21", "410")) for c in codes),
               "PNEUMONIA": any(c.startswith(("J12", "J13", "J14", "J15", "J16", "J17", "J18", "480", "481", "482", "483", "485", "486")) for c in codes),
               "admission_found": bool(a.height)}
        cases.append({"cid": RC.stable_rank("P85|" + r["note_id"])[:12], "ctpa": cat or "UNMAPPED", "ctpa_source": interpret_label(r["Type_of_PE"]), "ref": ref, "notused": dict(notused), "n_unknown_time": len(unk),
                      "ctpa_obs": RC.code_obs("CTPA", "OBS:CTPA_RESULT", cat, ct, stt) if cat else None,
                      "case": {"case_id": "m85", "timezone": "UTC", "timezone_basis": "NOMINAL_SINGLE_CLOCK(MIMIC naive — 순서·간격만)",
                               "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": t_iso, "reasons": []}, "observations": now},
                      "n_future": len(fut)})
        if len(cases) >= n:
            break
    return cases


def main():
    k, K, n = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    cases = build(n)
    mine = [c for i, c in enumerate(cases) if i % K == k]
    C, rows = Counter(), []
    t0 = time.time()
    for c in mine:
        row = {"cid": c["cid"], "ctpa": c["ctpa"], "ctpa_source": c["ctpa_source"], "ref": c["ref"], "notused": c["notused"]}
        try:
            case = c["case"]
            fut_in = sum(1 for o in case["observations"] if TP.cmp(o.get("available_at"), case["judgment"]["at"], "UTC") not in (None, -1, 0))
            upd = {"new_observations": [c["ctpa_obs"]], "review_at": c["ctpa_obs"]["available_at"]} if c["ctpa_obs"] else {}
            r = P.verify_full(case, "T3", **upd)
            first = r.get("previous") or r
            alts = {a["disease"] for a in first["run"]["alternatives"] + first["run"]["comorbidity"]}
            nt_pairs = [pr["D1"]["labels"] for it in first["analysis"]["items"] if "NTPROBNP" in it["key"] for pr in it["pairs"]]
            ctpa_t = [t["test_status"] for t in first["plan"]["tests"] if "CTPA" in json.dumps(t.get("keys") or [t["key"]])]
            dd_t = [t["test_status"] for t in first["plan"]["tests"] if "DDIMER" in json.dumps(t.get("keys") or [t["key"]])]
            row.update({"inputs": Counter(o.get("b09_test") or o.get("b09_code") for o in case["observations"]), "future_in_input": fut_in,
                        "stage_B": first["axes"]["STAGE"]["verdict"], "support": first["axes"]["SUPPORT"]["status"], "reasons": [x["code"] for x in first["run"]["reasons"]],
                        "alts": sorted(alts), "hf_presented": "MM:HEART_FAILURE" in alts, "ntprobnp_pairs": nt_pairs,
                        "ctpa_status": ctpa_t, "ddimer_status": dd_t,
                        "claim_errors": len(first["claim_errors"]), "contract": len(first["contract_violations"])})
            if c["ctpa_obs"]:
                after = r["run"]["sufficiency"]["criteria_state"]
                row["E"] = {"before": first["run"]["sufficiency"]["criteria_state"], "after": after, "label": c["ctpa"],
                            "consistent": None, "evaluation_status": "NOT_EVALUATED",
                            "reason": "Dataset PE label is not a gold label for full stage sufficiency",
                            "claim_errors_after": len(r["claim_errors"]), "contract_after": len(r["contract_violations"])}
            else:
                row["E"] = {"before": first["run"]["sufficiency"]["criteria_state"], "after": None,
                            "label": c["ctpa"], "consistent": None, "evaluation_status": "NOT_EVALUATED",
                            "reason": "Source label cannot safely instantiate criteria observation",
                            "claim_errors_after": 0, "contract_after": 0}
        except Exception:  # noqa: BLE001
            row["error"] = traceback.format_exc().splitlines()[-1][:120]
        rows.append(row)
    with (H / "local_protected" / f"mimic85_tracks_{k}.jsonl").open("w") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False, default=str) + "\n")
    agg = {"shard": k, "n": len(rows), "errors": sum(1 for x in rows if x.get("error")), "sec": round(time.time() - t0)}
    (H / "outputs" / "real" / f"mimic85_tracks_{k}.json").write_text(json.dumps(agg, indent=1))
    print("done")


if __name__ == "__main__":
    main()
