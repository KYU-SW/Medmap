"""검증자 간 불일치 조정(산출물 6 일부). 입력: 검증자별 JSONL 레코드 목록. 파일 I/O 없음.

- 각 (task, concept) 에 대해 검증자별 '최신 revision' 만 쓴다(이전 판은 보존되지만 비교에서 제외).
- 일치·불일치 목록과 Cohen's kappa(두 검증자)를 낸다. 불일치는 조정자(adjudicator)가 결정한다.
- 조정자는 원 검증자와 다른 사람이어야 하며, 조정 결과(gold)는 gold_type=HUMAN_ADJUDICATED 로 표시된다.
- 단일 검증자 라벨은 gold_type=HUMAN_SINGLE(일치도 산출 불가)로만 쓸 수 있다.
"""
from __future__ import annotations

import annotation  # noqa: F401  (sys.path)
from evaluation import cohen_kappa  # noqa: E402

FIELDS = ("label", "time_label", "laterality")


def latest(records: list[dict]) -> dict:
    out: dict = {}
    for r in records:
        k = (r["annotator_id"], r["task_id"], r["concept_key"])
        if k not in out or r.get("revision", 1) > out[k].get("revision", 1):
            out[k] = r
    return out


def compare(records: list[dict], a: str, b: str) -> dict:
    lt = latest(records)
    keys = sorted({(t, c) for (ann, t, c) in lt if ann in (a, b)})
    agree, disagree, la, lb = [], [], [], []
    for t, c in keys:
        ra, rb = lt.get((a, t, c)), lt.get((b, t, c))
        if ra is None or rb is None:
            disagree.append({"task_id": t, "concept_key": c, "reason": "MISSING_ANNOTATION"})
            continue
        la.append(ra["label"])
        lb.append(rb["label"])
        diff = [f for f in FIELDS if ra.get(f) != rb.get(f)]
        (disagree if diff else agree).append({"task_id": t, "concept_key": c, "fields": diff,
                                              a: {f: ra.get(f) for f in FIELDS}, b: {f: rb.get(f) for f in FIELDS}})
    return {"annotators": (a, b), "n_items": len(keys), "n_agree": len(agree), "n_disagree": len(disagree),
            "kappa_label": cohen_kappa(la, lb) if la else None, "disagreements": disagree}


def make_gold(records: list[dict], a: str, b: str, adjudications: dict, adjudicator: str) -> list[dict]:
    """adjudications: {(task_id, concept_key): {label, time_label, laterality, rationale}} — 불일치 항목 전부 필요."""
    if adjudicator in (a, b):
        raise ValueError("adjudicator must differ from the original annotators")
    cmp_ = compare(records, a, b)
    lt = latest(records)
    gold = []
    dis = {(d["task_id"], d["concept_key"]) for d in cmp_["disagreements"]}
    missing = dis - set(adjudications)
    if missing:
        raise ValueError(f"unadjudicated disagreements: {len(missing)}")
    keys = sorted({(t, c) for (ann, t, c) in lt if ann in (a, b)})
    for t, c in keys:
        if (t, c) in dis:
            adj = adjudications[(t, c)]
            if not adj.get("rationale"):
                raise ValueError("adjudication requires rationale")
            rec = {f: adj.get(f) for f in FIELDS}
            how = "ADJUDICATED"
        else:
            rec = {f: lt[(a, t, c)].get(f) for f in FIELDS}
            how = "AGREED"
        synth = bool(lt.get((a, t, c), {}).get("synthetic"))
        gold.append({"task_id": t, "concept_key": c, **rec, "gold_type": "SYNTHETIC" if synth else "HUMAN_ADJUDICATED",
                     "resolution": how, "adjudicator": adjudicator if how == "ADJUDICATED" else None,
                     "annotators": [a, b]})
    return gold
