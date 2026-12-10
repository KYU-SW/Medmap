"""EXP-DO-01B 사전 고정 SHA 기록(gate 전). 판정 코드·relations.yaml·V1_TABLE SHA 를 FREEZE.json 에 쓴다.
manifest 가 이미 RUN(잠김)이면 거부한다(잠긴 뒤 SHA 를 바꾸지 않음). 실행기는 실행 전에 이 파일과 현재 SHA 를 대조해 다르면 중단한다."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_do01b_reapply as R  # noqa: E402

if __name__ == "__main__":
    if R._manifest_status() == "RUN":
        sys.exit("BLOCKED: manifest 가 RUN — 사전 고정 SHA 는 바꾸지 않는다")
    st = R.freeze_state()
    R.FREEZE.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({"relations_yaml": st["relations_yaml"], "v1_table": st["v1_table"], "n_code_files": len(st["decision_code"])}, ensure_ascii=False))
