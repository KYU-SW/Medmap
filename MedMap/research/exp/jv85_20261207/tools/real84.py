"""84회차 실제 환자 평가(제한 자료 — safe_run 으로만, 집계만 출력). 선정 조건(결과 보기 전 고정, 2026-12-07):
  MIMIC-IV DEV2 T2D 코호트(run_mimic.build_lab_cohort: 첫 HbA1c 결과 시각 = 검토 기준 시점, 모의 의심 — 실제 의료진 판단 아님),
  해시 정렬 600–749번째 150명 전원(결과로 거르지 않음). 이전 사용: 0–449(83회차 평가), 450–(전문가 시트).
R1 실제 시간순 후향(관측 숨김 없음): 입력에 기준 시점 이후 정보 0건 확인 · 이미 결과가 있는 검사를 새 검사로 제안하는지 · 정책별 확인 항목 수·새 검사 수·실행 시간 ·
   제안한 검사 정보가 이후 실제로 확인됐는지(기술 통계 — 정답 아님).
R2 관측 숨김 통제: 기준 시점의 HbA1c 결과를 숨긴 사례에서 (a) 확인 계획이 HbA1c 를 확인 항목으로 내는가 (b) 실제 값(숨긴 관측)을 응답으로 넣었을 때
   계획이 예측한 '그 응답 구간의 기준 상태'와 실제 재평가 기준 상태가 같은가(응답별 예상 변화의 정확성 — 실제 값 사용).
출력: outputs/real/real84.json(집계) · local_protected/real84_cases.jsonl(사례별, 해시 ID)."""
from __future__ import annotations

import copy
import json
import sys
import time
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tools" / "real"))
from jv import acquire as AQ, bidir as B, pipeline as P  # noqa: E402
from vcore import timepolicy as TP  # noqa: E402
import run_mimic as RM  # noqa: E402

OFF, N = 600, int(sys.argv[1]) if len(sys.argv) > 1 else 150
ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")


def bin_answer(key, value, answers, conds=None):
    """실제 값 → 계획이 쓴 대표 응답 중 '모든 수치 조건의 참·거짓이 같은' 응답(85회차 4-6: 중점 분류 폐기 — 실제 조건식에 적용).
    conds = [(op, x)] (지식 묶음 수치 조건). 없으면 지식 묶음에서 키의 수치 조건을 찾는다. 같은 결과 구간의 대표 응답이 없으면 None(임의 근사 금지)."""
    from vcore import mds
    nums = [a for a in answers if isinstance(a, (int, float))]
    if not nums or value is None:
        return None
    if conds is None:
        conds = num_conds_for_key(key)
    if not conds:
        return None
    sig = mds.num_region_of(value, conds)
    hit = [a for a in nums if mds.num_region_of(a, conds) == sig]
    return hit[0] if hit else None


def num_conds_for_key(key):
    """지식 묶음 사본에서 이 확인 정보 키(LAB:개념)에 걸린 수치 조건 목록."""
    from jv import bidir as Bd
    from jv.pipeline import packs
    out = []
    for dz, pk in packs().items():
        for n, m in (pk.get("findings") or {}).items():
            k, r = Bd.leaf_rule(dz, n, m)
            if k == key and r and r[0] == "NUM":
                out.append((r[1], r[2]))
    return sorted(set((op, tuple(x) if isinstance(x, list) else x) for op, x in out), key=str)


