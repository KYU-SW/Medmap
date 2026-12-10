"""실제 환자 자료 → 검증 코어 case 변환 · 후향 평가 공통 함수(v0.3). 제한 자료 — safe_run 으로만 실행, 사례별 결과는 local_protected, 집계만 outputs/real.

시점 정의(자료 정의·기존 전처리 확인)
- MIMIC-IV labevents: charttime = 검체 채취 시각(관측 시각) · storetime = 결과가 시스템에 저장된 시각 → 결과 확인 가능 시각(available_at)으로 사용
  (의료진이 실제로 읽었다고 가정하지 않음). 시간대 정보 없음(naive) — 같은 자료 안 naive 끼리만 비교.
- MIMIC-IV-Ext-PE: charttime = CTPA 판독 문서 시각(검사 시행 무렵) · storetime = 판독 저장 시각(결과 확인 가능).
판단 시점: 명시적 의료진 판단 기록이 없는 자료 → '검토 기준 시점'(T_ref)을 정의하고 가설 종류를 구분해 기록
  INDIRECT_TEST_DECISION(검사 시행 = 의심 관련 간접 기준) · SIMULATED_HYPOTHESIS(모의 가설 — 실제 의료진 판단 아님)
미래 정보: T_ref 이후 확인 가능 관측은 입력에 넣지 않고 future 에 따로 보관 — 비교 알고리즘이 고른 정보의 실제 후속 결과를 찾을 때만 사용.
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timedelta
from pathlib import Path

A = Path(__file__).resolve().parents[2]   # JV v0.2 작업 공간(vcore 사본)
sys.path.insert(0, str(A))
from vcore import core, mds, qvalue  # noqa: E402
from jv import followup as FU  # noqa: E402
import os  # noqa: E402

# JV v0.2: 후속 결과 연결 규칙 선택 — 'v2'(공통 시간·독립 반복 판정, 기본) · 'v03'(v0.3 원 규칙 재현, 수정 전후 비교 전용)
FOLLOWUP_RULE = os.environ.get("JV_FOLLOWUP_RULE", "v2")
LINK_AUDIT = []   # 후보별 연결 판정 기록(집계용 — 환자 정보 없음)

METHODS = ["RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"]


def iso(x):
    if x is None:
        return None
    if isinstance(x, str):
        return x.replace(" ", "T")
    return x.isoformat()


def lab_obs(oid, short, name, value, unit, charttime, storetime, ref=None, specimen=None):  # v0.2: specimen 전달(3-4)
    o = {"oid": oid, "obs_type": "lab", "name": name, "b09_test": short, "value": value, "unit": unit, "observed_at": iso(charttime), "available_at": iso(storetime),
         "subject": "PATIENT", "origin": "REAL_RECORD", "source": {"record_id": oid, "span": None, "text": None}}
    if ref and ref[0] is not None and ref[1] is not None:
        o["ref"] = [float(ref[0]), float(ref[1])]
    if specimen is not None:
        o["specimen_id"] = str(specimen)
    if value is None:
        o["test_status"] = "RESULTED"
        o["result_state"] = "UNKNOWN"
    return o


def code_obs(oid, code, value, observed, available):
    return {"oid": oid, "obs_type": "symptom_finding", "b09_code": code, "name": code, "polarity": "PRESENT", "value": value, "observed_at": iso(observed),
            "available_at": iso(available), "subject": "PATIENT", "origin": "REAL_RECORD", "source": {"record_id": oid, "span": None, "text": None}}


def split_time(obs, t_ref):
    """T_ref 기준 이용 가능(available_at ≤ T_ref) / 미래(>) / 확인 시각 없음."""
    now, fut, unk = [], [], []
    for o in obs:
        av = o.get("available_at")
        if not av:
            unk.append(o)
        elif (TPc := __import__("vcore.timepolicy", fromlist=["cmp"]).cmp(av, t_ref, "UTC")) is not None and TPc <= 0:   # v0.2: 공통 시각 비교(MIMIC naive = 사례 명목 시간대 UTC)
            now.append(o)
        else:
            fut.append(o)
    return now, fut, unk


def stable_rank(key):
    return hashlib.sha256(str(key).encode()).hexdigest()


def _cand_shorts(c):
    """후보 → 실제 후속 관측과 맞출 키(검사 약어 집합 또는 관찰 코드)."""
    pack = mds.pack_by_label(c["pack"]) if c.get("pack") else {}
    F = pack.get("findings") or {}
    concepts = set()
    if c.get("kind") == "GROUP_LAB" or c.get("kind") == "REPEAT":
        for lf in c.get("leaves") or [c.get("leaf")]:
            if F.get(lf, {}).get("concept"):
                concepts.add(F[lf]["concept"])
    shorts = {s for s in mds.lab_short_to_loinc() if mds.concept_of_short(s) & concepts}
    codes = set()
    if c.get("kind") == "GROUP_OBS":
        codes.add(c.get("code"))
    if c.get("kind") == "CODE" and c.get("leaf"):
        codes.add(c["leaf"])
    return shorts, codes


def find_followup(c, future, t_ref, window_h, prior=None, tz=None):
    """후보가 묻는 정보의 '실제 후속 결과'. v0.2: 기본 = 공통 함수(jv.followup.find_followup — 시간대 정규화·결과<채취·이전 검사 요구·검체 번호).
    prior = 기준 시점까지 확인된 관측(반복 검사 판정용). FOLLOWUP_RULE=v03 이면 아래 원 규칙(대조용)."""
    if c is None:
        return None
    shorts, codes = _cand_shorts(c)
    if FOLLOWUP_RULE == "v2":
        hit, audit = FU.find_followup(shorts, codes, "REPEAT" if c.get("kind") == "REPEAT" else "NEW", prior or [], future, t_ref, window_h, tz=tz)
        LINK_AUDIT.append({"kind": c.get("kind"), "linked": hit is not None, "codes": sorted({a["status"] for a in audit})})
        return hit
    lim = datetime.fromisoformat(t_ref) + timedelta(hours=window_h)
    hits = [o for o in future if (o.get("b09_test") in shorts or o.get("b09_code") in codes) and o.get("available_at")
            and datetime.fromisoformat(o["available_at"]) <= lim and (o.get("b09_code") or o.get("value") is not None)]
    if c.get("kind") == "REPEAT":   # 같은 검사 다른 시점: 이미 있는 측정과 다른 채취 시각
        hits = [o for o in hits if o.get("observed_at")]
    hits.sort(key=lambda o: o["available_at"])
    return hits[0] if hits else None


def first_actual(future, sel, t_ref, window_h, case=None):
    """실제로 T_ref 이후 가장 먼저 확인된 후보 정보(추천-실제 일치 계산용)."""
    best, bt = None, None
    for c in sel["ranked"]:
        f = find_followup(c, future, t_ref, window_h, case.get('observations'), case.get('timezone'))
        if f and (bt is None or f["available_at"] < bt):
            best, bt = c["cid_key"], f["available_at"]
    return best


def evaluate_case(case, future, window_h, rnd_seed):
    """한 사례: 장부 → 질문 선택 → 방법별 1개 선택 → 실제 후속 결과 적용 → 지표. 숫자·범주만 반환."""
    led = core.verify(case)
    sel = qvalue.select(case, led)
    base = sel["base"]
    t_ref = case["judgment"]["at"]
    actual_first = first_actual(future, sel, t_ref, window_h, case)
    out = {"base_state": base["criteria_state"], "base_remaining": base["remaining_min"], "n_candidates": len(sel["ranked"]),
           "n_excluded": len(sel["excluded"]), "flags": led["status_flags"], "accuracy": base.get("accuracy"),
           "criteria_run": led["criteria_run"]["status"], "actual_first_key": actual_first, "methods": {}}
    out["future_keys"] = sorted({o.get("b09_code") or o.get("b09_test") for o in future})
    out["cand_followup"] = {c["cid_key"].split(":", 1)[-1]: find_followup(c, future, t_ref, window_h, case.get('observations'), case.get('timezone')) is not None for c in sel["ranked"]}
    out["_sel"], out["_led"] = sel, led   # 2차(NEW_STATS) 평가용 — 저장하지 않음
    for m in METHODS:
        rank = qvalue.baseline_rank(m, sel, seed=int(rnd_seed[:8], 16)) if sel["ranked"] else []
        c = rank[0] if rank else None
        r = {"picked": c["cid_key"] if c else None, "picked_kind": (c or {}).get("kind"), "picked_method": (c or {}).get("method"),
             "decides_all_pred": (c or {}).get("value", {}).get("decides_all"), "decides_any_pred": (c or {}).get("value", {}).get("decides_any"),
             "followup": False, "after_state": None, "decided": False, "after_remaining": None, "hours_to_info": None, "matches_actual_first": bool(c) and c["cid_key"] == actual_first}
        f = find_followup(c, future, t_ref, window_h, case.get('observations'), case.get('timezone'))
        if f is not None:
            U = qvalue.apply_actual(case, led, [f], f["available_at"])
            r.update({"followup": True, "after_state": U["after"]["criteria_state"], "decided": U["after"]["criteria_state"] in ("MET", "NOT_MET") and base["criteria_state"] == "UNDETERMINED",
                      "after_remaining": U["after"]["remaining_min"],
                      "hours_to_info": round((datetime.fromisoformat(f["available_at"]) - datetime.fromisoformat(t_ref)).total_seconds() / 3600, 2)})
        # 질문 예산 3: 상위 3개 중 실제 후속 결과가 있는 것을 시간순으로 모두 반영
        fs = sorted([f for f in (find_followup(x, future, t_ref, window_h, case.get('observations'), case.get('timezone')) for x in rank[:3]) if f is not None], key=lambda o: o["available_at"])
        r["k3_picked"] = [x["cid_key"] for x in rank[:3]]
        r["k3_followups"] = len(fs)
        if fs:
            U3 = qvalue.apply_actual(case, led, fs, fs[-1]["available_at"])
            r["k3_after_state"] = U3["after"]["criteria_state"]
            r["k3_decided"] = U3["after"]["criteria_state"] in ("MET", "NOT_MET") and base["criteria_state"] == "UNDETERMINED"
            r["k3_after_remaining"] = U3["after"]["remaining_min"]
        else:
            r["k3_after_state"], r["k3_decided"], r["k3_after_remaining"] = None, False, None
        r["first_non_safety"] = next((x["cid_key"] for x in rank if x["source"] != "SAFETY"), None)
        out["methods"][m] = r
    return out


def eval_new_stats(case, future, window_h, out, avail):
    """NEW_STATS: NEW 와 같은 논리 가치 순서에서, 부담(burden) 대신 '개발 절반 환자에서 실제로 그 정보가 확보된 비율'(avail)을 먼저 비교.
    응답 확률이 아니라 정보 확보 가능성 통계(관측 수·표본 수 함께 기록). 통계 없는 후보는 0 으로 보지 않고 부담 순서 유지(None)."""
    sel, led = out["_sel"], out["_led"]
    t_ref = case["judgment"]["at"]
    base = sel["base"]

    def key(c):
        vk = qvalue.value_key(c)
        a = avail.get(c["cid_key"].split(":", 1)[-1])
        return vk[:-1] + ((-(a["rate"]) if a and a["n"] >= 20 else 0.5),) + vk[-1:] + (qvalue._yaml_pos(c), c["cid_key"])
    rank = sorted(sel["ranked"], key=key)
    c = rank[0] if rank else None
    r = {"picked": c["cid_key"] if c else None, "picked_kind": (c or {}).get("kind"), "followup": False, "decided": False, "after_remaining": None,
         "decides_any_pred": (c or {}).get("value", {}).get("decides_any"), "decides_all_pred": (c or {}).get("value", {}).get("decides_all"),
         "matches_actual_first": bool(c) and c["cid_key"] == out.get("actual_first_key"), "hours_to_info": None}
    f = find_followup(c, future, t_ref, window_h, case.get('observations'), case.get('timezone'))
    if f is not None:
        U = qvalue.apply_actual(case, led, [f], f["available_at"])
        r.update({"followup": True, "after_state": U["after"]["criteria_state"], "decided": U["after"]["criteria_state"] in ("MET", "NOT_MET") and base["criteria_state"] == "UNDETERMINED",
                  "after_remaining": U["after"]["remaining_min"], "hours_to_info": round((datetime.fromisoformat(f["available_at"]) - datetime.fromisoformat(t_ref)).total_seconds() / 3600, 2)})
    fs = sorted([f for f in (find_followup(x, future, t_ref, window_h, case.get('observations'), case.get('timezone')) for x in rank[:3]) if f is not None], key=lambda o: o["available_at"])
    r["k3_followups"] = len(fs)
    if fs:
        U3 = qvalue.apply_actual(case, led, fs, fs[-1]["available_at"])
        r["k3_decided"] = U3["after"]["criteria_state"] in ("MET", "NOT_MET") and base["criteria_state"] == "UNDETERMINED"
        r["k3_after_remaining"] = U3["after"]["remaining_min"]
    else:
        r["k3_decided"], r["k3_after_remaining"] = False, None
    r["first_non_safety"] = next((x["cid_key"] for x in rank if x["source"] != "SAFETY"), None)
    return r
