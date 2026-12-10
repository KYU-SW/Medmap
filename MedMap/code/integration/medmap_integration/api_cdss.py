"""BASE-08 연구용 기본 CDSS 진단 검토 endpoint(/v1/integration/cdss/*). 원본 medmap/api.py 수정 없음 — app.py 에서 붙인다.

- 플래그 MEDMAP_RESEARCH_CDSS=1 일 때만 동작(꺼져 있으면 404 RESEARCH_CDSS_DISABLED). 연구용 — 임상 승인 제품 아님.
- 엔진: TRACK A 연구 엔진. BASE-11 복합질환 서비스(exp/base11_combo/service_b11.review — 동결 BASE-10B 판정 + 공통 결함 수정 의심 검토 + 복합질환 검토).
  경로 = MEDMAP_TRACK_A_CDSS(기본 ~/medmap-worktrees/main-ai/exp/base11_combo — BASE-10B 로 되돌리려면 이 변수로 base10b_general 지정). 읽기 전용 import.
  모듈 우선순위: service_b11 > service_b09 > service_b08.
- 서버 저장 없음(stateless). 기존 49질환(DDXPlus) 의사 화면 경로와 분리 — 이 응답은 감별 모델 결과가 아니다.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field

LOG = logging.getLogger("medmap.integration.cdss")
router = APIRouter()
_SERVICE = None


def _api():
    from medmap import api
    return api


def _service():
    global _SERVICE
    if _SERVICE is None:
        repo = Path(__file__).resolve().parents[3] / "research" / "exp" / "base11_combo"   # 공개 저장소판: MedMap/research/exp 의 엔진
        p = Path(os.environ.get("MEDMAP_TRACK_A_CDSS") or (repo if repo.is_dir() else Path.home() / "medmap-worktrees" / "main-ai" / "exp" / "base11_combo")).resolve()
        name = next((n for n in ("service_b11", "service_b09", "service_b08") if (p / f"{n}.py").is_file()), None)
        if name is None:
            raise _api().ApiError(503, "RESEARCH_ENGINE_NOT_FOUND", "RESEARCH_ENGINE_NOT_FOUND")
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
        import importlib
        _SERVICE = importlib.import_module(name)
    return _SERVICE


class Lab(BaseModel):
    model_config = ConfigDict(extra="forbid")
    test: str = Field(max_length=24)
    value: float | str | None = None
    unit: str | None = Field(default=None, max_length=24)
    collected_at: str = Field(max_length=40)
    available_at: str | None = Field(default=None, max_length=40)
    ref: list[float] | None = Field(default=None, min_length=2, max_length=2)
    method: str | None = Field(default=None, max_length=40)
    patient_id: str | None = Field(default=None, max_length=64)


class Obs(BaseModel):
    """BASE-09 관찰(증상·징후·병력·영상·병리·폐활량 등) — 코드는 서버 질병 지식 묶음 어휘만 사용(미등록 코드는 서버가 '사용 안 함'으로 표시)."""
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=64)
    status: Literal["PRESENT", "ABSENT"] = "PRESENT"
    value: float | str | None = None
    at: str = Field(max_length=40)
    available_at: str | None = Field(default=None, max_length=40)
    patient_id: str | None = Field(default=None, max_length=64)


class UO(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str = Field(max_length=40)
    end: str = Field(max_length=40)
    ml: float = Field(ge=0, le=5000)


class Weight(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kg: float = Field(gt=0, le=400)
    measured_at: str = Field(max_length=40)


class Flag(BaseModel):
    model_config = ConfigDict(extra="forbid")
    flag: Literal["KRT_INITIATED", "IODINATED_CONTRAST_PLANNED", "IODINATED_CONTRAST_PLANNED_IV", "IODINATED_CONTRAST_ADMINISTERED", "GADOLINIUM_CONTRAST_PLANNED",
                  "NEPHROTOXIC_DRUG_EXPOSURE", "ON_METFORMIN"]
    at: str = Field(max_length=40)
    status: Literal["PRESENT", "ABSENT"] = "PRESENT"


class WD(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str | None = Field(default=None, max_length=32)
    label: str = Field(min_length=1, max_length=60)
    entered_at: str = Field(max_length=40)
    action: Literal["SET", "REVISE", "WITHDRAW"] = "SET"
    supersedes: str | None = Field(default=None, max_length=32)


class Demo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    age: int | None = Field(default=None, ge=0, le=120)
    sex: Literal["M", "F"] | None = None
    age_capped: bool = False


class Known(BaseModel):
    """BASE-11 기존 확진 질환(기록) — 의사 잠정 진단(working_diagnoses)과 별개."""
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(default=None, max_length=60)
    concept: str | None = Field(default=None, max_length=64)
    since: str | None = Field(default=None, max_length=40)


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient_id: str = Field(min_length=1, max_length=64)
    as_of: str = Field(max_length=40)
    demographics: Demo = Demo()
    labs: list[Lab] = Field(default_factory=list, max_length=500)
    urine_output: list[UO] = Field(default_factory=list, max_length=500)
    weight: Weight | None = None
    flags: list[Flag] = Field(default_factory=list, max_length=50)
    observations: list[Obs] = Field(default_factory=list, max_length=200)
    working_diagnoses: list[WD] = Field(default_factory=list, max_length=10)
    known_conditions: list[Known] = Field(default_factory=list, max_length=20)
    session: dict | None = None
    previous: "ReviewBody | None" = None


ReviewBody.model_rebuild()


def _enabled():
    if os.environ.get("MEDMAP_RESEARCH_CDSS") != "1":
        raise _api().ApiError(404, "RESEARCH_CDSS_DISABLED", "RESEARCH_CDSS_DISABLED")


@router.get("/v1/integration/cdss/support")
def cdss_support() -> dict:
    _enabled()
    s = _service()
    out = {"version": s.VERSION, "research_only": True, "support": s.SUPPORT, "lab_tests": sorted(s.LAB_CODES), "not_supported_note": s.NOT_SUPPORTED_NOTE}
    if hasattr(s, "observation_catalog"):
        out["observations_by_disease"] = s.observation_catalog()
    return out


@router.post("/v1/integration/cdss/review")
def cdss_review(body: ReviewBody) -> dict:
    _enabled()
    s = _service()
    req = body.model_dump(exclude_none=False)
    try:
        out = s.review(req)
    except s.InputError as e:
        raise _api().ApiError(422, "CDSS_INPUT_INVALID", str(e)[:120])
    except Exception as e:  # noqa: BLE001 — 원인 유형만 기록(입력 내용은 로그에 남기지 않음)
        LOG.warning("cdss_review_failed type=%s", type(e).__name__)
        raise _api().ApiError(500, "CDSS_ENGINE_ERROR", "CDSS_ENGINE_ERROR")
    return jsonable_encoder(out, custom_encoder={set: sorted, tuple: list}, sqlalchemy_safe=False)
