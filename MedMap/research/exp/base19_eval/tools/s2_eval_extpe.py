"""BASE-19 S2 평가 A — MIMIC-IV-Ext-PE 문서 단위 폐색전증 상태 (전문가 정답: 의사 2인 판정, kappa 0.82, 2026-12-04).

정답 단위 = CTPA 판독문 1건 → Negative / Acute / Subsegmental / Chronic / Equivocal(대소문자 통일).
평가 = 문서 단위 상태 판정(개별 표현 위치 정답 없음 → 표현 단위 추출 정확도는 이 자료로 평가하지 않음).
대상 = b19_guard 허용(EXTPE_DEV: 해시 0~3, 이전 세션 사용 이력 있음 → 독립 아님). 봉인(SEALED_EXTPE_TEST·NBI) 환자 행은 읽은 뒤 즉시 버림.
문서 상태 규칙(모든 방법 공통, 사전 고정):
  폐색전증 개념(그룹: 'pulmonary embolism' 계열 CUI·동의어·약어 PE) 언급 중 환자·현재 기준
  PRESENT 1개 이상 → POSITIVE / 아니고 UNCERTAIN 1개 이상 → EQUIVOCAL / 아니고 ABSENT 1개 이상 → NEGATIVE / 언급 없음 → NO_MENTION
  만성: POSITIVE 이면서 같은 언급 절에 chronic 표지(또는 '만성 폐색전증' 개념) → CHRONIC
비교: B19(통합 사전 + 02A 문맥) · D1(BASE-16 d1 추출기: UMLS 문자열 + NegEx 형) · X02(EXP-DO-02A 원 추출기·원 사전).
지표: 이진(정답 Acute+Subsegmental = 양성, Negative = 음성; Chronic·Equivocal 별도) 민감도·특이도·정밀도·F1·kappa, 언급 없음 비율, 5×5 혼동표.
출력: outputs/s2/extpe_eval.json (집계만, 원문·ID 없음)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(HERE / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402

SRC = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/MIMIC-IV-Ext-PE.csv"))
CHRONIC = re.compile(r"\bchronic\b")


def gold_of(lbl):
    l_ = (lbl or "").strip().lower()
    return {"negative": "NEGATIVE", "acute": "ACUTE", "subsegmental": "ACUTE", "chronic": "CHRONIC", "equivocal": "EQUIVOCAL"}.get(l_, "OTHER")


CONCL = re.compile(r"^(?:IMPRESSION|IMPRESSIONS|CONCLUSION|CONCLUSIONS|OPINION|SUMMARY)$")
FIND = re.compile(r"^(?:FINDINGS|FINDING|REPORT|RESULTS?)$")
SKIP = re.compile(r"(?:INDICATION|HISTORY|CLINICAL|TECHNIQUE|COMPARISON|REASON|EXAMINATION|EXAM|PROCEDURE|DOSE|CONTRAST|NOTIFICATION|PROTOCOL)")


def pick_section(mentions_sec):
    """판독 결론 구역 우선(v2 규칙, DEV 결과 확인 후 수정 — 결과 보고서에 명시): 결론 > 소견 > (사유·병력·기법·비교 제외한) 나머지."""
    c = [m for s, m in mentions_sec if s and CONCL.match(s.upper().strip())]
    if c:
        return c
    f = [m for s, m in mentions_sec if s and FIND.match(s.upper().strip())]
    if f:
        return f
    return [m for s, m in mentions_sec if not (s and SKIP.search(s.upper()))]


def status_from(mentions):
    """mentions: [(assertion, experiencer, chronic_flag)]"""
    ms = [m for m in mentions if m[1] == "PATIENT"]
    if any(a == "PRESENT" for a, _, _ in ms):
        return "CHRONIC" if any(a == "PRESENT" and c for a, _, c in ms) and not any(a == "PRESENT" and not c for a, _, c in ms) else "POSITIVE"
    if any(a == "UNCERTAIN" for a, _, _ in ms):
        return "EQUIVOCAL"
    if any(a in ("ABSENT",) for a, _, _ in ms):
        return "NEGATIVE"
    return "NO_MENTION"


def main():
    import extractor_b19 as E
    out_dir = HERE / "outputs" / "s2"
    out_dir.mkdir(parents=True, exist_ok=True)
    # 폐색전증 개념 그룹(통합 사전에서 'pulmonary embolism' 과 동의어 수준인 질환 개념)
    lex, names = E.lexicon()
    pe_ids = {s[0] for k in ("pulmonary embolism", "pulmonary embolus", "pe", "pulmonary thromboembolism", "lung embolism") for s in lex.get(k, ()) if s[1] in ("disease", "finding")}
    pe_ids = {c for c in pe_ids if "embol" in (names.get(c) or "").lower()}
    pe_eq = set(pe_ids)
    for c in list(pe_ids):
        pe_eq |= set(E._linked(c))
    df = pl.read_csv(SRC, columns=["subject_id", "text", "Type_of_PE"], infer_schema=False)
    rows = []
    lab = Counter()
    for sid, text, t in df.iter_rows():
        L = G.mimic4_label(sid)
        lab[L] += 1
        if L != "EXTPE_DEV":
            continue
        rows.append((text or "", gold_of(t)))
    del df
    # 기준선 준비
    sys.path.insert(0, str(EXP / "base16_eval" / "tools"))
    sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
    import d2_judge as J  # noqa: E402
    V = J.V()
    d1_pe = {c for c in V["dis"] if "embol" in str(V.get("names", {}).get(c, "")).lower()} if V.get("names") else set()
    pe_str = {"pulmonary embolism", "pulmonary embolus", "pulmonary emboli", "pulmonary thromboembolism", "lung embolism"}
    d1_cuis = set()
    for s_ in pe_str:
        d1_cuis |= set(V["lex"].get(tuple(J.D1.TOK.findall(s_)), ()) or ())
    sys.path.insert(0, str(EXP / "exp_do02a_temporal_extraction"))
    import extractor as X02  # noqa: E402
    import time_policy as TP  # noqa: E402
    T0 = datetime(2100, 1, 1, tzinfo=timezone.utc)
    preds = defaultdict(list)
    for i, (text, g) in enumerate(rows):
        # B19
        ms = []
        secs = X02.sections(text)
        for e in E.extract(text, "x", f"r{i}"):
            if e.concept_id in pe_eq and e.sense_status != "AMBIGUOUS":
                sent_txt = text[max(0, e.span[0] - 60):e.span[1] + 20].lower()
                ms.append((e.section, (e.assertion_status, e.experiencer, bool(CHRONIC.search(sent_txt)) or "chronic" in (e.concept_name or "").lower())))
        preds["B19_v1_all_sections"].append(status_from([m for _, m in ms]))
        preds["B19"].append(status_from(pick_section(ms)))
        # D1
        # D1 은 위치를 돌려주지 않음 → 구역별로 나눠 각각 추출(같은 구역 규칙 적용)
        ms = []
        for a_, b_, sname in secs or [(0, len(text), None)]:
            for cs, n, u in J.D1.extract(text[a_:b_], V):
                if set(cs) & (d1_cuis | d1_pe):
                    ms.append((sname, ("ABSENT" if n else ("UNCERTAIN" if u else "PRESENT"), "PATIENT", False)))
        preds["D1"].append(status_from(pick_section(ms)))
        # X02
        ms = []
        try:
            doc = TP.DocumentMeta(source_id=f"r{i}", source_type="RADIOLOGY", patient_key="x", available_at=datetime(2000, 1, 1, tzinfo=timezone.utc))
            for ev in X02.extract_document(doc, text, T0):
                cid = (getattr(ev, "concept_id", "") or "") + " " + str(getattr(ev, "provenance", {}).get("concept_key", ""))
                if "embol" in cid.lower() or "UNMAPPED:pe" in cid or "PE" in cid.split(":")[-1:]:
                    a = str(getattr(ev, "assertion_status", "")).split(".")[-1]
                    sec = (getattr(ev, "provenance", {}) or {}).get("section")
                    ms.append((sec, ({"PRESENT": "PRESENT", "ABSENT": "ABSENT", "UNCERTAIN": "UNCERTAIN"}.get(a, a), "PATIENT", False)))
        except Exception as ex:  # noqa: BLE001
            ms = [(None, ("ERROR", "PATIENT", False))]
            preds["X02_errors"].append(type(ex).__name__)
        preds["X02"].append(status_from(pick_section(ms)))
        if i % 1000 == 0:
            print("doc", i, flush=True)
    gold = [g for _, g in rows]
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_docs": len(rows), "guard_labels_all_rows": dict(lab), "gold_dist": dict(Counter(gold)),
           "pe_concepts_b19": len(pe_eq), "methods": {}}
    for m in ("B19", "B19_v1_all_sections", "D1", "X02"):
        p = preds[m]
        conf = Counter(zip(gold, p))
        pos = [g == "ACUTE" for g in gold]
        neg = [g == "NEGATIVE" for g in gold]
        pp = [x in ("POSITIVE",) for x in p]
        tp = sum(a and b for a, b in zip(pos, pp))
        fn = sum(a and not b for a, b in zip(pos, pp))
        fp = sum(a and b for a, b in zip(neg, pp))
        tn = sum(a and not b for a, b in zip(neg, pp))
        sens = tp / max(tp + fn, 1)
        spec = tn / max(tn + fp, 1)
        prec = tp / max(tp + fp, 1)
        n2 = tp + fn + fp + tn
        po = (tp + tn) / max(n2, 1)
        pe_ = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / max(n2 * n2, 1)
        res["methods"][m] = {"binary(acute+subseg vs negative)": {"sens": round(sens, 4), "spec": round(spec, 4), "prec": round(prec, 4),
                                                                  "f1": round(2 * prec * sens / max(prec + sens, 1e-9), 4), "kappa": round((po - pe_) / max(1 - pe_, 1e-9), 4),
                                                                  "tp": tp, "fn": fn, "fp": fp, "tn": tn},
                             "pred_dist": dict(Counter(p)), "confusion(gold|pred)": {f"{a}|{b}": n for (a, b), n in sorted(conf.items())},
                             "chronic_gold_pred": dict(Counter(x for g, x in zip(gold, p) if g == "CHRONIC")),
                             "equivocal_gold_pred": dict(Counter(x for g, x in zip(gold, p) if g == "EQUIVOCAL"))}
    res["X02_errors"] = dict(Counter(preds["X02_errors"]))
    (out_dir / "extpe_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({m: v["binary(acute+subseg vs negative)"] for m, v in res["methods"].items()}, indent=1))


if __name__ == "__main__":
    main()
