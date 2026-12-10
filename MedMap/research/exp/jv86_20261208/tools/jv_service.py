"""85회차 공통 판단 검증 코어 상주 실행기(제품 서버 연결용). 표준입력 JSON 한 줄 → 표준출력 JSON 한 줄.
요청: {"op": "verify", "case": {...}, "policy": "T2"|"T3"}  또는  {"op": "update", "case": {...}, "new_observations": [...], "review_at": "...", "policy": ...}
       {"op": "health"}
응답: {"ok": true, "out": {...}} / {"ok": false, "error": "<유형>"}
판단 계산은 jv.pipeline.verify_full(연구 공통 코어) 하나만 호출한다 — 이 파일은 입출력 변환만(알고리즘 없음).
환자 정보는 로그에 남기지 않는다(오류 유형만)."""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import pipeline as P  # noqa: E402


def main():
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("invalid request")
            op = req.get("op")
            if op in ("verify", "update") and req.get("policy", "T2") not in ("T2", "T3"):
                raise ValueError("invalid policy")
            if op == "health":
                out = {"version": P.VERSION2, "core": "jv86", "policies": ["T2", "T3"]}
            elif op == "verify":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T2")))
            elif op == "update":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T2"), new_observations=req.get("new_observations") or [],
                                                  review_at=req.get("review_at")))
            else:
                raise ValueError(f"unknown op {op}")
            sys.stdout.write(json.dumps({"ok": True, "out": out}, ensure_ascii=False, default=str) + "\n")
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("JV_REQUEST_FAILED\n")
            sys.stdout.write(json.dumps({"ok": False, "error": "JV_REQUEST_FAILED"}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
