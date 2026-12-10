"""85회차 BASE-10B/11 실행기 시작점(이 작업 공간 전용). 기존 실행기(b19fp_engine_20261206/b09_worker.py)를 코드 무수정으로 그대로 실행하되,
같은 프로세스 안에서 질환 지식 묶음 위치를 이 작업 공간 사본(knowledge/diseases)으로, 출처 목록에 knowledge/sources_85.yaml 을 더한다.
해석기·판정 논리는 기존 것을 그대로 쓴다(새 해석기를 만들지 않음). 인용 대조(registry_b09.validate)는 그대로 실행 — 새 출처 인용도 원문 텍스트와 대조된다."""
import os
import runpy
import sys
from pathlib import Path

import yaml

# 87회차: 실행기는 요청마다 같은 지식 YAML(수백 개)을 다시 파싱했다(요청당 처리 시간의 ~90%). 내용이 같으면 파싱 결과를 재사용한다
# (키 = 원문 내용 전체 — 파일이 바뀌면 내용이 달라져 다시 파싱). 호출자가 결과를 수정할 수 있으므로 깊은 복사본을 돌려준다.
import copy as _copy
_YAML_CACHE = {}
_orig_safe_load = yaml.safe_load
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _cached_safe_load(stream):
    if hasattr(stream, "read"):
        stream = stream.read()
    if isinstance(stream, bytes):
        stream = stream.decode("utf-8")
    hit = _YAML_CACHE.get(stream)
    if hit is None:
        hit = yaml.load(stream, Loader=_Loader)
        _YAML_CACHE[stream] = hit
    return _copy.deepcopy(hit)


if os.environ.get("MEDMAP_YAML_CACHE", "1") == "1":
    yaml.safe_load = _cached_safe_load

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

# 87회차 LEAN: JV 가 읽지 않는 출력(추가 정보 선택 info_needs·next_information, 의심 검토 info)을 계산하지 않는다.
# JV 가 읽는 필드(b10_adapter.run: input_dropped·finding_literals·evidence_index·hypothesis_leaks·self_support_violations·reviews 의 기준 필드)는
# 그대로여야 한다 — tests/test_worker_lean87.py 가 FULL 과 대조한다. 기본은 FULL(환경변수로만 켬).
if os.environ.get("MEDMAP_WORKER_LEAN") == "1":
    import service_b11 as _S11
    import service_b09 as _S9
    import info_select_b06 as _IS6
    _S9._info_selection = lambda v, r, case: {}
    _IS6.select = lambda *a, **k: {}
    _orig_b11_run = _S11.run

    def _b11_run_lean(req, *, fix=True, ablate=(), info=True):
        return _orig_b11_run(req, fix=fix, ablate=ablate, info=False)
    _S11.run = _b11_run_lean
    if os.environ.get("MEDMAP_WORKER_LEAN2") == "1":   # 의심·복합 검토(BASE-11 추가 실행) 자체를 건너뜀 — JV 미사용 출력
        _orig_sv = _S9.suspicion_view

        def _b11_review_lean(req):
            _S9.suspicion_view = lambda v, r, case: {"by_disease": {}, "candidates": [], "policy": "LEAN(미계산 — JV 미사용)"}
            try:
                out = _S9.review({k: v for k, v in req.items() if k != "known_conditions"})
            finally:
                _S9.suspicion_view = _orig_sv
            out["version"] = _S11.VERSION
            out["known_conditions"] = _S11.known_conditions(req)
            out["combo_review"] = None
            return out
        _S11.review = _b11_review_lean
os.environ["JV85_PACK_DIR"] = str(R.DISEASE_DIR)
sys.argv = [str(ENG / "b09_worker.py")]
runpy.run_path(str(ENG / "b09_worker.py"), run_name="__main__")
