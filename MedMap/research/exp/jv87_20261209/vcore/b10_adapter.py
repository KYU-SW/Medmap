"""검증된 근거 장부 → BASE-10B 요청 변환기(v0.2 신규) · 실행 · 결과 정리.

기존 criteria_b09_bridge 의 build_request(고정 합성 시각·질환 언급을 관찰로 전달) 경로는 쓰지 않는다. 쓰는 것은 대응표(maps·pack_of·LAB_EN)와 상주 실행기(_review)뿐.
전달 규칙
- as_of = 의료진 판단 시점(없으면 실행하지 않음 — 시각을 만들지 않음).
- 환자 본인 · 판단 시점에 확인 가능(timepolicy AVAILABLE, 재평가 때만 HYPOTHETICAL) · 제외 아님 · 같은 질환 언급(판단 대상)이 아닌 관측만.
- 같은 대상의 인스턴스 중 판단 시점 기준 최신 1개만(instances.latest). 해소 안 된 상충 인스턴스는 보내지 않고(BASE-10B 에서는 미확인) withheld 에 CONFLICT 로 기록.
- 관찰 코드: 구조화 입력의 b09_code(그대로) 또는 개념 대응(maps). 병력 코드는 과거·확정(의심 아님) 질환 기록만. 현재 증상 코드는 현재 관측만.
- 관찰 at = observed_at(없으면 보내지 않음), available_at 그대로. 가상 응답은 at = available_at = 판단 시점(임시 상태 표시).
- 검사: b09_test(구조화) 또는 검사 그룹 이름 대응. 결과 확인 시각 없는 검사는 보내지 않음(BASE-10B 계약과 같음).
"""
from __future__ import annotations

import re

from . import ENG  # noqa: F401
from . import instances as INS
from . import kbx
from . import timepolicy as TP

HISTORY_PREFIX = "MM:HX_"


def _maps():
    import criteria_b09_bridge as CB
    pk, ob = CB.maps()
    return CB, pk, ob


_PROC85 = {}
_RESP_CACHE = {}


