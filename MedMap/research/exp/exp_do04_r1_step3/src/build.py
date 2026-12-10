"""합성·실제 공통: 원천 테이블 → 추출기 v2 → StructCase(01A 행) + 추가 사건 → 03A-R1 변환·02B 그래프(v1 build_record 경로) → R2 시간 파이프라인."""
from __future__ import annotations

from types import SimpleNamespace

from .extract_v2 import extract


def struct_case(p, mode):
    from r1.structural import StructCase                  # 경로는 실행 맥락(Ctx)이 설정
    rows, extra, copd, audit = extract(p["tables"], p["key"], p["subject"], p["stay"], p["intime"], p["t1"], mode)
    return StructCase(p["key"], p["intime"], p["t1"], tuple(rows), tuple(copd)), extra, audit


def record(cx, case, extra, T, mp, hyp, mode):
    import run_04r1 as V1
    rec0, av = V1.build_record(cx, case, T, mp, hyp)
    evs = list(rec0.events)
    if mode == "v2":
        drop = {"RAW:DDIMER", "RAW:BNP"}                     # v1 이 범주 근거에서 만든 원 검사 사건 → v2 원천 사건(메타데이터 보존)으로 대체
        evs = [e for e in evs if e.concept not in drop] + list(extra)
    return cx.P2.interpret(SimpleNamespace(patient_id=rec0.patient_id, as_of=T, events=tuple(evs)), [])
