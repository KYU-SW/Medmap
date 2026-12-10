"""85회차 의료진 판단 검증 endpoint(/v1/integration/jv/*). 연구용 개발·시연 환경 전용 — 임상 승인 제품 아님.

- 플래그 MEDMAP_RESEARCH_JV=1 일 때만 동작(꺼져 있으면 404).
- 판단 계산 = 연구 공통 코어(jv.pipeline.verify_full)를 별도 상주 프로세스(MEDMAP_JV_CORE/tools/jv_service.py)로 호출. 이 파일에는 판단 알고리즘이 없다
  (제품이 연구 코드를 복사해 따로 판단하지 않음 — 같은 코어를 부른다). 별도 프로세스인 이유: 서버가 같은 프로세스에서 쓰는 BASE-11 모듈과 이름 충돌 방지.
- 판단 기록은 서버 메모리의 세션별 판(version) 목록에 추가만 한다(이전 판 수정·삭제 없음). 서버 재시작 시 사라짐(시연용).
- 환자 정보를 로그에 남기지 않는다(오류 유형만).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

LOG = logging.getLogger("medmap.integration.jv85")
router = APIRouter()
_LOCK = threading.Lock()
_PROC: dict = {}
_SESSIONS: dict[str, list] = {}
MAX_SESSIONS = 200


def _api():
    from medmap import api
    return api


def _enabled():
    if os.environ.get("MEDMAP_RESEARCH_JV") != "1":
        raise _api().ApiError(404, "RESEARCH_JV_DISABLED", "RESEARCH_JV_DISABLED")


def _core() -> Path:
    repo = Path(__file__).resolve().parents[3] / "research" / "exp" / "jv87_20261209"     # 공개 저장소판: MedMap/research/exp 의 판단 검증 코어
    return Path(os.environ.get("MEDMAP_JV_CORE") or (repo if repo.is_dir() else Path.home() / "medmap-worktrees" / "main-ai" / "exp" / "jv87_20261209")).resolve()


CALL_TIMEOUT_S = float(os.environ.get("MEDMAP_JV_TIMEOUT_S", "30"))
_LOGF: dict = {}


def _call(req: dict) -> dict:
    """상주 코어 실행기에 요청 1건(JSON 한 줄) → 응답. 실행기가 죽어 있으면 다시 띄운다. 한 번에 한 요청(직렬).
    87회차: 응답 대기 시간 제한(MEDMAP_JV_TIMEOUT_S, 기본 30초) — 넘으면 실행기를 종료하고 503(코어가 멈춰 API 전체가 멈추던 문제).
    로그 파일은 한 번만 열어 재사용. 오류 응답의 유형 코드(예외 이름만, 환자 정보 없음)를 그대로 전달."""
    import select
    with _LOCK:
        p = _PROC.get("p")
        if p is None or p.poll() is not None:
            core = _core()
            svc = core / "tools" / "jv_service.py"
            if not svc.is_file():
                raise _api().ApiError(503, "JV_CORE_NOT_FOUND", "JV_CORE_NOT_FOUND")
            if "f" not in _LOGF:
                logd = Path(os.environ.get("MEDMAP_JV_LOG_DIR", str(core / "logs")))
                logd.mkdir(parents=True, exist_ok=True)
                _LOGF["f"] = open(logd / "jv_service.stderr.log", "a")
            py = os.environ.get("MEDMAP_JV_PYTHON") or sys.executable   # 공개 저장소판: 서버와 같은 파이썬(개발 PC 는 ~/ai_env)
            p = subprocess.Popen([py, "-I", str(svc)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=_LOGF["f"],
                                 text=True, cwd=str(core))
            _PROC["p"] = p
        p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        p.stdin.flush()
        ready, _, _ = select.select([p.stdout], [], [], CALL_TIMEOUT_S if req.get("op") != "health" else max(CALL_TIMEOUT_S, 300))
        if not ready:
            LOG.warning("JV_CORE_TIMEOUT")
            p.kill()
            _PROC.pop("p", None)
            raise _api().ApiError(503, "JV_CORE_TIMEOUT", "JV_CORE_TIMEOUT")
        line = p.stdout.readline()
    if not line:
        raise _api().ApiError(500, "JV_CORE_EXITED", "JV_CORE_EXITED")
    r = json.loads(line)
    if not r.get("ok"):
        kind = str(r.get("error_type") or "")
        LOG.warning("JV_CORE_ERROR %s", kind[:40])
        raise _api().ApiError(422 if kind in ("ValueError", "KeyError", "TypeError") else 500, "JV_CORE_ERROR", "JV_CORE_ERROR")
    return r["out"]


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=120)
    value: float | str | None = None
    unit: str | None = Field(default=None, max_length=24)
    b09_test: str | None = Field(default=None, max_length=24)
    b09_code: str | None = Field(default=None, max_length=64)


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    disease_text: str = Field(min_length=1, max_length=80)
    stage: Literal["SUSPECTED", "WORKING", "CONFIRMED", "RULED_OUT", "WITHDRAWN", "UNSPECIFIED"] = "SUSPECTED"
    at: str = Field(max_length=40)
    reasons: list[Reason] = Field(default_factory=list, max_length=20)


class Observation(BaseModel):
    """환자 관측(구조화 입력). 검사: obs_type=lab + b09_test·value·unit·observed_at(채취)·available_at(결과 확인). 관찰: b09_code + polarity."""
    model_config = ConfigDict(extra="forbid")
    obs_type: Literal["lab", "test", "symptom_finding", "disease", "other"]
    name: str | None = Field(default=None, max_length=80)
    b09_test: str | None = Field(default=None, max_length=24)
    b09_code: str | None = Field(default=None, max_length=64)
    cid: str | None = Field(default=None, max_length=24)
    value: float | str | None = None
    unit: str | None = Field(default=None, max_length=24)
    ref: list[float] | None = Field(default=None, min_length=2, max_length=2)
    polarity: Literal["PRESENT", "ABSENT", "UNCERTAIN"] | None = None
    test_state: Literal["NOT_ORDERED", "ORDERED", "AWAITING_PROCEDURE", "PERFORMED", "RESULT_PENDING", "RESULTED", "CORRECTED", "CANCELLED",
                        "NOT_PERFORMED", "UNKNOWN"] | None = None
    observed_at: str | None = Field(default=None, max_length=40)
    available_at: str | None = Field(default=None, max_length=40)
    subject: Literal["PATIENT", "FAMILY", "OTHER"] = "PATIENT"


class VerifyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    judgment: Judgment
    observations: list[Observation] = Field(default_factory=list, max_length=300)
    timezone: str | None = Field(default=None, max_length=40)
    policy: Literal["T2", "T3"] = "T2"
    source: Literal["STRUCTURED_DEMO", "STRUCTURED_MANUAL", "EXTRACTED"] = "STRUCTURED_MANUAL"


class UpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_observations: list[Observation] = Field(min_length=1, max_length=100)
    review_at: str = Field(max_length=40)


def _case(body: VerifyBody, sid: str) -> dict:
    c = {"case_id": sid, "judgment": body.judgment.model_dump(exclude_none=True),
         "observations": [o.model_dump(exclude_none=True) for o in body.observations]}
    if body.timezone:
        c["timezone"] = body.timezone
    return c


@router.get("/v1/integration/jv/health")
def jv_health() -> dict:
    _enabled()
    return dict(_call({"op": "health"}), research_only=True)


@router.post("/v1/integration/jv/verify")
def jv_verify(body: VerifyBody) -> dict:
    _enabled()
    sid = uuid.uuid4().hex[:16]
    case = _case(body, sid)
    out = _call({"op": "verify", "case": case, "policy": body.policy})
    with _LOCK:
        if len(_SESSIONS) >= MAX_SESSIONS:
            _SESSIONS.pop(next(iter(_SESSIONS)))
        _SESSIONS[sid] = [{"version": 1, "at": datetime.now(timezone.utc).isoformat(), "case": case, "policy": body.policy, "source": body.source, "result": out}]
    return {"session_id": sid, "version": 1, "source": body.source, "research_only": True, "result": out, "kb89": _kb89(out), "learned90": _learned90(case, out)}


@router.post("/v1/integration/jv/{sid}/update")
def jv_update(sid: str, body: UpdateBody) -> dict:
    _enabled()
    with _LOCK:
        hist = _SESSIONS.get(sid)
    if not hist:
        raise _api().ApiError(404, "JV_SESSION_NOT_FOUND", "JV_SESSION_NOT_FOUND")
    last = hist[-1]
    new = [o.model_dump(exclude_none=True) for o in body.new_observations]
    out = _call({"op": "update", "case": last["case"], "new_observations": new, "review_at": body.review_at, "policy": last["policy"]})
    case2 = dict(last["case"], observations=list(last["case"]["observations"]) + [dict(o, origin=o.get("origin") or "REAL_FOLLOWUP") for o in new],
                 review_at=body.review_at)
    entry = {"version": last["version"] + 1, "at": datetime.now(timezone.utc).isoformat(), "case": case2, "policy": last["policy"], "source": last["source"],
             "result": out, "added": new}
    with _LOCK:
        hist.append(entry)   # 추가만 — 이전 판 보존
    return {"session_id": sid, "version": entry["version"], "research_only": True, "result": out, "kb89": _kb89(out), "learned90": _learned90(case2, out)}


class UtteranceBody(BaseModel):
    """87회차: 의사 발화(음성 인식 결과 또는 직접 입력 문장) → 해석 → 검증. 의사 확인 단계 없이 바로 검증(사용자 결정 2026-12-09)."""
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=2000)
    policy: Literal["T2", "T3"] = "T2"
    source: Literal["VOICE", "TYPED"] = "TYPED"
    record_observations: list[Observation] = Field(default_factory=list, max_length=300)


def _b19_kb() -> Path:
    """판단 검증 코어(jv87)가 개념 연결에 쓰는 UMLS 파생 지식 DB 위치(라이선스상 공개 저장소에 없음)."""
    return Path(os.environ.get("MEDMAP_B19_KB") or (Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"))


def _public_mode() -> bool:
    """공개 저장소판 판정: UMLS 지식 DB 가 없으면(또는 MEDMAP_JV_MODE=public) 전체 코어 대신 공개 코어(demo/medmap_demo)를 쓴다.
    공개 코어 = 같은 발화 해석기·3값 논리 진단 기준 평가(vcore/mds)·지침 지식 묶음 10질환. 빠지는 것 = UMLS 개념 관계(B19)에 기대는
    대안 질환 탐색·양방향 구별·근거 가치 분류(코드는 MedMap/research/exp/jv87_20261209/jv/ 에 공개, 실행에는 UMLS DB 필요)."""
    return os.environ.get("MEDMAP_JV_MODE") == "public" or (os.environ.get("MEDMAP_JV_MODE") != "full" and not _b19_kb().is_file())


_PUBLIC_PKG = "medmap_public_core"


def _public_core():
    """저장소 최상위 demo/medmap_demo 를 다른 패키지 이름(medmap_public_core)으로 불러온다.
    연구 코드에 같은 이름의 옛 시연 패키지(medmap_final_demo/medmap_demo)가 있어, 이름을 그대로 쓰면 진단 검토 엔진이 엉뚱한 패키지를 import 한다."""
    import importlib
    import importlib.util
    if _PUBLIC_PKG not in sys.modules:
        pkg = Path(os.environ.get("MEDMAP_PUBLIC_DEMO") or (Path(__file__).resolve().parents[4] / "demo" / "medmap_demo"))
        spec = importlib.util.spec_from_file_location(_PUBLIC_PKG, pkg / "__init__.py", submodule_search_locations=[str(pkg)])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[_PUBLIC_PKG] = mod
        spec.loader.exec_module(mod)
    return importlib.import_module(f"{_PUBLIC_PKG}.speech.parse87"), importlib.import_module(f"{_PUBLIC_PKG}.speech.public_demo87")


def _verify_public(text: str, t0: float) -> dict:
    import time as _t
    DP, DD = _public_core()
    at = datetime.now(timezone.utc).isoformat()
    parsed = DP.parse(text, at=at)
    t1 = _t.perf_counter()
    r = DD.run(text, at=at)
    t2 = _t.perf_counter()
    pr = parsed.get("parse") or {}
    out = {"status": "PUBLIC_CORE" if r.get("status") == "OK" else r.get("status"), "research_only": True, "core": "public",
           "parsed": {"judgments": parsed.get("judgments"), "observations": parsed.get("observations"),
                      "unparsed": [u.get("text") for u in pr.get("unparsed") or []], "flags": pr.get("flags")},
           "timing_ms": {"parse": (t1 - t0) * 1000, "verify": (t2 - t1) * 1000, "server_total": (t2 - t0) * 1000}}
    if r.get("status") == "OK":
        out["public_review"] = {"judgment": r.get("judgment"), **(r.get("review") or {})}
    return out


def _learned90(case, result) -> dict:
    """90회차 판단 검증 학습판(MEDMAP_LEARNED90 모델 파일이 있을 때만). 판정 결과는 바꾸지 않는 부가 표시."""
    from . import learned90
    return learned90.attach(case, result)


def _kb89(result: dict) -> dict:
    """89회차: 전체판 결과에도 판정 취약성·진단 기준/기각 동시 충족(상충)을 붙인다. 조건 상태는 전체판이 계산한 leaf_states 그대로,
    지식 묶음은 공개 코어와 같은 파일(같은 질환 YAML). 실패하면 아무것도 붙이지 않는다(판정 결과는 바꾸지 않음)."""
    try:
        run = (result or {}).get("run") or {}
        suf = run.get("sufficiency") or {}
        ls = suf.get("leaf_states") or {}
        dz = next((c.get("disease") for c in result.get("claims") or [] if str(c.get("disease", "")).startswith("MM:")), None)
        if not ls or not dz:
            return {}
        import importlib
        _public_core()
        mds = importlib.import_module(f"{_PUBLIC_PKG}.vcore.mds")
        fr_mod = importlib.import_module(f"{_PUBLIC_PKG}.vcore.fragility")
        pack = mds.packs().get(dz)
        if not pack:
            return {}
        root, leaves = mds.build_tree(pack, "criteria")
        st = {n: ls.get(n, "U") for n in leaves}
        F = pack.get("findings") or {}
        label = {n: (F.get(n) or {}).get("label_ko") or (pack.get("observations") or {}).get(n) or n for n in leaves}
        out = {}
        fr = fr_mod.fragility(root, leaves, st)
        if fr["min_flips"]:
            out["fragility"] = {"min_flips": fr["min_flips"], "n_observed": fr["n_observed"],
                                "flip_sets": [{"facts": [f"{label[n]}({'있음' if st[n] == 'T' else '없음'})" for n in h["flip"]], "to": h["to"]} for h in fr["flip_sets"][:4]]}
        if suf.get("criteria_state") == "MET" and suf.get("refuted"):
            cf_mod = importlib.import_module(f"{_PUBLIC_PKG}.vcore.conflict")
            out["conflict"] = cf_mod.analyze(pack, ls) or conflict_of(mds, pack, ls)
        return out
    except Exception as e:  # noqa: BLE001 — 부가 표시 실패는 판정에 영향 없음(원인 유형만 기록)
        LOG.warning("kb89_attach_failed type=%s", type(e).__name__)
        return {}


def conflict_of(mds, pack: dict, ls: dict) -> dict:
    """충족된 진단 기준 경로와 충족된 기각 경로(지식 작성자 검토 대상 — 지침 문장끼리 겹치는 상태)."""
    def met(which):
        out = []
        for c in pack.get(which) or []:
            q = dict(pack)
            q["criteria"] = [c]
            root, leaves = mds.build_tree(q, "criteria")
            if mds.Logic(root, leaves, {n: ls.get(n, "U") for n in leaves}).resolved()[0] == "T":
                out.append(c.get("label_ko") or c["id"])
        return out
    return {"criteria_met": met("criteria"), "refuting_met": met("refuting"),
            "note": "진단 기준과 지침상 기각 조합이 함께 충족됨 — 지식에 우선순위가 없어 의사가 판단해야 함"}


@router.post("/v1/integration/jv/verify_utterance")
def jv_verify_utterance(body: UtteranceBody) -> dict:
    _enabled()
    import time as _t
    t0 = _t.perf_counter()
    if _public_mode():
        return _verify_public(body.text, t0)
    out = _call({"op": "utterance", "text": body.text, "policy": body.policy, "at": datetime.now(timezone.utc).isoformat(),
                 "record_observations": [o.model_dump(exclude_none=True) for o in body.record_observations]})
    server_ms = (_t.perf_counter() - t0) * 1000
    if out.get("status") != "OK":
        return {"status": out.get("status"), "parsed": out.get("parsed"), "research_only": True, "server_ms": server_ms}
    sid = uuid.uuid4().hex[:16]
    with _LOCK:
        if len(_SESSIONS) >= MAX_SESSIONS:
            _SESSIONS.pop(next(iter(_SESSIONS)))
        _SESSIONS[sid] = [{"version": 1, "at": datetime.now(timezone.utc).isoformat(), "case": out["case"], "policy": body.policy,
                           "source": "UTTERANCE_" + body.source, "result": out["result"]}]
    return {"status": "OK", "session_id": sid, "version": 1, "source": "UTTERANCE_" + body.source, "research_only": True, "parsed": out["parsed"],
            "result": out["result"], "kb89": _kb89(out["result"]), "learned90": _learned90(out.get("case"), out["result"]), "timing_ms": dict(out.get("timing_ms") or {}, server_total=server_ms)}


@router.get("/v1/integration/jv/{sid}/history")
def jv_history(sid: str) -> dict:
    _enabled()
    hist = _SESSIONS.get(sid)
    if not hist:
        raise _api().ApiError(404, "JV_SESSION_NOT_FOUND", "JV_SESSION_NOT_FOUND")
    return {"session_id": sid, "versions": [{"version": h["version"], "at": h["at"], "added": h.get("added"),
                                             "axes": h["result"].get("axes"), "states": h["result"]["run"].get("states")} for h in hist]}
