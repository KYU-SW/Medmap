"""BASE-07B 환자 중복 감사(채점 전, 추론과 분리). 환자 번호는 출력하지 않고 개수만 기록.

pyAKI stay_id → MIMIC-IV Demo 2.2 icu/icustays(ODbL, 공개) → subject_id(hadm_id) 대응.
대조 대상:
 1. 이전 MedMap 개발 — lab-gap 파일럿 Demo 환자 분할표(patient_split.json, train·test 모두 개발 사용으로 취급)
 2. BASE-07A RENAL07 보류 해시(subject_id 만으로 계산 — 임상 정보 미열람): 보류 집합이면 BASE-07A 코호트 밖, 아니면 BASE-07A 코호트 포함 여부 UNKNOWN
    (BASE-07A 코호트 목록은 봉인 폴더 — 열람 금지, 재계산하려면 MIMIC ED 원자료 접근 = 실험 승인 필요)
 3. Ext-PE DEV/TEST — 이번 실행에서 원자료 미열람 → UNKNOWN (보호 분할: subject_id 외 열 접근 금지 규칙)
 4. ER-REASON(UCSF 자료, MIMIC 아님) — 다른 기관 자료라 환자 공간이 다름 → NOT_APPLICABLE
실행: ~/ai_env/bin/python -I audit_overlap_b07b.py"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07bpaths as P  # noqa: E402


def renal07_holdout(sid: str) -> bool:
    return hashlib.sha256(("RENAL07|" + sid).encode()).hexdigest()[0] in "cdef"      # base07a_real_eval/run_b07a.holdout 와 같은 식


def run() -> dict:
    km = {r["case_key"]: int(r["stay_id"]) for r in csv.DictReader(open(P.LABELS / "key_map.csv"))}
    icu = {}
    with gzip.open(P.DEMO_ICU, "rt") as f:
        for r in csv.DictReader(f):
            icu[int(r["stay_id"])] = r["subject_id"]
    lab = json.loads(P.LABGAP_SPLIT.read_text())
    labgap = {str(s) for v in lab.values() for s in v}
    subj = {k: icu.get(s) for k, s in km.items()}
    mapped = {k: s for k, s in subj.items() if s is not None}
    subjects = set(mapped.values())
    res = {
        "n_stays": len(km), "n_stays_mapped_to_demo_subject": len(mapped), "n_unique_subjects": len(subjects),
        "n_subjects_with_multiple_stays": sum(1 for s in subjects if list(mapped.values()).count(s) > 1),
        "labgap_pilot_overlap_subjects": len(subjects & labgap), "labgap_pilot_size": len(labgap),
        "renal07_holdout_subjects": sum(renal07_holdout(s) for s in subjects),
        "base07a_cohort_membership": "UNKNOWN(봉인 목록 열람 금지 · 재계산은 ED 원자료 접근 필요)",
        "ext_pe": "UNKNOWN(이번 실행 원자료 미열람)", "er_reason": "NOT_APPLICABLE(UCSF 자료 — 환자 공간 다름)",
        "demo_icustays_sha256": hashlib.sha256(P.DEMO_ICU.read_bytes()).hexdigest(),
    }
    res["verdict_patient_overlap"] = ("FAIL(개발 사용 환자와 중복)" if res["labgap_pilot_overlap_subjects"] else
                                      "UNKNOWN") if len(mapped) == len(km) else "UNKNOWN(대응 안 되는 체류 존재)"
    res["independence_class"] = "OVERLAP_OR_UNKNOWN"
    return res


if __name__ == "__main__":
    r = run()
    (P.OUT / "overlap_audit_b07b.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
    print(json.dumps(r, ensure_ascii=False))
