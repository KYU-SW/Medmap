"""P4 설계: 검사 결과 확장 입력(medmap-lab-observation-v0) — 스키마·검증·시점 투영 함수.

제품 진단 모델(DDXPlus)은 검사값을 입력으로 받지 않는다. 이 모듈은 의사 화면·연구 엔진이 공유할 입력 계약만 정한다.
상태(서로 섞지 않음):
  POSITIVE / NEGATIVE      결과가 나왔고 판정 있음
  INDETERMINATE            결과가 나왔지만 판정 불가
  PENDING                  오더됨, 결과 아직 없음
  NOT_PERFORMED            시행하지 않음(오더 없음 확인)
  NOT_RECORDED             기록 자체가 없음(시행 여부 모름)
시각: ordered_at ≤ collected_at ≤ result_available_at (있는 것끼리). 결과 가용 시각 이전 시점에는 결과를 쓰지 않는다.
as_of 투영은 결과 미가용을 NEGATIVE 로 바꾸지 않는다(PENDING 또는 NOT_RECORDED).
TRACK A 연구 어댑터(exp_do01)와 같은 상태 이름을 쓰되 코드는 공유하지 않는다(서로 독립).
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

LAB_SCHEMA_VERSION = "medmap-lab-observation-v0"
STATES = ("POSITIVE", "NEGATIVE", "INDETERMINATE", "PENDING", "NOT_PERFORMED", "NOT_RECORDED")
RESULTED = {"POSITIVE", "NEGATIVE", "INDETERMINATE"}


class LabValidationError(ValueError):
    pass


def _t(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise LabValidationError("time_format") from None


@dataclass(frozen=True)
class LabObservation:
    test_code: str
    state: str
    value: float | str | None = None
    unit: str | None = None
    reference_range: str | None = None
    ordered_at: datetime | None = None
    collected_at: datetime | None = None
    result_available_at: datetime | None = None
    source: str = "UNSPECIFIED"           # 예: EHR_LAB, PATIENT_REPORT, RESEARCH_REPLAY

    @classmethod
    def from_dict(cls, d: dict) -> "LabObservation":
        allowed = {"test_code", "state", "value", "unit", "reference_range", "ordered_at", "collected_at",
                   "result_available_at", "source", "schema_version"}
        extra = set(d) - allowed
        if extra:
            raise LabValidationError("unknown_field")
        if d.get("schema_version", LAB_SCHEMA_VERSION) != LAB_SCHEMA_VERSION:
            raise LabValidationError("schema_version")
        obs = cls(test_code=d.get("test_code"), state=d.get("state"), value=d.get("value"), unit=d.get("unit"),
                  reference_range=d.get("reference_range"), ordered_at=_t(d.get("ordered_at")),
                  collected_at=_t(d.get("collected_at")), result_available_at=_t(d.get("result_available_at")),
                  source=d.get("source", "UNSPECIFIED"))
        validate(obs)
        return obs


def validate(o: LabObservation) -> None:
    if not isinstance(o.test_code, str) or not o.test_code.strip():
        raise LabValidationError("test_code")
    if o.state not in STATES:
        raise LabValidationError("state")
    times = [t for t in (o.ordered_at, o.collected_at, o.result_available_at) if t is not None]
    if times != sorted(times):
        raise LabValidationError("time_order")
    if o.state in RESULTED and o.result_available_at is None:
        raise LabValidationError("resulted_without_available_time")
    if o.state not in RESULTED and o.value is not None:
        raise LabValidationError("value_without_result")
    if o.state == "PENDING" and (o.ordered_at is None or o.result_available_at is not None):
        raise LabValidationError("pending_shape")
    if o.state in ("NOT_PERFORMED", "NOT_RECORDED") and any((o.ordered_at, o.collected_at, o.result_available_at)):
        raise LabValidationError("not_done_with_times")


def as_of(o: LabObservation, when) -> LabObservation:
    """시점 when 에 알 수 있던 상태. 미래 결과는 지우고 PENDING/NOT_RECORDED 로, 음성으로 바꾸지 않는다."""
    when = _t(when)
    if o.state not in RESULTED and o.state != "PENDING":
        return o
    if o.result_available_at is not None and o.result_available_at <= when:
        return o
    if o.ordered_at is not None and o.ordered_at <= when:
        return replace(o, state="PENDING", value=None, collected_at=o.collected_at if (o.collected_at and o.collected_at <= when) else None,
                       result_available_at=None)
    return LabObservation(test_code=o.test_code, state="NOT_RECORDED", source=o.source)
