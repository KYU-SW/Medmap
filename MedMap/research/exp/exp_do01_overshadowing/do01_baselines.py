"""EXP-DO-01A 기존 방법 기준선(연구용, 임상 성능 주장 없음). 모든 기준선은 AsOfInput(시점 T 에 알 수 있던 정보)만 받는다.

출력 판정(공통, 4범주): SIGNAL(추가 질병=PE 검토 신호) / NO_SIGNAL(근거 기반 무신호) / RULE_OUT_DIRECTION(PE 가능성을 낮추는 방향 —
  이번 설계에서는 모든 기준선에서 구조적으로 0) / HOLD(정보 부족·적용 불가로 판단 보류)
  + reasons, used(사용 근거 개념), ignored(입력에 있었지만 쓰지 않은 확인 양성 개념), applicability 메모.

A  기존 assess_working_dx(EXP-01b, 무수정 호출) — 실험적으로 부여한 현재 진단 'COPD'(EXPERIMENTAL_ASSIGNED)
   + DisMech PE·COPD 그래프(knowledge_pe_copd). SIGNAL = DX:PE 가 review_candidates 에 있음.
   그래프 안 양성 근거가 하나도 없으면 HOLD(INFORMATION_INSUFFICIENT) — 정보 부족과 근거 기반 무신호를 분리.
B  기존 하이브리드 PE 규칙(v5-2B Shadow + Legacy v4, 무수정 호출).
   B_WD : 현재 진단 'COPD 악화'를 등록 → 기존 코드가 개념 미지원으로 거부(코드로 확인됨) → PE 판단 경로 없음 = HOLD(NOT_APPLICABLE).
   B_PROBE: PE 를 AI_CANDIDATE_UNCONFIRMED 가설로 실험적 등록 + 시점 T 에 이용 가능한 D-dimer 를 어댑터 문장 템플릿으로 전달.
            SUPPORT 판단이 나올 때만 SIGNAL. (기존 규칙상 D-dimer 상승 = NO_DIRECTION, 정상 = 검사 전 확률 없으면 INSUFFICIENT — 합성 확인)
            → 이번 설계(D-dimer 단독 입력)에서는 모든 입력에서 HOLD: 구조 칸 ALWAYS HOLD 로 사전 등록(2차 gate 반영). 관측 결과 아님.
C  COPD 환자 PE 관련 기존 임상 예측인자 접근. 실제 존재 정보만, 결측은 음성으로 대체하지 않는다.
   C1 revised Geneva(점수표 [기억] — 원문 대조 확인 필요) + D-dimer(검사실 원천 범주) 분기. 미확인 항목은 0점/최대점 양쪽을 모두 계산해
      모든 가능한 분기에서 결론이 같을 때만 판정, 아니면 HOLD. 원래 적용 조건 = PE 가 임상적으로 의심되는 환자 → 시점 T 를 CTPA 시행 직전으로
      둘 때만 적용(의심의 대리 = CTPA 오더 존재). 이 조건 밖 시점은 HOLD(OUT_OF_ORIGINAL_APPLICABILITY).
   C2 COPD 환자 PE 예측인자(호흡수≥30·심방세동·BNP 상승·최근 부동; 2025 IPD 메타분석 [초록 기록, EXP_DO01_PREP_REPORT §7]).
      검증된 결정 규칙 아님 → 판정 규칙은 연구자 사전 정의(RESEARCHER_RULE): 확인 양성 ≥1 → SIGNAL, 4개 모두 확인 음성 → NO_SIGNAL, 그 외 HOLD.
REF 참조용: ALL_SIGNAL(모두 경고) — 목표가 아닌 기준점.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product
from pathlib import Path

from asof_adapter import C2_RR_CUTOFF, CONCEPTS, SENS_TACHYPNEA_CUTOFF, AsOfInput, to_patient_record

EXP = Path(__file__).resolve().parents[1]
for _d in ("exp01b_graph_engine", "hybrid_reassessment_v5_2b_research"):
    if str(EXP / _d) not in sys.path:
        sys.path.insert(0, str(EXP / _d))

import graph_engine as GE  # noqa: E402

# D6: RULE_OUT_DIRECTION = 기존 규칙이 'PE 가능성을 낮추는 방향'(WEAKEN)을 낸 경우. HOLD(정보 부족·적용 불가)와 분리.
#     네 범주는 상호 배타·전체 포괄이며 분모는 모두 '군 환자 전체'(HOLD·RULE_OUT_DIRECTION 포함).
DECISIONS = ("SIGNAL", "NO_SIGNAL", "RULE_OUT_DIRECTION", "HOLD")
B_PROBE_ID = "B_hybrid_DDIMER_LIMITED_PROBE"     # D5: 'D-dimer 제한 프로브' — 검사 전 확률·혈역학·의사 판단 문장을 만들지 않는다


@dataclass
class BaselineResult:
    baseline: str
    decision: str
    reasons: tuple = ()
    used: tuple = ()
    ignored: tuple = ()
    detail: dict = field(default_factory=dict)
    rule_scope: tuple = ()     # 이 기준선 규칙 정의가 입력으로 받는 개념(F2 분리용: 정의 안 미사용 vs 정의상 미포함)

    def __post_init__(self):
        if self.decision not in DECISIONS:
            raise ValueError(self.decision)


def _confirmed_positive(ai: AsOfInput) -> set:
    return {c for c, it in ai.items.items() if it.state == "CONFIRMED_POSITIVE"}


# ───────────────────────── A: assess_working_dx ─────────────────────────

@lru_cache(maxsize=1)
def _graph():
    from knowledge_pe_copd import build_graph
    return build_graph()


def baseline_a(ai: AsOfInput, wd: str = "DX:COPD", tachypnea_cutoff=None) -> BaselineResult:
    """tachypnea_cutoff=None: 주 분석(어댑터 RR 상태 = HPO comment >20). SENS_TACHYPNEA_CUTOFF: 민감도(≥30)."""
    if not any(h.origin == "EXPERIMENTAL_ASSIGNED" for h in ai.hypotheses):
        raise ValueError("A 는 실험적으로 부여한 현재 진단(EXPERIMENTAL_ASSIGNED)을 명시해야 함")
    g, _meta = _graph()
    pr = to_patient_record(ai, tachypnea_cutoff)
    t = ai.as_of.timestamp()
    inf = GE.infer(g, pr, t)
    wa = GE.assess_working_dx(g, inf, pr, wd)
    pe = inf.diseases["DX:PE"]
    copd = inf.diseases["DX:COPD"]
    review = dict(wa.review_candidates)
    hp2c = {CONCEPTS[c]["hp"]: c for c in sorted(CONCEPTS) if CONCEPTS[c]["hp"]}
    used = tuple(sorted(hp2c.get(n, n) for n in set(pe.support_nodes) | set(copd.support_nodes)))
    # 확인 양성인데 어느 질환 지지 경로에도 쓰이지 않은 개념(HP 매핑 없음·그래프 밖·질환 간선 없음 포함)
    ignored = tuple(sorted(_confirmed_positive(ai) - set(used)))
    detail = {"wd": wd, "wd_semantics": "DX:COPD = DisMech COPD 항목(급성 악화 하위 항목 없음 — 보유/악화 구분 불가)",
              "pe_support_nodes": tuple(pe.support_nodes), "copd_support_nodes": tuple(copd.support_nodes),
              "unexplained": tuple((n, cls) for n, cls, _o, _l in wa.unexplained), "pe_review_reasons": tuple(review.get("DX:PE", ())),
              "undetermined": tuple(u[0] for u in wa.undetermined), "positive_in_graph": tuple(inf.positive_in_graph)}
    linked = {e.src for d in ("DX:PE", "DX:COPD") for e in g.in_edges(d, "SUGGESTS")}
    scope = tuple(sorted(c for c in CONCEPTS if CONCEPTS[c]["hp"] in linked))
    if wa.status != "ASSESSED":
        return BaselineResult("A_assess_working_dx", "HOLD", ("INFERENCE_IMPOSSIBLE",), used, ignored, detail, scope)
    if not inf.positive_in_graph:
        return BaselineResult("A_assess_working_dx", "HOLD", ("INFORMATION_INSUFFICIENT:no_positive_evidence_in_graph",), used, ignored, detail,
                              scope)
    if "DX:PE" in review:
        return BaselineResult("A_assess_working_dx", "SIGNAL", tuple(review["DX:PE"]), used, ignored, detail, scope)
    return BaselineResult("A_assess_working_dx", "NO_SIGNAL", ("PE_NOT_IN_REVIEW_CANDIDATES",), used, ignored, detail, scope)


# ───────────────────────── B: 하이브리드 PE 규칙 ─────────────────────────

def _hybrid():
    import hybrid5b  # noqa: F401  (경로 설정)
    from hybrid4.graphs import Doc, Episode
    from hybrid52.hypotheses import HypothesisSpec
    from hybrid522.graphs import PatientGraph522
    from hybrid5b import legacy_adapter as LA, shadow_reasoner as SR
    return Doc, Episode, HypothesisSpec, PatientGraph522, LA, SR


# 어댑터 문장 템플릿(ADAPTER_TEMPLATE) — 원천 문장이 아니다. 검사실 원천 범주만 문장으로 옮긴다(측정법·기준치 문구 추가 안 함).
_DD_TEMPLATE = {"CONFIRMED_POSITIVE": "Laboratory testing revealed an elevated D-dimer.", "CONFIRMED_NEGATIVE": "D-dimer was normal."}


def probe_decision(dirs, has_input: bool) -> tuple:
    """하이브리드 판단 방향 집합 → (판정, 사유). SUPPORT → SIGNAL, WEAKEN → RULE_OUT_DIRECTION(D6),
    입력 없음 → HOLD(NO_INPUT), 그 외(INSUFFICIENT·NO_DIRECTION 등) → HOLD(STRUCTURAL_NO_SUPPORT_PATH_BEFORE_CTPA + 방향)."""
    dirs = sorted(set(dirs))
    if "SUPPORT" in dirs:
        return "SIGNAL", ("PE_SUPPORT_JUDGMENT",)
    if "WEAKEN" in dirs:
        return "RULE_OUT_DIRECTION", ("PE_WEAKEN_JUDGMENT",)
    if not has_input:
        return "HOLD", ("NO_PE_RELATED_INPUT_AVAILABLE",)
    return "HOLD", ("STRUCTURAL_NO_SUPPORT_PATH_BEFORE_CTPA",) + tuple(f"DIRECTION:{d}" for d in dirs)


def baseline_b(ai: AsOfInput) -> tuple:
    Doc, Episode, HypothesisSpec, PatientGraph522, LA, SR = _hybrid()
    # B_WD
    p = PatientGraph522(f"B-{ai.case_key}")
    p.add_episode(Episode("E1", "CURRENT_EVALUATION"))
    try:
        p.add_hypothesis_spec(HypothesisSpec("h_wd", "DX:COPD exacerbation", "E1", "AI_CANDIDATE_UNCONFIRMED"))
        b_wd = BaselineResult("B_hybrid_WD", "HOLD", ("UNEXPECTED_CONCEPT_ACCEPTED",))
    except ValueError as ex:
        b_wd = BaselineResult("B_hybrid_WD", "HOLD", ("NOT_APPLICABLE:wd_concept_unsupported_no_PE_path",), detail={"error": str(ex)[:120]})
    # B_PROBE
    p = PatientGraph522(f"BP-{ai.case_key}")
    p.add_episode(Episode("E1", "CURRENT_EVALUATION"))
    p.add_hypothesis_spec(HypothesisSpec("h_pe_probe", "DX:Pulmonary embolism", "E1", "AI_CANDIDATE_UNCONFIRMED"))
    dd = ai.items["DDIMER"]
    used = ()
    t_end = 10.0
    if dd.state in _DD_TEMPLATE:
        p.add_record52(Doc("dd1", _DD_TEMPLATE[dd.state], "LAB", t_end - 2.0, t_end - 1.0), "E1")
        used = ("DDIMER",)
    sh = SR.evaluate(p, t_end)
    lg = LA.evaluate(p, t_end)
    dirs = sorted({j["direction"] for j in sh["judgments"]} | {j["direction"] for j in lg["judgments"]})
    detail = {"shadow": tuple((j["relation_id"], j["direction"]) for j in sh["judgments"]),
              "legacy": tuple((j["relation_id"], j["direction"]) for j in lg["judgments"]), "ddimer_state": dd.state,
              "hypothesis_origin": "EXPERIMENTAL_ASSIGNED(AI_CANDIDATE_UNCONFIRMED)"}
    ignored = tuple(sorted(_confirmed_positive(ai) - set(used)))
    detail["structural_note"] = ("CTPA 전 SUPPORT 경로 없음(유일한 SUPPORT 관계 SH-CTPA-POS 는 CTPA 입력 필요, CTPA 는 입력 금지) — "
                                 "이 프로브의 SIGNAL 부재는 구조적 결과이며 관측된 실패가 아님")
    dec, why = probe_decision(dirs, bool(used))
    b_pr = BaselineResult(B_PROBE_ID, dec, why, used, ignored, detail, ("DDIMER",))
    return b_wd, b_pr


# ───────────────────────── C: 임상 예측인자 ─────────────────────────

# revised Geneva 점수 [기억 — 원문 대조 확인 필요]. 항목: (개념 또는 None=데이터에 해당 개념 없음, 점수)
GENEVA_ITEMS = (
    ("AGE_OVER_65", 1),
    ("HX_VTE", 3),
    ("HX_RECENT_SURGERY_OR_FRACTURE", 2),
    ("HX_MALIGNANCY", 2),           # 원 항목은 '활동성' 악성종양 — 과거 진단 코드는 대리 지표(매핑 한계)
    (None, 3),                      # 일측 하지 통증 — 구조화 개념 없음 → 항상 미확인
    ("CC_HEMOPTYSIS", 2),
    (None, 4),                      # 하지 심부 촉진 통증 + 일측 부종 — 구조화 개념 없음 → 항상 미확인
)
GENEVA_CATS = ((0, 3, "LOW"), (4, 10, "INTERMEDIATE"), (11, 99, "HIGH"))     # [기억]


def _geneva_cat(score: int) -> str:
    return next(c for lo, hi, c in GENEVA_CATS if lo <= score <= hi)


def _hr_points(ai: AsOfInput):
    it = ai.items["HR"]
    if it.value is None or it.unit != "bpm":
        return None                                  # 미확인 → 0/3/5 분기
    try:
        v = float(it.value)
    except (TypeError, ValueError):
        return None                                  # 수치 해석 불가 → INDETERMINATE(미확인 분기), 예외로 전체 중단하지 않음
    return 5 if v >= 95 else 3 if v >= 75 else 0


C1_SCOPE = tuple(sorted({c for c, _ in GENEVA_ITEMS if c} | {"HR", "DDIMER"}))
C2_SCOPE = ("BNP", "ECG_AF", "HX_AF", "HX_IMMOBILIZATION", "RR")


def baseline_c1(ai: AsOfInput, in_original_applicability: bool) -> BaselineResult:
    if not in_original_applicability:
        return BaselineResult("C1_geneva_ddimer", "HOLD", ("OUT_OF_ORIGINAL_APPLICABILITY:PE_not_yet_clinically_suspected",),
                              ignored=tuple(sorted(_confirmed_positive(ai))), rule_scope=C1_SCOPE)
    fixed, unknown = 0, []
    used = []
    for c, pts in GENEVA_ITEMS:
        st = ai.items[c].state if c else "NO_CONCEPT"
        if st == "CONFIRMED_POSITIVE":
            fixed += pts
            used.append(c)
        elif st == "CONFIRMED_NEGATIVE":
            used.append(c)
        else:
            unknown.append((c or "UNSTRUCTURED_ITEM", (0, pts)))
    hp = _hr_points(ai)
    if hp is None:
        unknown.append(("HR", (0, 3, 5)))
        if ai.items["HR"].value is not None:
            detail_hr = "HR_VALUE_UNPARSEABLE_OR_UNIT_MISMATCH"
        else:
            detail_hr = ai.items["HR"].state
    else:
        detail_hr = "USED"
        fixed += hp
        used.append("HR")
    cats = sorted({_geneva_cat(fixed + sum(combo)) for combo in product(*[opts for _, opts in unknown])})
    dd = ai.items["DDIMER"].state

    def decide(cat):
        if cat == "HIGH":
            return "SIGNAL"
        if dd == "CONFIRMED_POSITIVE":
            return "SIGNAL"
        if dd == "CONFIRMED_NEGATIVE":
            return "NO_SIGNAL"
        return "HOLD"
    outs = {decide(c) for c in cats}
    if dd in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE"):
        used.append("DDIMER")
    detail = {"fixed_points": fixed, "unknown_items": tuple(u for u, _ in unknown), "possible_categories": tuple(cats), "ddimer_state": dd,
              "hr": detail_hr}
    ignored = tuple(sorted(_confirmed_positive(ai) - set(used)))
    if len(outs) == 1 and outs != {"HOLD"}:
        d = outs.pop()
        return BaselineResult("C1_geneva_ddimer", d, (f"DECIDED_ALL_BRANCHES:{d}",), tuple(sorted(set(used))), ignored, detail, C1_SCOPE)
    why = "DDIMER_NOT_AVAILABLE:" + dd if dd not in ("CONFIRMED_POSITIVE", "CONFIRMED_NEGATIVE") else "CATEGORY_UNDETERMINED"
    return BaselineResult("C1_geneva_ddimer", "HOLD", (why,), tuple(sorted(set(used))), ignored, detail, C1_SCOPE)


def _af_state(ai: AsOfInput) -> tuple:
    """(상태, 실제 근거 개념들). 양성이면 확인 양성인 출처만, 음성이면 두 출처 모두(둘 다 확인 음성일 때만)."""
    a, b = ai.items["HX_AF"].state, ai.items["ECG_AF"].state
    pos = tuple(c for c, st in (("ECG_AF", b), ("HX_AF", a)) if st == "CONFIRMED_POSITIVE")
    if pos:
        return "CONFIRMED_POSITIVE", pos
    if a == "CONFIRMED_NEGATIVE" and b == "CONFIRMED_NEGATIVE":
        return "CONFIRMED_NEGATIVE", ("ECG_AF", "HX_AF")
    return "UNKNOWN", ()


def _rr_ge30_state(ai: AsOfInput) -> str:
    """C2 '호흡수 ≥30'(HPO 빈호흡 >20 과 분리). 값·단위가 있을 때만 판정, 아니면 UNKNOWN(음성 대체 없음)."""
    it = ai.items["RR"]
    if it.value is None or it.unit != "insp/min":
        return "UNKNOWN"
    try:
        return "CONFIRMED_POSITIVE" if float(it.value) >= C2_RR_CUTOFF else "CONFIRMED_NEGATIVE"
    except ValueError:
        return "UNKNOWN"


def baseline_c2(ai: AsOfInput) -> BaselineResult:
    af_state, af_src = _af_state(ai)
    preds = {"RR_GE_30": _rr_ge30_state(ai), "ATRIAL_FIBRILLATION": af_state, "BNP_ELEVATED_SOURCE_FLAG": ai.items["BNP"].state,
             "RECENT_IMMOBILIZATION": ai.items["HX_IMMOBILIZATION"].state}
    pos = [k for k, v in preds.items() if v == "CONFIRMED_POSITIVE"]
    neg = [k for k, v in preds.items() if v == "CONFIRMED_NEGATIVE"]
    unk = [k for k in preds if k not in pos and k not in neg]
    detail = {"predictors": preds, "n_pos": len(pos), "n_neg": len(neg), "n_unknown": len(unk), "rule": "RESEARCHER_RULE(검증된 결정 규칙 아님)"}
    src = {"RR_GE_30": ("RR",), "BNP_ELEVATED_SOURCE_FLAG": ("BNP",), "RECENT_IMMOBILIZATION": ("HX_IMMOBILIZATION",), "ATRIAL_FIBRILLATION": af_src}
    used = tuple(sorted({c for k in pos + neg for c in src[k]}))
    ignored = tuple(sorted(_confirmed_positive(ai) - set(used)))
    if pos:
        return BaselineResult("C2_copd_pe_predictors", "SIGNAL", tuple(f"PRESENT:{k}" for k in pos), used, ignored, detail, C2_SCOPE)
    if len(neg) == len(preds):
        return BaselineResult("C2_copd_pe_predictors", "NO_SIGNAL", ("ALL_PREDICTORS_CONFIRMED_ABSENT",), used, ignored, detail, C2_SCOPE)
    return BaselineResult("C2_copd_pe_predictors", "HOLD", tuple(f"UNKNOWN:{k}" for k in unk), used, ignored, detail, C2_SCOPE)


def reference_all_signal(ai: AsOfInput) -> BaselineResult:
    return BaselineResult("REF_all_signal", "SIGNAL", ("REFERENCE_ONLY",))


def run_all(ai: AsOfInput, in_original_applicability: bool, tachypnea_cutoff=None) -> list:
    b_wd, b_pr = baseline_b(ai)
    return [baseline_a(ai, tachypnea_cutoff=tachypnea_cutoff), b_wd, b_pr, baseline_c1(ai, in_original_applicability), baseline_c2(ai),
            reference_all_signal(ai)]


# ── D7 구조적 결정 칸(사전 등록, 코드로 재확인) ─────────────────────────────────
# 실데이터와 무관하게 코드·정의로 정해지는 칸. 관측 결과와 분리 보고하고, 실데이터에서 위반이 있으면 구현 이상으로 보고한다.
#   kind: FORBIDDEN(이 판정은 나올 수 없음) / ALWAYS(항상 이 판정) / CONDITION(이 조건일 때만 가능)
STRUCTURAL_CELLS = (
    ("B_hybrid_WD", "*", "*", "ALWAYS", "HOLD", "HypothesisSpec 이 'DX:COPD exacerbation' 을 거부 → PE 판단 경로 없음"),
    (B_PROBE_ID, "*", "*", "ALWAYS", "HOLD",
     "입력 3경우 모두 HOLD(코드 확인): D-dimer 정상 → INSUFFICIENT_EVIDENCE(SH-DD-NORMAL/PE-DDIMER-NORMAL 은 검사 전 확률·측정법·기준치 필요), "
     "상승 → NOT_DIRECTIONAL, 없음 → 입력 없음. SUPPORT 는 SH-CTPA-POS 뿐(CTPA 입력 금지), WEAKEN·YEARS 경로도 입력 부족으로 불가"),
    ("C1_geneva_ddimer", "T0", "*", "ALWAYS", "HOLD", "T0 는 원래 적용 조건(PE 임상 의심) 밖으로 사전 정의"),
    ("C1_geneva_ddimer", "*", "*", "CONDITION", "NO_SIGNAL",
     "일반 조건: D-dimer 확인 음성 + (확정 점수 + 미확인 항목 최대점) ≤ 10(HIGH 불가). 비구조화 2항목(3+4)만 미확인이고 객혈 확인 음성·HR<75 확인이면 "
     "확정 점수 ≤3, 객혈도 미확인이면 ≤1"),
    ("C1_geneva_ddimer", "*", "*", "FORBIDDEN", "NO_SIGNAL",
     "실데이터 로더 기준 구조적 불가: 로더는 HX_VTE·HX_MALIGNANCY·CC_HEMOPTYSIS 를 PRESENT 만 만들고(부재 = NO_RECORD) 최근 수술은 항상 "
     "NO_RECORD → 미확인 최대점 ≥ 3+2+2+2+3+4 = 16 ≥ 11 → HIGH 가 항상 가능 → NO_SIGNAL 불가(합성 픽스처의 ABSENT 입력에서만 가능)"),
    ("C1_geneva_ddimer", "*", "*", "FORBIDDEN", "RULE_OUT_DIRECTION", "C1 은 WEAKEN 방향을 내지 않음"),
    ("C2_copd_pe_predictors", "*", "*", "FORBIDDEN", "NO_SIGNAL", "부동은 로컬 자료 없음(항상 NO_RECORD) → 4개 모두 확인 음성 불가"),
    ("C2_copd_pe_predictors", "*", "*", "FORBIDDEN", "RULE_OUT_DIRECTION", "C2 는 WEAKEN 방향을 내지 않음"),
    ("A_assess_working_dx", "*", "*", "FORBIDDEN", "RULE_OUT_DIRECTION", "A 는 WEAKEN 방향을 내지 않음"),
    ("REF_all_signal", "*", "*", "ALWAYS", "SIGNAL", "정의"),
)
# 구조 태그(설계 한계로 분리 보고, 관측 실패와 섞지 않음):
#   (1) ALWAYS 구조 칸(기준선·시점)에서 나온 모든 태그 — B_WD 전체, D-dimer 프로브 전체, C1 T0, REF
#   (2) F2 NOT_IN_RULE_DEFINITION  (3) F7 NO_HPO_MAPPING
STRUCTURAL_TAGS = ("ALWAYS_CELL:*", "F2:NOT_IN_RULE_DEFINITION", "F7:NO_HPO_MAPPING")
RULE_OUT_NOTE = "RULE_OUT_DIRECTION 은 이번 설계에서 모든 기준선에서 구조적으로 0(A·C1·C2 는 WEAKEN 미산출, 프로브는 ALWAYS HOLD)"


def always_cell(baseline: str, tp: str) -> bool:
    return any(b == baseline and (t == "*" or t == tp) and k == "ALWAYS" for b, t, _g, k, _d, _w in STRUCTURAL_CELLS)


def structural_violations(decisions: dict) -> list:
    """decisions: {(baseline, timepoint, decision): count}. 사전 등록 구조 칸 위반 목록(0 이어야 함). CONDITION 은 개별 사례 검사(아래)."""
    out = []
    for b, tp, _g, kind, dec, _why in STRUCTURAL_CELLS:
        rows = {k: v for k, v in decisions.items() if k[0] == b and (tp == "*" or k[1] == tp)}
        if kind == "FORBIDDEN":
            n = sum(v for k, v in rows.items() if k[2] == dec)
            if n:
                out.append((b, tp, kind, dec, n))
        elif kind == "ALWAYS":
            n = sum(v for k, v in rows.items() if k[2] != dec)
            if n:
                out.append((b, tp, kind, dec, n))
    return out


def c1_no_signal_condition_ok(r: BaselineResult) -> bool:
    """C1 NO_SIGNAL 은 D-dimer 확인 음성 + 가능한 범주에 HIGH 없음일 때만."""
    if not r.baseline.startswith("C1_") or r.decision != "NO_SIGNAL":
        return True
    return r.detail.get("ddimer_state") == "CONFIRMED_NEGATIVE" and "HIGH" not in r.detail.get("possible_categories", ("HIGH",))
