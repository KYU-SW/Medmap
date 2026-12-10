"""사람 검증용 표본 추출 프로토콜 코드. 입력은 '문서 색인'(doc_ref·환자 키·유형·키워드 적중 여부)뿐 — 본문 없음. 파일 I/O 없음.

- 환자 단위 분할: split_of(patient_key) = sha256(SALT|patient) 첫 hex → 0~7 DEV_RULES(규칙 개발), 8~f EVAL_EXTRACTION.
  추출 규칙 수정은 DEV_RULES 문서만 보고 하며, EVAL_EXTRACTION 은 규칙 동결 후 한 번 평가한다.
  01A/01B DEV 사례 전체는 이미 규칙 작성에 노출됐으므로 독립 평가 데이터가 아니다(exclude_patients 로 빼는 것을 기본 권장).
- 제외: Ext-PE TEST(01A is_dev 규칙의 반대: sha256('EXTPE|'+subject) 첫 글자 ∉ 0123), MC-MED VAL/TEST, 봉인 결과.
- 대표 표본(REPRESENTATIVE): 적격 문서 중 무작위, 환자당 최대 1문서. 키워드와 무관 → 놓친 사례(재현율) 평가 가능.
- 보강 표본(ENRICHMENT): 키워드 적중 문서 중 무작위(대표 표본과 중복 없음). 희귀 소견 문맥 평가용 — 전체 성능으로 보고 금지.
- 각 층의 모집단 크기를 함께 반환(나중에 가중 추정 시 필요).
"""
from __future__ import annotations

import hashlib
import random

SPLIT_SALT = "DO02A-EXTRACTION-SPLIT-v1"


def split_of(patient_key: str) -> str:
    h = hashlib.sha256(f"{SPLIT_SALT}|{patient_key}".encode()).hexdigest()[0]
    return "DEV_RULES" if h in "01234567" else "EVAL_EXTRACTION"


def is_extpe_test(subject_id: str) -> bool:
    """01A run_dev_pilot.is_dev 의 반대(같은 해시 규칙)."""
    return hashlib.sha256(("EXTPE|" + subject_id).encode()).hexdigest()[0] not in "0123"


def eligible(row: dict, split: str, exclude_patients: frozenset = frozenset()) -> bool:
    if row.get("patient_key") in exclude_patients:
        return False
    if row.get("dataset") == "MIMIC" and row.get("in_extpe") and is_extpe_test(str(row.get("subject_id", ""))):
        return False
    if row.get("dataset") == "MCMED" and row.get("mcmed_split") != "TRAIN":
        return False
    if row.get("sealed"):
        return False
    return split_of(row["patient_key"]) == split


def sample(index_rows: list[dict], *, split: str, n_representative: int, n_enrichment: int, seed: int,
           exclude_patients: frozenset = frozenset()) -> dict:
    rows = sorted((r for r in index_rows if eligible(r, split, exclude_patients)), key=lambda r: r["doc_ref"])
    rng = random.Random(seed)
    by_patient: dict = {}
    for r in rows:
        by_patient.setdefault(r["patient_key"], []).append(r)
    patients = sorted(by_patient)
    rng.shuffle(patients)
    rep = []
    for p in patients[:n_representative]:
        rep.append(rng.choice(by_patient[p]))
    chosen = {r["doc_ref"] for r in rep}
    pool = [r for r in rows if r.get("keyword_hit") and r["doc_ref"] not in chosen]
    rng.shuffle(pool)
    enr, seen_p = [], {r["patient_key"] for r in rep}
    for r in pool:
        if len(enr) >= n_enrichment:
            break
        if r["patient_key"] not in seen_p:
            enr.append(r)
            seen_p.add(r["patient_key"])
    return {"split": split, "seed": seed, "salt": SPLIT_SALT,
            "population": {"eligible_docs": len(rows), "eligible_patients": len(patients),
                           "keyword_hit_docs": sum(1 for r in rows if r.get("keyword_hit"))},
            "REPRESENTATIVE": [dict(r, stratum="REPRESENTATIVE") for r in rep],
            "ENRICHMENT": [dict(r, stratum="ENRICHMENT") for r in enr]}
