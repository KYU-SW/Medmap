"""BASE-07B-2(AKI 상태·pyAKI 재평가) 경로(_paths 이름 금지). BASE-07B 모듈은 import 만(수정 금지 — 실데이터 동결 FROZEN_B07B2 보호)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B07B = EXP / "base07b_public_eval"
for p in (B07B, EXP / "base07a_real_eval"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import b07bpaths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

HOME = Path.home()
RAW_XLSX = HOME / "medmap_b07b_data" / "pyaki_data" / "public_data.xlsx"       # 정답 포함 원본 — 확보 프로그램만
DEMO_ICU = HOME / "medmap_b07b_data" / "mimic_demo_icu" / "icustays.csv.gz"
DATA2 = HOME / "medmap_b07b2_data"                                              # 확보 출력(정답·대응표 포함) — 추론 네임스페이스에서 가림
LABELS = DATA2 / "labels"
INPUTS = DATA2 / "inputs"                                                       # 허용 입력 원본(추론은 샌드박스 사본만)
SANDBOX = HOME / "medmap_b07b2_sandbox"                                         # 추론 실행별 입력 사본·출력
ENV = HOME / "medmap_b07b2_env"                                                 # pyAKI 전용 venv·pyaki 패키지 사본(시험 자료 제외)
OUT = HERE / "outputs"
# 추론 네임스페이스에서 빈 tmpfs 로 덮는 경로(어떤 경로·심볼릭 링크로도 접근 불가)
HIDE = [HOME / "medmap_b07b_data", DATA2, HOME / ".claude", Path("/mnt/c"), EXP / "base07b_public_eval" / "outputs", HERE / "outputs",
        HOME / "medmap_base07a_sealed", HOME / "medmap_base07b2_sealed", Path(tempfile.gettempdir()) / f"claude-{os.getuid()}"]   # 도구 임시 폴더
