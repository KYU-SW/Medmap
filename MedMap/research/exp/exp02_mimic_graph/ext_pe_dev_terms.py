"""Ext-PE DEV 분할 오류 분석(집계만): 위양성·위음성 문서에서 어떤 '일치 단어'가 어떤 유형으로 잡혔는지 건수.

출력 = 일치 단어(정규식 일치 문자열, 소문자) × 유형 × 정답 건수. 문장·식별자·원문 비출력. TEST 분할은 읽지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import ext_pe_eval as X
import mimic_adapter as A
from mimic_paths import SEALED, cell


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--sealed-name", required=True, help="ext_pe_eval run 의 봉인 폴더 이름")
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    csv.field_size_limit(10 ** 9)
    pred = {}
    with open(SEALED / a.sealed_name / "ext_pe_predictions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == "DEV":
                pred[r["note_id"]] = r
    fp_terms, fn_cats, n_fp, n_fn = Counter(), Counter(), 0, 0
    with open(a.csv, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            p = pred.get(r["note_id"])
            if p is None:
                continue
            gold_pos = p["gold"] in X.GOLD_POS
            if p["pred"] == "PRED_ACUTE_POS" and not gold_pos:
                n_fp += 1
                body, _ = X.report_body(r["text"])
                for sent in A.split_sentences(body or ""):
                    for m in __import__("re").finditer(A.RAD_TERMS[X.NODE][0], sent, __import__("re").I):
                        cat = A.sentence_category(sent, m, X.NODE)
                        if cat == "EXPLICIT_POSITIVE":
                            fp_terms[(p["gold"], m.group(0).lower())] += 1
            elif gold_pos and p["pred"] != "PRED_ACUTE_POS":
                n_fn += 1
                fn_cats[(p["pred"], p["categories"] or "(없음)")] += 1
    out = {"split": "DEV", "n_false_positive_notes": cell(n_fp), "n_not_detected_positive_notes": cell(n_fn),
           "fp_explicit_positive_matched_term": {f"{g}|{t}": cell(n) for (g, t), n in sorted(fp_terms.items(), key=lambda z: -z[1])},
           "positive_not_detected_by_pred_category": {f"{p}|{c}": cell(n) for (p, c), n in sorted(fn_cats.items(), key=lambda z: -z[1])}}
    po = Path(a.public_out)
    po.mkdir(parents=True, exist_ok=False)
    (po / "ext_pe_dev_terms_public.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
