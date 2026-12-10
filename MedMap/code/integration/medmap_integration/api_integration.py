"""통합 endpoint(/v1/integration/*). 원본 medmap/api.py 를 수정하지 않고 app.py 에서 붙인다.

- 환자 앱 MM2 는 기기(브라우저) 안에서 연다(팀 규격). 이 endpoint 는 **이미 열린** 내용만 받는다:
  ClinicalHandoffV2 전체 형태, 또는 복호화 직후의 compact wire(f="mmh") — wire 면 서버가 from_wire 후 같은 검사.
  12자리 번호·암호문은 받지 않는다(요청 모델 extra=forbid).
- received_kind(선택): 브라우저가 본 접두어 종류(handoff_qr|handoff_file). 주면 transport 와 대조한다.
- 서버 저장 없음(stateless). 원문(transcript)·근거 구절은 응답·로그에 넣지 않는다. 오류는 code 만.
- 진단·질문은 제품 경로 그대로: restore_session → run_session → doctor_view(blind 규칙 포함).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from medmap import doctor_view
from medmap.serialization import deserialize_session

from .mm2_schema import WIRE_FORMAT, HandoffSchemaError, check_handoff, from_wire
from .receiver import freshness
from .mm2_to_session import MM2Converter

LOG = logging.getLogger("medmap.integration.api")
router = APIRouter()
_converter: MM2Converter | None = None
HANDOFF_MAX_BYTES = 512 * 1024


def _api():
    from medmap import api
    return api


def converter() -> MM2Converter:
    global _converter
    if _converter is None:
        reg = _api().registry()
        _converter = MM2Converter(reg.catalog, initial_ids=reg.initial_ids)
    return _converter


class ConvertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handoff: dict
    initial_evidence: str | None = Field(default=None, max_length=8)
    model_context: str = "k3"
    as_of: str | None = Field(default=None, max_length=40)
    received_kind: str | None = Field(default=None, pattern="^(handoff_qr|handoff_file)$")


class DoctorFromMM2Request(ConvertRequest):
    working_diagnosis: dict


def _err(status: int, code: str):
    return _api().ApiError(status, code, code)


def _convert(body: ConvertRequest) -> dict:
    import json
    if len(json.dumps(body.handoff, ensure_ascii=False).encode("utf-8")) > HANDOFF_MAX_BYTES:
        raise _err(413, "MM2_TOO_LARGE")
    if body.model_context not in ("k3", "k5", "k10"):
        raise _err(400, "MEDMAP_INVALID_MODEL_CONTEXT")
    try:
        raw = body.handoff
        if raw.get("f") == WIRE_FORMAT:
            if raw.get("v") != 2:
                v = raw.get("v")
                raise HandoffSchemaError("version.newer" if isinstance(v, int) and not isinstance(v, bool) and v > 2 else "version")
            raw = from_wire(raw)
        handoff = check_handoff(raw)
        if body.received_kind is not None and (handoff["transport"] == "qr") != (body.received_kind == "handoff_qr"):
            raise HandoffSchemaError("transport.mismatch")
    except HandoffSchemaError as exc:
        LOG.info("integration event=mm2_rejected code=%s", exc.code)
        raise _err(400, f"MM2_INVALID:{exc.code}") from None
    try:
        result = converter().convert(handoff, initial_evidence=body.initial_evidence,
                                     model_context=body.model_context, as_of=body.as_of)
    except ValueError:
        raise _err(400, "MM2_AS_OF_INVALID") from None
    out = result.to_dict()
    out["receipt"] = {"handoff_id": handoff["handoffId"], "content_digest": handoff["contentDigest"],
                      "created_at": handoff["createdAt"], **freshness(handoff)}
    return out


def question_accounting(session: dict, imported_ids: list, next_information: dict) -> dict:
    """질문 예산 정책은 그대로 두고 표시만 나눈다: 엔진이 실제로 물은 질문 수 vs 인계로 들어온 관측 수."""
    asked = session["patient_state"]["asked_question_ids"]
    initial = session["patient_state"].get("initial_evidence")
    imported = set(imported_ids) | ({initial} if initial else set())
    engine_asked = [q for q in asked if q not in imported]
    raw = next_information.get("status")
    imported_n = sum(1 for q in asked if q in imported and q != initial)
    if raw == "BUDGET_REACHED" and not engine_asked:
        display = "IMPORTED_OBSERVATIONS_FILL_BUDGET"
    else:
        display = raw
    return {"engine_questions_asked": len(engine_asked), "imported_observations": imported_n,
            "product_questions_used": next_information.get("questions_used"),
            "max_questions": next_information.get("max_questions"), "raw_status": raw, "display_status": display}


@router.post("/v1/integration/mm2/convert")
def mm2_convert(body: ConvertRequest) -> dict:
    return _convert(body)


@router.post("/v1/integration/doctor/view-from-mm2")
def doctor_view_from_mm2(body: DoctorFromMM2Request) -> dict:
    """MM2 → 세션 → 제품 의사 화면(medmap-doctor-view-v1). 세션을 못 만들면 409 와 변환 보고만."""
    api = _api()
    registry = api.registry()
    try:
        wd = doctor_view.parse_working_diagnosis(body.working_diagnosis, registry.diagnosis["k3"].classes)
    except ValueError:
        raise _err(400, "MEDMAP_INVALID_WORKING_DIAGNOSIS") from None
    conversion = _convert(body)
    if conversion["session"] is None:
        raise api.ApiError(409, "MM2_SESSION_BLOCKED", "MM2_SESSION_BLOCKED:" + ",".join(conversion["blocked"]))
    state, model_context = api.restore_session(conversion["session"])
    payload = api.run_session(state, model_context)
    state_after = deserialize_session(payload["session"], registry.catalog).state
    diagnoses = registry.diagnosis[model_context].diagnose(state_after)
    view = doctor_view.build_doctor_view(turn_payload=payload, diagnoses=diagnoses, working_diagnosis=wd,
                                         labels=registry.summary_labels, catalog=registry.catalog)
    imported = [m["evidence_id"] for m in conversion["mapped"]]
    accounting = question_accounting(view["session"], imported, view["next_information"]) \
        if view["next_information"].get("status") != "LOCKED" else None
    return {"conversion": {k: v for k, v in conversion.items() if k != "session"}, "doctor_view": view,
            "question_accounting": accounting}
