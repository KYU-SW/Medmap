"""BASE-12F F1 — B11F 구성요소 분해(DEV2 만, 시스템 python3). BASE-10B·11 코드 무수정, BASE-12E 입력 파일 읽기 전용.
엔진(BASE-10B S._run) 1회 → 같은 엔진 결과로 변형별 판단:
  M10B           BASE-10B 의심 후보(Q10)
  KNOWN_NOSTRUCT 기존 질환 입력 + 복합질환 판단 구조 전부 끔(scope·contra·temporal·relation·refute 제거) — '정보만 추가'
  B11F           기존 질환 입력 + 전체 구조
  B11F-<x>       하나씩 제거(scope·contra·temporal·relation·refute)
  B11F-noknown   기존 질환 입력 없이 전체 구조(= 공통 결함 수정 계층 + 복합질환, 기존 질환 0)
  derived_ratio  combo_b11.derived_lab 의 'SCR ≥1.5×(7–365일 이전 최저)' 상태(PRESENT/ABSENT/UNKNOWN) — 단순 규칙 대조군 계산용
또 B11F 행에서 AKI 의 tier·shared·distinguishing·contradicts 기록(설명 범위가 후보를 억제하는지 확인).
  python3 -I f1_ablation_predict.py --part A|B [--workers 4] [--limit N]"""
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
SRC = EXP / "base12e_aki/local_protected"
LP = HERE / "local_protected"
ABL = ("scope", "contra", "temporal", "relation", "refute")
S = SB = Q10 = C = None


def _guard(event, args):
    p = str(args[0]) if (event == "open" and args) else ""
    if p and ("/ref_" in p or "split_test2" in p or "t24_TEST" in p):
        raise PermissionError("예측 단계 정답·시험군 파일 열람 금지")


def _init():
    global S, SB, Q10, C
    sys.path.insert(0, str(EXP / "base11_combo"))
    import b11paths  # noqa: F401
    import combo_b11 as _C
    import service_b09 as _S
    import service_b11 as _SB
    import suspicion_b10b as _Q10
    S, SB, Q10, C = _S, _SB, _Q10, _C
    sys.addaudithook(_guard)


def aki(combo):
    for x in combo["candidates"] + combo.get("not_candidates", []):
        if x["concept"] == "MM:AKI":
            return x
    return None


def one(line):
    x = json.loads(line)
    req = x["req"]
    out = {"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "known": [k["label"] for k in req.get("known_conditions") or []]}
    case = S.to_case(json.loads(json.dumps({k: v for k, v in req.items() if k != "known_conditions"})))
    v, r, blocked = S._run(case)
    if blocked:
        return {**out, "blocked": True}
    ex = SB._existence(v, r)
    s10, _ = SB.analyze(v, r, case, req, fix=False, info=False)
    out["M10B"] = "MM:AKI" in {c["concept"] for c in Q10.candidates(s10, ex)}
    res = {}
    for name, rq, ab in [("B11F", req, ()), ("KNOWN_NOSTRUCT", req, ABL), ("B11F-noknown", {**req, "known_conditions": []}, ())] + \
                        [(f"B11F-{a}", req, (a,)) for a in ABL]:
        _, combo = SB.analyze(v, r, case, rq, fix=True, ablate=ab, info=False)
        a = aki(combo)
        res[name] = bool(a) and a in combo["candidates"]
        if name == "B11F" and a:
            out["b11f_aki"] = {"tier": a["tier"], "why": a["why"][:60], "shared": a["shared"], "distinguishing": a["distinguishing"],
                               "contradicts": [c["literal"] for c in a["contradicts_existing"]], "temporal": a["new_or_worsening"], "relations": [rr.get("existing") for rr in a["relations"]],
                               "susp": a["suspicion_state"]}
    out.update(res)
    k = C.knowledge()
    out["derived_ratio"] = C.derived_lab(case, k, SB.LAB_CODES, case["_T"]).get("DERIVED:SCR_GE_1_5X_PRIOR_BASELINE")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", required=True, choices=["A", "B"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    for d, chk in (("base10b_general", "tools/freeze_b10b.py"), ("base11_combo", "tools/freeze_b11.py")):
        if subprocess.run([sys.executable, "-I", str(EXP / d / chk), "--check"], capture_output=True).returncode != 0:
            raise SystemExit(f"{d} 동결 대조 실패")
    src = SRC / f"req_{a.part}.jsonl"
    lines = src.read_text(encoding="utf-8").splitlines()[: a.limit]
    dst = LP / f"f1_{a.part}{'_smoke' if a.limit else ''}.jsonl"
    if dst.exists():
        raise SystemExit(f"이미 있음 {dst}")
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
