"""추출 정확도 평가 코드(산출물 8). 파일 I/O 없음.

정답 없는 정확도 보고 금지
  - gold_type 이 HUMAN_ADJUDICATED / HUMAN_SINGLE 이 아니면 '정확도'를 내지 않는다.
    SYNTHETIC 정답은 허용하되 보고서 상단에 SYNTHETIC_ONLY(임상 정확도 아님) 표시.
  - 추출기 출력과 정답의 단위: (문서 doc_ref, 개념 key). 문서 안 여러 언급은 집계 규칙으로 1개 라벨로 만든다.
  - 표본층(stratum): REPRESENTATIVE(대표 무작위) / ENRICHMENT(희귀 소견 보강, 키워드 기반) 를 따로 보고하고,
    ENRICHMENT 결과를 전체 성능으로 합치지 않는다(combined 는 만들지 않음).
지표
  - 언급 탐지: P/R/F1(양성 = 라벨 ≠ NOT_MENTIONED), 개념별.
  - 문맥: 라벨 혼동표, 부정(ABSENT)·과거(HISTORICAL)·불확실·비환자 각 P/R/F1, NOT_MENTIONED ↔ ABSENT 혼동 수.
  - 좌우·시간 가용성: 정답에 값이 있는 항목의 일치율. 매핑: 단계 B 응답 중 APPROPRIATE 비율.
  - 검증자 간 일치: Cohen's kappa(adjudicate.compare).
  - 공개용 보기(public_view): 1~9 칸은 '<10' 으로 가림.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import _paths  # noqa: F401

LABEL_PRIORITY = ("PRESENT", "UNCERTAIN", "ABSENT", "HISTORICAL", "NOT_PATIENT", "NOT_EVALUABLE", "NOT_MENTIONED")
ACCEPTED_GOLD = ("HUMAN_ADJUDICATED", "HUMAN_SINGLE")


class EvaluationRefused(ValueError):
    pass


def cohen_kappa(a: list, b: list) -> float | None:
    if len(a) != len(b) or not a:
        raise ValueError("label lists must be same non-zero length")
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe == 1.0:
        return None                     # 한 범주뿐 — kappa 정의 불가
    return (po - pe) / (1 - pe)


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f}


def system_labels(evidences, doc_ref_of: dict) -> dict:
    """ClinicalEvidence 목록 → {(doc_ref, concept_key): {label, time_label, laterality}}.
    문서 안 여러 언급: LABEL_PRIORITY 순으로 가장 앞선 라벨. CONDITIONAL(교육 문구 등)은 환자 소견이 아니므로 NOT_MENTIONED."""
    grp = defaultdict(list)
    for e in evidences:
        key = (doc_ref_of[e.source_id], e.provenance.get("concept_key"))
        grp[key].append(e)
    out = {}
    for key, es in grp.items():
        labs = ["NOT_MENTIONED" if e.assertion_status.value == "CONDITIONAL" else e.assertion_status.value for e in es]
        lab = min(labs, key=LABEL_PRIORITY.index)
        best = next(e for e, l in zip(es, labs) if l == lab)
        out[key] = {"label": lab, "time_label": best.time_availability.value if lab != "NOT_MENTIONED" else None,
                    "laterality": best.laterality}
    return out


def evaluate(system: dict, gold: list[dict], *, mapping_reviews: list[dict] | None = None) -> dict:
    """system: system_labels() 출력. gold: [{doc_ref, concept_key, label, time_label, laterality, gold_type, stratum}]."""
    if not gold:
        raise EvaluationRefused("NO_GOLD: accuracy cannot be reported without reference labels")
    types = {g.get("gold_type") for g in gold}
    if types - set(ACCEPTED_GOLD) - {"SYNTHETIC"}:
        raise EvaluationRefused(f"UNACCEPTED_GOLD_TYPE: {sorted(t or 'None' for t in types)}")
    if "SYNTHETIC" in types and types & set(ACCEPTED_GOLD):
        raise EvaluationRefused("MIXED_SYNTHETIC_AND_HUMAN_GOLD")
    synthetic = types == {"SYNTHETIC"}
    strata = sorted({g.get("stratum") or "UNSPECIFIED" for g in gold})
    report = {"report_kind": "SYNTHETIC_ONLY (not clinical accuracy)" if synthetic else "HUMAN_REFERENCE",
              "gold_types": sorted(types), "strata": {}, "note": "ENRICHMENT stratum must not be reported as overall"}
    for st in strata:
        rows = [g for g in gold if (g.get("stratum") or "UNSPECIFIED") == st]
        report["strata"][st] = _eval_rows(system, rows)
    if mapping_reviews:
        c = Counter(r["answer"] for r in mapping_reviews)
        report["mapping_review"] = {"n": sum(c.values()), "counts": dict(c),
                                    "appropriate_rate": c["APPROPRIATE"] / sum(c.values())}
    return report


def _eval_rows(system: dict, rows: list[dict]) -> dict:
    det = Counter()
    per_concept = defaultdict(Counter)
    confusion = Counter()
    lat, tim = Counter(), Counter()
    cls = {k: Counter() for k in ("ABSENT", "HISTORICAL", "UNCERTAIN", "NOT_PATIENT", "PRESENT")}
    for g in rows:
        k = (g["doc_ref"], g["concept_key"])
        s = system.get(k, {"label": "NOT_MENTIONED", "time_label": None, "laterality": None})
        gl, sl = g["label"], s["label"]
        confusion[(gl, sl)] += 1
        gpos, spos = gl != "NOT_MENTIONED", sl != "NOT_MENTIONED"
        cell = "tp" if gpos and spos else "fp" if spos else "fn" if gpos else "tn"
        det[cell] += 1
        per_concept[g["concept_key"]][cell] += 1
        for c, cnt in cls.items():
            cnt["tp" if gl == c and sl == c else "fp" if sl == c else "fn" if gl == c else "tn"] += 1
        if g.get("laterality") not in (None, "NOT_APPLICABLE") and gpos and spos:
            lat["agree" if g["laterality"] == s.get("laterality") else "disagree"] += 1
        if g.get("time_label") and gpos and spos:
            tim["agree" if g["time_label"] == s.get("time_label") else "disagree"] += 1
    return {
        "n_items": len(rows),
        "detection": prf(det["tp"], det["fp"], det["fn"]),
        "per_concept_detection": {c: prf(v["tp"], v["fp"], v["fn"]) for c, v in sorted(per_concept.items())},
        "assertion_classes": {c: prf(v["tp"], v["fp"], v["fn"]) for c, v in cls.items()},
        "not_mentioned_vs_absent": {"gold_NOT_MENTIONED_sys_ABSENT": confusion[("NOT_MENTIONED", "ABSENT")],
                                    "gold_ABSENT_sys_NOT_MENTIONED": confusion[("ABSENT", "NOT_MENTIONED")]},
        "confusion": {f"{a}->{b}": n for (a, b), n in sorted(confusion.items())},
        "laterality_agreement": dict(lat), "time_label_agreement": dict(tim),
    }


def public_view(obj, small: int = 10):
    """정수 칸 1~(small-1) 을 '<small' 로 가린 사본(소수 셀 공개 금지). 비율은 가린 칸이 있으면 숨김."""
    if isinstance(obj, dict):
        out = {k: public_view(v, small) for k, v in obj.items()}
        if any(isinstance(v, str) and v.startswith("<") for v in out.values()):
            for k in ("precision", "recall", "f1", "appropriate_rate"):
                if k in out:
                    out[k] = "MASKED"
        return out
    if isinstance(obj, list):
        return [public_view(v, small) for v in obj]
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, int) and 0 < obj < small:
        return f"<{small}"
    return obj
