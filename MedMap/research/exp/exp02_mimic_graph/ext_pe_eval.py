"""EXP-02 외부 전문가 라벨 평가: MIMIC-IV-Ext-PE v1.0.0(CTPA 판독문 19,942, 의사 2명·합의) vs MedMap 판독문 추출(v2 규칙).

평가 질문(사전 고정, 2026-10-30): "CT 판독문 텍스트에서 급성 PE 여부를 MedMap 규칙이 얼마나 정확히 추출하는가"
  - 판독문 텍스트 추출 정확도일 뿐 — 영상 진단·의사 오진·임상 성능 아님.

정답(Type_of_PE, 공식 정의) → GOLD
  Acute(급성 또는 급성+만성) → ACUTE · Subsegmental(하위분절만 급성) → SUBSEGMENTAL   ← 양성
  Chronic(만성·만성 여부 불명·이전과 유사) → CHRONIC · Equivocal(모호 표현) → EQUIVOCAL
  Negative(PE 없음·영상 불충분·폐동맥 기술 없음) → NEGATIVE                          ← 음성
  그 외 값 → INVALID(평가 제외, 건수 보고)

예측(MedMap v2 문장 유형 → 보고서 단위, 우선순위 순)
  EXPLICIT_POSITIVE 1개 이상            → PRED_ACUTE_POS
  CHRONIC_POSITIVE/PERSISTENT_POSITIVE  → PRED_CHRONIC_OR_PERSISTENT (급성 아님으로 셈)
  불확실 유형(PARTIAL_NEGATIVE·CANNOT_EXCLUDE·SUSPECTED·HISTORY_MENTION·QUALITY_LIMITED) → PRED_UNCERTAIN (보류)
  EXPLICIT_NEGATIVE 만                  → PRED_NEGATIVE
  언급 없음                             → PRED_NO_MENTION (보류 — 음성으로 바꾸지 않음)

지표 정책(사전 고정)
  P1(주) 보류 제외: PRED_UNCERTAIN·PRED_NO_MENTION 을 지표에서 빼고 보류율을 정답 클래스별로 함께 보고
  P2(민감도 분석) 보류 = '양성 아님': 보수적 민감도 하한. 보류를 음성 판독으로 재해석한 것이 아님
  하위군: SUBSEGMENTAL 민감도 · CHRONIC 중 급성 오판 비율 · EQUIVOCAL 예측 분포
분할(사전 고정): sha256('EXTPE|'+subject_id) 첫 16진수 0–3 → DEV(약 25%, 오류 유형 집계 허용), 4–f → TEST(규칙 수정 후 평가용 보존).
  첫 실행(동결 v2 규칙)의 전체·DEV·TEST 지표를 함께 기록. 이후 규칙을 고치면 TEST 만 독립 재평가로 인정.
출력: 공개 = 집계('<10' 가림) · 봉인 = 문서별 정답·예측·유형(원문 없음). 원문·식별자는 표준출력에 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import mimic_adapter as A
from mimic_paths import SEALED, cell

NODE = "CONCEPT:ctpa_filling_defect"
REQUIRED_COLS = ("note_id", "subject_id", "text", "Type_of_PE")
GOLD_MAP = {"acute": "ACUTE", "subsegmental": "SUBSEGMENTAL", "chronic": "CHRONIC", "equivocal": "EQUIVOCAL",
            "negative": "NEGATIVE"}
GOLD_POS = {"ACUTE", "SUBSEGMENTAL"}
UNCERTAIN_CATS = {"PARTIAL_NEGATIVE", "CANNOT_EXCLUDE", "SUSPECTED", "HISTORY_MENTION", "QUALITY_LIMITED"}
ABSTAIN = {"PRED_UNCERTAIN", "PRED_NO_MENTION"}
PRED_ORDER = ["PRED_ACUTE_POS", "PRED_CHRONIC_OR_PERSISTENT", "PRED_UNCERTAIN", "PRED_NEGATIVE", "PRED_NO_MENTION"]
GOLD_ORDER = ["ACUTE", "SUBSEGMENTAL", "CHRONIC", "EQUIVOCAL", "NEGATIVE"]
DROP_HEADS = ("INDICATION", "CLINICAL INDICATION", "HISTORY", "REASON FOR EXAM", "CLINICAL HISTORY", "TECHNIQUE",
              "COMPARISON", "EXAMINATION", "DOSE", "NOTIFICATION")
FROZEN_FILES = ("mimic_adapter.py", "ext_pe_eval.py")


def normalize_gold(v) -> str:
    return GOLD_MAP.get(str(v or "").strip().lower(), "INVALID")


def report_body(text) -> tuple[str | None, str]:
    """FINDINGS/IMPRESSION 절이 있으면 그것만(EXP-02 v2 와 동일). 없으면 의뢰 사유·기법·비교 절을 뺀 나머지(대체 경로, 건수 보고)."""
    if not isinstance(text, str) or not text.strip():
        return None, "EMPTY"
    b = A.report_sections(text)
    if b:
        return b, "SECTIONS"
    heads = list(A.SEC_HEADER.finditer(text))
    if not heads:
        return text, "NO_HEADERS_WHOLE_TEXT"
    keep = [text[:heads[0].start()]]
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        if h.group(1).strip().upper() not in DROP_HEADS:
            keep.append(text[h.end():end])
    body = "\n".join(keep).strip()
    return (body or None), "FALLBACK_DROP_INDICATION"


def predict(text) -> tuple[str, tuple, str]:
    body, route = report_body(text)
    if body is None:
        return "PRED_NO_MENTION", (), route
    _, found = A.mention_status(body, A.RAD_TERMS[NODE][0], NODE)
    cats = tuple(dict.fromkeys(f[2] for f in found))
    if "EXPLICIT_POSITIVE" in cats:
        return "PRED_ACUTE_POS", cats, route
    if {"CHRONIC_POSITIVE", "PERSISTENT_POSITIVE"} & set(cats):
        return "PRED_CHRONIC_OR_PERSISTENT", cats, route
    if UNCERTAIN_CATS & set(cats):
        return "PRED_UNCERTAIN", cats, route
    if "EXPLICIT_NEGATIVE" in cats:
        return "PRED_NEGATIVE", cats, route
    return "PRED_NO_MENTION", cats, route


def split_of(subject_id) -> str:
    return "DEV" if hashlib.sha256(f"EXTPE|{subject_id}".encode()).hexdigest()[0] in "0123" else "TEST"


def wilson(k: int, n: int) -> list | None:
    if n == 0:
        return None
    z, p = 1.959964, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def ratio(k, n):
    return None if n == 0 else round(k / n, 4)


def metrics(pairs: list) -> dict:
    """pairs: [(gold, pred)] — gold 는 INVALID 제외된 상태로 들어온다. 공개 전 cell() 로 가리는 것은 호출자."""
    out = {"n": len(pairs)}
    cm = Counter(pairs)
    out["confusion_raw"] = {f"{g}|{p}": cm.get((g, p), 0) for g in GOLD_ORDER for p in PRED_ORDER}
    for name, abst_as_neg in (("P1_abstain_excluded", False), ("P2_abstain_as_not_positive", True)):
        tp = fp = fn = tn = ab = 0
        for g, p in pairs:
            if p in ABSTAIN and not abst_as_neg:
                ab += 1
                continue
            pos_pred, pos_gold = p == "PRED_ACUTE_POS", g in GOLD_POS
            tp += pos_pred and pos_gold
            fp += pos_pred and not pos_gold
            fn += (not pos_pred) and pos_gold
            tn += (not pos_pred) and not pos_gold
        sens, spec, ppv = ratio(tp, tp + fn), ratio(tn, tn + fp), ratio(tp, tp + fp)
        f1 = None if not sens or not ppv else round(2 * sens * ppv / (sens + ppv), 4)
        out[name] = {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "abstained": ab,
                     "sensitivity_recall": sens, "sensitivity_ci95": wilson(tp, tp + fn),
                     "specificity": spec, "specificity_ci95": wilson(tn, tn + fp),
                     "precision_ppv": ppv, "npv": ratio(tn, tn + fn), "f1": f1}
    by_gold = Counter(g for g, _ in pairs)
    out["abstain_rate_by_gold"] = {g: ratio(sum(1 for gg, p in pairs if gg == g and p in ABSTAIN), by_gold[g])
                                   for g in GOLD_ORDER}
    out["abstain_rate_overall"] = ratio(sum(1 for _, p in pairs if p in ABSTAIN), len(pairs))
    sub = [(g, p) for g, p in pairs if g == "SUBSEGMENTAL"]
    out["subsegmental_detected"] = [sum(p == "PRED_ACUTE_POS" for _, p in sub), len(sub)]
    chr_ = [(g, p) for g, p in pairs if g == "CHRONIC"]
    out["chronic_called_acute"] = [sum(p == "PRED_ACUTE_POS" for _, p in chr_), len(chr_)]
    out["equivocal_pred_distribution"] = dict(Counter(p for g, p in pairs if g == "EQUIVOCAL"))
    return out


def mask(m: dict) -> dict:
    """공개용: 건수 칸만 '<10' 가림(비율·CI 는 그대로 — 분모가 작으면 표에 n 이 '<10' 으로 보임)."""
    out = dict(m)
    out["n"] = cell(m["n"])
    out["confusion"] = {k: cell(v) for k, v in m["confusion_raw"].items()}
    del out["confusion_raw"]
    for name in ("P1_abstain_excluded", "P2_abstain_as_not_positive"):
        out[name] = {k: (cell(v) if k in ("TP", "FP", "FN", "TN", "abstained") else v) for k, v in m[name].items()}
    out["subsegmental_detected"] = [cell(x) for x in m["subsegmental_detected"]]
    out["chronic_called_acute"] = [cell(x) for x in m["chronic_called_acute"]]
    out["equivocal_pred_distribution"] = {k: cell(v) for k, v in m["equivocal_pred_distribution"].items()}
    return out


def load_rows(path: Path) -> tuple[list, dict]:
    """CSV 검증·중복 처리. 반환 (평가 행, 품질 집계). 원문은 반환 행에만 있고 출력하지 않는다."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLS if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"필수 열 없음: {missing}")
        raw = list(rd)
    q = Counter()
    by_id: dict = {}
    for r in raw:
        nid = (r.get("note_id") or "").strip()
        if not nid:
            q["missing_note_id"] += 1
            continue
        by_id.setdefault(nid, []).append(r)
    rows = []
    for nid, rs in by_id.items():
        if len(rs) > 1:
            labels = {normalize_gold(r["Type_of_PE"]) for r in rs}
            texts = {r["text"] for r in rs}
            if len(labels) > 1 or len(texts) > 1:
                q["duplicate_note_id_conflict_excluded"] += 1
                continue
            q["duplicate_note_id_identical_merged"] += 1
        r = rs[0]
        g = normalize_gold(r["Type_of_PE"])
        if g == "INVALID":
            q["invalid_label_excluded"] += 1
            continue
        if not (r.get("text") or "").strip():
            q["empty_text"] += 1                      # 평가에는 포함(예측 = 언급 없음 → 보류), 건수 보고
        rows.append({"note_id": nid, "subject_id": (r.get("subject_id") or "").strip(), "gold": g, "text": r["text"]})
    q["rows_in_file"] = len(raw)
    q["evaluated_notes"] = len(rows)
    return rows, dict(q)


