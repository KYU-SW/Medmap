"""담당 D 모듈(part_d/knowledge/t2d_ckd_pharmacotherapy.yaml) 합성 환자 사례 — 비교 실행 전에 작성·고정(2026-11-25).

알고리즘 검증용. 임상 사례 아님. eGFR 구간 literal 은 모듈이 원문 값으로 정의한 것만 쓴다(egfr_facts 가 수치 → 모듈 literal 로 옮김).
기대(구조적, 실행 전 기록):
  DK1 eGFR 35·metformin 미사용: DKM-R03(KDIGO 시작) vs R04/R05(FDA·ADA 시작 비권고) 반대 결론, 출처 있는 우선순위 없음
      → B3 CONFLICT_UNRESOLVED, B5·B6 UNDECIDED(검토 요청), preferred 2개 이상
  DK2 eGFR 25·metformin 사용 중: R06·R07 엄격 금지, R08 중단 권고 → do:metformin 미권고, B4·B6 CSP 에서 FORBIDDEN 또는 미포함
  DK3 eGFR 50: metformin·SGLT2i 권고(충돌 없음)
  DK4 eGFR 결과 대기: metformin·SGLT2i 권고 규칙 PENDING → INSUFFICIENT_INFORMATION(음성 처리 금지)
  DK5 eGFR 50 + 신장이식 수혜자: SGLT2i 규칙 예외(undercut) → do:sglt2i 성립 안 함, metformin 은 유지
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cases.abstract_cases import E, REC  # noqa: E402
from md04.model import load_module_yaml  # noqa: E402

MODULE = ROOT / "part_d" / "knowledge" / "t2d_ckd_pharmacotherapy.yaml"
EGFR_LITS = ("egfr_ge_30", "egfr_lt_30", "egfr_30_to_44", "egfr_lt_45", "egfr_ge_20", "egfr_lt_20", "egfr_ge_25", "egfr_30_to_60")


def egfr_facts(v, pid="P1", status="PRESENT"):
    if status != "PRESENT":
        return [E(f"egfr:{x}", x, status, pid=pid, kind="LAB") for x in EGFR_LITS]
    truth = {"egfr_ge_30": v >= 30, "egfr_lt_30": v < 30, "egfr_30_to_44": 30 <= v < 45, "egfr_lt_45": v < 45, "egfr_ge_20": v >= 20,
             "egfr_lt_20": v < 20, "egfr_ge_25": v >= 25, "egfr_30_to_60": 30 <= v <= 60}
    return [E(f"egfr:{k}", k, "PRESENT" if b else "ABSENT", pid=pid, kind="LAB", value=v, unit="mL/min/{1.73_m2}",
              source_event_key="EGFR-1") for k, b in truth.items()]


def base(extra=()):
    return [E("dx1", "dx_t2d", kind="DIAGNOSIS"), E("dx2", "dx_ckd", kind="DIAGNOSIS")] + list(extra)


def cases():
    m = [load_module_yaml(MODULE)]
    return [
        ("DK1", m, REC(base(egfr_facts(35) + [E("m0", "on_metformin", "ABSENT", kind="MEDICATION")]))),
        ("DK2", m, REC(base(egfr_facts(25) + [E("m1", "on_metformin", kind="MEDICATION")]))),
        ("DK3", m, REC(base(egfr_facts(50) + [E("m0", "on_metformin", "ABSENT", kind="MEDICATION")]))),
        ("DK4", m, REC(base(egfr_facts(None, status="PENDING") + [E("m0", "on_metformin", "ABSENT", kind="MEDICATION")]))),
        ("DK5", m, REC(base(egfr_facts(50) + [E("m0", "on_metformin", "ABSENT", kind="MEDICATION"), E("tx", "kidney_transplant_recipient", kind="HISTORY")]))),
    ]


EXPECT = {
    "DK1": lambda c: c["B3"].actions.get("do:initiate_metformin") == "CONFLICT_UNRESOLVED"
    and c["B5"].claims.get("do:initiate_metformin") == "UNDECIDED" and c["B5"].claims.get("-do:initiate_metformin") == "UNDECIDED",
    "DK2": lambda c: c["B5"].actions.get("do:metformin") != "RECOMMENDED" and c["B5"].claims.get("do:discontinue_metformin") == "ACCEPTED",
    "DK3": lambda c: c["B5"].actions.get("do:metformin") == "RECOMMENDED" and c["B5"].actions.get("do:sglt2i") == "RECOMMENDED",
    "DK4": lambda c: c["B5"].claims.get("do:metformin") == "INSUFFICIENT_INFORMATION" and c["B5"].claims.get("do:sglt2i") == "INSUFFICIENT_INFORMATION",
    "DK5": lambda c: c["B5"].claims.get("do:sglt2i") != "ACCEPTED" and c["B5"].actions.get("do:metformin") == "RECOMMENDED",
}
