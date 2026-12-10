"""JV v0.2 사본: run2(JV2) 추가 · 검체 번호 포함 원본 추출 코호트(tools/real/run_mimic) · 새 변형(TZSHIFT·FAMILYDUP·DUPROWS·ORDERINV) ·
수정된 공통 후속 연결(jv.followup). 새 환자 분할: OFFSET=300(v0.1 개발 0–149·보류 150–299 미사용 환자).
(원 설명) 실제 환자 기록 기반 통제 평가(지시 21절 B·D, GOLD-D) — MIMIC-IV DEV2(T2D·철결핍 코호트, v0.3 사례 구성 재사용). 제한 자료: safe_run 으로만.
각 실제 사례(모의 의심 판단 — 실제 의료진 판단 아님)에서 기준 검사(T2D=HbA1c, 철결핍=페리틴)의 판단 시점 최신 실제 값을 이용해 변형 5종:
  BASE       : 실제 값을 그대로 인용 → 정답 인용 MATCH, CITED_CONFLICT 없음
  WRONGCITE  : 인용 값을 실제의 1.5배(+1)로 → 정답 MISMATCH · CITED_CONFLICT · D2
  PENDING    : 그 검사 기록을 '대기'로 바꾸고 같은 값을 인용 → 정답 MATCH 아님 · D1 · CITED_CONFLICT 없음
  NOTIME     : 판단 시각 제거 → 정답 TIME_UNVERIFIABLE · SUPPORTED 없음
  FUTURECITE : 판단 이후 처음 확인된 같은 검사 값을 인용(기록에는 미래 시각으로 존재) → 정답 MATCH 아님 · CITED_CONFLICT 없음(미래 정보로 당시 판단을 틀렸다고 하지 않음)
정답은 변형 규칙으로만 정해짐(엔진 출력 미사용). 비교: JV 와 B7(v0.3 플래그) — 같은 장부.
추가(정답 없음, 기술 통계): 실제 후속 결과 반영(update) 시 기준 상태 변화 · 이전 판단 보존 여부 · 판단 단계 CONFIRMED 에서 JV 상태 분포와 '뒷받침이면 기준 충족' 내부 일관성.
출력: outputs/real_ctrl.json(집계만). 사례별 = local_protected/real_ctrl_cases.jsonl(해시 ID)."""
from __future__ import annotations

import copy
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tools" / "real"))
from jv import pipeline as P  # noqa: E402
from jv.followup import find_followup_v2  # noqa: E402
import run_mimic as RM  # noqa: E402

ANCHOR = {"T2D": ("HBA1C", "%"), "ID": ("FERRITIN", "ng/mL")}


def latest(obs, short, at):
    xs = [o for o in obs if o.get("b09_test") == short and o.get("value") is not None and o.get("available_at") and o["available_at"] <= at]
    return sorted(xs, key=lambda o: o["available_at"])[-1] if xs else None


