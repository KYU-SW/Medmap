"""85회차 공통 판단 검증 코어 상주 실행기(제품 서버 연결용). 표준입력 JSON 한 줄 → 표준출력 JSON 한 줄.
요청: {"op": "verify", "case": {...}, "policy": "T2"|"T3"}  또는  {"op": "update", "case": {...}, "new_observations": [...], "review_at": "...", "policy": ...}
       {"op": "health"}
응답: {"ok": true, "out": {...}} / {"ok": false, "error": "<유형>"}
판단 계산은 jv.pipeline.verify_full(연구 공통 코어) 하나만 호출한다 — 이 파일은 입출력 변환만(알고리즘 없음).
환자 정보는 로그에 남기지 않는다(오류 유형만)."""
import json
import sys
import traceback
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from jv import pipeline as P  # noqa: E402


def main():
    for line in sys.stdin:
        try:
            req = json.loads(line)
            op = req.get("op")
            if op == "health":
                out = {"version": P.VERSION2, "core": "jv85", "policies": ["T2", "T3"]}
            elif op == "verify":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T3")))
            elif op == "update":
                out = P.public_view(P.verify_full(req["case"], policy=req.get("policy", "T3"), new_observations=req.get("new_observations") or [],
                                                  review_at=req.get("review_at")))
            else:
                raise ValueError(f"unknown op {op}")
            sys.stdout.write(json.dumps({"ok": True, "out": out}, ensure_ascii=False, default=str) + "\n")
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(traceback.format_exc()[-2000:])
            sys.stdout.write(json.dumps({"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
