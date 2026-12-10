"""관측 인스턴스·상충 처리(v0.2 공통) — 사실 검증·근거 장부·진단 기준 변환이 같은 결과를 쓴다.

같은 관측(인스턴스) 판정 키 = (관측 대상 subject, 관측 대상 개념 target, 검체·관측 식별자)
  - target: 검사 = lab_group(없으면 cid) · 그 외 = 동의 묶음 대표 cid
  - 식별자: specimen_id(명시) > observed_at(명시 시각) > 없음(그 기록 단독 인스턴스 — 다른 기록과 같은 관측이라고 단정하지 않음)
  - 같은 시각이라도 specimen_id 가 다르면 다른 인스턴스(다른 검체를 합치지 않음)
값 비교: 검사 = (test_status, result_state, 표준 단위 값) — 단위 변환은 BASE-04(labs_b19.b04_normalize) 가 변환한 경우만, 아니면 (원 단위, 원 값)
해소: record_status 가 CORRECTED 이고 corrects 가 같은 인스턴스의 기록을 가리키면 그 정정 결과 사용 · FINAL 과 PRELIMINARY 가 섞이면 FINAL 사용 — 출처 보존(resolution)
      그 밖의 값 차이 = CONFLICT(해소 안 됨). 다른 시각 인스턴스 사이 값 변화 = 변화(상충 아님).
"""
from __future__ import annotations

from . import kbx, timepolicy as TP
from .record import norm_unit


def target(o):
    if o.get("obs_type") in ("lab", "test"):
        return ("LAB", o.get("lab_group") or o.get("cid") or o.get("name"))
    if o.get("cid"):
        return ("C", min(kbx.same(o["cid"])))
    if o.get("b09_code"):   # 개념 ID 없이 제품·기준 관찰 코드만 있는 구조화 관측
        return ("CODE", o["b09_code"])
    return ("OID", o["oid"])


def _std_lab(o):
    """BASE-04 가 아는 검사·단위면 표준 단위 값, 아니면 None."""
    if o.get("value") is None or not isinstance(o.get("value"), (int, float)) or not o.get("unit"):
        return None
    try:
        from . import ENG  # noqa: F401
        import labs_b19 as LB
        r = LB.b04_normalize(o.get("name") or "", o["value"], o["unit"])
    except Exception:  # noqa: BLE001
        return None
    if r is None or isinstance(r, str) or getattr(r, "value_std", None) is None:
        return None
    return (round(float(r.value_std), 6), r.unit_std)


def value_key(o):
    if o.get("obs_type") in ("lab", "test"):
        std = _std_lab(o)
        if std:
            return ("LAB", o.get("test_status"), o.get("result_state"), std)
        return ("LAB", o.get("test_status"), o.get("result_state"), (o.get("value"), norm_unit(o.get("unit"))))
    return ("POL", o.get("polarity"))


def instance_id(o):
    if o.get("specimen_id"):
        return ("SPEC", str(o["specimen_id"]))
    if o.get("observed_at"):
        d = TP.parse(o["observed_at"])
        return ("T", d.isoformat() if d else str(o["observed_at"]))
    return ("REC", o["oid"])


def build(obs):
    """관측 목록 → 인스턴스 목록. 각 인스턴스: key, members, value, status(OK/CONFLICT/RESOLVED), resolution."""
    groups = {}
    for o in obs:
        k = (o.get("subject", "PATIENT"), target(o), instance_id(o))
        groups.setdefault(k, []).append(o)
    out = []
    for k, ms in groups.items():
        vals = {str(value_key(m)) for m in ms}
        inst = {"key": k, "subject": k[0], "target": k[1], "id": k[2], "members": [m["oid"] for m in ms], "status": "OK", "resolution": None,
                "rep": ms[0], "time_explicit": k[2][0] != "REC"}
        if len(vals) > 1:
            corr = [m for m in ms if m.get("record_status") == "CORRECTED" and m.get("corrects") in {x["oid"] for x in ms}]
            final = [m for m in ms if m.get("record_status") == "FINAL"]
            prelim = [m for m in ms if m.get("record_status") == "PRELIMINARY"]
            if corr:
                inst["status"], inst["rep"] = "RESOLVED", corr[-1]
                inst["resolution"] = {"rule": "CORRECTED_RECORD", "by": corr[-1]["oid"], "corrects": corr[-1].get("corrects")}
            elif final and prelim and len({str(value_key(m)) for m in final}) == 1 and len(final) + len(prelim) == len(ms):
                inst["status"], inst["rep"] = "RESOLVED", final[0]
                inst["resolution"] = {"rule": "FINAL_OVER_PRELIMINARY", "by": final[0]["oid"], "superseded": [m["oid"] for m in prelim]}
            else:
                inst["status"] = "CONFLICT"
                inst["conflict_values"] = sorted(vals)
        out.append(inst)
    return out


def by_target(insts):
    g = {}
    for i in insts:
        g.setdefault((i["subject"], i["target"]), []).append(i)
    return g


def latest(insts, tz=None):
    """같은 대상 인스턴스들 중 판단 시점 기준 최신(명시 시각끼리만 정렬). 반환 (대표 인스턴스, 변화 여부, 시각 미상 불일치 여부)."""
    timed = [i for i in insts if i["time_explicit"]]
    untimed = [i for i in insts if not i["time_explicit"]]
    vals = {str(value_key(i["rep"])) for i in insts if i["status"] != "CONFLICT"}
    no_time_disagree = bool(untimed) and len(vals) > 1
    if timed:
        timed.sort(key=lambda i: TP.sort_key(i["rep"], tz))
        rep = timed[-1]
    else:
        rep = untimed[-1]
    changed = len({str(value_key(i["rep"])) for i in timed if i["status"] != "CONFLICT"}) > 1
    return rep, changed, no_time_disagree
