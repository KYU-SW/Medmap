"""EXP-DO-01A 시점 기준(as-of) 입력 어댑터. 연구용 — 임상 성능 주장 없음.

재사용(수정 없이 import)
  - medmap_final_demo/medmap_demo/events.py  : Event·EventStore·make_event (추가 전용 저장소, 시각 3종, 정정 계보)
  - medmap_final_demo/medmap_demo/replay.py  : replay(store, case, as_of) — recorded_at<=T 기록만, available_at<=T 결과만 USABLE,
                                               ORDERED/PENDING/미가용은 HELD, 취소·무효·중복은 EXCLUDED
  - exp01b_graph_engine/graph_engine.py       : EvidenceRecord·PatientRecord(as_of view, append-only) — 기준선 A 입력
  - EXP-03 시간 정책(P-AVAIL): 시점 T 사용 = available_at 존재 + available_at<=T. 영상 판독 available = 판독 확인 시각(storetime).
새로 구현(이 파일)
  - 추상 이벤트 행(오더·시행·결과가용 시각을 분리한 사전) → Event 들로 펼치기
  - 6상태 판정: CONFIRMED_POSITIVE / CONFIRMED_NEGATIVE / NOT_PERFORMED / RESULT_PENDING / NO_RECORD / INDETERMINATE
  - 참조 기준(CTPA·Ext-PE 라벨)은 어떤 시점에도 모델 입력에서 제외, T 가 참조 결과 이용 가능 시각 이후면 거부
  - 가설 출처 구분: EXPERIMENTAL_ASSIGNED(실험적으로 부여) vs PHYSICIAN_RECORDED(근거 기록 필수 — 없으면 거부)
  - 누수 감사 집계(T 이후 기록 수, 미가용 결과 수, 차단된 참조 기준 수)

원칙
  - 기록이 없거나 시행하지 않은 검사·미확인 증상은 절대 음성이 아니다.
  - 수치 → 양성/음성은 사전 등록 기준치(CUTOFFS)가 있을 때만. 기준치 미등록(None)이면 INDETERMINATE(NO_PREREGISTERED_CUTOFF), 값은 보존.
  - 원천 시스템이 붙인 범주(예: 검사실 abnormal flag)는 value_category 로 받아 그대로 쓴다(source-defined).
  - 시각은 가명 이동된 MIMIC 시각일 수 있다. 시간대 의미는 없고 비교를 위해 UTC 를 붙인다.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

EXP = Path(__file__).resolve().parents[1]
for _d in ("medmap_final_demo", "exp01b_graph_engine"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))

from medmap_demo.events import EventStore  # noqa: E402  (재사용)
from medmap_demo.replay import Case, replay  # noqa: E402  (재사용)
import graph_engine as GE  # noqa: E402  (재사용: EvidenceRecord, PatientRecord, Status)

STATES = ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE", "NOT_PERFORMED", "RESULT_PENDING", "NO_RECORD", "INDETERMINATE")
LINK_ALL = "H_ASOF_ALL"     # replay 의 가설 연결 필터를 쓰지 않기 위한 중립 연결 태그(진단 가설 아님)

# ── 개념 등록부(사전 고정). absence: 시점 T 까지 기록이 하나도 없을 때의 상태 ─────────────
#   LAB/IMAGING(방문 중 검사): 검사 기록 없음 = NOT_PERFORMED(시행 안 함)  — 음성 아님
#   HISTORY/SYMPTOM/VITAL: 기록 없음 = NO_RECORD                         — 음성 아님
#   reference=True: 참조 기준. 모델 입력 금지
CONCEPTS = {
    # 활력징후(ED triage·vitalsign)
    "RR": {"kind": "VITAL", "absence": "NO_RECORD", "hp": "HP:0002789"},          # 빈호흡
    "HR": {"kind": "VITAL", "absence": "NO_RECORD", "hp": "HP:0001649"},          # 빈맥
    "SPO2": {"kind": "VITAL", "absence": "NO_RECORD", "hp": "HP:0012418"},        # 저산소(낮을 때 양성)
    "SBP": {"kind": "VITAL", "absence": "NO_RECORD", "hp": None},
    "TEMP": {"kind": "VITAL", "absence": "NO_RECORD", "hp": "HP:0001945"},
    # 주호소 핵심어(존재만 양성. 언급 없음은 NO_RECORD 이지 음성 아님)
    "CC_DYSPNEA": {"kind": "NOTE", "absence": "NO_RECORD", "hp": "HP:0002094"},
    "CC_CHEST_PAIN": {"kind": "NOTE", "absence": "NO_RECORD", "hp": "HP:0100749"},
    "CC_HEMOPTYSIS": {"kind": "NOTE", "absence": "NO_RECORD", "hp": "HP:0002105"},
    "CC_SYNCOPE": {"kind": "NOTE", "absence": "NO_RECORD", "hp": "HP:0001279"},
    "CC_COUGH": {"kind": "NOTE", "absence": "NO_RECORD", "hp": "HP:0012735"},
    "CC_LEG_PAIN_OR_SWELLING": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    # 방문 중 검사(값 + 원천 범주)
    "DDIMER": {"kind": "LAB", "absence": "NOT_PERFORMED", "hp": None},
    "BNP": {"kind": "LAB", "absence": "NOT_PERFORMED", "hp": None},
    "TROPONIN": {"kind": "LAB", "absence": "NOT_PERFORMED", "hp": None},
    "ECG_AF": {"kind": "ECG", "absence": "NOT_PERFORMED", "hp": None},
    # 과거력(이전 입원/ED 진단 코드 — 이용 가능 시각 = 그 입원 퇴원/ED 퇴실 시각)
    "HX_COPD": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "HX_VTE": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "HX_AF": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "HX_MALIGNANCY": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "HX_RECENT_SURGERY_OR_FRACTURE": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "HX_IMMOBILIZATION": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    "AGE_OVER_65": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None},
    # 참조 기준(입력 금지)
    "CTPA": {"kind": "IMAGING", "absence": "NOT_PERFORMED", "hp": None, "reference": True},
    "EXTPE_LABEL": {"kind": "NOTE", "absence": "NO_RECORD", "hp": None, "reference": True},
}

# 수치 기준치(사전 고정). (방향, 기준값, 단위). None = 미등록 → INDETERMINATE.
# 활력징후 기준치는 관습적 연구자 정의(RESEARCHER_DEFINED_CUTOFF, [기억]) — 임상 검증된 진단 기준 아님.
CUTOFFS = {
    # D4(2026-11-23 사용자 결정 + 원문 확인): HPO HP:0002789 Tachypnea — 로컬 hp.obo(data-version hp/releases/2026-09-01)
    #   def "Very rapid breathing."(수치 없음), comment "In adults ... tachypnea is present with a ventilatory rate greater than
    #   20 breaths per minute." → 주 분석 기준 = 원문 comment 의 성인 기준 >20. C2 의 '호흡수 ≥30'은 별도(C2_RR_CUTOFF), A 민감도로만 사용.
    "RR": (">", 20.0, "insp/min"),
    "HR": (">", 100.0, "bpm"),         # 관습적 빈맥 기준 [기억]
    "SPO2": ("<", 90.0, "%"),          # 관습적 저산소 기준 [기억]
    "TEMP": (">=", 38.0, "degC"),      # 관습적 발열 기준 [기억]
    "SBP": None,
    "DDIMER": None,                    # 기준치 미등록 — 검사실 범주(value_category)만 사용
    "BNP": None,                       # IPD 예측인자의 BNP 기준치 확인 필요 — 검사실 범주만 사용
    "TROPONIN": None,
}
CUTOFF_SOURCE = {
    "RR": "HPO_HP:0002789_COMMENT_ADULT_GT20(hp.obo 2026-09-01; def 자체에는 수치 없음)",
    "HR": "RESEARCHER_CONVENTIONAL[기억] — HPO HP:0001649 def 에 수치 없음('exceeds normal resting heartrate for age')",
    "SPO2": "RESEARCHER_CONVENTIONAL[기억] — HPO HP:0012418 comment 는 동맥혈 산소분압 기준(SpO2 는 대리 지표)",
    "TEMP": "RESEARCHER_CONVENTIONAL[기억]",
}
C2_RR_CUTOFF = 30.0          # C2 예측인자 '호흡수 ≥30'(EXP_DO01_PREP_REPORT §7 [초록 기록]) — HPO 매핑과 분리
SENS_TACHYPNEA_CUTOFF = (">=", 30.0, "insp/min")     # A 민감도: 빈호흡 매핑을 ≥30 으로
# D3 활력징후 집계(사전 고정): 주 분석 WORST = 시점 T 이전 이용 가능 관측 중 HR 최대·RR 최대·SpO2 최소·SBP 최소. 민감도 LAST = 마지막 값.
#   한계: 최악값은 일시적 이상치·측정 오류를 과장할 수 있다.
VITAL_WORST = {"HR": max, "RR": max, "SPO2": min, "SBP": min}
VITAL_RULES = ("WORST", "LAST")
# 생리적 허용 범위(사전 고정, 경계 포함). 근거 수준: 관습값(RESEARCHER_CONVENTIONAL) — 입력 오류값(예: SpO2 0)이 최악값으로 뽑히는 것을 막는 용도.
# 범위 밖 관측은 두 규칙(WORST·LAST) 모두에서 후보에서 빼고 감사 집계(n_implausible_values). 범위 안 관측이 없으면 INDETERMINATE(IMPLAUSIBLE_VALUE).
PLAUSIBLE = {"HR": (20.0, 300.0), "RR": (4.0, 80.0), "SPO2": (50.0, 100.0), "SBP": (40.0, 300.0)}


def _utc(v) -> datetime | None:
    if v is None or v == "":
        return None
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class AdapterError(ValueError):
    pass


@dataclass(frozen=True)
class Hypothesis:
    text: str
    origin: str                       # EXPERIMENTAL_ASSIGNED / PHYSICIAN_RECORDED
    source_event_id: str | None = None

    def __post_init__(self):
        if self.origin not in ("EXPERIMENTAL_ASSIGNED", "PHYSICIAN_RECORDED"):
            raise AdapterError(f"unknown hypothesis origin {self.origin}")
        if self.origin == "PHYSICIAN_RECORDED" and not self.source_event_id:
            raise AdapterError("PHYSICIAN_RECORDED 가설은 근거 기록(source_event_id)이 필요함 — 실제 의사 판단을 만들어내지 않음")


@dataclass(frozen=True)
class AsOfItem:
    concept: str
    state: str
    value: str | None
    unit: str | None
    value_category: str | None
    ordered_at: datetime | None
    observed_at: datetime | None
    available_at: datetime | None
    evidence_id: str | None
    lineage_id: str | None
    reasons: tuple = ()


@dataclass
class AsOfInput:
    case_key: str
    as_of: datetime
    items: dict                                    # concept → AsOfItem (CONCEPTS 의 모든 비참조 개념)
    hypotheses: tuple = ()
    audit: dict = field(default_factory=dict)

    def state(self, concept: str) -> str:
        return self.items[concept].state

    def counts(self) -> dict:
        out = {s: 0 for s in STATES}
        for it in self.items.values():
            out[it.state] += 1
        return out


def expand_rows(rows: list) -> list:
    """추상 이벤트 행 → replay 용 Event 사전들.
    행 필드: case_key, row_id, concept, ordered_at?, performed_at?, available_at?, recorded_at?, cancelled_at?,
             value?, unit?, value_category?(원천 범주: POSITIVE/NEGATIVE/ABNORMAL/NORMAL/PRESENT/ABSENT,
             NONNUMERIC = 결과 기록은 있으나 수치·범주 없음 → INDETERMINATE), source?
    - ordered_at 이 있으면 ORDERED 사건(recorded_at=ordered_at)
    - 결과(value 또는 value_category)가 있으면 AVAILABLE 사건(observed=performed_at, available=available_at,
      recorded=recorded_at 또는 available_at). available_at 없음 → 시각 모름(replay 가 보류)
    - 결과 없이 performed_at 만 있으면 PENDING 사건(recorded=performed_at)
    - cancelled_at 이 있으면 CANCELLED 사건"""
    evs = []
    for r in rows:
        c = r["concept"]
        if c not in CONCEPTS:
            raise AdapterError(f"unknown concept {c}")
        kind = CONCEPTS[c]["kind"]
        lin = f"{r['case_key']}:{c}:{r['row_id']}"
        base = dict(patient_id=r["case_key"], feed_id=r["case_key"], lineage_id=lin, kind=kind, item=c,
                    hypothesis_ids=[LINK_ALL], source=r.get("source", "SOURCE_TABLE"))
        if r.get("ordered_at"):
            evs.append({**base, "event_id": f"{lin}:O", "status": "ORDERED", "recorded_at": _utc(r["ordered_at"]).isoformat()})
        has_result = r.get("value") not in (None, "") or r.get("value_category") not in (None, "")
        if has_result:
            av = _utc(r.get("available_at"))
            rec = _utc(r.get("recorded_at")) or av or _utc(r.get("performed_at")) or _utc(r.get("ordered_at"))
            if rec is None:
                raise AdapterError(f"{lin}: 결과 기록 시각을 알 수 없음")
            pf = _utc(r.get("performed_at"))
            if pf is not None and av is not None and pf < av and kind in ("LAB", "IMAGING", "ECG"):
                # 시행(검체 채취·촬영) 시각부터 결과 이용 가능 전까지는 '결과 대기'로 알려져 있다(결과 내용은 숨김). 사전 고정 규칙.
                evs.append({**base, "event_id": f"{lin}:P", "status": "PENDING", "recorded_at": pf.isoformat(), "observed_at": pf.isoformat()})
            content = f"{c}|value={r.get('value')}|unit={r.get('unit')}|cat={r.get('value_category')}"
            evs.append({**base, "event_id": f"{lin}:R", "status": "AVAILABLE", "recorded_at": rec.isoformat(), "content": content,
                        "observed_at": _utc(r.get("performed_at")).isoformat() if r.get("performed_at") else None,
                        "available_at": av.isoformat() if av else None})
        elif r.get("performed_at"):
            evs.append({**base, "event_id": f"{lin}:P", "status": "PENDING", "recorded_at": _utc(r["performed_at"]).isoformat(),
                        "observed_at": _utc(r["performed_at"]).isoformat()})
        if r.get("cancelled_at"):
            evs.append({**base, "event_id": f"{lin}:C", "status": "CANCELLED", "recorded_at": _utc(r["cancelled_at"]).isoformat()})
    return evs


def _parse_content(content: str) -> dict:
    out = {}
    for part in content.split("|")[1:]:
        k, _, v = part.partition("=")
        out[k] = None if v == "None" else v
    return out


def _judge(concept: str, value, unit, cat) -> tuple:
    """결과 1개 → (상태, 사유). 원천 범주 우선, 없으면 사전 등록 기준치, 둘 다 없으면 INDETERMINATE."""
    if cat and cat.upper() == "NONNUMERIC":
        return "INDETERMINATE", ("NONNUMERIC_RESULT",)     # 결과 기록(storetime)은 있으나 수치·원천 범주 없음
    if cat:
        c = cat.upper()
        if c in ("POSITIVE", "ABNORMAL", "PRESENT"):
            return "CONFIRMED_POSITIVE", ("SOURCE_CATEGORY",)
        if c in ("NEGATIVE", "NORMAL", "ABSENT"):
            return "CONFIRMED_NEGATIVE", ("SOURCE_CATEGORY",)
        return "INDETERMINATE", (f"UNKNOWN_SOURCE_CATEGORY:{c}",)
    cut = CUTOFFS.get(concept)
    if cut is None:
        return "INDETERMINATE", ("NO_PREREGISTERED_CUTOFF",)
    op, thr, cu = cut
    if unit != cu:
        return "INDETERMINATE", (f"UNIT_MISMATCH:{unit}!={cu}",)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "INDETERMINATE", ("VALUE_UNPARSEABLE",)
    ok = {">=": v >= thr, ">": v > thr, "<=": v <= thr, "<": v < thr}[op]
    return ("CONFIRMED_POSITIVE" if ok else "CONFIRMED_NEGATIVE"), ("RESEARCHER_DEFINED_CUTOFF",)


_PENDING_REASONS = {"EVIDENCE_ORDERED_ONLY", "EVIDENCE_PENDING", "EVIDENCE_NOT_YET_AVAILABLE"}


def _num(item) -> float | None:
    try:
        return float(_parse_content(item.used.content).get("value"))
    except (TypeError, ValueError):
        return None


def build_asof(case_key: str, rows: list, as_of, hypotheses=(), reference_available_at=None, vital_rule: str = "WORST") -> AsOfInput:
    """시점 T(as_of) 의 입력. reference_available_at: 이 사례 참조 기준(CTPA 판독) 이용 가능 시각.
    T >= 그 시각이면 거부(확진 이후 시점은 이 실험의 입력 시점이 아님)."""
    if vital_rule not in VITAL_RULES:
        raise AdapterError(f"unknown vital_rule {vital_rule}")
    T = _utc(as_of)
    ref_t = _utc(reference_available_at)
    if ref_t is not None and T >= ref_t:
        raise AdapterError("POST_REFERENCE_TIME: 참조 기준 결과 이용 가능 시각 이후 시점은 입력으로 만들지 않음")
    for h in hypotheses:
        if not isinstance(h, Hypothesis):
            raise AdapterError("hypotheses 는 Hypothesis 객체만(출처 구분 필수)")
    ref_rows = [r for r in rows if CONCEPTS.get(r["concept"], {}).get("reference")]
    model_rows = [r for r in rows if not CONCEPTS.get(r["concept"], {}).get("reference")]
    store = EventStore().extend(expand_rows(model_rows))
    rejected = [x for x in store.log if x["action"] == "REJECTED"]
    rp = replay(store, Case(case_key, (case_key,), LINK_ALL, "AS_OF_ALL"), T)
    order_time = {}
    for e in store.events.values():
        if e.status == "ORDERED":
            order_time[e.lineage_id] = e.recorded_at
    per_concept: dict = {}
    n_implausible = 0
    for it in rp.items:
        per_concept.setdefault(it.item, []).append(it)
    items = {}
    for c, meta in CONCEPTS.items():
        if meta.get("reference"):
            continue
        cand = per_concept.get(c, [])
        if not cand:
            items[c] = AsOfItem(c, meta["absence"], None, None, None, None, None, None, None, None, ("NO_EVENT_BEFORE_AS_OF",))
            continue
        usable = [i for i in cand if i.state == "USABLE"]
        if usable:
            # 같은 개념의 결과가 여러 개면 가장 늦게 이용 가능해진 것(동점이면 event_id) — 사전 고정 규칙
            u = max(usable, key=lambda i: (i.used.available_at, i.used.event_id))      # 기본: 마지막(가장 늦게 이용 가능)
            implaus = False
            if c in PLAUSIBLE:
                lo, hi = PLAUSIBLE[c]
                bad = [i for i in usable if _num(i) is not None and not (lo <= _num(i) <= hi)]
                n_implausible += len(bad)
                ok = [i for i in usable if i not in bad]
                if bad and not any(_num(i) is not None for i in ok):
                    implaus = True                      # 수치 관측이 모두 범위 밖 → 판단 불가
                usable = ok or usable
                if ok:
                    u = max(ok, key=lambda i: (i.used.available_at, i.used.event_id))      # LAST: 범위 안 마지막 값
            if vital_rule == "WORST" and c in VITAL_WORST and not implaus:
                cut_unit = (CUTOFFS.get(c) or (None, None, None))[2]
                num = [i for i in usable if _num(i) is not None
                       and (cut_unit is None or _parse_content(i.used.content).get("unit") == cut_unit)]
                if num:
                    best = VITAL_WORST[c](_num(i) for i in num)
                    u = max((i for i in num if _num(i) == best), key=lambda i: (i.used.available_at, i.used.event_id))
            p = _parse_content(u.used.content)
            st, why = _judge(c, p.get("value"), p.get("unit"), p.get("cat"))
            if implaus:                                  # 값은 버린다(하위 규칙이 범위 밖 값을 쓰지 못하게)
                st, why = "INDETERMINATE", ("IMPLAUSIBLE_VALUE",)
                p = {**p, "value": None}
            items[c] = AsOfItem(c, st, p.get("value"), p.get("unit"), p.get("cat"), order_time.get(u.lineage_id), u.used.observed_at,
                                u.used.available_at, u.used.event_id, u.lineage_id, why + tuple(u.reasons))
            continue
        held = [i for i in cand if i.state == "HELD"]
        if any(set(i.reasons) & _PENDING_REASONS for i in held):
            i = next(i for i in held if set(i.reasons) & _PENDING_REASONS)
            items[c] = AsOfItem(c, "RESULT_PENDING", None, None, None, order_time.get(i.lineage_id), None, None, None, i.lineage_id,
                                tuple(i.reasons))
        elif held:
            items[c] = AsOfItem(c, "INDETERMINATE", None, None, None, None, None, None, None, held[0].lineage_id, tuple(held[0].reasons))
        elif all("EVIDENCE_CANCELLED" in i.reasons for i in cand):
            items[c] = AsOfItem(c, "NOT_PERFORMED" if meta["absence"] == "NOT_PERFORMED" else "NO_RECORD", None, None, None, None,
                                None, None, None, cand[0].lineage_id, ("EVIDENCE_CANCELLED",))
        else:
            items[c] = AsOfItem(c, "INDETERMINATE", None, None, None, None, None, None, None, cand[0].lineage_id,
                                tuple(sorted({r for i in cand for r in i.reasons})))
    audit = {
        "n_rows": len(rows),
        "n_reference_rows_blocked": len(ref_rows),
        "n_events": len(store.events),
        "n_events_rejected": len(rejected),
        "rejected_codes": sorted({x["code"] for x in rejected}),
        "n_unknown_future_records": rp.n_unknown_future_records,
        "n_results_not_yet_available": sum(1 for i in rp.items if "EVIDENCE_NOT_YET_AVAILABLE" in i.reasons),
        "n_implausible_values": n_implausible,
        "n_nonnumeric_results": sum(1 for it in items.values() if "NONNUMERIC_RESULT" in it.reasons),
        "max_used_available_at": max((it.available_at for it in items.values() if it.available_at), default=None),
    }
    if audit["max_used_available_at"] is not None and audit["max_used_available_at"] > T:
        raise AdapterError("LEAK: 사용한 근거의 이용 가능 시각이 T 이후")     # replay 가 막지만 이중 확인
    audit["vital_rule"] = vital_rule
    return AsOfInput(case_key, T, items, tuple(hypotheses), audit)


# ── 기준선 A(graph_engine) 입력 변환 ──────────────────────────────────────────

_STATE_TO_STATUS = {
    "CONFIRMED_POSITIVE": GE.Status.POSITIVE,
    "CONFIRMED_NEGATIVE": GE.Status.NEGATIVE,
    "NOT_PERFORMED": GE.Status.NOT_TESTED,
    "RESULT_PENDING": GE.Status.NOT_TESTED,
    "INDETERMINATE": GE.Status.UNCERTAIN,
    # NO_RECORD 는 기록을 만들지 않는다(graph_engine 기본 NOT_RECORDED)
}


def to_patient_record(ai: AsOfInput, tachypnea_cutoff=None) -> GE.PatientRecord:
    """HP 매핑이 있는 개념만 EvidenceRecord 로. observed=시행 시각, recorded=이용 가능 시각(EXP-03 BASELINE-E 매핑).
    NO_RECORD 는 기록 없음 그대로(NOT_RECORDED). 시각이 없는 비양성 상태는 as_of 직전 시각으로 '그때 알려진 부재 상태'만 기록."""
    pr = GE.PatientRecord(ai.case_key)
    t_asof = ai.as_of.timestamp()
    for c, it in sorted(ai.items.items()):
        hp = CONCEPTS[c]["hp"]
        if hp is None or it.state == "NO_RECORD":
            continue
        st = _STATE_TO_STATUS[it.state]
        if c == "RR" and tachypnea_cutoff is not None and it.value is not None:
            op, thr, cu = tachypnea_cutoff
            try:
                v = float(it.value)
                st = (GE.Status.POSITIVE if {">=": v >= thr, ">": v > thr}[op] else GE.Status.NEGATIVE) if it.unit == cu else GE.Status.UNCERTAIN
            except ValueError:
                st = GE.Status.UNCERTAIN
        rec_t = it.available_at.timestamp() if it.available_at else t_asof
        obs_t = it.observed_at.timestamp() if it.observed_at else rec_t
        eid = it.evidence_id or f"{ai.case_key}:{c}:state"
        if pr._by_id.get(eid) or any(o.node_id == hp for o in pr.all_records()):
            continue                              # 같은 HP 로 매핑되는 개념이 둘이면 첫 개념만(이중 계산 방지, 사전 고정: 개념 이름순)
        pr.add(GE.EvidenceRecord(hp, st, it.lineage_id or eid, obs_t, rec_t, "test" if CONCEPTS[c]["kind"] in ("LAB", "IMAGING", "ECG") else "record",
                                 value=it.value, evidence_id=eid, provenance=f"asof:{c}"))
    return pr
