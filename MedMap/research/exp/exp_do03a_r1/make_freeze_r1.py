"""EXP-DO-03A-R1 사전 고정 SHA 기록(gate 전). 실행기·의존 코드·계약·지식·프로토콜·승인 파일 SHA 를 FREEZE_R1.json 에 쓴다.
manifest 가 이미 RUN 이면 거부한다(잠긴 뒤 SHA 를 바꾸지 않음). run_r1.py --real 은 실행 전 이 파일과 현재 SHA 를 대조해 다르면 중단한다."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_r1 as R  # noqa: E402
from r1 import _paths as P  # noqa: E402

if __name__ == "__main__":
    st, _locked = R.manifest_status(P.RG_DIR)
    if st == "RUN":
        sys.exit("BLOCKED: manifest 가 RUN — 사전 고정 SHA 는 바꾸지 않는다")
    state = R.freeze_state()
    missing = [k for g in state.values() for k, v in g.items() if v == "MISSING"]
    if missing:
        sys.exit(f"BLOCKED: 고정 대상 파일 없음 {missing}")
    (HERE / "FREEZE_R1.json").write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({g: len(v) for g, v in state.items()}, ensure_ascii=False))
