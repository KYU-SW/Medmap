"""BASE-12D 연구용 실행 — 한 환자(DDXPlus 증거 토큰 + 나이·성별 + 기록된 기존 질환)에 대해 방법별 후보를 만든다. 이전 단계 파일 무수정.

방법(사전 등록 docs/PREREG_B12D.md §2):
  D  BASE-10B 원본 의심 검토(BASE-10A 대응표 12개)                     — BASE-11 그대로
  E  BASE-11 공통 결함 수정판(같은 12개)                                 — BASE-11 그대로
  F  BASE-11 복합질환(combo_b11, 같은 12개)                              — BASE-11 그대로
  R0 E + 대응표 v1(evidence_map_b12d: 기존 관찰 코드로 가는 증거만 추가, 새 규칙 없음)  — '증거 연결' 효과
  R1 R0 + 증상 기반 의심 규칙(suspicion_b12d, 새 어휘 포함)                            — '규칙' 효과
  F1 R1 위 복합질환 검토(combo_b11 코드 그대로)
확정 판정(진단 기준 충족, tier 1)은 모든 방법에서 기존 규칙 엔진 그대로."""
from __future__ import annotations

import b12dpaths  # noqa: F401
import service_b11 as S11
import suspicion_b10b as Q10
import suspicion_b11 as Q11
import suspicion_b12d as B

AS_OF, OBS_AT = "2150-03-10T10:00:00+00:00", "2150-03-10T09:00:00+00:00"


def _request(age, sex, codes, known):
    req = {"patient_id": "DDX", "as_of": AS_OF, "demographics": {"age": int(age), "sex": sex},
           "observations": [{"code": c, "at": OBS_AT} for c in sorted(codes)], "labs": [], "working_diagnoses": [],
           "known_conditions": [{"concept": c} for c in (known or [])]}
    return S11.eval_request(req)


def _engine(req):
    case = S11.S.to_case(req)
    v, r, blocked = S11.S._run(case)
    return case, v, r, blocked


def _cands(lst):
    return [[z["concept"], z["tier"]] for z in lst]


def run_b11(age, sex, mm_codes, known=()):
    """D·E·F(BASE-11 방법 그대로 — 입력 관찰 코드만 다름)."""
    req = _request(age, sex, mm_codes, known)
    case, v, r, blocked = _engine(req)
    if blocked:
        return {"blocked": True}
    ex = S11._existence(v, r)
    sd, _ = S11.analyze(v, r, case, req, fix=False, info=False)
    se, cf = S11.analyze(v, r, case, req, fix=True, info=False)
    return {"D": _cands(Q10.candidates(sd, ex)), "E": _cands(Q11.candidates(se, ex)), "F": _cands(cf["candidates"]),
            "F_existing": [e["concept"] for e in cf["existing"]]}


def run_b12d(age, sex, mm_codes, b12d_atoms, known=(), *, detail=False):
    """R0·R1·F1. 엔진 실행 1회(입력 관찰 = 기존 코드) — R0 은 합본 없이, R1·F1 은 active 문맥(합본 지식 + 새 어휘)."""
    req = _request(age, sex, mm_codes, known)
    case, v, r, blocked = _engine(req)
    if blocked:
        return {"blocked": True}
    ex = S11._existence(v, r)
    s0, _ = S11.analyze(v, r, case, req, fix=True, info=False)
    r["_b12d_atoms"] = frozenset(b12d_atoms)
    with B.active():
        s1, c1 = S11.analyze(v, r, case, req, fix=True, info=False)
    out = {"R0": _cands(Q11.candidates(s0, ex)), "R1": _cands(Q11.candidates(s1, ex)), "F1": _cands(c1["candidates"]),
           "F1_existing": [e["concept"] for e in c1["existing"]],
           "R1_state": {dz: s["state"] for dz, s in s1.items()}, "R1_fired_b12d": sorted(
               f"{dz}:{x['id']}" for dz, s in s1.items() for x in s["rules"] if x["id"].startswith("B12D-") and x["status"] == "SATISFIED")}
    if detail:
        out["_susp"], out["_combo"] = s1, c1
    return out
