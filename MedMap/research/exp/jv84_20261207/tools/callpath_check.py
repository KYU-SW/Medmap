"""공통 함수 실제 호출 경로 확인(지시 2절: '함수 이름만 같거나 복사한 것을 재사용이라 하지 않는다').
공통 함수에 호출 계수기를 씌우고(호출한 모듈·함수 기록) 실제 진입점을 실행: run2(통합) · update2 · 후속 연결(find_followup) · 실제 평가 공통 함수(realcases.find_followup).
출력: outputs/callpath.json · docs/CALLPATH_TABLES.md. 합성 사례만(제한 자료 없음)."""
from __future__ import annotations

import functools
import inspect
import json
import sys
from collections import defaultdict
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
sys.path.insert(0, str(H / "tests"))
sys.path.insert(0, str(H / "tools" / "real"))
from vcore import core, instances as INS, timepolicy as TP, criteria_logic as CL, factcheck, evidence, b10_adapter  # noqa: E402,F401

CALLS = defaultdict(lambda: defaultdict(int))
TARGETS = [(TP, "parse"), (TP, "cmp"), (TP, "status"), (TP, "time_order"), (TP, "annotate"), (INS, "build"), (INS, "repeat_status"),
           (INS, "distinct_collections"), (core, "validated_view"), (core, "verify"), (CL, "criterion_roles"), (CL, "_repeat_count")]


def wrap(mod, name):
    f = getattr(mod, name)

    @functools.wraps(f)
    def g(*a, **k):
        fr = inspect.stack()[1]
        caller = f"{Path(fr.filename).parent.name}/{Path(fr.filename).name}:{fr.function}"
        CALLS[f"{mod.__name__}.{name}"][caller] += 1
        return f(*a, **k)
    setattr(mod, name, g)


for m, n in TARGETS:
    wrap(m, n)
# 모듈 안에서 'from .timepolicy import …' 로 가져간 이름이 있으면 그 사본은 계수되지 않음 → 확인용 정적 표시
from jv import pipeline as P, followup as FU  # noqa: E402
import realcases as RC  # noqa: E402
from ctrl_cases import CP, PROB, A1C, FPG, R_CP, J, LATER, T2  # noqa: E402

case = {"case_id": "cp1", "judgment": {"disease_text": "pulmonary embolism", "stage": "SUSPECTED", "at": J, "reasons": [R_CP()]}, "observations": [CP(), PROB("INTERMEDIATE")]}
o = P.run2(case)
P.update2(case, o, [dict(PROB("HIGH"), observed_at=T2, available_at=LATER)], "2026-01-01T12:00:00+00:00")
t2d = {"case_id": "cp2", "judgment": {"disease_text": "type 2 diabetes mellitus", "stage": "CONFIRMED", "at": J, "reasons": []}, "observations": [A1C(7.0), A1C(6.9, t=T2, av=LATER)]}
P.run2(t2d, light=True)
prior = [dict(A1C(7.0), oid="p1")]
fut = [dict(A1C(7.1), oid="f1", observed_at="2026-01-02T08:00:00+00:00", available_at="2026-01-02T09:00:00+00:00")]
FU.find_followup({"HBA1C"}, set(), "REPEAT", prior, fut, J, 72)
cand = {"kind": "REPEAT", "pack": "제2형 당뇨병", "leaf": "hba1c_ge_6_5", "leaves": ["hba1c_ge_6_5"]}
RC.FOLLOWUP_RULE = "v2"
RC.find_followup(cand, fut, J, 72, prior, "UTC")
out = {k: dict(v) for k, v in CALLS.items()}
(H / "outputs" / "callpath.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
md = ["# 공통 함수 실제 호출 경로(계수기, 합성 사례 실행)", "", "| 공통 함수 | 호출한 곳(모듈:함수 → 횟수) |", "|---|---|"]
for k, v in out.items():
    md.append(f"| {k} | " + "<br>".join(f"{c} → {n}" for c, n in sorted(v.items(), key=lambda x: -x[1])) + " |")
for m, n in TARGETS:
    if f"{m.__name__}.{n}" not in out:
        md.append(f"| {m.__name__}.{n} | 호출 없음 |")
(H / "docs" / "CALLPATH_TABLES.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
