"""BASE-07B-2 E — pyAKI(github.com/aidh-ms/pyAKI, MIT, 커밋 7b82978 패키지 사본)를 MedMap 신기능 진단 모듈로 연결.

흐름: 원 입력 → MedMap 어댑터 v2 → 엔진(계약 검사·단위 표준화·사건 ID) → 기록 사건(RAW:CREATININE·RAW:URINE_OUTPUT·RAW:BODY_WEIGHT·krt_initiated)
→ 시간 단위 표(크레아티닌 = 그 시각 이하 최신 측정, 소변량 = 그 시각에 끝나는 구간, RRT = 최신 상태 — 과거만 사용) → pyAKI(전용 venv 하위 프로세스, 기본 probe 4종)
→ 시간별 기준 병기 + 근거 사건 ID(abs: 48h 창 SCr, rel: 7일 창 SCr, uo: 24h 창 소변량 구간 + 체중, rrt: 최신 RRT 사건).
pyAKI 는 이동 최저 기저치(abs 2일·rel 7일) — 현재 상태 의미. 자르기 시험으로 미래 자료 의존 0 확인(120 시점)."""
from __future__ import annotations

import json
import subprocess
from datetime import timedelta
from pathlib import Path

import b07b2spaths as P

VENV_PY = P.ENV / "venv_pyaki" / "bin" / "python"
PKG = P.ENV / "pyaki_pkg"
RUNNER = Path(__file__).resolve().parent / "pyaki_worker_b07b2.py"


def frame_from_record(r, hours):
    """엔진 기록 사건 → 시간 단위 표 + 시간별 근거 사건 ID."""
    import medmap_adapter_b07b2 as A2
    ev = [e for e in r["_record"].events if e.status == "PRESENT" or e.concept == "krt_initiated"]
    scr = sorted([(e.observed_at, float(e.value), e.event_id) for e in ev if e.concept == "RAW:CREATININE" and isinstance(e.value, (int, float)) and e.unit in ("mg/dL",)],
                 key=lambda x: x[0])
    uo = {}
    for e in ev:
        if e.concept == "RAW:URINE_OUTPUT" and isinstance(e.value, (int, float)):
            pr = dict(e.provenance or ())
            uo[pr.get("interval_end")] = (float(e.value), e.event_id)
    wt = [(e.observed_at, float(e.value), e.event_id) for e in ev if e.concept == "RAW:BODY_WEIGHT" and isinstance(e.value, (int, float))]
    krt = sorted([(e.observed_at, e.status, e.event_id) for e in ev if e.concept == "krt_initiated"], key=lambda x: x[0])
    rows, evid = [], {}
    for h in hours:
        t = A2.at(h)
        s = [x for x in scr if x[0] <= t]
        k = [x for x in krt if x[0] <= t]
        u = uo.get(t.isoformat())
        rows.append({"h": h, "creat": s[-1][1] if s else None, "urineoutput": u[0] if u else None, "weight": wt[0][1] if wt else None,
                     "rrt_status": (1 if k[-1][1] == "PRESENT" else 0) if k else 0})
        evid[h] = {"abs": [x[2] for x in s if t - x[0] <= timedelta(hours=48)], "rel": [x[2] for x in s if t - x[0] <= timedelta(days=7)],
                   "uo": [uo[(A2.at(hh)).isoformat()][1] for hh in range(h - 23, h + 1) if (A2.at(hh)).isoformat() in uo] + ([wt[0][2]] if wt else []),
                   "rrt": [k[-1][2]] if k else []}
    return rows, evid


def run_pyaki(rows):
    p = subprocess.run([str(VENV_PY), "-I", "-W", "ignore", str(RUNNER), str(PKG)], input=json.dumps(rows), capture_output=True, text=True, timeout=600)
    if p.returncode:
        raise RuntimeError(f"PYAKI_WORKER_FAILED:{p.stderr.strip().splitlines()[-1][:200] if p.stderr.strip() else p.returncode}")
    return {int(k): v for k, v in json.loads(p.stdout).items()}


def run_stay(rows_in):
    """한 체류: 마지막 시각까지 어댑터 v2 사례로 엔진 1회 → 기록 사건 → pyAKI → 시간별 병기·근거."""
    import medmap_adapter_b07b2 as A2
    import runner_b06 as RN
    hours = sorted(r["hour"] for r in rows_in)
    H = hours[-1]
    v, r = RN.run_case(A2.build_case_v2(rows_in, H, "detect"), A2.at(H) + timedelta(minutes=1))
    if v.get("status") != "OK":
        raise RuntimeError(f"ENGINE:{v.get('status')}")
    frame, evid = frame_from_record(r, hours)
    st = run_pyaki(frame)
    return {h: {**st[h], "evidence": evid[h]} for h in hours}
