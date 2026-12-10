"""어댑터 C 확장(BASE-05): adapter_lab_b04.convert 를 그대로 호출하고, 엔진 사건에 수치가 없을 때(예: '>60' 보고 상한 절단 — BASE-02 어댑터의 숫자 변환이
None 을 돌려 사건 값이 비고 원문이 사라짐) 원 값·단위 문자열을 provenance(value_raw·unit_raw)에 보존한다 → 검사 결과 계약(labresult_b04.from_event)이
원문을 다시 읽어 ABOVE/BELOW_DETECTION 으로 분류할 수 있다. 값 해석은 하지 않는다(재현: repro D8)."""
from __future__ import annotations

from dataclasses import replace

import b05paths  # noqa: F401
import adapter_lab_b04 as AL4


def convert(obs_dict: dict, **kw):
    # BASE-07A D10: 공백 단위 문자열(MIMIC 요 비중 valueuom=" ")은 '단위 없음'으로 정규화 — 이전에는 통합 근거 계약이
    # NUMERIC_VALUE_NEEDS_UNIT_OR_UNIT_UNKNOWN 으로 환자 전체를 중단(RUN_B07A_01 표본에서 ContractError 다수)
    if isinstance(obs_dict.get("unit"), str) and not obs_dict["unit"].strip():
        obs_dict = dict(obs_dict, unit=None)
    e, ev = AL4.convert(obs_dict, **kw)
    if ev is not None and ev.value is None and obs_dict.get("value") not in (None, ""):
        p = dict(ev.provenance or ())
        if "value_raw" not in p:
            ev = replace(ev, provenance=tuple(ev.provenance or ()) + (("value_raw", str(obs_dict["value"])), ("unit_raw", obs_dict.get("unit")),
                                                                      ("b05_raw_preserved", "VALUE_NOT_NUMERIC_AT_ADAPTER")))
    return e, ev
