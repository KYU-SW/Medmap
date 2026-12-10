"""EXP-DO-01B PHASE 9 실행기 — 01A DEV 사례에 사전 고정 알고리즘을 탐색적으로 재적용(독립 평가 아님).
모드
  --dry-run       : 합성 사례(01A synthetic_cases)로 전체 경로 실행. 파일을 쓰지 않는다(지식은 합성 픽스처).
  --real RUN_ID   : 01A 로더(real_cases, 읽기 전용 import)로 같은 DEV 코호트를 다시 만들어 M0·M1(주·민감도 2)·M3·M4 를 적용한다.
                    조건: DO01B_APPROVED=1, RG manifest(EXP-DO-01B) review_status == RUN, FREEZE.json 의 사전 고정 SHA 와 현재 코드·지식 SHA 일치,
                    knowledge/relations.yaml 스키마 통과, 같은 RUN_ID 출력 없음. provenance.py 증적 기록 필수.
출력(실데이터): 봉인 ~/medmap_exp_do01b_sealed/<RUN_ID>/reapply_sealed.json(600) + provenance.json(600). **공개 파일은 만들지 않는다.**
사전 고정: 모든 실데이터 실행은 보고한다. 첫 실행(FIRST_RUN)이 주 결과다(재실행은 보조, 결과를 보고 재실행해 주 결과를 바꾸지 않음).
C1·C2 는 재계산하지 않고 01A 봉인 집계값을 인용한다(비교 B).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXP / "exp_do01_overshadowing"))
import asof_adapter as A  # noqa: E402
import baseline_m1 as M1  # noqa: E402
import coexistence_audit as M3  # noqa: E402
import knowledge_loader as KL  # noqa: E402
import provenance as PV  # noqa: E402
import run_dev_pilot as P01  # noqa: E402  (01A 로더·코호트 규칙·시점 정의 — 읽기 전용 재사용)

SEALED = Path.home() / "medmap_exp_do01b_sealed"
RG = EXP.parent / ".research-guardian/experiments"
MANIFEST = RG / "EXP-DO-01B/manifest.yaml"
SEALED_01A = Path.home() / "medmap_exp_do01_sealed" / "do01a_dev_20261123_2351" / "pilot_sealed.json"
LOCK_01A = RG / "EXP-DO-01A/protocol.lock.json"
FREEZE = HERE / "FREEZE.json"
# 판정에 영향을 주는 코드(사전 고정 SHA 대상) — 01B·01A·재사용 엔진
DECISION_CODE = [HERE / f for f in ("run_do01b_reapply.py", "coexistence_audit.py", "baseline_m1.py", "knowledge_loader.py", "provenance.py")] + \
    [EXP / "exp_do01_overshadowing" / f for f in ("run_dev_pilot.py", "asof_adapter.py", "do01_baselines.py", "do01_failure_types.py",
                                                    "knowledge_pe_copd.py")] + \
    [EXP / "exp01b_graph_engine/graph_engine.py", EXP / "exp01b_graph_engine/knowledge_real_kg.py", EXP / "main_ai/common/evidence_graph.py",
     EXP / "medmap_final_demo/medmap_demo/events.py", EXP / "medmap_final_demo/medmap_demo/replay.py",
     EXP / "hybrid_reassessment_v5_2a1/hybrid521/lineage.py"]
# 판정에 영향을 주는 로컬 지식 파일(사전 고정 SHA 대상): DisMech PE·COPD(M0·M1 그래프), HPO(개념 이름·IS_A 로드)
KNOWLEDGE_FILES = [Path.home() / "medmap/data/dismech/raw/dismech/kb/disorders/Pulmonary_Embolism.yaml",
                   Path.home() / "medmap/data/dismech/raw/dismech/kb/disorders/Chronic_Obstructive_Pulmonary_Disease.yaml",
                   Path.home() / "medmap/data/hpo/hp.obo"]
CODE_FILES = DECISION_CODE
# 01B protocol.lock.json 은 rg.py 가 RUN 기록 시 생성한다(01A 에서 확인: 'FROZEN … protocol.lock.json'). RUN 전에는 없고, 실행기는 RUN 일 때만
# 실행되므로 provenance 가 실행 시점에 존재·SHA 를 확인한다(없으면 integrity MISSING → 해석 BLOCKED).
PROTOCOL_FILES = [HERE / "PROTOCOL.md", MANIFEST, RG / "EXP-DO-01B/protocol.lock.json", KL.RELATIONS_PATH, SEALED_01A, LOCK_01A, FREEZE] + KNOWLEDGE_FILES
INPUT_FILES = [P01.EXTPE, P01.RAD, P01.ED, P01.H / "admissions.csv.gz", P01.H / "diagnoses_icd.csv.gz", P01.H / "patients.csv.gz",
               P01.H / "d_labitems.csv.gz", P01.H / "labevents.csv.gz"]
CHRONIC = M3.ChronicContext(present=True, present_evidence="cohort_eligibility:prior_COPD_code_available_before_arrival",
                            exacerbation_origin="EXPERIMENTAL_ASSIGNED")
METHODS = ("M0", "M1", "M1_SENS_SHARED_COPD", "M1_SENS_UNGRADED", "M3", "M4")
NOT_EVALUABLE = {"M5_NOISY_OR": "출처 있는 확률 매개변수 없음(합성 sweep 시연만)", "ABEL": "정량 범위 지식 없음", "RICHENS_2020": "확률 모델 없음"}
NARROW = {"M0": ("SIGNAL",), "M1": ("SIGNAL",), "M4": ("SIGNAL",), "M3": ("COEXISTENCE_REVIEW",)}
BROAD_EXTRA = {"M0": ("HOLD",), "M1": ("HOLD",), "M4": ("HOLD",), "M3": ("HOLD_MISSING_INFORMATION", "HOLD_INSUFFICIENT_EVIDENCE")}


def sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def freeze_state() -> dict:
    """사전 고정 대상 SHA: 판정 코드 전체, relations.yaml, V1_TABLE(구조화 변환표) 내용."""
    return {"decision_code": {str(p.relative_to(EXP)): sha_file(p) for p in DECISION_CODE},
            "knowledge_files": {p.name: sha_file(p) for p in KNOWLEDGE_FILES},
            "relations_yaml": sha_file(KL.RELATIONS_PATH),
            "v1_table": hashlib.sha256(json.dumps(KL.V1_TABLE, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()}


def freeze_check() -> list:
    """FREEZE.json 과 현재 상태가 다르면 차이 목록(비면 일치)."""
    if not FREEZE.exists():
        return ["FREEZE.json 없음"]
    want, have = json.loads(FREEZE.read_text(encoding="utf-8")), freeze_state()
    diff = [f"code:{k}" for k in sorted(set(want["decision_code"]) | set(have["decision_code"]))
            if want["decision_code"].get(k) != have["decision_code"].get(k)]
    diff += [f"knowledge:{k}" for k in sorted(set(want.get("knowledge_files", {})) | set(have["knowledge_files"]))
             if want.get("knowledge_files", {}).get(k) != have["knowledge_files"].get(k)]
    diff += [k for k in ("relations_yaml", "v1_table") if want.get(k) != have.get(k)]
    return diff


def _m3_dict(r) -> dict:
    return {"decision": r.decision, "reasons": list(r.reasons), "review_basis": r.review_basis,
            "residual": [[x.concept, x.cls, x.state, list(x.relation_ids)] for x in r.residual], "missing_levels": r.missing_levels(),
            "risk_factors": [list(x) for x in r.risk_factors], "hypotheses": r.hypotheses, "n_alt_groups": len(r.alt_groups),
            "context_concepts": [x.concept for x in r.residual if x.context_relation_ids]}


def evaluate_case_01b(case: dict, kb) -> dict:
    out = {"label": case["label"], "exac_subgroup": case["exac_subgroup"], "label_subtype": case.get("label_subtype"),
           "prior_vte_band": (case.get("confounders") or {}).get("prior_vte"), "timepoints": {}}
    t0 = min(case["intime"] + P01.T0_OFFSET, case["t1"])
    for name, t in (("T0", t0), ("T1", case["t1"])):
        ai = A.build_asof(case["key"], case["rows"], t, P01.HYP, reference_available_at=case["ref_available_at"], vital_rule="WORST")
        m0 = M1.baseline_m0(ai)
        m1 = M1.baseline_m1(ai, kb)
        m1s = M1.baseline_m1(ai, kb, shared_to="COPD")
        m1u = M1.baseline_m1(ai, kb, edge_class=None)
        m4 = M1.baseline_m4_pct(ai, kb)
        m3 = M3.audit(ai, CHRONIC, kb)
        out["timepoints"][name] = {
            "M0": m0.decision, "M1": m1["decision"], "M1_SENS_SHARED_COPD": m1s["decision"], "M1_SENS_UNGRADED": m1u["decision"],
            "M3": m3.decision, "M4": m4["decision"],
            "detail": {"M0": {"reasons": list(m0.reasons), "pe_support_nodes": list(m0.detail.get("pe_support_nodes", ()))},
                       "M1": {"reasons": list(m1["reasons"]), "pe_support_nodes": list(m1["pe_support_nodes"])},
                       "M1_SENS_SHARED_COPD": {"reasons": list(m1s["reasons"])}, "M1_SENS_UNGRADED": {"reasons": list(m1u["reasons"])},
                       "M4": {k: list(v) if isinstance(v, tuple) else v for k, v in m4.items()}, "M3": _m3_dict(m3)},
            "concept_states": {c: it.state for c, it in ai.items.items()},
            "audit": {k: v for k, v in ai.audit.items() if isinstance(v, int) and not isinstance(v, bool)},
        }
    return out


def _groups(e) -> list:
    return [e["label"]] + (["PE_NEG_EXAC"] if e["label"] == "PE_NEG" and e["exac_subgroup"] else [])


def operating_points(evals: list, tp: str = "T1") -> dict:
    """방법별 동작점(PE_POS k/n, PE_NEG k/n) — 좁은 경고(SIGNAL|COEXISTENCE_REVIEW)·넓은 경고(+보류). NOT_APPLICABLE 별도. 비율·CI 없음."""
    n = {g: sum(1 for e in evals if g in _groups(e)) for g in ("PE_POS", "PE_NEG", "PE_NEG_EXAC")}
    out = {}
    for m in ("M0", "M1", "M3", "M4"):
        row = {}
        for g in ("PE_POS", "PE_NEG", "PE_NEG_EXAC"):
            ds = [e["timepoints"][tp][m] for e in evals if g in _groups(e)]
            row[g] = {"n": n[g], "narrow_k": sum(d in NARROW[m] for d in ds), "broad_k": sum(d in NARROW[m] + BROAD_EXTRA[m] for d in ds),
                      "not_applicable_k": sum(d == "NOT_APPLICABLE" for d in ds)}
        out[m] = row
    return out


RESOLUTION_NOTE = "PE_POS 1명 = 10%p(n=10), 0/10 정확 95% 상한 30.8%(양측; 단측 25.9%), PE_NEG 1명 ≈ 0.6%p(n=168)"


def compare_points(a: dict, b: dict, kind: str) -> str:
    """사전 고정 규칙(검정 아님 — 동작점 우세의 기술): PE_POS 경고 수 ≥ 이고 PE_NEG 경고 수 ≤(하나는 엄격)이면 A 의 동작점 우세,
    반대면 B 의 동작점 우세, 같으면 동일 동작점, 교차하면 비교 불가. 차이 명수(ΔPE_POS, ΔPE_NEG = A − B)를 함께 표기."""
    pa, pb = a["PE_POS"][f"{kind}_k"], b["PE_POS"][f"{kind}_k"]
    na, nb = a["PE_NEG"][f"{kind}_k"], b["PE_NEG"][f"{kind}_k"]
    d = f"(ΔPE_POS={pa - pb:+d}명, ΔPE_NEG={na - nb:+d}명; 검정 없음)"
    if (pa, na) == (pb, nb):
        return "SAME_OPERATING_POINT" + d
    if pa >= pb and na <= nb:
        return "A_OPERATING_POINT_DOMINANCE_NO_TEST" + d
    if pb >= pa and nb <= na:
        return "B_OPERATING_POINT_DOMINANCE_NO_TEST" + d
    return "NOT_COMPARABLE_CROSSING" + d


def crosstab(evals: list, a: str, b: str, tp: str = "T1", group: str | None = None, tp_b: str | None = None) -> dict:
    t = collections.Counter()
    for e in evals:
        if group and group not in _groups(e):
            continue
        t[f"{e['timepoints'][tp][a]}x{e['timepoints'][tp_b or tp][b]}"] += 1
    return dict(t)


def aggregate(evals: list) -> dict:
    n = {g: sum(1 for e in evals if g in _groups(e)) for g in ("PE_POS", "PE_NEG", "PE_NEG_EXAC")}
    agg = {"n_cases": n, "resolution": RESOLUTION_NOTE, "note": "탐색적 재적용(01A 개발 데이터) — 독립 평가 아님. 검정·CI 없음. 봉인 전용. PE_NEG_EXAC ⊂ PE_NEG(합산 금지). "
                                 "PE_NEG 경고는 k/168 로만 표기(위양성률·특이도·PPV 명칭 금지)",
           "decisions": {}, "operating_points": {}, "comparisons_T1": {}, "primary_cells_T1": {}, "crosstabs": {}, "m3_missing_levels": {},
           "m3_single_item_review": {}, "not_evaluable": NOT_EVALUABLE}
    for tp in ("T0", "T1"):
        dc = collections.Counter()
        for e in evals:
            for g in _groups(e):
                for m in METHODS:
                    dc[f"{m}|{g}|{e['timepoints'][tp][m]}"] += 1
        agg["decisions"][tp] = dict(dc)
        agg["operating_points"][tp] = operating_points(evals, tp)
        ml = collections.Counter()
        for e in evals:
            lv = e["timepoints"][tp]["detail"]["M3"]["missing_levels"]
            for g in _groups(e):
                ml[f"{g}|CONTRACT_ONLY"] += bool(lv["CONTRACT"]) and not lv["CASE"]
                ml[f"{g}|ANY_CASE_LEVEL"] += bool(lv["CASE"])
        agg["m3_missing_levels"][tp] = dict(ml)
        agg["m3_single_item_review"][tp] = {g: sum(1 for e in evals if g in _groups(e) and
                                                   e["timepoints"][tp]["detail"]["M3"]["review_basis"] == "SINGLE_SCORE_ITEM_ONLY")
                                            for g in n}
    op = agg["operating_points"]["T1"]
    for a, b in (("M0", "M3"), ("M1", "M3"), ("M4", "M3"), ("M0", "M1")):
        agg["comparisons_T1"][f"{a}_vs_{b}"] = {k: compare_points(op[a], op[b], k) for k in ("narrow", "broad")}
        if "M3" in (a, b):   # M3 넓은 경고 = 군 전체(구조, PROTOCOL §0) → 넓은 정의 비교는 기록만, 해석 안 함
            agg["comparisons_T1"][f"{a}_vs_{b}"]["broad"] += " [NOT_INTERPRETED: M3 넓은 경고는 구조적으로 군 전체]"
    for g in ("PE_POS", "PE_NEG", "PE_NEG_EXAC"):
        agg["crosstabs"][f"T1|M0xM3|{g}"] = crosstab(evals, "M0", "M3", group=g)
        agg["crosstabs"][f"T1|M1xM3|{g}"] = crosstab(evals, "M1", "M3", group=g)
        agg["crosstabs"][f"T1|M4xM3|{g}"] = crosstab(evals, "M4", "M3", group=g)
        agg["crosstabs"][f"T1|M0xM1|{g}"] = crosstab(evals, "M0", "M1", group=g)
        agg["crosstabs"][f"M3_T0xT1|{g}"] = crosstab(evals, "M3", "M3", tp="T0", tp_b="T1", group=g)
    hold_neg = sum(1 for e in evals if e["label"] == "PE_NEG" and e["timepoints"]["T1"]["M3"] == "HOLD_MISSING_INFORMATION")
    # 주 칸(사전 고정): 좁은 경고 불일치 2칸 — (가) M0 SIGNAL × M3 비검토, (나) M0 비SIGNAL(NO_SIGNAL·HOLD 포함 — M0 HOLD 는 '비SIGNAL'로 귀속) × M3 검토
    def dis(g, m0sig, m3rev):
        return sum(1 for e in evals if g in _groups(e) and (e["timepoints"]["T1"]["M0"] == "SIGNAL") == m0sig
                   and (e["timepoints"]["T1"]["M3"] == "COEXISTENCE_REVIEW") == m3rev)
    agg["primary_cells_T1"] = {
        **{f"{g}|M0_SIGNAL_x_M3_NOT_REVIEW": f"{dis(g, True, False)}/{n[g]}" for g in ("PE_POS", "PE_NEG")},
        **{f"{g}|M0_NOT_SIGNAL_x_M3_REVIEW": f"{dis(g, False, True)}/{n[g]}" for g in ("PE_POS", "PE_NEG")},
        "PE_NEG_M3_HOLD_MISSING": f"{hold_neg}/{n['PE_NEG']}", "PE_NEG_M3_HOLD_MISSING_MAJORITY": hold_neg * 2 > n["PE_NEG"],
    }
    # 제2 동치 점검(PROTOCOL §0): M4 SIGNAL ⇔ 객혈 확인 양성 ⇔ M3 COEXISTENCE_REVIEW → T1 M4×M3 좁은 불일치는 0 이어야 함(아니면 구현 이상)
    agg["equivalence_check_T1"] = {
        "M4_SIGNAL_vs_M3_REVIEW_disagree": sum(1 for e in evals if (e["timepoints"]["T1"]["M4"] == "SIGNAL") != (e["timepoints"]["T1"]["M3"] == "COEXISTENCE_REVIEW")),
        "M3_REVIEW_vs_hemoptysis_disagree": sum(1 for e in evals if (e["timepoints"]["T1"]["M3"] == "COEXISTENCE_REVIEW")
                                                 != (e["timepoints"]["T1"].get("concept_states", {}).get("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE")),
        "M4_split_T1": {g: dict(collections.Counter(e["timepoints"]["T1"]["M4"] for e in evals if g in _groups(e))) for g in n}}
    # 객혈 hit·공존(기술): 군별 객혈 확인 양성 수, 그중 HX_MALIGNANCY 확인 양성 공존 수
    agg["hemoptysis_T1"] = {g: {"hits": sum(1 for e in evals if g in _groups(e) and e["timepoints"]["T1"].get("concept_states", {}).get("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE"),
                                "with_HX_MALIGNANCY": sum(1 for e in evals if g in _groups(e)
                                                          and e["timepoints"]["T1"].get("concept_states", {}).get("CC_HEMOPTYSIS") == "CONFIRMED_POSITIVE"
                                                          and e["timepoints"]["T1"].get("concept_states", {}).get("HX_MALIGNANCY") == "CONFIRMED_POSITIVE")}
                            for g in n}
    # 과거 VTE 시점 구간 × 군 × 방법(T1) — 같은 에피소드 가능성(≤30일) 확인용 기술 칸
    pv = collections.Counter()
    for e in evals:
        for g in _groups(e):
            for m in ("M0", "M1", "M3", "M4"):
                pv[f"{g}|{e.get('prior_vte_band')}|{m}|{e['timepoints']['T1'][m]}"] += 1
    agg["prior_vte_band_T1"] = dict(pv)
    # CONTEXT 관계가 있는 개념의 잔여(판정 미사용) — 잔여 분포와 분리 집계
    cx = collections.Counter()
    for e in evals:
        m3d = e["timepoints"]["T1"]["detail"]["M3"]
        for c, cls_, _st, _rids in m3d.get("residual", []):
            if c in (m3d.get("context_concepts") or []):
                for g in _groups(e):
                    cx[f"{g}|{c}|{cls_}"] += 1
    agg["m3_residual_with_context_relation_T1"] = dict(cx)
    # 중단 조건 5 자동 표시: M3 의 PE_POS 좁은 경고 0 이고 PE_NEG 좁은 경고가 M0 보다 적으면 새 알고리즘 주장 단계 BLOCKED
    m3, m0 = op["M3"], op["M0"]
    sc5 = m3["PE_POS"]["narrow_k"] == 0 and m3["PE_NEG"]["narrow_k"] < m0["PE_NEG"]["narrow_k"]
    agg["stop_condition_5"] = "BLOCKED_NEW_ALGORITHM_CLAIM(SC5: 경고 감소와 함께 PE 양성 신호 소멸)" if sc5 else "NOT_TRIGGERED"
    return agg


def cite_01a_c1_c2(sealed_path: Path = SEALED_01A) -> dict:
    """비교 B: 01A C1·C2 는 재계산하지 않고 봉인 집계값을 그대로 인용한다."""
    a = json.loads(Path(sealed_path).read_text(encoding="utf-8"))["aggregate"]
    out = {}
    for tp in ("T0", "T1"):
        cells = {**a["decisions_observed"][tp], **a["decisions_structural"][tp]}
        out[tp] = {k: v for k, v in cells.items() if k.startswith(("C1_", "C2_"))}
    return {"source": "01A pilot_sealed.json aggregate(재계산 없음)", "cells": out}


def check_against_01a(evals: list, sealed_path: Path = SEALED_01A) -> dict:
    """01A 봉인 사례(같은 순번 정렬: label → intime)와 군 n·라벨·M0(=01A A) 판정·개념 상태를 사례·시점 단위로 대조. 하나라도 다르면 해석 BLOCKED."""
    s = json.loads(Path(sealed_path).read_text(encoding="utf-8"))["cases"]
    out = {"n_01a": len(s), "n_01b": len(evals), "label_mismatch": 0, "m0_vs_01a_A_mismatch": 0, "concept_state_mismatch": 0}
    for e, o in zip(evals, s):
        out["label_mismatch"] += e["label"] != o["label"] or e["exac_subgroup"] != o["exac_subgroup"]
        for tp in ("T0", "T1"):
            a01 = next(r["decision"] for r in o["timepoints"][tp]["results"] if r["baseline"] == "A_assess_working_dx")
            out["m0_vs_01a_A_mismatch"] += e["timepoints"][tp]["M0"] != a01
            cs01, cs1b = o["timepoints"][tp].get("concept_states"), e["timepoints"][tp].get("concept_states")
            if cs01 is None or cs1b is None:
                out["concept_state_missing"] = out.get("concept_state_missing", 0) + 1      # 한쪽이라도 없으면 대조 불가 = 불일치로 센다
                out["concept_state_mismatch"] += 1
            else:
                out["concept_state_mismatch"] += sum(cs01.get(c) != cs1b.get(c) for c in set(cs01) | set(cs1b))
    ok = out["n_01a"] == out["n_01b"] and not out["label_mismatch"] and not out["m0_vs_01a_A_mismatch"] and not out["concept_state_mismatch"]
    out["status"] = "CONSISTENT" if ok else "BLOCKED_INTERPRETATION"
    return out


def _manifest_status() -> str:
    if not MANIFEST.exists():
        return "MISSING"
    m = re.search(r"^review_status:\s*(\S+)", MANIFEST.read_text(encoding="utf-8"), re.M)
    return m.group(1).strip("'\"") if m else "MISSING"


def _run_index() -> dict:
    """이전 실행 전부(성공·실패) 목록. 봉인 폴더가 있으면 실행 시도로 센다 — 실패(결과 파일 없음)도 목록에 남긴다."""
    prior = []
    if SEALED.exists():
        for p in sorted(SEALED.iterdir()):
            if p.is_dir():
                status = "COMPLETED" if (p / "reapply_sealed.json").exists() else "FAILED_OR_INCOMPLETE"
                prior.append({"run_id": p.name, "status": status})
    first_done = next((x["run_id"] for x in prior if x["status"] == "COMPLETED"), None)
    return {"label": "FIRST_RUN(주 결과)" if first_done is None else f"REPEAT_RUN(보조 — 주 결과는 첫 완료 실행 {first_done})",
            "prior_runs": prior}


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--real", metavar="RUN_ID")
    a = ap.parse_args()
    if a.dry_run:
        sys.path.insert(0, str(HERE / "tests"))
        import fixtures as X
        evals = [evaluate_case_01b(c, X.kb()) for c in P01.synthetic_cases()]
        print(json.dumps({"mode": "DRY_RUN_SYNTHETIC(지식 = 합성 픽스처)", "aggregate": aggregate(evals)}, ensure_ascii=False, indent=1, default=str))
        return
    if os.environ.get("DO01B_APPROVED") != "1":
        sys.exit("BLOCKED: DO01B_APPROVED=1 (사용자 승인) 없음")
    if _manifest_status() != "RUN":
        sys.exit(f"BLOCKED: RG review_status={_manifest_status()} (RUN 필요)")
    diff = freeze_check()
    if diff:
        sys.exit(f"BLOCKED: 사전 고정 SHA 불일치 {diff[:5]}")
    kb = KL.load_relations()
    sealed = SEALED / a.real
    if sealed.exists():
        sys.exit("BLOCKED: 같은 RUN_ID 출력 존재")
    run_index = _run_index()
    sealed.mkdir(parents=True)
    os.chmod(sealed, 0o700)
    rec = PV.RunRecord(a.real, sealed / "provenance.json", CODE_FILES, PROTOCOL_FILES, INPUT_FILES, sys.argv,
                       log_path=os.environ.get("DO01B_LOG"), test_log_path=os.environ.get("DO01B_TEST_LOG"))
    rec.start()
    rc = 1
    try:
        def log(msg):
            print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)
        cases, flow = P01.real_cases(log)
        evals = [evaluate_case_01b(c, kb) for c in cases]
        consistency = check_against_01a(evals)
        flow = {**{"labevents_malformed_rows": 0, "refaudit:c_index_neg_same_visit_pos_after_24h": 0}, **flow}   # 감사 키 0 초기화
        out = sealed / "reapply_sealed.json"
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"run_id": a.real, "run_index": run_index, "freeze": freeze_state(), "consistency_with_01a": consistency,
                       "knowledge_origin": kb.origin, "use_count": KL.use_count_statement(kb), "kb_flags": kb.flags,
                       "kb_trace_only": kb.trace_only, "kb_context_subjects": kb.context_subjects, "flow": flow,
                       "aggregate": aggregate(evals), "comparison_B_01a_cited": cite_01a_c1_c2(), "cases": evals},
                      f, ensure_ascii=False, indent=1, default=str)
        rc = 0
        log(f"done n={P01.sup(len(evals))} consistency={consistency['status']}")
    finally:
        rec.finish(rc, [sealed / "reapply_sealed.json"] if rc == 0 else [])
    sys.exit(rc)


if __name__ == "__main__":
    main()
