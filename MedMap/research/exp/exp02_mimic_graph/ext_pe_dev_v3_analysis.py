"""v3 개발용 DEV 오류 유형 집계(A–H). DEV 분할만 읽고, 원문·문장·식별자는 출력하지 않는다(단어 종류·건수, 10 미만 '<10').

A 부정 범위: 같은 절(scope break 이후) 안 앞쪽에 부정어가 있으나 8단어 창 밖
B 만성 오판: 정답 CHRONIC 위양성 — 보고서 안 만성 단서 단어 종류
C 과거력: 과거력 단어가 절 안 8단어 창 밖
D 의심: 불확실 단어가 절 안 8단어 창 밖
G 경계: 언급 문장에 줄바꿈 포함 또는 40단어 초과
H 급성+만성: 같은 문장에 'acute' 와 만성 단서
그 외: 부정어 없음·경계 정상(F 다른 진단 맥락 포함, 원문 없이 구분 불가 → '기타')
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

import ext_pe_eval as X
import mimic_adapter as A
from mimic_paths import SEALED, cell

CHRONIC_CUES = {"chronic": r"\bchronic", "organized": r"\borgani[sz]ed", "eccentric": r"\beccentric", "web": r"\bwebs?\b",
                "recanaliz": r"recanali[sz]", "calcified": r"\bcalcif", "similar_to_prior": r"similar (in appearance )?to (the )?prior",
                "unchanged": r"\bunchanged", "residual": r"\bresidual", "stable": r"\bstable", "old": r"\bold\b",
                "previously_seen": r"previously (seen|noted|demonstrated|described)", "decreased": r"\bdecreas"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--sealed-name", required=True)
    ap.add_argument("--public-out", required=True)
    a = ap.parse_args()
    csv.field_size_limit(10 ** 9)
    pred = {}
    with open(SEALED / a.sealed_name / "ext_pe_predictions.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == "DEV":
                pred[r["note_id"]] = r
    typ, neg_cue, connector, chronic_fp, chronic_tn, acute_tp_cues = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
    n = Counter()
    with open(a.csv, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            p = pred.get(r["note_id"])
            if p is None:
                continue
            body, _ = X.report_body(r["text"])
            body = body or ""
            fp = p["pred"] == "PRED_ACUTE_POS" and p["gold"] not in X.GOLD_POS
            tp = p["pred"] == "PRED_ACUTE_POS" and p["gold"] in X.GOLD_POS
            cues = {k for k, pat in CHRONIC_CUES.items() if re.search(pat, body, re.I)}
            if p["gold"] == "CHRONIC":
                (chronic_fp if fp else chronic_tn).update(cues)
                n["chronic_fp" if fp else "chronic_other"] += 1
            if tp:
                acute_tp_cues.update(cues)
                n["acute_tp"] += 1
            if not fp:
                continue
            n["fp_notes"] += 1
            for sent in A.split_sentences(body):
                for m in re.finditer(A.RAD_TERMS[X.NODE][0], sent, re.I):
                    if A.sentence_category(sent, m, X.NODE) != "EXPLICIT_POSITIVE":
                        continue
                    n["fp_explicit_positive_mentions"] += 1
                    pre = sent[:m.start()]
                    br = list(A.SCOPE_BREAK.finditer(pre))
                    clause = pre[br[-1].end():] if br else pre
                    words = clause.split()
                    win, far = " ".join(words[-8:]), " ".join(words[:-8])
                    t = []
                    nm = list(A.NEG_PRE.finditer(far))
                    if nm:
                        t.append("A_negation_out_of_window")
                        neg_cue[nm[-1].group(0).lower()] += 1
                    if p["gold"] == "CHRONIC":
                        t.append("B_gold_chronic")
                    if A.HISTORY_PRE.search(far):
                        t.append("C_history_out_of_window")
                    if A.UNC.search(far):
                        t.append("D_uncertain_out_of_window")
                    if "\n" in sent or len(sent.split()) > 40:
                        t.append("G_boundary_newline_or_long")
                    if re.search(r"\bacute\b", sent, re.I) and any(re.search(CHRONIC_CUES[k], sent, re.I) for k in CHRONIC_CUES):
                        t.append("H_acute_and_chronic_cue_same_sentence")
                    if not t:
                        t.append("OTHER(F 포함, 원문 없이 구분 불가)")
                    for x in t:
                        typ[x] += 1
                    conn = re.sub(r"\d+", "#", " ".join(win.lower().split()[-3:]))
                    connector[conn] += 1
    out = {"split": "DEV", "counts": {k: cell(v) for k, v in n.items()},
           "fp_mention_types(중복 가능)": {k: cell(v) for k, v in typ.most_common()},
           "A_negation_cue_word": {k: cell(v) for k, v in neg_cue.most_common()},
           "fp_last3_words_before_term(>=10)": {k: v for k, v in connector.most_common() if v >= 10},
           "chronic_cues_in_gold_chronic_FP_notes": {k: cell(v) for k, v in chronic_fp.most_common()},
           "chronic_cues_in_gold_chronic_nonFP_notes": {k: cell(v) for k, v in chronic_tn.most_common()},
           "chronic_cues_in_acute_TP_notes(오탐 위험 확인용)": {k: cell(v) for k, v in acute_tp_cues.most_common()}}
    po = Path(a.public_out)
    po.mkdir(parents=True, exist_ok=False)
    (po / "dev_v3_analysis_public.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
