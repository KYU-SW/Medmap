"""TEMP-B3 기록 계층(mdtemp.record_t, 무수정)에 정정 반례 적용 + F3 단독·F2+F3 복합 결함 주입. 합성 전용."""
import json, sys
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _paths  # noqa: F401
from mdtemp import record_t as RT
from mdtemp.scenarios_t import t
from mdr2 import corr_cases as K

def run(cls):
    out = []
    for cid, desc, evs, m, c, val, why in K.cases():
        try:
            r = cls("P1", t(m), tuple(evs))
            f = r.fact(c)
            reason = "|".join(sorted(set(getattr(r, "uncertain_reasons", {}).values()) | set(getattr(r, "excluded_reasons", {}).values())))
            ok = f.value == val and (why is None or why in reason)
            out.append({"id": cid, "desc": desc, "expect": [val, why], "got": [f.value, f.reason, reason], "ok": ok})
        except Exception as e:  # noqa: BLE001
            out.append({"id": cid, "desc": desc, "expect": [val, why], "got": f"{type(e).__name__}:{e}", "ok": False})
    return out

if __name__ == "__main__":
    cls = RT.TemporalRecord
    if len(sys.argv) > 2:
        import importlib
        mod, name = sys.argv[2].rsplit(".", 1)
        cls = getattr(importlib.import_module(mod), name)
    res = {"normal": run(cls)}
    with mock.patch.object(RT, "correction_known", lambda tt, a: tt != "INVALID" and tt is not None):
        res["F3_only"] = run(cls)
    with mock.patch.object(RT, "correction_known", lambda tt, a: tt != "INVALID" and tt is not None), mock.patch.object(RT, "is_future", lambda tt, a: False):
        res["F2_F3"] = run(cls)
    with mock.patch.object(RT, "is_future", lambda tt, a: False):
        res["F2_only"] = run(cls)
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=False)
    (out / "repro_corr.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    for k, v in res.items():
        print(k, sum(not x["ok"] for x in v), "/", len(v), [x["id"] for x in v if not x["ok"]])
    for x in res["normal"]:
        if not x["ok"]: print("  ", x["id"], x["desc"], x["expect"], x["got"])