def _review85(req):
    """85회차: 기존 BASE-10B/11 실행기를 이 작업 공간 시작점(vcore/b09_worker85.py)으로 실행 — 지식 묶음 사본·85 출처를 읽음(해석기 코드 동일).
    응답 형식은 criteria_b09_bridge._review 와 같다."""
    import json
    import subprocess
    import sys
    from pathlib import Path
    CB, _pk, _ob = _maps()
    import copy as _copy
    import os as _os
    key = json.dumps(req, ensure_ascii=False, sort_keys=True) if _os.environ.get("MEDMAP_WORKER_CACHE") == "1" else None
    if key is not None and key in _RESP_CACHE:   # 87회차: 같은 요청 = 같은 응답(결정적 실행기 — tests 에서 프로세스 간 동일 확인). 깊은 복사로 반환
        return _copy.deepcopy(_RESP_CACHE[key])
    p = _PROC85.get("p")
    if p is None or p.poll() is not None:
        here = Path(__file__).resolve().parent
        (here.parent / "logs").mkdir(exist_ok=True)   # 85회차: 로그 폴더가 없는 사본에서도 실행기가 시작되게(없으면 기준 평가 전체 실패 — 변이 사본에서 발견)
        p = subprocess.Popen([sys.executable, "-I", str(here / "b09_worker85.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, cwd=str(CB.B10))   # raw worker diagnostics must not contain patient text in logs
        _PROC85["p"] = p
    p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
    p.stdin.flush()
    line = p.stdout.readline()
    if not line:
        raise RuntimeError("JV_CRITERIA_WORKER_EXITED")
    r = json.loads(line)
    if not r.get("ok"):
        raise RuntimeError("JV_CRITERIA_WORKER_FAILED")
    r["out"]["_concept_label"] = r.get("concept_label", {})
    if key is not None:
        if len(_RESP_CACHE) > 5000:
            _RESP_CACHE.clear()
        _RESP_CACHE[key] = _copy.deepcopy(r["out"])
    return r["out"]


def _lab_short(o):
    if o.get("b09_test"):
        return o["b09_test"]
    import labs_b19 as LB
    CB, _pk, _ob = _maps()
    nm = (LB.lab_name(o.get("lab_group") or "") or o.get("name") or "").lower()
    for short, rx in CB.LAB_EN.items():
        if re.search(rx, nm):
            return short
    return None


def _codes_for(o, ob):
    if o.get("b09_code"):
        return [o["b09_code"]]
    if not o.get("cid"):
        return []
    eq = kbx.same(o["cid"])
    return [code for code, cs in ob.items() if eq & cs]


def build_request(judgment, obs, demographics=None, tz=None, include_hypothetical=False):
    """반환 (req 또는 None, 대응 정보). 대응 정보 = code_sources{코드: [oid]}, lab_sources, withheld[{oid, reason}], not_run 사유."""
    info = {"code_sources": {}, "lab_sources": {}, "withheld": [], "conflict_codes": [], "conflict_labs": [], "not_run": None}
    dcid = judgment.get("disease_cid")
    if not dcid:
        info["not_run"] = "판단 질환 연결 실패"
        return None, info
    if not judgment.get("at") or TP.parse(judgment["at"], tz) is None:
        info["not_run"] = "판단 시점 없음 — BASE-10B 는 판단 시점(as_of) 기준 평가라 실행하지 않음(시각을 만들지 않음)"
        return None, info
    CB, _pk, ob = _maps()
    labels = CB.pack_of(dcid)
    if not labels:
        info["not_run"] = "이 질환의 출처 확인 진단 기준 묶음 없음(BASE-10B 10질환 밖)"
        return None, info
    sel = []
    for o in TP.annotate(obs, judgment["at"], tz):
        why = None
        if o.get("excluded"):
            why = f"제외 관측({o['excluded'][:40]})"
        elif o.get("subject") != "PATIENT":
            why = "환자 본인 관측 아님"
        elif o["time_status"] == TP.HYPO and not include_hypothetical:
            why = "가상 응답(재평가 아님)"
        elif not TP.usable(o["time_status"]):
            why = f"판단 시점 이용 불가({o['time_status']})"
        elif o.get("obs_type") == "disease" and kbx.is_same_disease(dcid, o.get("cid")) and not (o.get("temporality") == "PAST" and o.get("dx_status") in (None, "CONFIRMED")):
            why = "판단 대상 질환의 언급(가설) — 환자 관측으로 전달하지 않음"
        elif o.get("obs_type") == "disease" and o.get("dx_status") in ("SUSPECTED", "RULED_OUT", "WITHDRAWN"):
            why = f"질환 언급의 판단 상태 {o.get('dx_status')} — 환자 관측 아님"
        if why:
            info["withheld"].append({"oid": o["oid"], "reason": why})
            continue
        sel.append(o)
    observations, labs = [], []
    jt_iso = TP.parse(judgment["at"], tz).isoformat()
    for (_subj, _tgt), its in INS.by_target(INS.build(sel, tz)).items():
        rep_i, _ch, no_time = INS.latest(its, tz)
        o = rep_i["rep"]
        hyp = o["time_status"] == TP.HYPO
        at = jt_iso if hyp else (TP.parse(o.get("observed_at"), tz).isoformat() if TP.parse(o.get("observed_at"), tz) else None)
        av = jt_iso if hyp else (TP.parse(o.get("available_at"), tz).isoformat() if TP.parse(o.get("available_at"), tz) else None)
        members = [m for x in its for m in x["members"]]
        if o.get("obs_type") in ("lab", "test"):
            # 검사: 판단 시점에 쓸 수 있는 시점별 측정을 모두 전달(같은 검사 반복 측정을 세는 기준 — 예: ADA '같은 검사 다른 시점' — 을 위해). 상충 인스턴스만 보류.
            short = _lab_short(o)
            if not short:
                info["withheld"].extend({"oid": m, "reason": "BASE-10B 검사 코드 대응 없음"} for m in members)
                continue
            for inst in its:
                io = inst["rep"]
                ihyp = io["time_status"] == TP.HYPO
                iat = jt_iso if ihyp else (TP.parse(io.get("observed_at"), tz).isoformat() if TP.parse(io.get("observed_at"), tz) else None)
                iav = jt_iso if ihyp else (TP.parse(io.get("available_at"), tz).isoformat() if TP.parse(io.get("available_at"), tz) else None)
                if inst["status"] == "CONFLICT":
                    info["conflict_labs"].append(short)
                    info["withheld"].extend({"oid": m, "reason": "같은 관측 상충(해소 안 됨) — 값 전달 안 함"} for m in inst["members"])
                    continue
                if io.get("test_status") in ("PENDING", "NOT_DONE"):
                    info["withheld"].extend({"oid": m, "reason": f"검사 {io.get('test_status')} — 값 없음"} for m in inst["members"])
                    info.setdefault("pending_labs", []).append(short)
                    continue
                if iat is None or iav is None or not inst["time_explicit"]:
                    info["withheld"].extend({"oid": m, "reason": "채취 시각 또는 결과 확인 시각 없음(BASE-10B 계약상 사용 불가)"} for m in inst["members"])
                    continue
                lab = {"test": short, "value": io.get("value"), "unit": io.get("unit"), "collected_at": iat, "available_at": iav}
                if io.get("ref"):
                    lab["ref"] = list(io["ref"])
                labs.append(lab)
                info["lab_sources"].setdefault(short, []).extend(inst["members"])
                # v0.2(JV): 반복 횟수 계산용 측정 기록(검체 번호 포함) — 공통 독립 반복 판정(instances.distinct_collections)이 사용
                info.setdefault("lab_measures", []).append({"oid": io.get("oid"), "test": short, "value": io.get("value"), "unit": io.get("unit"),
                                                            "observed_at": iat, "available_at": iav, "specimen_id": io.get("specimen_id"),
                                                            "test_status": io.get("test_status"), "result_state": io.get("result_state")})
            continue
        codes = _codes_for(o, ob)
        if not codes:
            continue
        pol = o.get("polarity")
        for code in codes:
            if not o.get("b09_code") and code.startswith(HISTORY_PREFIX) != (o.get("temporality") == "PAST"):   # 구조화 b09_code 는 입력 계약 그대로
                info["withheld"].append({"oid": o["oid"], "reason": f"{code}: 병력 코드↔현재 관측 시제 불일치"})
                continue
            if rep_i["status"] == "CONFLICT" or no_time:
                info["conflict_codes"].append(code)
                info["withheld"].extend({"oid": m, "reason": f"{code}: 같은 관측 상충 — 전달 안 함(미확인으로 남김)"} for m in members)
                continue
            if pol not in ("PRESENT", "ABSENT"):
                info["withheld"].append({"oid": o["oid"], "reason": f"{code}: 극성 {pol} — 전달 안 함"})
                continue
            if at is None:
                info["withheld"].append({"oid": o["oid"], "reason": f"{code}: 관측 시각 없음 — 전달 안 함"})
                continue
            x = {"code": code, "status": pol, "at": at, "available_at": av or at}
            if o.get("value") is not None:
                x["value"] = o["value"]
            observations.append(x)
            info["code_sources"].setdefault(code, []).extend(members)
    req = {"patient_id": "VCORE", "as_of": jt_iso, "labs": labs, "observations": observations,
           "working_diagnoses": [{"label": lab, "entered_at": jt_iso} for lab in labels]}
    if demographics:
        req["demographics"] = {k: v for k, v in demographics.items() if k in ("age", "sex")}
    info["labels"] = list(labels)
    return req, info


def category(reason):
    """제외 사유 → 범주(제품 출력용). TIME · RESULT_TIME_UNKNOWN · CONFLICT · UNIT · CONCEPT_LINK · NOT_USED_BY_CRITERIA · NOT_PATIENT · HYPOTHESIS · EXCLUDED · PENDING · OTHER."""
    r = str(reason)
    if "AFTER_JUDGMENT" in r:
        return "TIME_AFTER_JUDGMENT"
    if "TIME_ORDER_INVALID" in r:
        return "TIME_ORDER_INVALID"
    if "AVAILABILITY_UNKNOWN" in r or "TZ_INCOMPARABLE" in r or "확인 시각" in r or "관측 시각 없음" in r:
        return "RESULT_TIME_UNKNOWN"
    if "상충" in r or "값 차이" in r:
        return "CONFLICT"
    if "단위" in r:
        return "UNIT"
    if "대응 없음" in r:
        return "CONCEPT_LINK"
    if "환자 본인" in r:
        return "NOT_PATIENT"
    if "가설" in r or "판단 상태" in r:
        return "HYPOTHESIS_NOT_OBSERVATION"
    if "제외 관측" in r:
        return "EXCLUDED_OBSERVATION"
    if "PENDING" in r or "NOT_DONE" in r:
        return "PENDING_OR_NOT_DONE"
    if "시제" in r or "극성" in r:
        return "NOT_USED_BY_CRITERIA"
    return "OTHER"


def run(judgment, obs, demographics=None, tz=None, include_hypothetical=False):
    """변환 → BASE-10B 실행(기존 상주 실행기). 반환 dict: request, info, reviews(필요 필드), finding_literals, input_dropped, error."""
    req, info = build_request(judgment, obs, demographics, tz, include_hypothetical)
    for w in info.get("withheld", []):
        w["category"] = category(w["reason"])
    # 코드 대응이 없어 아예 보내지 않은 관측(기준에서 쓰지 않는 정보)도 사유로 남김
    sent = {m for v in info.get("code_sources", {}).values() for m in v} | {m for v in info.get("lab_sources", {}).values() for m in v} | {w["oid"] for w in info.get("withheld", [])}
    info["not_used_by_criteria"] = [o["oid"] for o in obs if o["oid"] not in sent and o.get("origin") != "HYPOTHETICAL"]
    res = {"called": req is not None, "request": req, "info": info}
    if req is None:
        res["status"] = "NOT_RUN"
        return res
    try:
        out = _review85(req)
    except Exception as e:  # noqa: BLE001
        res["status"], res["error"] = "ERROR", "JV_CRITERIA_EVAL_FAILED"
        return res
    res["status"] = out.get("status")
    if out.get("status") != "OK":
        res["status"], res["error"] = "ERROR", "JV_CRITERIA_INVALID_RESPONSE"
        return res
    res["input_dropped"] = out.get("input_dropped")
    res["finding_literals"] = out.get("finding_literals") or {}
    res["evidence_index"] = out.get("evidence_index")
    res["hypothesis_leaks"] = out.get("hypothesis_leaks")
    res["self_support_violations"] = out.get("self_support_violations")
    res["reviews"] = [{"label": rv.get("label"), "concept": rv.get("concept"), "existence": rv.get("existence"), "support_level": rv.get("support_level"),
                       "criteria_paths": (rv.get("certainty") or {}).get("criteria_paths"), "criteria_met": (rv.get("certainty") or {}).get("criteria_met"),
                       "criteria_unconfirmed": (rv.get("certainty") or {}).get("criteria_unconfirmed"), "contradicting_rules": rv.get("contradicting_rules"),
                       "applicability_exclusions": rv.get("applicability_exclusions"), "pending_information": rv.get("pending_information")}
                      for rv in out.get("reviews", [])]
    return res
