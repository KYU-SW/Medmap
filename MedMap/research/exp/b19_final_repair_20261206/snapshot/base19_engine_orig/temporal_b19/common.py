"""공통 시간 처리 알고리즘 — 04B-TEMPORAL-R2 의 R2Record(원본 무수정)를 그대로 호출해 판단 시점의 유효 근거를 만든다.

질환 목록과 무관: 입력은 통합 의료정보 계약 형태의 사건(개념 id·상태·종류·관측 시각·가용 시각·정정/철회 정보)이며, 어떤 개념이든 같은 규칙.
  미래 정보(가용 시각 > 판단 시점) 제외 · 시각 불명 = 미확인 · 정정(supersedes) 반영 · 철회(retracted) 제외 · 정정 기록 철회 = 원 기록 미확인 ·
  같은 사건 중복 병합 · 사후 진단(퇴원·최종 진단) 입력 제외 — 모두 04B R2 정책(record_r2@2026-11-27) 그대로.
주의: 04B 경로 모듈은 import 시 MEDMAP_UNITTEST_NEVER_REALDATA=1(시험 프로세스 표시)을 켠다. 실제 자료 실행기는 import '전' 값을 먼저 기록해 판단한다(run_real.py).
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2]
R2 = EXP / "exp_do04b_temporal_r2"
_MODS = {}


def _load():
    if not _MODS:
        runpy.run_path(str(R2 / "_paths.py"))          # 04B 경로 설정(원본 그대로)
        from md04.patient import Event                  # noqa: E402
        from mdr2 import record_r2 as R                 # noqa: E402
        _MODS.update(R=R, Event=Event)
    return _MODS["R"], _MODS["Event"]


def to_event(it: dict, pid: str):
    """계약 사건(dict) → md04 Event. provenance: supersedes·retracted·retracted_at·corrected_at·documented_at 만 사용."""
    _, Ev = _load()
    prov = tuple(sorted((k, str(v)) for k, v in (it.get("provenance") or {}).items() if v is not None))
    kw = {k: it[k] for k in ("kind", "temporality", "observed_at", "available_at", "source_event_key", "value", "unit", "hyp_origin") if it.get(k) is not None}
    return Ev(event_id=str(it["event_id"]), patient_id=pid, concept=str(it["concept"]), status=it.get("status", "PRESENT"), provenance=prov, **kw)


def effective(events, as_of, pid: str = "P") -> dict:
    """사건 목록(dict 또는 md04 Event) + 판단 시점(시간대 있는 datetime) → 개념별 사실 상태와 제외·미확인 사유. 질환 무관."""
    R, Ev = _load()
    evs = tuple(e if isinstance(e, Ev) else to_event(e, pid) for e in events)
    rec = R.R2Record(pid, as_of, evs)
    concepts = sorted({e.concept for e in evs})
    facts = {c: rec.fact(c).value for c in concepts}
    reasons = {c: rec.fact(c).reason for c in concepts}
    # 가용 시각 점검: 판단 시점 이후에 가용한 사건이 '제외'되지 않고 사실 근거로 남았는지(04B 결과 위에서 한 번 더 확인 — 0 이어야 함)
    used = {eid for c in concepts for eid in rec.fact(c).events}
    fut = {e.event_id for e in evs if isinstance(R.RT.availability(e), type(as_of)) and R.RT.is_future(R.RT.availability(e), as_of)}
    future_leak = len((fut - set(rec.excluded_reasons) - set(rec.uncertain_reasons)) & used)
    return {"facts": facts, "fact_reasons": reasons, "excluded": dict(rec.excluded_reasons), "uncertain": dict(rec.uncertain_reasons),
            "merged_duplicates": len(rec.merged_duplicates), "future_leak": future_leak, "policy": R.R2_POLICY}
