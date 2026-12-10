"""BASE-07B import 경로(_paths 이름 금지). BASE-07A(→06·05·04·03·02) 경로 재사용 + 데이터 위치 상수."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B07A = EXP / "base07a_real_eval"
if str(B07A) not in sys.path:
    sys.path.insert(0, str(B07A))
import b07apaths  # noqa: E402,F401
if str(HERE) in sys.path:
    sys.path.remove(str(HERE))
sys.path.insert(0, str(HERE))

DATA = Path.home() / "medmap_b07b_data"            # 내려받은 공개 자료(신뢰하지 않는 자료 — 코드 실행 금지 폴더)
RAW_PYAKI = DATA / "pyaki_data" / "public_data.xlsx"
SPLIT = DATA / "pyaki_split"                       # 확보 프로그램 출력: inputs/(추론 허용) · labels/(채점 전용)
INPUTS = SPLIT / "inputs"
LABELS = SPLIT / "labels"
DEMO_ICU = DATA / "mimic_demo_icu" / "icustays.csv.gz"
LABGAP_SPLIT = Path.home() / "medmap-patient-lab-gap-pilot" / "uncertainty" / "patient_split.json"
OUT = HERE / "outputs"
FROZEN = HERE / "frozen"
