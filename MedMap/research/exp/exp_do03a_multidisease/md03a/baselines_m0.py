"""M0 기준선 — 실제 존재하는 기존 코드를 무수정 호출한다(입력 변환 어댑터만 03A).

M0a (주 기준선, '현 MedMap 연구 엔진 그대로')
  함수  : exp_do01_overshadowing/do01_baselines.baseline_a(ai, wd="DX:COPD")  → 내부에서 graph_engine.infer + assess_working_dx(무수정)
  지식  : knowledge_pe_copd.build_graph() (DisMech PE·COPD phenotypes, commit eaa5fe99)
  입력  : 01A asof_adapter.AsOfInput + Hypothesis("COPD", EXPERIMENTAL_ASSIGNED) — 현재 진단을 실험적으로 부여해야 함
  출력  : SIGNAL / NO_SIGNAL / HOLD (+ reasons, used, ignored). SIGNAL = DX:PE 가 review_candidates 에 있음
  적용  : COPD 기록이 있는 사례만(현재 진단 = COPD 가 전제). COPD 기록 없는 사례는 NOT_RUN(엔진에 현재 진단이 필요)
M0b (가장 강한 기존 연구 기준선): 01B coexistence_audit.audit(asof, chronic, kb=relations.yaml) — 02B to_m3_inputs 로 같은 KG 입력
  출력  : COEXISTENCE_REVIEW / NO_ADDITIONAL_SIGNAL / HOLD_INSUFFICIENT_EVIDENCE / HOLD_MISSING_INFORMATION / NOT_APPLICABLE
M0c (선행기술 대표): 01B baseline_m4_pct(PCT 최소 덮개) — COPD 기록 있는 사례만(COPD 를 해에 고정하는 설계)
제품 DiagnosisEngine(~/medmap/medmap/diagnosis.py): DDXPlus 질문 공간(E_xx) + 학습된 분류기 확률(softmax) — 아래 PRODUCT_CHECK 참조.
코드 SHA 는 실행 시 계산해 결과에 남긴다(code_shas()).
"""
from __future__ import annotations

import hashlib

from . import _paths

CODE_FILES = {
    "graph_engine.py": _paths.GE_DIR / "graph_engine.py",
    "do01_baselines.py": _paths.D01A / "do01_baselines.py",
    "asof_adapter.py": _paths.D01A / "asof_adapter.py",
    "knowledge_pe_copd.py": _paths.D01A / "knowledge_pe_copd.py",
    "coexistence_audit.py": _paths.D01B / "coexistence_audit.py",
    "baseline_m1.py": _paths.D01B / "baseline_m1.py",
    "knowledge_loader.py": _paths.D01B / "knowledge_loader.py",
    "relations.yaml": _paths.D01B / "knowledge" / "relations.yaml",
    "patient_kg.py(02B)": _paths.D02B / "ontology" / "patient_kg.py",
    "product diagnosis.py(worktree)": _paths.EXP.parent / "medmap" / "diagnosis.py",
}

PRODUCT_CHECK = {
    "engine": "medmap.diagnosis.DiagnosisEngine.diagnose(state) (worktree 사본 = ~/medmap 사본 diff 없음 확인)",
    "input_space": "DDXPlus release_evidences.json 223 문항(E_xx: 이진·범주·다중) + 나이·성별 — 활력징후(SpO2·HR·RR)·검사(D-dimer·BNP) 입력 칸 없음",
    "related_items_present": "E_123/E_31 COPD 보유, E_72 COPD 악화 과거, E_66 호흡곤란, E_201 기침, E_45 객혈, E_220 흡기 시 통증, "
                             "E_109 과거 DVT, E_196 최근 수술, E_34 활성 암, E_151/E_152 부종(부위) — 문항 텍스트 확인(문항 메타데이터만 열람)",
    "output": "학습 분류기 predict_proba — 상호배타 클래스 확률 분포(합 1). 두 질병 '동시 유지' 상태·질병별 근거·출처 출력 없음",
    "accepts_copd_pe_synthetic": "부분적: 문항 공간에 COPD 보유·PE 관련 문항이 있어 형식상 입력 가능하나, (1) 03A 개념→E_xx 매핑이 존재하지 않음(새 매핑 작성 = "
                                 "새 지식 생성), (2) 검사·활력 소견 입력 불가, (3) 단일 라벨 확률 출력이라 §6 표준 출력·비배타 상태로 변환 불가, "
                                 "(4) 모델 파일(pickle) 로드는 이번 세션 권한에서 거부됨 → 클래스 목록 미확인",
    "decision": "M0 로 사용하지 않음(NOT_COMPARABLE_INPUT_OUTPUT). 연구 기준선 M0a/M0b/M0c 를 M0 후보로 명시",
}