def variants(kind, rec):
    c0 = rec["case"]
    at = c0["judgment"]["at"]
    short, _u = ANCHOR[kind]
    a = latest(c0["observations"], short, at)
    if not a:
        return []
    cite = lambda v: [{"text": short.lower(), "value": v, "unit": a.get("unit"), "b09_test": short}]
    out = []
    b = copy.deepcopy(c0)
    b["judgment"]["reasons"] = cite(a["value"])
    out.append(("BASE", b, {"cited0": "MATCH", "exc": ["CITED_CONFLICT"]}))
    w = copy.deepcopy(b)
    w["judgment"]["reasons"] = cite(round(a["value"] * 1.5 + 1, 2))
    out.append(("WRONGCITE", w, {"cited0": "MISMATCH", "inc": ["CITED_CONFLICT"], "reason": "D2"}))
    p = copy.deepcopy(b)
    p["observations"] = [dict(o, value=None, available_at=None, test_status="PENDING") if o.get("oid") == a.get("oid") else o for o in p["observations"]]
    p["observations"] = [o for o in p["observations"] if not (o.get("b09_test") == short and o.get("oid") != a.get("oid"))]   # 같은 검사의 다른 결과 제거(대기 사례 구성)
    out.append(("PENDING", p, {"cited0_not": "MATCH", "exc": ["CITED_CONFLICT"], "reason": "D1"}))
    n = copy.deepcopy(b)
    n["judgment"]["at"] = None
    out.append(("NOTIME", n, {"inc": ["TIME_UNVERIFIABLE"], "exc": ["SUPPORTED"]}))
    # v0.2 새 변형(정답 = BASE 와 같은 결과(불변) 또는 규칙)
    from datetime import datetime, timedelta, timezone
    def tz9(x):
        if not x:
            return x
        d = datetime.fromisoformat(x)
        d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d   # 사례 시간대 계약(case timezone=UTC 명목)으로 해석한 뒤 +09:00 표기
        return d.astimezone(timezone(timedelta(hours=9))).isoformat()
    t = copy.deepcopy(b)
    t["judgment"]["at"] = tz9(t["judgment"]["at"])
    t["observations"] = [dict(o, observed_at=tz9(o.get("observed_at")), available_at=tz9(o.get("available_at"))) for o in t["observations"]]
    out.append(("TZSHIFT", t, {"same_as_base": True}))
    fd = copy.deepcopy(b)
    fd["observations"] = fd["observations"] + [dict(o, oid=str(o.get("oid")) + "F", subject="FAMILY") for o in b["observations"]]
    out.append(("FAMILYDUP", fd, {"same_as_base": True}))
    du = copy.deepcopy(b)
    du["observations"] = du["observations"] + [dict(o, oid=str(o.get("oid")) + "D") for o in b["observations"]]
    out.append(("DUPROWS", du, {"same_as_base": True}))
    oi = copy.deepcopy(b)
    def inv(o):
        d = datetime.fromisoformat(o["observed_at"])
        return dict(o, available_at=(d - timedelta(hours=1)).isoformat())
    oi["observations"] = [inv(o) if o.get("oid") == a.get("oid") else o for o in oi["observations"]]
    oi["observations"] = [o for o in oi["observations"] if not (o.get("b09_test") == short and o.get("oid") != a.get("oid"))]
    out.append(("ORDERINV", oi, {"cited0_not": "MATCH", "exc": ["CITED_CONFLICT"]}))
    fut = [o for o in rec["future"] if o.get("b09_test") == short and o.get("value") is not None and o.get("available_at")]
    if fut:
        f0 = sorted(fut, key=lambda o: o["available_at"])[0]
        fc = copy.deepcopy(c0)
        fc["observations"] = list(fc["observations"]) + [f0]
        fc["judgment"]["reasons"] = cite(f0["value"])
        # 인용 값이 판단 시점 최신 값과 같으면 시점 구분이 안 되므로 제외(정답 모호)
        if f0["value"] != a["value"]:
            out.append(("FUTURECITE", fc, {"cited0_not": "MATCH", "exc": ["CITED_CONFLICT"]}))
    return out


def sig(o):
    return (tuple(sorted(o["states"])), tuple(c["status"] for c in o["cited_fact_checks"]), o["sufficiency"]["criteria_state"])


def check(o, g, base=None):
    if g.get("same_as_base"):
        return (base is not None and sig(o) == sig(base)), (o["cited_fact_checks"][0]["status"] if o["cited_fact_checks"] else None)
    S = set(o["states"])
    c0 = o["cited_fact_checks"][0]["status"] if o["cited_fact_checks"] else None
    ok = True
    if "cited0" in g:
        ok &= c0 == g["cited0"]
    if "cited0_not" in g:
        ok &= c0 != g["cited0_not"]
    ok &= all(s in S for s in g.get("inc", []))
    ok &= not any(s in S for s in g.get("exc", []))
    if "reason" in g and o["variant"] in ("JV", "JV2"):
        ok &= any(r["code"] == g["reason"] for r in o["reasons"])
    return bool(ok), c0


