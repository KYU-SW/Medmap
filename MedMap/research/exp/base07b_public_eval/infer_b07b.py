"""BASE-07B 추론 프로그램(확보·채점과 분리). 정답 폴더 접근을 감사 훅으로 차단한 뒤 입력만 읽어 예측을 저장하고 동결 manifest 를 쓴다.

시스템: A = 독립 KDIGO(kdigo_icu_ref_b07b) · C = 기존 MedMap(K_B06, 가설 없음 — 탐지 시험) · D = 결함 수정 MedMap
       (BASE-07B 수정은 CKD 보고 층·보고 eGFR 분류·원인 분류 — AKI 판정 경로 변경 없음 → D 의 AKI 출력은 C 와 같은 코드 경로. 같음을 별도로 확인해 기록)
       · R = MedMap 검토 시험(모든 사례 같은 연구용 가설) — 판정 불변·자기 지지 0 확인용.
B2(공식 pyAKI 재실행)는 별도 프로세스(pyaki_official_b07b.py).
실행: ~/ai_env/bin/python -I -W ignore infer_b07b.py <RUN_ID>"""
from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07bpaths as P  # noqa: E402
import leak_guard_b07b as LG  # noqa: E402

ALLOWED = ("case_key", "hour_index", "urineoutput", "creat", "weight", "rrt_status")
CODE_DIRS = ("base03_renal_knowledge", "base04_lab_interp", "base05_dx_review", "base06_info_select", "base07a_real_eval", "base02_integration")


def code_files():
    fs = sorted(P.HERE.glob("*.py"))
    for d in CODE_DIRS:
        fs += sorted((P.EXP / d).glob("*.py")) + sorted((P.EXP / d).glob("knowledge/*.yaml")) + sorted((P.EXP / d).glob("avail/*.py"))
    return [f for f in fs if f.is_file()]


def load_inputs():
    man = json.loads((P.SPLIT / "acquire_manifest.json").read_text())
    f = P.INPUTS / "pyaki_inputs.csv"
    if LG.sha256_file(f) != man["outputs"]["inputs/pyaki_inputs.csv"]:
        raise LG.LeakError("INPUT_HASH_MISMATCH")
    rows = {}
    with open(f, newline="") as fh:
        rd = csv.DictReader(fh)
        LG.require_input_columns(rd.fieldnames, ALLOWED)
        num = lambda x: float(x) if x not in ("", None) else None  # noqa: E731
        for r in rd:
            rows.setdefault(r["case_key"], []).append({"hour": int(r["hour_index"]), "creat": num(r["creat"]), "urineoutput": num(r["urineoutput"]),
                                                        "weight": num(r["weight"]), "rrt_status": num(r["rrt_status"])})
    LG.require_opaque_ids(list(rows), [f.name])
    return rows, man


def main(run_id: str):
    LG.block_paths([P.LABELS])                                # 이후 이 프로세스는 정답 폴더 파일을 열 수 없다
    import kdigo_icu_ref_b07b as A
    import medmap_icu_b07b as M
    out = P.OUT / run_id
    out.mkdir(parents=True, exist_ok=False)
    rows, man = load_inputs()
    t0 = time.time()
    preds = []
    n_err = 0
    for k in sorted(rows):
        rs = sorted(rows[k], key=lambda r: r["hour"])
        for a in A.stay_stages(rs):
            preds.append({"case_key": k, "hour_index": a["hour"], "system": "A", **{x: a[x] for x in ("abs", "rel", "uo", "rrt", "stage")}})
        for r in rs:
            h = r["hour"]
            c = M.run_hour(rs, h, "detect")
            rv = M.run_hour(rs, h, "review")
            n_err += ("error" in c) + ("error" in rv)
            for sysname, o in (("C", c), ("D", c), ("R", rv)):
                preds.append({"case_key": k, "hour_index": h, "system": sysname, **{x: o.get(x) for x in ("abs", "rel", "uo", "rrt", "stage")},
                              "label": o.get("label"), "error": o.get("error"), "hyp_leaks": o.get("hyp_leaks"), "safety_items": o.get("safety_items"),
                              "reviews": o.get("reviews")})
        print(f"[{time.time() - t0:.0f}s] {k} {len(rs)}h", flush=True)
    cols = ["case_key", "hour_index", "system", "abs", "rel", "uo", "rrt", "stage", "label", "error", "hyp_leaks", "safety_items", "reviews"]
    pf = out / "predictions.csv"
    with open(pf, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for p in preds:
            w.writerow({c: p.get(c) for c in cols})
    LG.require_no_self_support([p.get("hyp_leaks") or 0 for p in preds if p["system"] == "R"])
    expected = sorted({(k, r["hour"]) for k, rs in rows.items() for r in rs})
    fr = LG.freeze(code_files() + [pf, P.INPUTS / "pyaki_inputs.csv"],
                   {"run_id": run_id, "created_utc": datetime.now(timezone.utc).isoformat(), "systems": ["A", "C", "D", "R"],
                    "expected_keys_sha256": __import__("hashlib").sha256(json.dumps(expected).encode()).hexdigest(), "n_expected": len(expected),
                    "acquire_manifest": man["outputs"], "engine_errors": n_err, "seconds": round(time.time() - t0, 1),
                    "metrics_frozen": "PREREG_B07B.md §6", "kb_key": "K_B06"})
    (out / "FREEZE.json").write_text(json.dumps(fr, ensure_ascii=False, indent=1))
    print("INFER_OK", run_id, len(preds), "errors", n_err)


if __name__ == "__main__":
    main(sys.argv[1])