def main():
    t0 = time.time()
    recs, stats = RM.build_lab_cohort("T2D", OFF + N)
    recs = recs[OFF:OFF + N]
    agg = Counter()
    sec = Counter()
    fh = (H / "local_protected" / "real84_cases.jsonl").open("w")
    for r in recs:
        c = r["case"]
        row = {"cid": r["cid"]}
        try:
            tz, tr = c.get("timezone"), c["judgment"]["at"]
            fut_in_input = sum(1 for o in c["observations"] if TP.cmp(o.get("available_at"), tr, tz) not in (None, -1, 0))
            agg["R1_future_in_input"] += fut_in_input
            t1 = time.time()
            o = P.run2(c, alt_mode="SCAN")
            sec["run2"] += time.time() - t1
            resulted = {o2.get("b09_test") for o2 in c["observations"] if o2.get("value") is not None}
            for pol in ("T0", "T3"):
                t2 = time.time()
                pl = AQ.plan(c, o, pol)
                sec[pol] += time.time() - t2
                act = [t for t in pl["tests"] if t.get("test_status") in ACTIVE and t.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW"]
                agg[f"{pol}_items"] += len(pl["questions"]) + len(act)
                agg[f"{pol}_new_tests"] += len(act)
                # 이미 결과가 있는 검사를 새 검사로 제안했는가(검사 키 → 검사 약어 비교)
                keys = [k for t in act for k in (t.get("keys") or [t.get("key") or t.get("id") or ""])]
                redo = [k for k in keys if any(s and (s in str(k) or str(k).endswith(":" + s)) for s in resulted)]
                if pol == "T3":
                    from vcore import mds
                    redo = [k for k in keys if k.startswith("LAB:") and any(set(k[4:].split("|")) & set(mds.concept_of_short(s)) for s in resulted if s)]
                agg[f"{pol}_new_test_for_already_resulted"] += int(bool(redo))
                if pol == "T3":
                    later = {o2.get("b09_test") for o2 in r["future"] if o2.get("value") is not None}
                    from vcore import mds
                    for t in act:
                        lk = [k for k in t.get("keys") or [] if k.startswith("LAB:")]
                        got = any(set(k[4:].split("|")) & set(mds.concept_of_short(s)) for k in lk for s in later if s)
                        agg["T3_active_test_lab"] += int(bool(lk))
                        agg["T3_active_test_lab_later_obtained"] += int(bool(lk) and got)
                    row["T3_status"] = sorted(Counter(t["test_status"] for t in pl["tests"]).items())
                    row["problems"] = [p["type"] for p in pl["problems"]]
            # R2: 기준 시점 HbA1c 숨김
            a1c = [x for x in c["observations"] if x.get("b09_test") == "HBA1C" and x.get("value") is not None]
            if a1c:
                hid = sorted(a1c, key=lambda x: str(x.get("available_at")))[-1]
                c2 = copy.deepcopy(c)
                c2["observations"] = [x for x in c2["observations"] if x.get("oid") != hid.get("oid")]
                o2 = P.run2(c2, alt_mode="SCAN")
                pl2 = AQ.plan(c2, o2, "T3")
                agg["R2_n"] += 1
                item = [t for t in pl2["tests"] if any(k == "LAB:HBA1C" for k in t.get("keys") or [])]
                agg["R2_hidden_info_proposed"] += int(bool(item))
                if item:
                    t = item[0]
                    ba = (t.get("by_answer_by_key") or {}).get("LAB:HBA1C") or {}
                    ans = bin_answer("LAB:HBA1C", hid["value"], [float(a) for a in ba if a.replace(".", "", 1).isdigit()])
                    pred = (ba.get(str(ans)) or ba.get(ans) or {}).get("criteria_after") if ans is not None else None
                    u = P.update2(c2, o2, [dict(hid, origin="REAL_FOLLOWUP")], tr, light=True)
                    actual = u["updated"]["sufficiency"]["criteria_state"]
                    agg["R2_pred_available"] += int(pred is not None)
                    agg["R2_pred_matches_actual"] += int(pred is not None and pred == actual)
                    row["R2"] = {"pred": pred, "actual": actual}
        except Exception as e:  # noqa: BLE001
            agg["errors"] += 1
            row["error"] = type(e).__name__
        fh.write(json.dumps(row, default=str) + "\n")
    fh.close()
    out = {"selection": f"DEV2 T2D 코호트 해시 정렬 {OFF}–{OFF + N - 1} 전원", "cohort": stats, "n": len(recs), "agg": dict(agg),
           "sec_per_case": {k: round(v / max(1, len(recs)), 2) for k, v in sec.items()}, "sec": round(time.time() - t0, 1),
           "note": "모의 의심(실제 의료진 판단 아님) · 실제 의료진 판단 타당성·검사 적절성 정답 없음 · 관측 숨김 통제는 실제 값으로 계획의 응답별 예측 일치만 확인"}
    (H / "outputs" / "real" / "real84.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("done", out["n"], agg.get("errors", 0), out["sec"])


if __name__ == "__main__":
    main()
