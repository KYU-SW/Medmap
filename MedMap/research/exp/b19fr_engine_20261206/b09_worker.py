"""BASE-11 service_b11.review 상주 실행기(별도 프로세스 — 모듈 이름 충돌 방지, 기존 코드 무수정).
BASE-11 = 동결 BASE-10B(service_b09: BASE-09 기준 + BASE-06/05 검토층) + 의심 질환 검토(suspicion_b11) + 복합질환 검토(combo_b11).
표준입력 JSON 한 줄 → 표준출력 JSON 한 줄. 응답에 묶음 개념코드 → 라벨 표를 붙임."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "base11_combo"))
import b11paths  # noqa: E402,F401
import registry_b09 as R  # noqa: E402
import service_b11 as S  # noqa: E402

# 79회차 3차 지시 8항: 내부 모듈 제거 실험(원본 코드 무수정 — 이 실행기 프로세스 안에서만 함수 교체)
#   B19_ABLATE_MODULES 에 '04B' → 04B 시간 처리의 판단 기여 제거: 정정·철회·작성/정정 시각 정보를 지우고 시간 조건 파생 없이 기록 생성(기록 형식·검사 해석은 유지)
#   B19_EF_METHOD=04B-B6s 등 → 질환 판정 방식 교체(기본 bridge 는 04B-B0 = EXP-DO-04 기준선 방식). EXP-DO-04 통합 그래프 논증의 기여 측정용
_ABL = set(filter(None, os.environ.get("B19_ABLATE_MODULES", "").split(",")))
_SAVED_PATH = list(sys.path)
_SAVED_MODS = set(sys.modules)
if "04B" in _ABL or os.environ.get("B19_EF_METHOD"):
    import runpy as _rp
    _rp.run_path(str(Path(__file__).resolve().parents[1] / "exp_do04b_temporal_r2" / "_paths.py"))
if "04B" in _ABL:
    from dataclasses import replace as _replace
    from mdr2 import pipeline_r2 as _P2
    from mdr2.record_r2 import R2Record as _R2
    from md04.patient import PatientRecord as _PR
    from md04bfix import labs_v3 as _L3
    from mdtemp.record_t import availability as _avail
    _DROP = ("supersedes", "retracted", "retracted_at", "corrected_at", "documented_at")

    def _interpret_no04b(raw, time_spec=None):
        evs = tuple(_replace(e, provenance=tuple((k, v) for k, v in (e.provenance or ()) if k not in _DROP)) for e in raw.events)
        tr = _R2(raw.patient_id, raw.as_of, evs)
        clean = [_replace(tr._orig[e.event_id], available_at=_avail(tr._orig[e.event_id])) for e in tr.usable()
                 if tr._orig[e.event_id].kind in ("LAB", "VITAL") and not (e.status == "UNCERTAIN" and e.event_id in tr.uncertain_reasons)]
        lab_rec, _a, reg, _x, issues = _L3.interpret(_PR(raw.patient_id, raw.as_of, tuple(clean)))
        derived = [e for e in lab_rec.events if e.event_id in reg]
        final = _R2(raw.patient_id, raw.as_of, evs + tuple(derived))
        final.lab_registry, final.time_states, final.lab_issues = reg, {}, issues
        return final
    _P2.interpret = _interpret_no04b
if os.environ.get("B19_EF_METHOD"):
    from md04bfix import engine_fix as _EF
    _ef_orig = _EF.evaluate

    def _ef_method(kb, store, record, method="04B-B6s", *a, **k):
        return _ef_orig(kb, store, record, os.environ["B19_EF_METHOD"], *a, **k)
    _EF.evaluate = _ef_method
sys.path[:] = _SAVED_PATH + [x for x in sys.path if x not in _SAVED_PATH]   # 기존 문맥 모듈 검색 순서 복원(교체한 모듈은 sys.modules 에 남음)
for _m in [m for m in set(sys.modules) - _SAVED_MODS if m == "_paths" or m.endswith("._paths")]:   # 경로 설정 모듈 이름 충돌 방지(문맥 코드의 import _paths)
    del sys.modules[_m]
c2l = {}
for lab, c in R.names().items():
    c2l.setdefault(c, lab)
import os
from collections import Counter
WATCH = ("exp_do04_patient_kg_reasoning", "exp_do04b_temporal", "exp_do04b_temporal_r2", "exp_do07_timing_cohort", "exp_do02b_ontology",
         "base05_dx_review", "base06_info_select", "base09_general", "base10b_general", "base11_combo", "exp_do03a_r1", "base02_integration")
TRACE = os.environ.get("B19_TRACE_MODULES") == "1"
for line in sys.stdin:
    try:
        calls = Counter()
        if TRACE:   # 검증 모드: 기존 모듈 함수 호출 수(연결 7항목 중 '실제 호출' 확인용)
            def modof(fn):
                for w in WATCH:
                    if f"/{w}/" in fn:
                        return w
                return None

            def prof(frame, event, arg):
                if event == "call":
                    w = modof(frame.f_code.co_filename)
                    if w:
                        calls[w] += 1
                        if os.environ.get("B19_TRACE_ENTRY") == "1" and frame.f_back is not None:   # 79회차: 모듈 진입 함수(다른 모듈에서 호출된 함수)
                            cw = modof(frame.f_back.f_code.co_filename) or "OTHER"
                            if cw != w:
                                calls[f"ENTRY|{cw}>{w}|{frame.f_code.co_name}|{Path(frame.f_code.co_filename).name}"] += 1
            sys.setprofile(prof)
        out = S.review(json.loads(line))
        sys.setprofile(None)
        out["_module_calls"] = dict(calls)
        print(json.dumps({"ok": True, "out": out, "concept_label": c2l}, ensure_ascii=False, default=str), flush=True)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}), flush=True)