def code_sha() -> dict:
    here = Path(__file__).resolve().parent
    return {f: hashlib.sha256((here / f).read_bytes()).hexdigest() for f in FROZEN_FILES}


def freeze(out: Path):
    out.mkdir(parents=True, exist_ok=False)
    proto = {"created": datetime.now().isoformat(timespec="seconds"), "dataset": "MIMIC-IV-Ext-PE v1.0.0 (doi:10.13026/5qq1-zv65)",
             "question": "CT 판독문 텍스트에서 급성 PE 추출 정확도(영상 진단·임상 성능 아님)",
             "gold_map": GOLD_MAP, "gold_positive": sorted(GOLD_POS), "pred_order": PRED_ORDER,
             "abstain": sorted(ABSTAIN), "policies": ["P1_abstain_excluded(주)", "P2_abstain_as_not_positive(민감도 분석)"],
             "split": "sha256('EXTPE|'+subject_id)[0] in 0-3 → DEV, else TEST", "code_sha256": code_sha(),
             "rule_dev_note": "v2 규칙은 판독문 원문을 모델이 보지 않고 작성(집계 어휘만). Ext-PE 는 첫 접촉 — 첫 실행 = 동결 규칙의 외부 평가"}
    (out / "ext_pe_protocol.json").write_text(json.dumps(proto, ensure_ascii=False, indent=1), encoding="utf-8")
    print("FROZEN", out)