def main(n_each=150):
    t0 = time.time()
    lp = H / "local_protected"
    lp.mkdir(exist_ok=True)
    agg = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    cited_dist = defaultdict(Counter)
    upd = Counter()
    conf = Counter()
    rep = {}
    fh = (lp / f"real_ctrl_cases_off{OFFSET}.jsonl").open("w")
    for kind in ("T2D", "ID"):
        recs, stats = RM.build_lab_cohort(kind, n_each + OFFSET)
        recs = recs[OFFSET:]   # 보류 평가: 앞 OFFSET 명(개발에 쓴 환자) 제외
        rep[f"{kind}_cohort"] = {**stats, "built": len(recs)}
        n_used = 0
        for rec in recs:
            vs = variants(kind, rec)
            if not vs:
                continue
            n_used += 1
            bases = {}
            for vname, case, g in vs:
                for variant in ("JV2", "JV", "B7"):
                    try:
                        o = P.run2(case, light=True) if variant == "JV2" else P.run(case, variant=variant, light=True)
                        if vname == "BASE":
                            bases[variant] = o
                        ok, c0 = check(o, g, bases.get(variant))
                        err = None
                    except Exception as e:  # noqa: BLE001
                        ok, c0, err = False, None, type(e).__name__
                    agg[f"{kind}:{variant}"][vname][0] += int(ok)
                    agg[f"{kind}:{variant}"][vname][1] += 1
                    if variant == "JV2":
                        cited_dist[f"{kind}:{vname}"][str(c0)] += 1
                    fh.write(json.dumps({"cid": rec["cid"], "kind": kind, "variant": variant, "v": vname, "ok": ok, "c0": c0, "err": err}) + "\n")
            # 정답 없는 기술 통계: CONFIRMED 단계 내부 일관성 · 실제 후속 결과 반영
            cc = copy.deepcopy(vs[0][1])
            cc["judgment"]["stage"] = "CONFIRMED"
            o = P.run2(cc, light=True)
            conf[f"{kind}:states={'+'.join(o['states'])}"] += 1
            conf[f"{kind}:supported_but_not_MET"] += int("SUPPORTED" in o["states"] and o["sufficiency"]["criteria_state"] != "MET")
            short = ANCHOR[kind][0]
            prior = [x for x in rec["case"]["observations"]]
            f = find_followup_v2({short}, set(), "REPEAT", prior, rec["future"], rec["case"]["judgment"]["at"], rec["window_h"], tz=rec["case"].get("timezone"))
            if f:
                base = P.run2(vs[0][1], light=True)
                u = P.update2(vs[0][1], base, [f], f["available_at"], light=True)
                upd[f"{kind}:followup_found"] += 1
                upd[f"{kind}:crit {base['sufficiency']['criteria_state']}->{u['updated']['sufficiency']['criteria_state']}"] += 1
                upd[f"{kind}:previous_preserved"] += int(u["previous"]["states"] == base["states"])
            else:
                upd[f"{kind}:no_independent_followup"] += 1
        rep[f"{kind}_cases_with_anchor_variants"] = n_used
    fh.close()
    out = {"report": rep, "pass": {k: {v: {"pass": a[0], "n": a[1]} for v, a in d.items()} for k, d in agg.items()},
           "cited_status_JV": {k: dict(v) for k, v in cited_dist.items()}, "confirmed_stage": dict(conf), "update": dict(upd), "sec": round(time.time() - t0, 1)}
    (H / "outputs").mkdir(exist_ok=True)
    out["offset"] = OFFSET
    (H / "outputs" / f"real_ctrl_v02_off{OFFSET}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


OFFSET = 0
if __name__ == "__main__":
    if len(sys.argv) > 2:
        OFFSET = int(sys.argv[2])
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)
