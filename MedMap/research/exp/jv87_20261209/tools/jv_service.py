"""85회차 공통 판단 검증 코어 상주 실행기(제품 서버 연결용). 표준입력 JSON 한 줄 → 표준출력 JSON 한 줄.
요청: {"op": "verify", "case": {...}, "policy": "T2"|"T3"}  또는  {"op": "update", "case": {...}, "new_observations": [...], "review_at": "...", "policy": ...}
       {"op": "health"}
응답: {"ok": true, "out": {...}} / {"ok": false, "error": "<유형>"}
판단 계산은 jv.pipeline.verify_full(연구 공통 코어) 하나만 호출한다 — 이 파일은 입출력 변환만(알고리즘 없음).
환자 정보는 로그에 남기지 않는다(오류 유형만)."""
import json
import os
import sys
import time
from pathlib import Path

# 87회차 요청 경로 설정(결과 동일 — tests/test_sufficient87.py·test_worker_lean87.py·equiv_pipeline87.py 로 대조). 환경변수로 덮어쓸 수 있음.
for _k, _v in (("MEDMAP_EXHAUSTIVE_BACKEND", "off"), ("MEDMAP_SUFFICIENT_BACKEND", "vector"), ("MEDMAP_LOGIC_CACHE", "1"),
               ("MEDMAP_WORKER_LEAN", "1"), ("MEDMAP_WORKER_LEAN2", "1"), ("MEDMAP_WORKER_CACHE", "1")):
    os.environ.setdefault(_k, _v)
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import pipeline as P  # noqa: E402
from speech import service87 as SV  # noqa: E402


def _public_parse(parsed):
    """발화 해석 결과(의사 화면 표시용): 무엇을 알아들었는지·못 알아들은 부분."""
    pr = parsed.get("parse") or {}
    return {"judgments": parsed.get("judgments"), "observations": parsed.get("observations"),
            "unparsed": [u.get("text") for u in pr.get("unparsed") or []], "flags": pr.get("flags"), "normalized": pr.get("normalized")}


def main():
    if os.environ.get("MEDMAP_WARMUP", "1") == "1":   # 첫 요청 지연을 줄이는 예열(합성 문장 — 결과에 영향 없음)
        from speech import warmup87
        warmup87.warm()
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("invalid request")
            op = req.get("op")
            if op in ("verify", "update") and req.get("policy", "T2") not in ("T2", "T3"):
                raise ValueError("invalid policy")
            if op == "health":
                out = {"version": P.VERSION2, "core": "jv87", "policies": ["T2", "T3"], "speech": True}
            elif op == "utterance":   # 87회차: 의사 발화(음성 인식 결과 문자열) → 해석 → 검증
                t0 = time.perf_counter()
                case, parsed = SV.build_case(str(req.get("text") or "")[:2000], req.get("record_observations") or None, req.get("at"))
                t1 = time.perf_counter()
                if not case["judgment"]:
                    out = {"status": "NO_JUDGMENT_IN_UTTERANCE", "parsed": _public_parse(parsed), "timing_ms": {"parse": (t1 - t0) * 1000}}
                else:
                    r = P.verify_full(case, policy=req.get("policy", "T2"))
                    t2 = time.perf_counter()
                    out = {"status": "OK", "case": case, "parsed": _public_parse(parsed), "result": P.public_view(r),
                           "timing_ms": {"parse": (t1 - t0) * 1000, "verify": (t2 - t1) * 1000}}
            elif op == "verify":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T2")))
            elif op == "update":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T2"), new_observations=req.get("new_observations") or [],
                                                  review_at=req.get("review_at")))
            else:
                raise ValueError(f"unknown op {op}")
            sys.stdout.write(json.dumps({"ok": True, "out": out}, ensure_ascii=False, default=str) + "\n")
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(f"JV_REQUEST_FAILED {type(e).__name__}\n")   # 예외 이름만(환자 정보 없음)
            sys.stdout.write(json.dumps({"ok": False, "error": "JV_REQUEST_FAILED", "error_type": type(e).__name__}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