def run(csv_path: Path, protocol: Path, public_out: Path, sealed_name: str | None, radiology_parquet: Path | None):
    proto = json.loads(protocol.read_text(encoding="utf-8"))
    now = code_sha()
    if now != proto["code_sha256"]:
        raise SystemExit(f"코드 SHA 불일치 — 동결 후 코드가 바뀜: {[k for k in now if now[k] != proto['code_sha256'].get(k)]}")
    rows, q = load_rows(csv_path)
    route_c = Counter()
    for r in rows:
        p, cats, route = predict(r["text"])
        r.update(pred=p, cats="/".join(cats), route=route, split=split_of(r["subject_id"]))
        route_c[route] += 1
    res = {"created": datetime.now().isoformat(timespec="seconds"), "protocol": str(protocol), "quality": {k: cell(v) for k, v in q.items()},
           "body_route": {k: cell(v) for k, v in route_c.items()}}
    for sp in ("ALL", "DEV", "TEST"):
        pairs = [(r["gold"], r["pred"]) for r in rows if sp == "ALL" or r["split"] == sp]
        res[f"metrics_{sp}"] = mask(metrics(pairs))
    dev_err = Counter((r["gold"], r["pred"], r["cats"]) for r in rows
                      if r["split"] == "DEV" and (r["gold"] in GOLD_POS) != (r["pred"] == "PRED_ACUTE_POS"))
    res["dev_error_patterns"] = {f"{g}|{p}|{c}": cell(n) for (g, p, c), n in sorted(dev_err.items())}   # DEV 만(오류 분석 허용 범위)
    if radiology_parquet is not None:
        import pandas as pd
        ids = set(pd.read_parquet(radiology_parquet, columns=["note_id"])["note_id"].astype(str))
        res["overlap_with_exp02_radiology_notes"] = cell(sum(r["note_id"] in ids for r in rows))
    public_out.mkdir(parents=True, exist_ok=False)
    (public_out / "ext_pe_eval_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if sealed_name:
        sd = SEALED / sealed_name
        sd.mkdir(parents=True, exist_ok=False)
        with open(sd / "ext_pe_predictions.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["note_id", "split", "gold", "pred", "categories", "body_route"])
            for r in rows:
                w.writerow([r["note_id"], r["split"], r["gold"], r["pred"], r["cats"], r["route"]])
    print("DONE", public_out)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("freeze")
    f.add_argument("--out", required=True)
    r = sp.add_parser("run")
    r.add_argument("--csv", required=True)
    r.add_argument("--protocol", required=True)
    r.add_argument("--public-out", required=True)
    r.add_argument("--sealed-name")
    r.add_argument("--radiology-parquet")
    a = ap.parse_args()
    if a.cmd == "freeze":
        freeze(Path(a.out))
    else:
        run(Path(a.csv), Path(a.protocol), Path(a.public_out), a.sealed_name,
            Path(a.radiology_parquet) if a.radiology_parquet else None)


if __name__ == "__main__":
    main()
