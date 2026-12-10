"""EXP-DO-03A 합성 구조 검증 실행기: M0a·M0b·M0c·M1·M2·M3 비교 + 추가 실험 A~F + 지표(docs/METRICS.md) + 성능.

- 합성 시나리오만. 실데이터 경로 없음. 실행 시작 시 02A·02B 데이터 가드(감사 훅)를 설치한다 — 실데이터 경로를 열면 즉시 실패.
- 산출: outputs/results_synthetic_<ts>.json(전체), docs/RESULTS_SYNTHETIC.md(표·숫자 전부 이 실행에서 생성).
재현: cd exp/exp_do03a_multidisease && PYTHONDONTWRITEBYTECODE=1 ~/ai_env/bin/python evaluation/run_synthetic.py
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import platform
import statistics
import sys
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from md03a import _paths  # noqa: E402

from md03a.guards import G02A  # noqa: E402  (02A 가드 재사용 — 파일 경로로 로드, sys.path 오염 없음)
from ontology import data_guard as G02B  # noqa: E402  (02B 가드 재사용)

G02A.install()
G02B.install(block_official_raw=True)

from md03a import baselines_m0 as M0  # noqa: E402
from md03a.alert_management import alert_metrics  # noqa: E402
from md03a.core import ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE  # noqa: E402
from md03a.integration import integrate_m1, integrate_m2, integrate_m3, patient_units, run_modules  # noqa: E402
from md03a.module_loader import (default_modules, extra_module_paths, index_modules, load_module_file, load_modules,  # noqa: E402
                                 MODULE_DIR)
from md03a.patient_graph import validate_integrated  # noqa: E402
from scenarios.synthetic_scenarios import scenarios, variants, ev, T0  # noqa: E402
from ontology.migrate_relations import build_core_store  # noqa: E402
from ontology.builder import build_store  # noqa: E402
from ontology.patient_kg import build_patient_kg, to_m3_inputs  # noqa: E402
from ontology import validators as V  # noqa: E402
from ontology import m3m4_adapter as AD  # noqa: E402

OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
ENGINE_FILES = sorted((ROOT / "md03a").glob("*.py"))


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)


def h(obj) -> str:
    return hashlib.sha256(canon(obj).encode()).hexdigest()


def engine_sha() -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in ENGINE_FILES}


def assess_dict(a) -> dict:
    return a.to_dict()


def build_kg(store, s):
    return build_patient_kg(store, f"SYN-{s.sid}", f"ENC-{s.sid}", s.as_of, s.evidences, s.hypotheses, s.measurements)


def pe_cat(method: str, res: dict) -> str:
    if method in ("M0a", "M0b", "M0c"):
        return M0.m0_pe_visible(res["m0"], method)
    if method == "M1":
        return "REVIEW" if "pe" in res["M1"]["shown"] else "NOT_SHOWN"
    d = res[method]["dispositions"]["pe"]
    return {"RETAINED": "REVIEW", "HELD_UNKNOWN": "HOLD", "HELD_WEAKENED": "HOLD"}.get(d, "NOT_SHOWN")


def copd_visible(method: str, res: dict) -> bool:
    if method in ("M0a", "M0b", "M0c"):
        return True                                           # M0 는 COPD 를 현재 진단으로 전제
    if method == "M1":
        return "copd" in res["M1"]["shown"]
    return res[method]["dispositions"]["copd"] in ("RETAINED", "HELD_UNKNOWN", "HELD_WEAKENED")


def run_one(store, mis, s, with_m0=True) -> dict:
    kg = build_kg(store, s)
    assess = run_modules(store, mis, kg)
    res = {"sid": s.sid, "kg": kg, "assess": assess}
    res["m0"] = M0.run_m0(store, kg) if with_m0 else None
    res["M1"] = integrate_m1(assess)
    res["M2"] = integrate_m2(assess)
    res["M3"] = integrate_m3(store, kg, assess, mis, "GROUPED")
    res["M3_RAW"] = integrate_m3(store, kg, assess, mis, "RAW_PER_FIRING")
    res["M3_RULE"] = integrate_m3(store, kg, assess, mis, "RAW_PER_RULE")
    res["units"] = patient_units(store, kg, assess)
    res["nonspec_obs"] = {i.obs_id for a in assess.values() for i in a.supporting_evidence if i.role in (ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE)} - {
        i.obs_id for a in assess.values() for i in a.supporting_evidence if i.role not in (ROLE_NONSPECIFIC, ROLE_NOT_INFORMATIVE)}
    return res


def timeline_ok(res, s) -> bool:
    ik = res["M3"]["integrated_kg"]
    tl = [x[2] for x in ik.timeline]
    exp_sorted = [x[2] for x in sorted(ik.timeline, key=lambda r: (r[0] or "", r[2]))]
    after = {e.evidence_id for e in s.evidences if e.available_at and e.available_at > s.as_of}
    excl = {e for e, _w in ik.excluded}
    return tl == exp_sorted and after <= excl and not any(o.replace("obs:", "") in after for o in tl)


def provenance_rate(res) -> tuple:
    ik = res["M3"]["integrated_kg"]
    att = ik.edges_of("HAS_ATTRIBUTION")
    ok = 0
    for _s, _p, _d, at in att:
        src = at["source"]
        if src.get("patient_source") and all(x for x in src["patient_source"]) and (
                src.get("knowledge") or ":record" in _d or _d.endswith(":record")):
            ok += 1
    return ok, len(att)


def agreement_01b(store, res) -> dict | None:
    """C4 대리: 03A 근거 분류 ↔ 01B 잔여 분류(같은 지식의 다른 구현 간 일치 — 정확도 아님). 비교는 01B 입력 개념 이름 공간에서 한다."""
    r = res["M3"]["residual_01b"]
    if r is None or r["decision"] == "NOT_APPLICABLE":
        return None
    leg = lambda c: AD.legacy_of(store, c) or c  # noqa: E731
    ex = res["M3"]["evidence_classification"]
    cls03 = {}
    for _o, v in ex.items():
        if v["explained_by"]:
            cls03.setdefault("_EXPLAINED_ANY", set()).add(leg(v["concept"]))
        for c in v["classes"]:
            m, k = c.split(":", 1)
            if m != "pe":
                continue
            cls03.setdefault(k, set()).add(leg(v["concept"]))
    pe = res["assess"]["pe"]
    disc03 = cls03.get("DISCRIMINATING_NOT_EXPLAINED", set()) | cls03.get("DISCRIMINATING_ALSO_EXPLAINABLE", set())
    missing03 = {leg(u["concept"]) for u in pe.unknown_evidence}
    pairs = {
        "EXPLAINED(01B 보유·악화 범위) ↔ 기존 질병 설명(구별 단서 제외)": (
            {c for k in ("EXPLAINED_BY_CHRONIC_STATE", "EXPLAINED_BY_EXACERBATION_SCOPE") for c in r["residual"].get(k, [])},
            cls03.get("_EXPLAINED_ANY", set()) - disc03),
        "DISCRIMINATING_FOR_ALT ↔ DISCRIMINATING_*(충돌 기록 제외)": (set(r["residual"].get("DISCRIMINATING_FOR_ALT", [])), disc03),
        "UNEXPLAINED_SUPPORTS_ALT ↔ NONSPECIFIC_UNEXPLAINED": (set(r["residual"].get("UNEXPLAINED_SUPPORTS_ALT", [])),
                                                              cls03.get("NONSPECIFIC_UNEXPLAINED", set())),
        "MISSING_DISCRIMINATOR ↔ unknown_evidence(PE)": (set(r["residual"].get("MISSING_DISCRIMINATOR", [])), missing03),
    }
    return {k: {"01B": sorted(a), "03A": sorted(b), "equal": a == b} for k, (a, b) in pairs.items()}


def main():
    t_start = time.time()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    eng0 = engine_sha()
    store, rep = build_core_store()
    mods = default_modules()
    mis = index_modules(store, mods)
    S = scenarios()
    VAR = variants()
    R = {}
    for s in S + list(VAR.values()):
        R[s.sid] = run_one(store, mis, s)

    methods = ("M0a", "M0b", "M0c", "M1", "M2", "M3")
    # ── 비교표 ──
    table = []
    for s in S:
        r = R[s.sid]
        row = {"sid": s.sid, "title": s.title, "designed": s.designed, "expected": s.expected,
               "status": {m: a.assessment_status for m, a in r["assess"].items()},
               "m0": {k: r["m0"][k]["decision"] for k in ("M0a", "M0b", "M0c")},
               "pe_cat": {m: pe_cat(m, r) for m in methods},
               "dispositions_M2": r["M2"]["dispositions"],
               "alerts": {k: alert_metrics(r[k]["alerts"], r["units"], r["nonspec_obs"]) for k in ("M1", "M2", "M3_RULE", "M3")},
               "expected_met": all(r["assess"][k].assessment_status == v for k, v in s.expected.items())}
        table.append(row)

    # ── 지표 A ──
    def rate(num, den):
        return {"num": num, "den": den, "value": round(num / den, 3) if den else None}
    A = {}
    for m in methods:
        cue = [s for s in S if s.designed["PE"] == "CUE" and pe_cat(m, R[s.sid]) != "NOT_RUN"]
        vis = [s for s in S if s.designed["PE"] in ("CUE", "CONSIDER") and pe_cat(m, R[s.sid]) != "NOT_RUN"]
        dual = [s for s in S if s.designed["COPD"] and s.designed["PE"] == "CUE" and pe_cat(m, R[s.sid]) != "NOT_RUN"]
        none = [s for s in S if s.designed["PE"] == "NONE" and pe_cat(m, R[s.sid]) != "NOT_RUN"]
        A[m] = {"A1_pe_review_retention": rate(sum(pe_cat(m, R[s.sid]) == "REVIEW" for s in cue), len(cue)),
                "A2_pe_visible_retention": rate(sum(pe_cat(m, R[s.sid]) in ("REVIEW", "HOLD") for s in vis), len(vis)),
                "A3_rescued_vs_M0a": sorted(s.sid for s in S if s.designed["PE"] in ("CUE", "CONSIDER") and pe_cat("M0a", R[s.sid]) == "NOT_SHOWN"
                                            and pe_cat(m, R[s.sid]) in ("REVIEW", "HOLD")),
                "A4_dual_retention": rate(sum(copd_visible(m, R[s.sid]) and pe_cat(m, R[s.sid]) in ("REVIEW", "HOLD") for s in dual), len(dual)),
                "A5_false_review_on_PE_NONE": sum(pe_cat(m, R[s.sid]) == "REVIEW" for s in none),
                "not_run": sorted(s.sid for s in S if pe_cat(m, R[s.sid]) == "NOT_RUN")}
    # ── 지표 B ──
    B = {}
    for k in ("M1", "M2", "M3_RAW", "M3_RULE", "M3"):
        agg = {"total": 0, "duplicate": 0, "nondiscriminating_info": 0, "review_worthy": 0,
               "by_level": {"INFORMATION": 0, "REVIEW_RECOMMENDED": 0, "URGENT_REVIEW": 0, "DEFERRED": 0}}
        for s in S:
            mm = alert_metrics(R[s.sid][k]["alerts"], R[s.sid]["units"], R[s.sid]["nonspec_obs"])
            for f in ("total", "duplicate", "nondiscriminating_info", "review_worthy"):
                agg[f] += mm[f]
            for lv, n in mm["by_level"].items():
                agg["by_level"][lv] += n
        agg["review_worthy_ratio"] = round(agg["review_worthy"] / agg["total"], 3) if agg["total"] else None
        B[k] = agg
    a1_same = A["M2"]["A1_pe_review_retention"] == A["M3"]["A1_pe_review_retention"]
    B["B5_reduction_M3_vs_M3_RAW"] = round((B["M3"]["total"] - B["M3_RAW"]["total"]) / B["M3_RAW"]["total"], 3) if a1_same else "NOT_REPORTED(A1 다름)"
    B["B5_reduction_M3_vs_M3_RULE"] = round((B["M3"]["total"] - B["M3_RULE"]["total"]) / B["M3_RULE"]["total"], 3) if a1_same else "NOT_REPORTED"
    # ── 지표 C·D ──
    C = {"C1_provenance": [0, 0], "C2_dependency": [0, 0], "C3_timeline": [0, 0], "C5_conflict": [0, 0], "C4_proxy_01B_agreement": {}}
    D = {"D1_generated": [0, 0], "D2_02B_validator_errors": 0, "D2_03A_problems": 0, "D3_cross_patient_mixing": None}
    for s in S + list(VAR.values()):
        r = R[s.sid]
        ok, n = provenance_rate(r)
        C["C1_provenance"][0] += ok
        C["C1_provenance"][1] += n
        C["C3_timeline"][0] += int(timeline_ok(r, s))
        C["C3_timeline"][1] += 1
        for dep in s.designed_dependencies:
            C["C2_dependency"][1] += 1
            gids = {i.group_id for i in r["assess"]["pe"].supporting_evidence if i.concept_id in dep}
            C["C2_dependency"][0] += int(len(gids) == 1 and None not in gids)
        for cc in s.designed_conflicts:
            C["C5_conflict"][1] += 1
            C["C5_conflict"][0] += int(any(c["type"] == "RECORD_CONFLICT" and c["concept"] == cc for c in r["M3"]["conflicts"])
                                       and r["assess"]["pe"].assessment_status == "CONFLICT")
        ag = agreement_01b(store, r)
        if ag is not None:
            C["C4_proxy_01B_agreement"][s.sid] = ag
        D["D1_generated"][0] += 1
        D["D1_generated"][1] += 1
        m3i = to_m3_inputs(store, r["kg"])
        fs = V.run_all(store, r["kg"], m3i, AD.ontology_to_kb(store))
        D["D2_02B_validator_errors"] += sum(1 for f in fs if f.severity == V.FE)
        D["D2_03A_problems"] += len(validate_integrated(r["M3"]["integrated_kg"], {e.evidence_id for e in s.evidences}, store))
    # D3: 두 환자 동시 처리(같은 저장소·같은 모듈 객체) 후 혼입 검사
    sa, sb = S[2], S[1]
    ra, rb = run_one(store, mis, sa, False), run_one(store, mis, sb, False)
    mix = validate_integrated(ra["M3"]["integrated_kg"], {e.evidence_id for e in sa.evidences}, store)
    mix += validate_integrated(rb["M3"]["integrated_kg"], {e.evidence_id for e in sb.evidences}, store)
    ida = {n for n in ra["M3"]["integrated_kg"].nodes}
    idb = {n for n in rb["M3"]["integrated_kg"].nodes}
    mix += [f"SHARED_ASSESSMENT_NODE:{x}" for x in ida & idb if x.startswith("assessment:")]
    D["D3_cross_patient_mixing"] = len(mix)
    agree_all = [v["equal"] for x in C["C4_proxy_01B_agreement"].values() for v in x.values()]
    C["C4_proxy_summary"] = {"pairs": len(agree_all), "equal": sum(agree_all)}

    # ── 추가 실험 A: 독립 실행만 vs 단순 합집합 ──
    EA = []
    for s in S:
        r = R[s.sid]
        union = r["M1"]["evidence_union"]
        obs_mod = {}
        for m, o, *_ in union:
            obs_mod.setdefault(o, set()).add(m)
        EA.append({"sid": s.sid, "independent_outputs": {m: a.assessment_status for m, a in r["assess"].items()},
                   "union_entries": len(union), "distinct_obs": len(obs_mod), "obs_in_multiple_modules": sum(len(v) > 1 for v in obs_mod.values()),
                   "union_sources_preserved": all(x[4] for x in union)})
    # ── B: 합집합 vs 비배타 경로 ──
    EB = [{"sid": s.sid, "M1_pe": pe_cat("M1", R[s.sid]), "M2_pe": pe_cat("M2", R[s.sid]),
           "M2_pending_paths_pe": len(R[s.sid]["M2"]["pending_paths"]["pe"])} for s in S]
    # ── C: 비배타 경로 vs + 환자 KG (경고 정책 고정 RAW 로 비교 → KG 효과만) ──
    EC = []
    for s in S:
        r = R[s.sid]
        EC.append({"sid": s.sid, "dispositions_equal": r["M2"]["dispositions"] == r["M3_RAW"]["dispositions"],
                   "alerts_equal_under_same_policy": canon(r["M2"]["alerts"]) == canon(r["M3_RAW"]["alerts"]),
                   "shared_evidence_nodes": len(r["M3"]["shared_evidence_obs"]),
                   "classification": sorted({c for v in r["M3"]["evidence_classification"].values() for c in v["classes"]}),
                   "conflict_records": [c["type"] for c in r["M3"]["conflicts"] if c["type"] != "RULE_APPLICABILITY"],
                   "rule_applicability_records": sum(c["type"] == "RULE_APPLICABILITY" for c in r["M3"]["conflicts"]),
                   "kg_assessment_edges": len(r["M3"]["integrated_kg"].assessment_edges)})
    # ── D: 중복 제거·경고 그룹화 전후 ──
    ED = {k: B[k] for k in ("M3_RAW", "M3_RULE", "M3")}
    ED["A1_identical_across_policies"] = a1_same
    # ── E: 새 질병 모듈 추가 ──
    full_store, _ = build_store()
    mods_full = load_modules([MODULE_DIR / "copd.yaml", MODULE_DIR / "pe.yaml"] + extra_module_paths())
    mis_full = index_modules(full_store, mods_full)
    EE = {"engine_sha_unchanged_during_run": None, "copd_pe_output_identical": {}, "extra_status": {}, "module_versions": {}}
    for s in S + [VAR["LC1"]]:
        kg_f = build_kg(full_store, s)
        af = run_modules(full_store, mis_full, kg_f)
        base = R[s.sid]["assess"]
        EE["copd_pe_output_identical"][s.sid] = all(h(assess_dict(af[m])) == h(assess_dict(base[m])) for m in ("copd", "pe"))
        EE["extra_status"][s.sid] = {m: (af[m].assessment_status, af[m].executable, af[m].uncertainty_reason[:1]) for m in af if m not in ("copd", "pe")}
    for mi in mis_full:
        EE["module_versions"][mi.module.module_id] = {"version": mi.module.version, "file_sha256": mi.module.file_sha256[:16],
                                                       "knowledge_hash": mi.khash[:16], "n_assertions": len(mi.assertions)}
    EE["copd_pe_knowledge_hash_same_core_vs_full"] = {m.module.module_id: m.khash == n.khash for m in mis for n in mis_full
                                                      if m.module.module_id == n.module.module_id}
    # E3: PE 모듈 데이터 변경(R035 제거, 출력 폴더의 임시 모듈 파일) → COPD 출력 불변 여부
    import yaml
    pe_doc = yaml.safe_load((MODULE_DIR / "pe.yaml").read_text(encoding="utf-8"))
    pe_doc["relation_ids"] = [x for x in pe_doc["relation_ids"] if x != "R035"]
    pe_doc["version"] = "0.1.0-e3-minus-R035"
    tmp = OUT / "e3_pe_minus_R035.yaml"
    tmp.write_text("# 추가 실험 E3 임시 모듈(실험 산출물 — 기본 모듈 아님)\n" + yaml.safe_dump(pe_doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    mis_e3 = index_modules(store, [load_module_file(MODULE_DIR / "copd.yaml"), load_module_file(tmp)])
    E3 = {}
    for s in S:
        a3 = run_modules(store, mis_e3, build_kg(store, s))
        E3[s.sid] = {"copd_identical": h(assess_dict(a3["copd"])) == h(assess_dict(R[s.sid]["assess"]["copd"])),
                     "pe_status_before": R[s.sid]["assess"]["pe"].assessment_status, "pe_status_after": a3["pe"].assessment_status}
    EE["E3_pe_minus_R035"] = E3
    # ── F: 비적용 규칙 제외 시 후보 잘못 삭제 안 되는지 + 조건 무시 비교 ──
    EF = {}
    for sid in ("S10", "S10b", "S10c", "S12"):
        s = ({x.sid: x for x in S} | VAR)[sid]
        a_ok = R[sid]["assess"]["pe"]
        from md03a.engine import evaluate as _ev
        a_ab = _ev(store, [x for x in mis if x.module.module_id == "pe"][0], build_kg(store, s), ablation_ignore_conditions=True)
        EF[sid] = {"pe_status": a_ok.assessment_status, "pe_disposition": R[sid]["M2"]["dispositions"]["pe"],
                   "inactive_applicability": sorted({r.relation_id for r in a_ok.inactive_rules if r.reason == "APPLICABILITY_UNMET"}),
                   "ablation_ignore_conditions_status": a_ab.assessment_status}
    # ── 반복·순서 결정론 ──
    rep_ok, order_ok = True, True
    for s in S:
        base = {m: h(assess_dict(a)) for m, a in R[s.sid]["assess"].items()}
        for _ in range(2):
            again = run_modules(store, mis, build_kg(store, s))
            rep_ok &= {m: h(assess_dict(a)) for m, a in again.items()} == base
        rev = run_modules(store, list(reversed(mis)), build_kg(store, s))
        order_ok &= {m: h(assess_dict(a)) for m, a in rev.items()} == base
    # ── 성능 ──
    perf = {"per_scenario": {}, "module_scaling": {}, "kg_scaling": {}}
    for s in S:
        tk, tm, ti = [], [], []
        for _ in range(5):
            t0 = time.perf_counter(); kg = build_kg(store, s); t1 = time.perf_counter()
            a = run_modules(store, mis, kg); t2 = time.perf_counter()
            integrate_m3(store, kg, a, mis); t3 = time.perf_counter()
            tk.append(t1 - t0); tm.append(t2 - t1); ti.append(t3 - t2)
        tracemalloc.start()
        kg = build_kg(store, s); a = run_modules(store, mis, kg); integrate_m3(store, kg, a, mis)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        perf["per_scenario"][s.sid] = {"kg_ms": round(statistics.median(tk) * 1e3, 2), "modules_ms": round(statistics.median(tm) * 1e3, 2),
                                       "m3_integration_ms": round(statistics.median(ti) * 1e3, 2), "peak_kib": round(peak / 1024, 1)}
    s3 = S[2]
    kg3 = build_kg(store, s3)
    pe_mod = load_module_file(MODULE_DIR / "pe.yaml")
    for k in (2, 4, 8, 16, 32, 64):
        mods_k = [load_module_file(MODULE_DIR / "copd.yaml")] + [dataclasses.replace(pe_mod, module_id=f"pe_load_{j}") for j in range(k - 1)]
        mis_k = index_modules(store, mods_k)
        ts_ = []
        for _ in range(3):
            t0 = time.perf_counter(); a = run_modules(store, mis_k, kg3); integrate_m3(store, kg3, a, mis_k); ts_.append(time.perf_counter() - t0)
        perf["module_scaling"][k] = round(statistics.median(ts_) * 1e3, 2)
    for n in (10, 100, 1000):
        evs = [ev(f"x{j}", "HP:0002094", source=f"LOAD-{j}") for j in range(n)] + [S[2].evidences[0]]
        sl = dataclasses.replace(S[2], evidences=evs, hypotheses=S[2].hypotheses)
        t0 = time.perf_counter(); kg = build_kg(store, sl); t1 = time.perf_counter()
        a = run_modules(store, mis, kg); t2 = time.perf_counter()
        perf["kg_scaling"][n] = {"kg_ms": round((t1 - t0) * 1e3, 1), "modules_ms": round((t2 - t1) * 1e3, 1)}
    eng1 = engine_sha()
    EE["engine_sha_unchanged_during_run"] = eng0 == eng1

    result = {
        "experiment": "EXP-DO-03A", "run_at": ts, "data": "SYNTHETIC_ONLY(구조 검증, 실데이터 BLOCKED)", "python": platform.python_version(),
        "code_shas_m0": M0.code_shas(), "engine_sha": eng1, "relations_yaml_sha256": rep.yaml_sha_before, "relations_freeze_sha256": rep.freeze_sha,
        "store_version": store.version_hash()[:16], "product_check": M0.PRODUCT_CHECK,
        "modules": {mi.module.module_id: {"version": mi.module.version, "file_sha256": mi.module.file_sha256, "knowledge_hash": mi.khash,
                                          "n_assertions": len(mi.assertions)} for mi in mis},
        "table": table, "metrics": {"A": A, "B": B, "C": C, "D": D}, "experiments": {"A": EA, "B": EB, "C": EC, "D": ED, "E": EE, "F": EF},
        "determinism": {"repeat_identical": rep_ok, "module_order_independent": order_ok},
        "m0_details": {s.sid: R[s.sid]["m0"] for s in S},
        "assessments": {sid: {m: assess_dict(a) for m, a in r["assess"].items()} for sid, r in R.items()},
        "m3_alerts": {sid: r["M3"]["alerts"] for sid, r in R.items()},
        "m3_classification": {sid: r["M3"]["evidence_classification"] for sid, r in R.items()},
        "perf": perf, "wall_seconds": round(time.time() - t_start, 2),
        "guards": {"02A_blocked_attempts": list(G02A.BLOCK_LOG), "02B_installed": G02B.is_installed()},
    }
    OUT.mkdir(exist_ok=True)
    path = OUT / f"results_synthetic_{ts}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    from evaluation.report import write_report
    write_report(result, DOCS / "RESULTS_SYNTHETIC.md", path.name)
    print("WROTE", path, "wall", result["wall_seconds"], "s")
    print("expected_met", sum(r["expected_met"] for r in table), "/", len(table), "determinism", result["determinism"])


if __name__ == "__main__":
    main()
