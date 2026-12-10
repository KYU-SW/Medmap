"""85회차 BASE-10B/11 실행기 시작점(이 작업 공간 전용). 기존 실행기(b19fp_engine_20261206/b09_worker.py)를 코드 무수정으로 그대로 실행하되,
같은 프로세스 안에서 질환 지식 묶음 위치를 이 작업 공간 사본(knowledge/diseases)으로, 출처 목록에 knowledge/sources_85.yaml 을 더한다.
해석기·판정 논리는 기존 것을 그대로 쓴다(새 해석기를 만들지 않음). 인용 대조(registry_b09.validate)는 그대로 실행 — 새 출처 인용도 원문 텍스트와 대조된다."""
import os
import runpy
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
ENG = EXP / "b19fp_engine_20261206"
sys.path.insert(0, str(EXP / "base11_combo"))
import b11paths  # noqa: E402,F401
import registry_b09 as R  # noqa: E402

R.DISEASE_DIR = HERE / "knowledge" / "diseases"
_orig_sources = R.sources.__wrapped__
_extra = yaml.safe_load((HERE / "knowledge" / "sources_85.yaml").read_text(encoding="utf-8"))["sources"]


def _sources():
    out = dict(_orig_sources())
    for x in _extra:
        if x["id"] in out:
            raise R.RegistryError(f"출처 id 중복 {x['id']}")
        out[x["id"]] = x
    return out


R.sources = R.lru_cache(maxsize=1)(_sources)
_orig_text = R._source_text.__wrapped__


def _source_text(sid):
    s = R.sources().get(sid) or {}
    if s.get("local_text_abs"):
        p = Path(os.path.expanduser(s["local_text_abs"]))
        return R._norm(p.read_text(encoding="utf-8")) if p.is_file() else None
    return _orig_text(sid)


R._source_text = R.lru_cache(maxsize=None)(_source_text)
R.packs.cache_clear()
os.environ["JV85_PACK_DIR"] = str(R.DISEASE_DIR)
sys.argv = [str(ENG / "b09_worker.py")]
runpy.run_path(str(ENG / "b09_worker.py"), run_name="__main__")
