"""BASE-12C T24 예측(정답 파일 열람 차단). 시스템 python3 로 실행(BASE-10B 와 같은 환경).
  python3 -I predict_t24_b12c.py --split DEV --method FLAT|M10B|M12 [--part A|B] [--workers 4]
M10B 실행 1회로 M10A(확정 판정)도 같이 기록한다(같은 엔진 결과). M12 = M10B + layer_m12_b12c(새 계층, BASE-10B 무수정).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
B10B = EXP / "base10b_general"
LP = HERE / "local_protected"


def _guard(event, args):
    if event == "open" and args and "_ref" in str(args[0]) and "t24_" in str(args[0]):
        raise PermissionError("예측 단계에서 정답 파일 열람 금지")


_S = None
_EV = None
_L = None
_PRIOR = {}
_SPLIT = None


def _init(method, split):
    global _S, _EV, _L, _SPLIT, _PRIOR
    _SPLIT = split
    sys.addaudithook(_guard)
    sys.path.insert(0, str(B10B / "tools"))
    sys.path.insert(0, str(B10B))
    import b09paths  # noqa: F401
    import eval_mimic_demo_b10b as EV
    import service_b09 as S
    _S, _EV = S, EV
    if method == "M12":
        sys.path.insert(0, str(HERE / "tools"))
        import layer_m12_b12c as L
        _L = L
        _PRIOR = json.loads((LP / f"t24_{_SPLIT}_prior.json").read_text(encoding="utf-8"))   # 입력(이전 입원 진단 표지) — 정답 아님


def _one(args):
    method, line = args
    x = json.loads(line)
    req = x["req"]
    out = {"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "part": x["part"], "n_labs": len(req["labs"])}
    if method == "FLAT":
        try:                                   # 동결 FLAT 은 SCr ≤ 0 값에서 eGFR 계산 예외(ZeroDivisionError) — 코드 수정 없이 오류로 기록
            out["aki_alert"] = _EV.flat(req, fixed=True)["MM:AKI"] == "CRITERIA_MET"
        except ArithmeticError as e:
            out.update(aki_alert=False, flat_error=type(e).__name__)
        return out
    case = _S.to_case(json.loads(json.dumps(req)))
    v, r, blocked = _S._run(case)
    if blocked:
        out.update(blocked=True, aki_alert=False, aki_confirm=False)
        return out
    ex = {b["concept"]: b["existence"]["status"] for b in v["reviews"]}
    sv = _S.suspicion_view(v, r, case)
    cands = [c["concept"] for c in sv["candidates"]]
    a = (r["assessment"].get("diseases") or {}).get("MM:AKI") or {}
    out.update(aki_confirm=str(ex.get("MM:AKI", "")).startswith("CRITERIA_MET"), aki_status=str(ex.get("MM:AKI", ""))[:60],
               aki_susp=(sv["by_disease"].get("MM:AKI") or {}).get("state"), aki_alert="MM:AKI" in cands, n_candidates=len(cands),
               aki_crit={k: [str(vv.get("status")), str(vv.get("why"))[:90]] for k, vv in (a.get("criteria_applied") or {}).items()})
    if method == "M12":
        m = _L.evaluate(r, case, prior_esrd_dialysis=bool(_PRIOR.get(x["hadm_id"])), m10b_aki_candidate=out["aki_alert"])
        out["m10b_aki_alert"] = out["aki_alert"]
        out["m12"] = m
        out["aki_alert"] = bool(m["aki_candidate"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["DEV", "TEST"])
    ap.add_argument("--method", required=True, choices=["FLAT", "M10B", "M12"])
    ap.add_argument("--part", default=None)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    fz = subprocess.run([sys.executable, "-I", str(B10B / "tools/freeze_b10b.py"), "--check"], capture_output=True, text=True)
    if fz.returncode != 0:
        raise SystemExit("BASE-10B 동결 대조 실패 — 예측 거부")
    if a.split == "TEST" and not (HERE / "outputs/freeze_m12_b12c.json").exists():
        raise SystemExit("M12 동결 전 시험군 예측 금지")
    src = LP / f"t24_{a.split}_req.jsonl"
    lines = [ln for ln in src.read_text(encoding="utf-8").splitlines() if a.part is None or json.loads(ln)["part"] == a.part]
    tag = f"{a.split}{'_' + a.part if a.part else ''}_{a.method}"
    dst = LP / f"pred_{tag}.jsonl"
    if dst.exists():
        raise SystemExit(f"이미 있음(덮어쓰지 않음): {dst}")
    with Pool(a.workers, initializer=_init, initargs=(a.method, a.split)) as p:
        rows = []
        for i, o in enumerate(p.imap(_one, [(a.method, ln) for ln in lines], chunksize=8)):
            rows.append(o)
            if i % 200 == 0:
                print(tag, i, len(lines), flush=True)
    with open(dst, "w", encoding="utf-8") as f:
        for o in rows:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    meta = {"tag": tag, "n": len(rows), "input_sha256": hashlib.sha256(src.read_bytes()).hexdigest(), "pred_sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
            "freeze_b10b": json.loads(fz.stdout).get("digest")}
    (LP / f"pred_{tag}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", tag, len(rows))


if __name__ == "__main__":
    main()
