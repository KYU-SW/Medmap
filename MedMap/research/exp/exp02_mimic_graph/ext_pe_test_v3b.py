"""EXP-02 동결 v3b 의 MIMIC-IV-Ext-PE TEST 분할 1회 평가(사용자 조건부 승인 2026-10-31). 동결 파일은 수정하지 않는다.

선행 검사(하나라도 실패하면 실행하지 않음)
  - 원본 CSV SHA = c675ed24…(공식 SHA256SUMS)
  - v2 동결 protocol(outputs/ext_pe_protocol_20261030_1554) 코드 SHA 일치
  - v3 동결 기록(outputs/ext_pe_v3_freeze_20261030_1802) 선정 = v3b, 코드 SHA 4개 일치
  - 분할: DEV 4,946 · TEST 14,996 · 두 분할에 걸친 subject 0
  - v3b TEST 사용 표지(outputs/EXT_PE_V3B_TEST_USED) 없음, 이전 TEST 결과 폴더 없음
  - v2 TEST 공식 예측 = 봉인 ext_pe_eval_20261030_1735 예측 파일(재계산 대조: 불일치 0 이어야 함)
비교: 같은 TEST 문서·같은 분모. 개별 비율 CI = Wilson 95%. 버전 차이 CI = subject 단위 짝 부트스트랩(2,000회, seed 20261031, 백분위 95%).
공개 = 집계('<10'), 봉인 = 문서별 v2·v3b 예측(원문 없음). 실행 후 사용 표지를 남겨 재실행을 거부한다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

import ext_pe_eval as X
import ext_pe_eval_v3 as E3
from mimic_paths import SEALED, cell

HERE = Path(__file__).resolve().parent
CSV_SHA = "c675ed2435a1411bb097bbad2316f5cd1f04bf31832cb4796dd4468935c203fd"
V2_PROTO = HERE / "outputs/ext_pe_protocol_20261030_1554/ext_pe_protocol.json"
V3_FREEZE = HERE / "outputs/ext_pe_v3_freeze_20261030_1802/ext_pe_v3_freeze.json"
V2_SEALED = "ext_pe_eval_20261030_1735"
MARKER = HERE / "outputs/EXT_PE_V3B_TEST_USED"
B, SEED = 2000, 20261031


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def prechecks(csv_path: Path) -> tuple[list, dict]:
    chk = {}
    chk["csv_sha_match"] = sha(csv_path) == CSV_SHA
    v2 = json.loads(V2_PROTO.read_text(encoding="utf-8"))
    chk["v2_code_sha_match"] = all(sha(HERE / f) == h for f, h in v2["code_sha256"].items())
    fz = json.loads(V3_FREEZE.read_text(encoding="utf-8"))
    chk["v3_selected_is_v3b"] = fz["selected"] == "v3b"
    chk["v3_code_sha_match"] = all(sha(HERE / f) == h for f, h in fz["code_sha256"].items())
    chk["no_prior_v3b_test_marker"] = not MARKER.exists()
    chk["no_prior_v3b_test_outputs"] = not any(p.name.startswith("ext_pe_v3b_test_") for p in (HERE / "outputs").iterdir()) \
        and not any(p.name.startswith("ext_pe_v3b_test_") for p in SEALED.iterdir())
    csv.field_size_limit(10 ** 9)
    rows, subj_split = [], defaultdict(set)
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            s = (r.get("subject_id") or "").strip()
            sp = X.split_of(s)
            subj_split[s].add(sp)
            if sp == "TEST":
                rows.append({"note_id": r["note_id"].strip(), "subject_id": s, "gold": X.normalize_gold(r["Type_of_PE"]),
                             "text": r["text"]})
    counts = Counter(X.split_of(s) for s in subj_split)
    chk["subjects_in_both_splits"] = sum(len(v) > 1 for v in subj_split.values())
    chk["test_docs"] = len(rows)
    chk["test_docs_is_14996"] = len(rows) == 14996
    v2pred = {}
    with open(SEALED / V2_SEALED / "ext_pe_predictions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == "TEST":
                v2pred[r["note_id"]] = (r["gold"], r["pred"])
    chk["v2_official_test_docs"] = len(v2pred)
    chk["v2_official_dev_docs_is_4946"] = sum(1 for _ in open(SEALED / V2_SEALED / "ext_pe_predictions.csv", encoding="utf-8")) - 1 - len(v2pred) == 4946
    chk["gold_invalid_in_test"] = sum(r["gold"] == "INVALID" for r in rows)
    chk["subject_counts"] = {"DEV": counts.get("DEV", 0), "TEST": counts.get("TEST", 0)}
    for r in rows:
        r["v2_official"] = v2pred.get(r["note_id"], (None, None))[1]
    chk["all_test_docs_have_v2_official"] = all(r["v2_official"] is not None for r in rows)
    must = ("csv_sha_match", "v2_code_sha_match", "v3_selected_is_v3b", "v3_code_sha_match", "no_prior_v3b_test_marker",
            "no_prior_v3b_test_outputs", "test_docs_is_14996", "v2_official_dev_docs_is_4946", "all_test_docs_have_v2_official")
    chk["PASS_ALL"] = all(chk[k] for k in must) and chk["subjects_in_both_splits"] == 0 and chk["gold_invalid_in_test"] == 0
    return rows, chk


def paired_bootstrap(rows: list) -> dict:
    """subject 단위로 묶어 재표집 — 같은 환자 여러 문서의 상관 반영. 차이 = v3b − v2."""
    subj = sorted({r["subject_id"] for r in rows})
    idx = {s: i for i, s in enumerate(subj)}
    K = ("tp", "fp", "fn", "tn", "ab", "pos", "tp2", "fp2", "fn2", "tn2")
    M = {v: np.zeros((len(subj), len(K))) for v in ("v2", "v3b")}
    for r in rows:
        i, pos = idx[r["subject_id"]], r["gold"] in X.GOLD_POS
        for v, p in (("v2", r["v2_official"]), ("v3b", r["v3b"])):
            a = M[v][i]
            pp, ab = p == "PRED_ACUTE_POS", p in X.ABSTAIN
            a[5] += pos
            if ab:
                a[4] += 1
            else:
                a[0] += pp and pos; a[1] += pp and not pos; a[2] += (not pp) and pos; a[3] += (not pp) and not pos
            a[6] += pp and pos; a[7] += pp and not pos; a[8] += (not pp) and pos; a[9] += (not pp) and not pos

    def stats(t):
        tp, fp, fn, tn, ab, pos, tp2, fp2, fn2, tn2 = t
        sens, spec, ppv = tp / (tp + fn), tn / (tn + fp), tp / (tp + fp)
        return {"P1_sens": sens, "P1_spec": spec, "PPV": ppv, "P1_F1": 2 * sens * ppv / (sens + ppv),
                "P2_detection": tp2 / (tp2 + fn2), "P2_spec": tn2 / (tn2 + fp2), "FP": fp2}
    rng = np.random.default_rng(SEED)
    n = len(subj)
    diffs = defaultdict(list)
    tot_docs = np.zeros(len(subj))
    for r in rows:
        tot_docs[idx[r["subject_id"]]] += 1
    for _ in range(B):
        s = rng.integers(0, n, n)
        a, b = M["v2"][s].sum(0), M["v3b"][s].sum(0)
        d_docs = tot_docs[s].sum()
        sa, sb = stats(a), stats(b)
        for k in ("P1_sens", "P1_spec", "PPV", "P1_F1", "P2_detection", "P2_spec", "FP"):
            diffs[k].append(sb[k] - sa[k])
        diffs["abstain_rate"].append(b[4] / d_docs - a[4] / d_docs)
    return {k: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)] for k, v in diffs.items()} | \
        {"n_subjects": n, "B": B, "seed": SEED, "method": "subject 단위 짝 부트스트랩, 백분위 95%"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--public-out", required=True)
    ap.add_argument("--sealed-name", required=True)
    ap.add_argument("--precheck-only", action="store_true")
    a = ap.parse_args()
    rows, chk = prechecks(Path(a.csv))
    print("PRECHECK", json.dumps({k: v for k, v in chk.items()}, ensure_ascii=False))
    if not chk["PASS_ALL"]:
        raise SystemExit("선행 검사 실패 — 실행하지 않음")
    if a.precheck_only:
        return
    MARKER.write_text(f"used {datetime.now().isoformat(timespec='seconds')} v3b TEST 1회\n", encoding="utf-8")   # 실행 전에 표지(중단돼도 재실행 거부)
    mism = 0
    for r in rows:
        r["v3b"] = E3.predict_variant(r["text"], "v3b")[0]
        if E3.predict_variant(r["text"], "v2")[0] != r["v2_official"]:
            mism += 1
    gold = [r["gold"] for r in rows]
    res = {"created": datetime.now().isoformat(timespec="seconds"), "prechecks": chk, "v2_recompute_mismatch_vs_official": mism,
           "n_test": len(rows), "n_test_gold_positive": sum(g in X.GOLD_POS for g in gold)}
    for v, key in (("v2", "v2_official"), ("v3b", "v3b")):
        m = X.metrics([(r["gold"], r[key]) for r in rows])
        res[f"{v}_metrics"] = X.mask(m)
        res[f"{v}_overall_misses_P2_FN"] = cell(m["P2_abstain_as_not_positive"]["FN"])
    pos = [g in X.GOLD_POS for g in gold]
    v2p = [r["v2_official"] for r in rows]
    v3p = [r["v3b"] for r in rows]
    new_fn = sum(1 for g, a_, b_ in zip(pos, v2p, v3p) if g and a_ == "PRED_ACUTE_POS" and b_ != "PRED_ACUTE_POS")
    new_tp = sum(1 for g, a_, b_ in zip(pos, v2p, v3p) if g and a_ != "PRED_ACUTE_POS" and b_ == "PRED_ACUTE_POS")
    fp_v2 = sum(1 for g, a_ in zip(pos, v2p) if not g and a_ == "PRED_ACUTE_POS")
    fp_v3 = sum(1 for g, b_ in zip(pos, v3p) if not g and b_ == "PRED_ACUTE_POS")
    fp_fate = Counter((gg, b_) for gg, g, a_, b_ in zip(gold, pos, v2p, v3p) if not g and a_ == "PRED_ACUTE_POS" and b_ != "PRED_ACUTE_POS")
    fp_new = sum(1 for g, a_, b_ in zip(pos, v2p, v3p) if not g and a_ != "PRED_ACUTE_POS" and b_ == "PRED_ACUTE_POS")
    res["comparison"] = {
        "new_false_negative_vs_v2": cell(new_fn), "new_true_positive_vs_v2": cell(new_tp),
        "false_positive_v2": fp_v2, "false_positive_v3b": fp_v3, "false_positive_reduction": fp_v2 - fp_v3,
        "false_positive_reduction_rate": round((fp_v2 - fp_v3) / fp_v2, 4) if fp_v2 else None,
        "v2_FP_docs_fate_in_v3b(정답|v3b 예측)": {f"{g}|{b_}": cell(n) for (g, b_), n in sorted(fp_fate.items())},
        "new_false_positive_in_v3b": cell(fp_new),
        "transitions_v2_to_v3b": {f"{g}|{a_}->{b_}": cell(n) for (g, a_, b_), n in
                                  sorted(Counter((gg, a_, b_) for gg, a_, b_ in zip(gold, v2p, v3p) if a_ != b_).items())}}
    res["paired_bootstrap_diff_v3b_minus_v2"] = paired_bootstrap(rows)
    po = Path(a.public_out)
    po.mkdir(parents=True, exist_ok=False)
    (po / "ext_pe_v3b_test_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    sd = SEALED / a.sealed_name
    sd.mkdir(parents=True, exist_ok=False)
    with open(sd / "ext_pe_v3b_test_predictions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["note_id", "gold", "v2_official", "v3b"])
        for r in rows:
            w.writerow([r["note_id"], r["gold"], r["v2_official"], r["v3b"]])
    print("DONE", po)


if __name__ == "__main__":
    main()
