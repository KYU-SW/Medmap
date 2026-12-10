"""합성 자료 전용 실행기(79회차). 시작하자마자 합성 전용 표시(MEDMAP_UNITTEST_NEVER_REALDATA=1, 04B 와 같은 장치)를 켜서
이 프로세스에서 실제 자료 실행기가 동작하지 못하게 한다. 입력 경로는 guard.check_path(…, 'synthetic') — 실제 자료 경로 전부 거부.
사용: python -m temporal_b19.run_synthetic [합성 사례 JSON] — 인자 없으면 04B 정정·철회 반례(corr_cases, 기대값 고정)를 실행."""
from __future__ import annotations

import os
os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
import json  # noqa: E402
import sys  # noqa: E402
from datetime import timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from temporal_b19 import common, guard  # noqa: E402

OUT = guard.EXP / "base19_eval" / "outputs" / "temporal_synth"


def process(events, as_of, pid="S"):
    """실제 실행기와 같은 공통 알고리즘(common.effective) 그대로."""
    return common.effective(events, as_of, pid)


def corr_cases_run() -> dict:
    """04B-TEMPORAL-R2 반례(기대값 고정)를 공통 알고리즘으로 실행해 기대값과 대조."""
    common._load()
    from mdr2.corr_cases import cases
    from mdtemp.scenarios_t import t
    res = {}
    for cid, _desc, evs, m, concept, exp_val, exp_reason in cases():
        r = process(list(evs), t(m), pid="P1")
        got = r["facts"].get(concept)
        ok = got == exp_val and (exp_reason is None or exp_reason in (r["fact_reasons"].get(concept) or "") or
                                 exp_reason in json.dumps(r["uncertain"]) or exp_reason in json.dumps(r["excluded"]))
        res[cid] = {"expected": exp_val, "got": got, "ok": bool(ok), "future_leak": r["future_leak"]}
    return res


def main(argv):
    OUT.mkdir(parents=True, exist_ok=True)
    if len(argv) > 1:
        p = guard.check_path(argv[1], "synthetic")
        data = json.loads(p.read_text())
        out = {c["id"]: process(c["events"], common._load()[0].RT.parse_dt(c["as_of"]), pid=c.get("pid", "S")) for c in data}
    else:
        out = corr_cases_run()
    (OUT / "synthetic_result.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str))
    return out


if __name__ == "__main__":
    main(sys.argv)
