"""BASE-07B RUN_B07B_02 의 MedMap(C) 시간 단위 위양성(C 전체 병기 ≥1·참조 0) 원인 분해 — 사후 분석(개발 자료, 시스템 무변경).
참조 R1(의사 최초)·R2(조정) 각각. 시간마다 C 가 양성으로 낸 기준(abs·rel·uo·rrt)별로 원인을 고정 순서로 판정하고, 시간 단위 대표 원인 = 첫 원인(+ 기준별 다중 집계).

판정 재료(독립 재계산, MedMap·pyAKI 코드 미사용): 입력 시간 단위 표의 크레아티닌 측정(값 변화 시점)·소변량·체중·RRT.
  cur48(h)  = h 에서 끝나는 48h 창 안 최신 − 최저 ≥0.3 (측정 ≥2)
  curroll(h)= 최신 / h 에서 끝나는 7일 창 안 이전 측정 최저 ≥1.5  (이동 최저 기저치 — pyAKI 방식과 같은 구조)
  curfix(h) = 최신 / 사건 시작 때 기저치 ≥1.5 또는 +0.3   (사건 고정 기저치)
  uocur(h)  = h 에서 끝나는 연속 소변량 기록 6h 이상 각 시간 <0.5 mL/kg/h
원인 순서: RRT_FLAG_PERSISTS(C rrt≥1·당시 rrt_status 0) → INFO_MISSING(해당 기준 재료 부족) → UO_EVALUATION(uocur ≥1 인데 참조 uo 0) →
 UO_HISTORY_PERSISTS(uocur 0) → SCR_BASELINE_CHOICE(curfix ≥1·curroll 0·cur48 0) → SCR_HISTORY_PERSISTS(curfix·curroll·cur48 모두 0) →
 SCR_TIME_WINDOW(cur48 또는 curroll ≥1 인데 참조 0 — 측정·창 해석 차이) → OTHER_IMPLEMENTATION.
체중: 체류 상수(시각 미상) — 체중 원인은 재료상 판정 불가(UNKNOWN) 로 따로 표시."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07b2spaths as P  # noqa: E402

B07B = P.B07B
EPS = 1e-9


def num(x):
    if x in ("", None, "None", "nan"):
        return None
    v = float(x)
    return None if v != v else v


def main():
    import score_b07b as S0
    excl = S0.excluded_keys()
    R1, R2, _, _ = S0.refs(excl)
    rows = {}
    for r in csv.DictReader(open(Path.home() / "medmap_b07b_data" / "pyaki_split" / "inputs" / "pyaki_inputs.csv")):
        if r["case_key"] in excl:
            continue
        rows.setdefault(r["case_key"], []).append({"h": int(r["hour_index"]), "creat": num(r["creat"]), "uo": num(r["urineoutput"]), "w": num(r["weight"]), "rrt": num(r["rrt_status"])})
    C = {}
    for r in csv.DictReader(open(B07B / "outputs" / "RUN_B07B_02" / "predictions.csv")):
        if r["system"] == "C" and r["case_key"] not in excl:
            C[(r["case_key"], int(r["hour_index"]))] = r
    feats = {}
    for k, rs in rows.items():
        rs.sort(key=lambda x: x["h"])
        meas, last = [], None
        for x in rs:
            if x["creat"] is not None and (last is None or abs(x["creat"] - last) > EPS):
                meas.append((x["h"], x["creat"]))
            if x["creat"] is not None:
                last = x["creat"]
        w = next((x["w"] for x in rs if x["w"]), None)
        uo = {x["h"]: x["uo"] for x in rs if x["uo"] is not None}
        onset_base = None
        for x in rs:
            h = x["h"]
            m = [v for t, v in meas if t <= h]
            w48 = [v for t, v in meas if h - 48 < t <= h]
            prev7 = [v for t, v in meas if h - 168 < t <= h][:-1] if m else []
            cur48 = (len(w48) >= 2 and m[-1] - min(w48) >= 0.3 - EPS) if m else None
            curroll = (m[-1] / min(prev7) >= 1.5 - EPS) if (m and prev7) else None
            if onset_base is None and (cur48 or curroll):
                onset_base = min(prev7) if prev7 else (min(w48) if w48 else None)
            curfix = (m[-1] / onset_base >= 1.5 - EPS or m[-1] - onset_base >= 0.3 - EPS) if (m and onset_base) else None
            run, t = 0, h
            while t in uo:
                run += 1
                t -= 1
            if not w or run < 6:
                uocur = None
            else:
                lead = 0
                for t in range(h, h - run, -1):
                    if uo[t] / w < 0.5 - EPS:
                        lead += 1
                    else:
                        break
                uocur = lead >= 6
            feats[(k, h)] = {"cur48": cur48, "curroll": curroll, "curfix": curfix, "uocur": uocur, "rrt_now": x["rrt"] == 1, "weight": w is not None}
    out = {"label": "POST_HOC(BASE-07B RUN_B07B_02 C 위양성) — 시스템 무변경", "references": {}}
    for rn, R in (("R1", R1), ("R2", R2)):
        first, multi, n = Counter(), Counter(), 0
        for key, c in C.items():
            s, ref = num(c["stage"]), R["stage"].get(key)
            if s is None or ref is None or not (s >= 1 and ref == 0):
                continue
            n += 1
            f = feats[key]
            causes = []
            if (num(c["rrt"]) or 0) >= 1:
                causes.append("RRT_FLAG_PERSISTS" if not f["rrt_now"] else "OTHER_IMPLEMENTATION")
            if (num(c["uo"]) or 0) >= 1:
                causes.append("INFO_MISSING" if f["uocur"] is None else ("UO_EVALUATION" if f["uocur"] else "UO_HISTORY_PERSISTS"))
            if (num(c["abs"]) or 0) >= 1 or (num(c["rel"]) or 0) >= 1:
                if None in (f["cur48"], f["curroll"]) and f["curfix"] is None:
                    causes.append("INFO_MISSING")
                elif f["curfix"] and not f["curroll"] and not f["cur48"]:
                    causes.append("SCR_BASELINE_CHOICE")
                elif not f["curfix"] and not f["curroll"] and not f["cur48"]:
                    causes.append("SCR_HISTORY_PERSISTS")
                elif f["cur48"] or f["curroll"]:
                    causes.append("SCR_TIME_WINDOW")
                else:
                    causes.append("OTHER_IMPLEMENTATION")
            if not causes:
                causes = ["OTHER_IMPLEMENTATION"]
            order = ["RRT_FLAG_PERSISTS", "INFO_MISSING", "UO_EVALUATION", "UO_HISTORY_PERSISTS", "SCR_BASELINE_CHOICE", "SCR_HISTORY_PERSISTS", "SCR_TIME_WINDOW", "OTHER_IMPLEMENTATION"]
            first[min(causes, key=order.index)] += 1
            for x in set(causes):
                multi[x] += 1
        out["references"][rn] = {"fp_hours": n, "primary_cause": dict(first), "all_causes_multilabel": dict(multi),
                                 "weight_cause": "UNKNOWN(체중 체류 상수·측정 시각 없음)"}
    (P.OUT / "fp_decomposition_b07b2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out["references"], ensure_ascii=False))


if __name__ == "__main__":
    main()
