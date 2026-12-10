"""85회차 연구 질문 6 — 정확한 구조화 입력 vs 기존 자동 추출 입력(같은 사례·같은 정답·같은 채점, 정책 T2).
입력 변환: cases84 개발 사례의 구조화 관측을 같은 내용의 기록 문장(영어, 관측 1개 = 문장 1개, 같은 시각)으로 바꿔 case['records'] 로 넣는다(기존 추출기 record.from_text 경유).
문장 = 관측 이름 + 값 + 단위(검사) / 이름 + 'present'·'absent'(관찰). 코드 전용 관찰(OBS:CTPA_RESULT 등)은 이름과 값을 그대로 문장으로 — 추출기가 이를 기준 코드로 연결하지 못하면 그것이 측정 대상.
합성 사례(실제 환자 아님) — 추출기 성능 일반화 주장 안 함. 사용: python -I eval85/eval_input_mode85.py → outputs/eval85_input_mode.json · docs/EVAL85_INPUT_MODE_TABLES.md"""
import copy
import json
import sys
import time
import traceback
from pathlib import Path

H = Path(__file__).resolve().parents[1]
for p in (H, H / "tests", H / "tools"):
    sys.path.insert(0, str(p))
from jv import acquire as AQ, pipeline as P  # noqa: E402
import cases84 as G  # noqa: E402
import eval84 as E84  # noqa: E402


def to_text(case):
    c = copy.deepcopy(case)
    recs = []
    for i, o in enumerate(c.pop("observations", []) or []):
        nm = o.get("name") or o.get("b09_test") or o.get("b09_code") or "finding"
        if o.get("obs_type") in ("lab", "test"):
            if o.get("value") is None:
                txt = f"{nm} pending."
            else:
                txt = f"{nm} {o['value']} {o.get('unit') or ''}.".replace(" .", ".")
        else:
            pol = (o.get("polarity") or "PRESENT").upper()
            val = f" {o['value']}" if o.get("value") is not None else ""
            txt = f"{'No ' + nm if pol == 'ABSENT' else nm.capitalize() + val + ' noted'}."
        recs.append({"record_id": f"T{i:02d}", "text": txt, "observed_at": o.get("observed_at"), "available_at": o.get("available_at")})
    c["records"] = recs
    return c


def main():
    rows, agg = [], {"EXACT": [0, 0], "EXTRACTED": [0, 0]}
    t0 = time.time()
    prev = json.loads((H / "outputs" / "eval85_pol_dev.json").read_text())
    exact = {r["name"]: r["policies"]["T2"] for r in prev["rows"]}
    for item in G.full_cases():
        row = {"name": item["name"]}
        try:
            ex = exact.get(item["name"])
            row["EXACT"] = {"all": ex["all"], "checks": ex["checks"]} if ex else None
            c2 = to_text(item["case"])
            o = P.run2(c2)
            pl = AQ.plan(c2, o, "T2")
            R = E84.score_case(o, pl, item["gold"])
            row["EXTRACTED"] = {"all": bool(R) and all(R.values()), "checks": R, "n_obs_used": len(o["_ledger"]["V_validated"]["usable"]),
                                "excluded": len(o["_ledger"]["V_validated"].get("not_usable", [])) if isinstance(o["_ledger"]["V_validated"], dict) else None,
                                "criteria": o["sufficiency"]["criteria_state"], "states": o["states"]}
            for k in ("EXACT", "EXTRACTED"):
                if row.get(k):
                    agg[k][0] += int(row[k]["all"])
                    agg[k][1] += 1
        except Exception:  # noqa: BLE001
            row["error"] = traceback.format_exc().splitlines()[-1][:200]
        rows.append(row)
        print(item["name"][:40], "EXACT", (row.get("EXACT") or {}).get("all"), "EXTRACTED", (row.get("EXTRACTED") or {}).get("all"), flush=True)
    worse = [r["name"] for r in rows if r.get("EXACT") and r.get("EXTRACTED") and r["EXACT"]["all"] and not r["EXTRACTED"]["all"]]
    out = {"note": "합성 사례 · 84회차 정답 · 정책 T2 · 같은 채점", "agg": agg, "exact_pass_extracted_fail": worse, "errors": sum(1 for r in rows if r.get("error")),
           "sec": round(time.time() - t0), "rows": rows}
    (H / "outputs" / "eval85_input_mode.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    md = ["# 85회차 연구 질문 6 — 정확한 구조화 입력 vs 자동 추출 입력(합성 18사례, T2)", "",
          f"모든 평가 항목 동시 만족: 정확 입력 {agg['EXACT'][0]}/{agg['EXACT'][1]} · 추출 입력 {agg['EXTRACTED'][0]}/{agg['EXTRACTED'][1]}",
          f"정확 입력에서 통과했지만 추출 입력에서 실패: {len(worse)}건", ""] + [f"- {w}" for w in worse]
    (H / "docs" / "EVAL85_INPUT_MODE_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
