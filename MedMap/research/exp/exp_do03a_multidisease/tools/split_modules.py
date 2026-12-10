"""01B relations.yaml(46관계, FREEZE) → 질병별 모듈 파일(COPD·PE)의 관계 id 목록을 '기계적으로' 만든다.

분할 규칙(새 판단 없음): 각 관계의 원본 `disease` 필드(문자열 또는 목록)에 들어 있는 질병 모듈이 그 관계 id 를 참조한다.
  - disease: COPD         → copd 모듈
  - disease: PE           → pe 모듈
  - disease: [COPD, PE]   → 두 모듈 모두 참조(공유 관계 — 내용 복제 없이 id 참조만)
관계 내용(출처·조건·서술)은 모듈 파일에 복사하지 않는다. 엔진은 02B OntologyStore(01B 관계를 마이그레이션한 단언)에서 id 로 찾는다.
--check: 파일을 쓰지 않고 현재 모듈 파일과 비교만(테스트에서 사용).
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from md03a import _paths  # noqa: E402,F401

RELATIONS = _paths.D01B / "knowledge" / "relations.yaml"
DISEASE2MODULE = {"COPD": "copd", "PE": "pe"}


def mechanical_split(path: Path = RELATIONS) -> dict:
    import yaml
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    out = {m: [] for m in DISEASE2MODULE.values()}
    for e in doc["relations"]:
        ds = e["disease"] if isinstance(e["disease"], list) else [e["disease"]]
        for d in ds:
            out[DISEASE2MODULE[d]].append(str(e["id"]))
    return out


if __name__ == "__main__":
    split = mechanical_split()
    for m, ids in split.items():
        print(m, len(ids), ids)
