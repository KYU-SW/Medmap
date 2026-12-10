"""medmap_er_reason_pilot 공통: 경로·가림·정규화.

- 원본: PhysioNet Contributor Review Health Data License 1.5.0 (재배포·공유 금지). 읽기 전용, 복사 없음.
- 환자·내원 단위 산출물과 자유 서술(근거 문장, 근거 설명, 진료기록)은 SEALED(권한 700)에만 둔다.
- 공개(세션) 산출물: 집계만. 정수 1~9 는 '<10', 분자 또는 보수가 1~9 인 비율은 '<10건'.
- 진단 후보 이름은 10회 이상 나온 것만 어휘로 공개한다(그 미만은 건수만).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path("<WINDOWS_HOME>/Downloads/er-reason-1.1.0")
ZIP = Path("<WINDOWS_HOME>/Downloads/er-reason-a-benchmark-dataset-for-llm-based-clinical-reasoning-in-the-emergency-room-1.1.0.zip")
FILES = ("er_reason.csv", "sct_test.csv", "sct_reasoning.csv", "icd10_codes.csv")
SEALED = Path(__import__("os").path.expanduser("~/medmap_er_reason_sealed"))
PILOT = Path(__file__).resolve().parents[1]
OUT = PILOT / "outputs"
EXP = PILOT.parent
KEEP_INT_KEYS = {"seed", "n_boot", "k_folds", "min", "max", "score"}
_WS = re.compile(r"\s+")


def norm(s) -> str:
    """단순 표기 정규화(공백·대소문자·양끝 구두점)만. 의미 유사 판단 없음."""
    if s is None:
        return ""
    return _WS.sub(" ", str(s)).strip().strip(".;:,").casefold()


def small(k, n) -> bool:
    k, n = int(k), int(n)
    return 0 < k < 10 or 0 < n - k < 10


def pc(k, n, nd=1):
    k, n = int(k), int(n)
    if n == 0:
        return None
    return "<10건" if small(k, n) else round(100.0 * k / n, nd)


def mask_small(o, key=None):
    if isinstance(o, dict):
        return {k: mask_small(v, k) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [mask_small(v, key) for v in o]
    if isinstance(o, bool):
        return o
    if isinstance(o, int) and key not in KEEP_INT_KEYS and 0 < abs(o) < 10:
        return "<10"
    return o


def mask_dist(d: dict) -> dict:
    """분포 가림 + 2차 가림: 가려진 칸이 1개뿐이면 합계로 역산되므로 가장 작은 공개 칸도 가린다."""
    m = {str(k): ("<10" if isinstance(v, int) and 0 < v < 10 else v) for k, v in d.items()}
    hid = [k for k, v in m.items() if v == "<10"]
    if len(hid) == 1:
        rest = [k for k, v in m.items() if isinstance(v, int) and v > 0]
        if rest:
            m[min(rest, key=lambda k: m[k])] = "가림(역산 방지)"
    return m


def count_dist(d: dict) -> dict:
    """합계·행 수와 함께 공개되는 '단위당 개수' 분포용. 작은 칸이 하나라도 있으면 분포를 내지 않고 범위·최빈값만 낸다
    (가린 칸이 전체 합계와 연립해 복원되는 것을 막음)."""
    if not any(isinstance(v, int) and 0 < v < 10 for v in d.values()):
        return {str(k): v for k, v in d.items()}
    ks = sorted(d, key=lambda k: float(k))
    return {"범위": f"{ks[0]}~{ks[-1]}", "최빈값": str(max(d, key=lambda k: d[k])), "note": "10 미만 칸이 있어 분포 미공개"}


def dump(obj, path: Path, masked=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(mask_small(obj) if masked else obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    tmp.replace(path)
