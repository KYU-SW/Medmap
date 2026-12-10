"""실제 경로 입력 병합(FINAL PHASE A-A). v4 실행기 실제 분기는 `cases.append((c, extra, audit, True))` 로 v2 추출기의 rows·copd 를 버리고
01A 행만 썼다(감사 기록이 가리키는 추출 행이 그래프에 없음, v2 COPD 기록 미반영, 문맥 판정 반영 불가). 이 모듈이 그것을 대신한다.

규칙
  1) 01A 행·COPD 기록은 모두 보존(기존 의료정보를 덮어쓰지 않음). 예외는 2) 하나뿐.
  2) 같은 원천 문장(ED 분류 주호소)의 같은 개념을 v3 문맥 판정이 '현재 존재 아님'으로 읽으면, 01A 키워드 일치 PRESENT 행은 그래프 입력에서 빼고
     감사에 원 행 id·사유를 남긴다(CONTEXT_REINTERPRETED). 같은 사건의 재해석이지 다른 사건이 아니다.
  3) v3 행이 01A 행과 같은 사건(개념·출처 계열·시각·값·범주가 같음)이면 중복 — 01A 행을 쓰고 v3 행 id 를 01A 행 id 에 대응시킨다(감사 추적 유지).
  4) 같지 않으면 별개 사건으로 추가(origin=v3). 같은 개념 다른 시각 = 다른 측정.
  5) COPD 기록: (코드 체계, 원 코드, 이용 가능 시각)이 같으면 같은 기록. v3 에만 있는 기록은 추가.
  6) 환자·방문 귀속: 모든 행·기록의 case_key 가 같아야 한다(다르면 PatientMixError 와 같은 이유로 중단).
반환 (StructCase, extra, merge_audit). merge_audit 에는 식별자 원문이 아니라 개수·사유만(실데이터 공개 경로용).
"""
from __future__ import annotations

from collections import Counter

from .extract_v2 import ts

SRC_FAMILY = {"ED_TRIAGE_ASSUMED_AT_ARRIVAL": "TRIAGE", "ED_TRIAGE": "TRIAGE", "ED_TRIAGE_CHIEFCOMPLAINT": "TRIAGE_CC", "ED_VITALSIGN": "VITALSIGN",
              "LABEVENTS": "LABEVENTS", "PRIOR_DX_CODE": "PRIOR_DX"}
CC = ("CC_DYSPNEA", "CC_CHEST_PAIN", "CC_HEMOPTYSIS", "CC_SYNCOPE", "CC_COUGH", "CC_LEG_PAIN_OR_SWELLING")


class MergeError(RuntimeError):
    pass


def _num(v):
    if v in (None, ""):
        return None
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return str(v)


def row_key(r) -> tuple:
    t = ts(r.get("performed_at") or r.get("available_at"))
    return (r["concept"], SRC_FAMILY.get(r.get("source"), r.get("source")), t.isoformat() if t else None, _num(r.get("value")), r.get("value_category"))


def merge(case01, v3_rows, v3_extra, v3_copd, v3_audit, ctx_log):
    from r1.structural import StructCase
    ck = case01.case_key
    for r in list(case01.rows) + list(v3_rows):
        if r.get("case_key") != ck:
            raise MergeError("행 환자 귀속 불일치")
    for d in list(case01.copd_records) + list(v3_copd):
        if d.patient_key != ck:
            raise MergeError("COPD 기록 환자 귀속 불일치")
    for e in v3_extra:
        if e.patient_id != ck:
            raise MergeError("사건 환자 귀속 불일치")
    au = Counter()
    not_present = {c for c, a, _q in ctx_log if a != "PRESENT"}
    rows, id_map = [], {}
    k01 = {}
    for r in case01.rows:
        if r["concept"] in not_present and SRC_FAMILY.get(r.get("source")) == "TRIAGE_CC":
            au[f"CONTEXT_REINTERPRETED:{r['concept']}"] += 1      # 01A 키워드 PRESENT → v3 문맥 판정(extra 사건)으로 대체
            continue
        rows.append(r)
        k01.setdefault(row_key(r), r["row_id"])
        au["ROW_01A_KEPT"] += 1
    for r in v3_rows:
        k = row_key(r)
        if k in k01:
            id_map[r["row_id"]] = k01[k]
            au["ROW_V3_DUPLICATE_OF_01A"] += 1
            continue
        rows.append(r)
        k01[k] = r["row_id"]
        au[f"ROW_V3_ADDED:{r['concept']}"] += 1
    dk = {(d.code_system, d.original_code, d.available_at): d for d in case01.copd_records}
    copd = list(case01.copd_records)
    for d in v3_copd:
        k = (d.code_system, d.original_code, d.available_at)
        if k in dk:
            id_map[d.source_record_key] = dk[k].source_record_key
            au["COPD_V3_DUPLICATE_OF_01A"] += 1
        else:
            copd.append(d)
            dk[k] = d
            au["COPD_V3_ADDED"] += 1
    au["COPD_01A_KEPT"] = len(case01.copd_records)
    audit = {k: dict(v, extracted=[id_map.get(x, x) for x in v["extracted"]]) for k, v in v3_audit.items()}
    case = StructCase(ck, case01.intime, case01.t1, tuple(rows), tuple(copd))
    return case, tuple(v3_extra), audit, au


def old_v4_real_assembly(case01, v2_extra, v2_audit):
    """수정 전 v4 실제 분기 재현(비교·반례 전용): rows·copd 는 버리고 01A 사례 그대로."""
    return case01, tuple(v2_extra), v2_audit
