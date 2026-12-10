"""EXP-DO-03A 실데이터 실행기 — **골격만(BLOCKED)**. 실제 데이터 로더·경로·환자 처리 코드는 없다.

이번 작업 범위에는 03A 실데이터 실행에 대한 사용자의 명시 승인이 없다(사양 §9). 따라서
  1) 승인 파일(APPROVAL_PATH)이 없으면 BLOCKED 로 종료(exit 3)
  2) 승인 파일이 있어도 필수 필드·RG gate RUN 기록을 확인하고, 그 뒤에는 NotImplementedError — 승인 후 별도 구현·검토 대상
승인 파일 필수 필드: experiment_id=EXP-DO-03A, approved_by(사용자), approved_at, datasets(목록), purpose, rg_gate_status=RUN,
  forbidden_inputs_acknowledged(퇴원 요약·색인 CTPA 판독문·Ext-PE TEST·MC-MED VAL/TEST 입력 금지 확인)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APPROVAL_PATH = HERE / "approvals" / "EXP-DO-03A_REALDATA_APPROVAL.json"
REQUIRED = ("experiment_id", "approved_by", "approved_at", "datasets", "purpose", "rg_gate_status", "forbidden_inputs_acknowledged")


class RealDataBlocked(PermissionError):
    pass


def check_approval(path: Path = APPROVAL_PATH) -> dict:
    if not Path(path).exists():
        raise RealDataBlocked("BLOCKED: 03A 실데이터 실행 승인 파일 없음 — 합성 구조 검증만 허용")
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    miss = [k for k in REQUIRED if not d.get(k)]
    if miss or d.get("experiment_id") != "EXP-DO-03A" or d.get("rg_gate_status") != "RUN":
        raise RealDataBlocked(f"BLOCKED: 승인 파일 불완전 {miss} / experiment_id·rg_gate_status 확인")
    return d


def main(argv=None) -> int:
    try:
        check_approval()
    except RealDataBlocked as e:
        print(str(e))
        return 3
    raise NotImplementedError("실데이터 실행기는 승인 후 별도 설계·검토(RG gate RUN) 뒤 구현한다 — 현재 골격만")


if __name__ == "__main__":
    sys.exit(main())
