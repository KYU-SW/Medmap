"""EXP-02 v3 후보 평가(DEV 전용) + 최종 후보 동결. 기존 ext_pe_eval.py(v2 동결 평가)는 수정·재실행하지 않는다.

dev    : MIMIC-IV-Ext-PE 중 DEV 분할(subject 해시, ext_pe_eval.split_of) 문서만 예측 — TEST 행은 읽자마자 건너뛰고 예측하지 않는다.
         v2(재계산)·v3a·v3b 지표, v2→후보 전이, 거짓 양성 감소·새 거짓 음성, 보류율 변화. 공개 = 집계('<10').
         v2 재계산이 동결 실행(봉인 예측 파일)의 DEV 예측과 같은지 대조(같지 않으면 중단).
freeze : 최종 후보 1개 + 코드 SHA + DEV 결과 경로 + 선정 기준·결과 기록. TEST 평가는 별도 승인 후.
선정 기준(DEV 결과 확인 전 고정, 2026-10-30):
  (1) 새 거짓 음성(v2 에서 급성 양성으로 맞힌 정답 양성을 후보가 놓침) ≤ DEV 정답 양성의 1%
  (2) 전체 보류율 증가 ≤ 1%p
  (3) 위 둘을 만족하는 후보 중 P2(보류=양성 아님) F1 최대. 만족 후보 없음 → v2 유지
CI = Wilson score 95%(ext_pe_eval.wilson).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

import ext_pe_eval as X
import pe_rules_v3 as V
from mimic_paths import SEALED, cell

CANDIDATES = ("v3a", "v3b")
FROZEN_FILES = ("mimic_adapter.py", "ext_pe_eval.py", "pe_rules_v3.py", "ext_pe_eval_v3.py")


def predict_variant(text, variant: str) -> tuple[str, tuple]:
    body, _ = X.report_body(text)
    if body is None:
        return "PRED_NO_MENTION", ()
    cats = V.mention_categories(body, variant)
    s = set(cats)
    if "EXPLICIT_POSITIVE" in s:
        return "PRED_ACUTE_POS", cats
    if {"CHRONIC_POSITIVE", "PERSISTENT_POSITIVE"} & s:
        return "PRED_CHRONIC_OR_PERSISTENT", cats
    if X.UNCERTAIN_CATS & s:
        return "PRED_UNCERTAIN", cats
    if "EXPLICIT_NEGATIVE" in s:
        return "PRED_NEGATIVE", cats
    return "PRED_NO_MENTION", cats


def dev_rows(csv_path: Path) -> list:
    csv.field_size_limit(10 ** 9)
    out = []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if X.split_of((r.get("subject_id") or "").strip()) != "DEV":
                continue                                            # TEST 는 예측하지 않음
            g = X.normalize_gold(r["Type_of_PE"])
            if g == "INVALID":
                continue
            out.append({"note_id": r["note_id"].strip(), "gold": g, "text": r["text"]})
    return out


def compare(rows: list) -> dict:
    preds = {v: [predict_variant(r["text"], v)[0] for r in rows] for v in ("v2",) + CANDIDATES}
    gold = [r["gold"] for r in rows]
    n_pos = sum(g in X.GOLD_POS for g in gold)
    res = {"n_dev": len(rows), "n_dev_gold_positive": n_pos, "variants": {}}
    base = preds["v2"]
    for v, pr in preds.items():
        m = X.metrics(list(zip(gold, pr)))
        p1, p2 = m["P1_abstain_excluded"], m["P2_abstain_as_not_positive"]
        new_fn = sum(1 for g, a, b in zip(gold, base, pr) if g in X.GOLD_POS and a == "PRED_ACUTE_POS" and b != "PRED_ACUTE_POS")
        new_tp = sum(1 for g, a, b in zip(gold, base, pr) if g in X.GOLD_POS and a != "PRED_ACUTE_POS" and b == "PRED_ACUTE_POS")
        fp_removed = sum(1 for g, a, b in zip(gold, base, pr) if g not in X.GOLD_POS and a == "PRED_ACUTE_POS" and b != "PRED_ACUTE_POS")
        fp_added = sum(1 for g, a, b in zip(gold, base, pr) if g not in X.GOLD_POS and a != "PRED_ACUTE_POS" and b == "PRED_ACUTE_POS")
        trans = Counter((g, a, b) for g, a, b in zip(gold, base, pr) if a != b)
        res["variants"][v] = {
            "metrics_masked": X.mask(m), "_raw": {"P1": p1, "P2": p2, "abstain_rate": m["abstain_rate_overall"],
                                                  "subseg": m["subsegmental_detected"], "chronic_called_acute": m["chronic_called_acute"]},
            "overall_acute_detection(P2 민감도)": p2["sensitivity_recall"],
            "conditional_sensitivity(P1)": p1["sensitivity_recall"],
            "new_false_negative_vs_v2": new_fn, "new_true_positive_vs_v2": new_tp,
            "false_positive_removed_vs_v2": fp_removed, "false_positive_added_vs_v2": fp_added,
            "transitions_vs_v2": {f"{g}|{a}->{b}": cell(n) for (g, a, b), n in sorted(trans.items())}}
    ab0 = res["variants"]["v2"]["_raw"]["abstain_rate"]
    ok = {}
    for v in CANDIDATES:
        x = res["variants"][v]
        c1 = x["new_false_negative_vs_v2"] <= 0.01 * n_pos
        c2 = (x["_raw"]["abstain_rate"] - ab0) <= 0.01
        ok[v] = {"criterion1_new_FN_le_1pct": c1, "criterion2_abstain_increase_le_1pp": c2,
                 "P2_f1": x["_raw"]["P2"]["f1"]}
    passing = [v for v in CANDIDATES if ok[v]["criterion1_new_FN_le_1pct"] and ok[v]["criterion2_abstain_increase_le_1pp"]]
    best = max(passing, key=lambda v: ok[v]["P2_f1"] or 0) if passing else None
    if best and (ok[best]["P2_f1"] or 0) <= (res["variants"]["v2"]["_raw"]["P2"]["f1"] or 0):
        best = None
    res["selection"] = {"checks": ok, "selected": best or "v2(유지)"}
    return res, preds


def public_view(res: dict) -> dict:
    out = json.loads(json.dumps(res))
    for v in out["variants"].values():
        raw = v.pop("_raw")
        for k in ("new_false_negative_vs_v2", "new_true_positive_vs_v2", "false_positive_removed_vs_v2", "false_positive_added_vs_v2"):
            v[k] = cell(v[k])
        v["abstain_rate"] = raw["abstain_rate"]
    return out


def code_sha() -> dict:
    here = Path(__file__).resolve().parent
    return {f: hashlib.sha256((here / f).read_bytes()).hexdigest() for f in FROZEN_FILES}


def run_dev(csv_path: Path, sealed_name: str, public_out: Path):
    rows = dev_rows(csv_path)
    res, preds = compare(rows)
    frozen = {}
    with open(SEALED / sealed_name / "ext_pe_predictions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == "DEV":
                frozen[r["note_id"]] = r["pred"]
    mism = sum(1 for r, p in zip(rows, preds["v2"]) if frozen.get(r["note_id"]) != p)
    if mism or len(frozen) != len(rows):
        raise SystemExit(f"v2 재계산 ≠ 동결 DEV 예측: 불일치 {mism}, 행 {len(rows)} vs {len(frozen)}")
    res["v2_recompute_matches_frozen_dev"] = True
    res["code_sha256"] = code_sha()
    res["created"] = datetime.now().isoformat(timespec="seconds")
    public_out.mkdir(parents=True, exist_ok=False)
    (public_out / "ext_pe_v3_dev_public.json").write_text(json.dumps(public_view(res), ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE", public_out, "selected", res["selection"]["selected"])


def freeze(dev_public: Path, out: Path, tests_note: str):
    d = json.loads((dev_public / "ext_pe_v3_dev_public.json").read_text(encoding="utf-8"))
    now = code_sha()
    if now != d["code_sha256"]:
        raise SystemExit("DEV 평가 후 코드가 바뀜 — DEV 재실행 필요")
    out.mkdir(parents=True, exist_ok=False)
    rec = {"created": datetime.now().isoformat(timespec="seconds"), "selected": d["selection"]["selected"],
           "selection_checks": d["selection"]["checks"], "code_sha256": now, "dev_result": str(dev_public),
           "rules": {k: sorted(v) for k, v in V.VARIANTS.items()}, "dev_scope": "MIMIC-IV-Ext-PE DEV(subject 해시 0–3) 전체",
           "error_types_used": "outputs/ext_pe_dev_terms_20261030_1735 · outputs/ext_pe_dev_v3_analysis_*(DEV 공개 집계만)",
           "tests": tests_note,
           "test_split_note": "TEST 는 v2 동결 평가(2026-10-30 17:35)에서 이미 수치가 보고됨 — v3 개발에 TEST 오류·문장은 쓰지 않았으나 '완전 미노출' 아님. 독립 외부 성능 표현 금지."}
    (out / "ext_pe_v3_freeze.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("FROZEN", out, rec["selected"])


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    d = sp.add_parser("dev")
    d.add_argument("--csv", required=True)
    d.add_argument("--sealed-name", required=True)
    d.add_argument("--public-out", required=True)
    f = sp.add_parser("freeze")
    f.add_argument("--dev-public", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--tests-note", required=True)
    a = ap.parse_args()
    if a.cmd == "dev":
        run_dev(Path(a.csv), a.sealed_name, Path(a.public_out))
    else:
        freeze(Path(a.dev_public), Path(a.out), a.tests_note)


if __name__ == "__main__":
    main()
