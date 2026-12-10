"""EXP-DO-04-R1 실행기 v2(04B-TEMPORAL 연결). v1(run_04r1.py)은 고정 해시가 있어 수정하지 않고 import 해서 재사용한다.

v1 대비 수정(합성 환경에서 확인):
  1 시각 없는 기록: v1 은 md04 PatientRecord 정책(시각 없으면 가용) → v2 는 TemporalRecord(시각 없음·시간대 없음 = 미확인, 실험 설계 가설만 예외)
  2 전체/부분 그래프 중요 불일치(compare_fix 분류 C·D·E·F): v1 은 계수만 → v2 는 즉시 중단(SevereMismatch)
  3 승인 파일: v1 은 realdata_guard 의 '실험 id 문자열 포함' 검사뿐 → v2 는 JSON 구조(실험 id·approved_by=user·확인 시각·허용 범위 전부·금지 목록 전부)
    + 사전 등록 문서 SHA256 + 고정 파일(BASELINE_FROZEN_FIX.json) SHA256 + v2 실행기 자체 SHA256 일치 검사(realdata_guard 검사도 그대로 먼저 수행)
  4 테스트·import 에서 실데이터 불가: v1 가드 그대로(realdata_guard.refuse_if_test 가 첫 검사)
  5 증분: TEMP 증분(판단 시점이 캐시 키에 없음) 연결, 범위 = (환자, 매핑 변형, 가설 변형)
RG 등록·심사·RUN 기록·승인 파일 생성·current 변경은 하지 않는다. 실데이터 분기는 관문 미충족으로 실행된 적 없다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_04r1 as V1  # noqa: E402

EXP = V1.EXP
PREREG = HERE / "PREREG_04R1.md"
SCOPE_REQUIRED = ("MIMIC-IV(local)", "MIMIC-IV-ED(local)", "Ext-PE DEV", "EXP-DO-01A/03A-R1 COPD cohort", "information before T0/T1")
FORBIDDEN_REQUIRED = ("Ext-PE TEST", "MC-MED VALIDATION", "MC-MED TEST", "existing holdout", "reference-label performance evaluation",
                      "rule/threshold tuning on reference labels", "model training", "new data download", "external transfer", "external LLM input")
INC_MODE = "TEMP-B3"
SEVERE = ("C", "D", "E", "F")


class SevereMismatch(RuntimeError):
    pass


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).is_file() else "MISSING"


def check_approval(path: Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise V1.Refused("승인 파일 없음")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise V1.Refused("승인 파일이 JSON 아님")
    probs = []
    if d.get("experiment") != "EXP-DO-04-R1":
        probs.append("experiment")
    if d.get("approved_by") != "user" or not d.get("user_confirmed_at"):
        probs.append("approved_by/user_confirmed_at")
    miss = [s for s in SCOPE_REQUIRED if s not in (d.get("allowed") or [])]
    if miss:
        probs.append(f"allowed_missing:{miss}")
    nf = [s for s in FORBIDDEN_REQUIRED if s not in (d.get("not_allowed") or [])]
    if nf:
        probs.append(f"not_allowed_missing:{nf}")
    for k, f in (("prereg_sha256", PREREG), ("freeze_sha256", V1.FREEZE), ("runner_sha256", Path(__file__))):
        if d.get(k) != sha(f):
            probs.append(f"{k}_mismatch")
    if probs:
        raise V1.Refused(f"승인 기록 불충분 {probs}")
    return d


def gate_v2(run_id, flag, rg_dir=V1.RG_DIR, approval=V1.APPROVAL, freeze=V1.FREEZE, outs=None):
    V1.gate(run_id, flag, rg_dir, approval, freeze, outs)          # 테스트 거부·플래그·RG RUN·lock·FREEZE·RUN_ID·출력 (v1 그대로)
    return check_approval(approval)


class CtxT(V1.Ctx):
    def __init__(self):
        super().__init__()
        sys.path.insert(0, str(EXP / "exp_do04b_temporal"))
        import _paths  # noqa: F401
        from mdtemp import inc_t, pipeline_t
        self.IT, self.PT = inc_t, pipeline_t


def run_cases(cx, cases, maps=tuple(V1.MAPS), hyps=tuple(V1.HYPS), strict=True):
    out = {"compare": Counter(), "inc": Counter(), "fail": Counter(), "time_uncertain": Counter(), "reuse": Counter(), "stopped": None}
    times = {}
    kb, s = cx.K["K1"]
    for mp in maps:
        for h in hyps:
            for case in cases:
                st = cx.IT.TempState()
                for tp, T in cx.ST.timepoints(case):
                    try:
                        rec0, _av = V1.build_record(cx, case, T, mp, V1.HYPS[h])
                        rec = cx.PT.interpret(SimpleNamespace(patient_id=rec0.patient_id, as_of=T, events=rec0.events), [])
                    except Exception as e:  # noqa: BLE001
                        if type(e).__name__ in ("PatientMixError", "ReferenceLeak"):
                            raise
                        out["fail"][f"INPUT:{type(e).__name__}"] += 1
                        continue
                    out["time_uncertain"].update(rec.uncertain_reasons.values())
                    t = time.perf_counter()
                    full = cx.EF.evaluate(kb, s, rec, "04B-B0")[0]
                    times.setdefault("B3_full", []).append(time.perf_counter() - t)
                    t = time.perf_counter()
                    part = cx.EF.evaluate(kb, s, rec, "04B-B6s")[0]
                    times.setdefault("B4_B6s", []).append(time.perf_counter() - t)
                    t = time.perf_counter()
                    inc = cx.IT.evaluate(kb, s, rec, st, INC_MODE, (mp, h))[0]
                    times.setdefault("B5_temporal_inc", []).append(time.perf_counter() - t)
                    for name, x in (("B4", part), ("B5", inc)):
                        c = cx.CF.classify(cx.CF.compare(full, x))
                        out["compare"][f"{name}:{c}"] += 1
                        if strict and c in SEVERE:
                            out["stopped"] = f"{name}:{c}"
                            raise SevereMismatch(f"{name} 전체/부분 중요 불일치 {c} — 실행 중단")
                    out["inc"][f"{tp}:recomputed={st.log.get('recomputed_rules')}/selected={st.log.get('selected')}"] += 1
                    out["reuse"][f"{tp}:reused_rules"] += st.log.get("reused_rules") or 0
                    out["reuse"][f"{tp}:selected"] += st.log.get("selected") or 0
    out["time"] = {k: {"n": len(v), "median_ms": 1000 * statistics.median(v)} for k, v in times.items()}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", metavar="OUT")
    g.add_argument("--real", metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args(argv)
    if a.real:
        gate_v2(a.real, a.i_have_approval)
        cx = CtxT()
        from r1.cohort import load_cohort
        struct, chk, _f, _e = load_cohort(print)
        if not chk["matches_01a_reported_counts"]:
            raise V1.Refused("코호트 불일치 — 중단")
        d = V1.SEALED / a.real
        d.mkdir(parents=True, mode=0o700)
        res = run_cases(cx, struct)
        fd = os.open(d / "sealed_v2.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(V1.jsonable(res), f, ensure_ascii=False, indent=1, default=str)
        return 0
    sys.path.insert(0, str(EXP / "exp_do04b_fix"))
    import _paths  # noqa: F401
    import _common  # noqa: F401  (실데이터 차단 가드)
    cx = CtxT()
    cases = V1.synthetic_cases(cx)
    res = V1.jsonable(run_cases(cx, cases))
    res["n_cases"], res["mode"] = len(cases), "DRY_RUN_SYNTHETIC_V2"
    p = Path(a.dry_run)
    p.mkdir(parents=True, exist_ok=False)
    (p / "dry_run_v2.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, default=str)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