def sha256(p) -> str:
    try:
        with open(p, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return "MISSING"


def code_shas() -> dict:
    return {k: sha256(v) for k, v in CODE_FILES.items()}


def _asof_with_wd(asof, wd_text: str = "COPD"):
    import asof_adapter as A
    return A.AsOfInput(asof.case_key, asof.as_of, dict(asof.items), (A.Hypothesis(wd_text, "EXPERIMENTAL_ASSIGNED"),), dict(asof.audit))


def run_m0(store, kg) -> dict:
    """같은 환자 KG → M0a/M0b/M0c. 반환은 결정·사유만(직렬화 가능)."""
    import coexistence_audit as M3
    import knowledge_loader as KL
    import do01_baselines as B01
    import baseline_m1 as BM
    from ontology.patient_kg import to_m3_inputs
    m = to_m3_inputs(store, kg)
    kb = KL.load_relations()
    out = {"chronic_present": m.chronic.present, "unused_patient_info": list(m.unused)}
    r = M3.audit(m.asof, m.chronic, kb, extra_items=m.extra_items)
    out["M0b"] = {"decision": r.decision, "reasons": list(r.reasons), "residual": {k: v for k, v in r.by_class().items() if v},
                  "alt_groups": [sorted(g) for g in r.alt_groups], "review_basis": r.review_basis}
    if m.chronic.present:
        a = B01.baseline_a(_asof_with_wd(m.asof))
        out["M0a"] = {"decision": a.decision, "reasons": list(a.reasons), "used": list(a.used), "ignored": list(a.ignored),
                      "unexplained": [list(x) for x in a.detail.get("unexplained", ())]}
        c = BM.baseline_m4_pct(m.asof, kb, exacerbation_hypothesis=m.chronic.exacerbation_origin is not None)
        out["M0c"] = {"decision": c["decision"], "reasons": list(c["reasons"])}
    else:
        out["M0a"] = {"decision": "NOT_RUN", "reasons": ["NO_WORKING_DIAGNOSIS(현재 진단 COPD 전제 — COPD 기록 없음)"]}
        out["M0c"] = {"decision": "NOT_RUN", "reasons": ["PCT 기준선은 COPD 를 해에 고정하는 설계"]}
    return out


def m0_pe_visible(m0: dict, which: str) -> str:
    """M0 결과의 PE 표시 범주: REVIEW(검토 신호) / HOLD(보류로 표시) / NOT_SHOWN / NOT_RUN."""
    d = m0[which]["decision"]
    if d == "NOT_RUN":
        return "NOT_RUN"
    if d in ("SIGNAL", "COEXISTENCE_REVIEW"):
        return "REVIEW"
    if which == "M0b" and d.startswith("HOLD"):
        return "HOLD"
    if which == "M0b" and d == "NOT_APPLICABLE":
        return "NOT_SHOWN"
    if which in ("M0a", "M0c") and d == "HOLD":
        return "NOT_SHOWN"          # 01A A·PCT 의 HOLD 는 '정보 부족·미덮개'로 PE 를 후보로 보이지 않음(원 엔진 출력에 PE 없음)
    return "NOT_SHOWN"
