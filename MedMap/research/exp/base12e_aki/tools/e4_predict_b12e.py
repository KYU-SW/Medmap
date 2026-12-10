"""E4 엔진 실행(시스템 python3) — 정답 파일 열람 차단. 엔진 1회 실행으로 M10A·M10B(BASE-10B 의심)·B11E(공통 결함 수정 의심)·B11F(복합질환, known_conditions 전달) AKI 출력과
엔진의 '7일보다 오래된 최저값 대비 비율'(BASE-12C R1 계산값)을 기록. BASE-10B·11 코드 무수정.
  python3 -I e4_predict_b12e.py --part A|B [--workers 4]"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
LP = HERE / "local_protected"
S = Q10 = Q11 = SB = None


def _guard(event, args):
    p = str(args[0]) if (event == "open" and args) else ""
    if p and ((str(LP) in p and "/ref_" in p) or "split_test2" in p or "t24_TEST" in p):
        raise PermissionError("예측 단계 정답·시험군 파일 열람 금지")


def _init():
    global S, Q10, Q11, SB
    sys.path.insert(0, str(EXP / "base11_combo"))
    import b11paths  # noqa: F401
    import service_b09 as _S
    import service_b11 as _SB
    import suspicion_b10b as _Q10
    import suspicion_b11 as _Q11
    S, SB, Q10, Q11 = _S, _SB, _Q10, _Q11
    sys.addaudithook(_guard)


def older_ratio(r):
    a = (r["assessment"].get("diseases") or {}).get("MM:AKI") or {}
    why = str(((a.get("criteria_applied") or {}).get("aki_scr_ge_1_5x_baseline_7d") or {}).get("why") or "")
    m = re.search(r"OLDER_BASELINE_RATIO=([0-9.]+)", why) or re.search(r"BASELINE_OLDER_THAN_7D:RATIO=([0-9.]+)", why)
    return float(m.group(1)) if m else None


def one(line):
    x = json.loads(line)
    req = x["req"]
    out = {"hadm_id": x["hadm_id"], "subject_id": x["subject_id"]}
    case = S.to_case(json.loads(json.dumps({k: v for k, v in req.items() if k != "known_conditions"})))
    v, r, blocked = S._run(case)
    if blocked:
        return {**out, "blocked": True}
    ex = SB._existence(v, r)
    s10, _ = SB.analyze(v, r, case, req, fix=False, info=False)
    s11, combo = SB.analyze(v, r, case, req, fix=True, info=False)
    c10 = {c["concept"]: c["tier"] for c in Q10.candidates(s10, ex)}
    c11 = {c["concept"]: c["tier"] for c in Q10.candidates(s11, ex)}
    cf = {c["concept"]: c["tier"] for c in combo["candidates"]}
    out.update(m10a=str(ex.get("MM:AKI", "")).startswith("CRITERIA_MET"), m10b=("MM:AKI" in c10), m10b_tier=c10.get("MM:AKI"),
               b11e=("MM:AKI" in c11), b11f=("MM:AKI" in cf), b11f_tier=cf.get("MM:AKI"),
               b11f_existing=[e.get("concept") for e in combo.get("existing", [])] if isinstance(combo.get("existing"), list) else None,
               older_ratio=older_ratio(r))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, choices=["A", "B"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    for d, chk in (("base10b_general", "tools/freeze_b10b.py"), ("base11_combo", "tools/freeze_b11.py")):
        fz = subprocess.run([sys.executable, "-I", str(EXP / d / chk), "--check"], capture_output=True, text=True)
        if fz.returncode != 0:
            raise SystemExit(f"{d} 동결 대조 실패 — 예측 거부")
    src = LP / f"req_{a.part}.jsonl"
    lines = src.read_text(encoding="utf-8").splitlines()[: a.limit]
    dst = LP / f"pred_{a.part}{'_smoke' if a.limit else ''}.jsonl"
    if dst.exists():
        raise SystemExit(f"이미 있음: {dst}")
    with Pool(a.workers, initializer=_init) as p:
        rows = []
        for i, o in enumerate(p.imap(one, lines, chunksize=8)):
            rows.append(o)
            if i % 500 == 0:
                print(a.part, i, len(lines), flush=True)
    dst.write_text("\n".join(json.dumps(o, ensure_ascii=False) for o in rows) + "\n", encoding="utf-8")
    (LP / f"{dst.stem}.meta.json").write_text(json.dumps({"n": len(rows), "input_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                                                          "pred_sha256": hashlib.sha256(dst.read_bytes()).hexdigest()}, indent=1), encoding="utf-8")
    print("done", dst, len(rows))


if __name__ == "__main__":
    main()
