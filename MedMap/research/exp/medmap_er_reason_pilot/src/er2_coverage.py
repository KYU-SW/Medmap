"""2단계: 기존 MedMap(무수정)이 ER-REASON 전문가 평가 787행을 어디까지 처리하는지 측정. 새 추론 엔진·새 규칙·새 사전 항목 없음. (EXP-MAI-005, 1차 심사 반영본)

재사용(읽기 전용 import)
  - 문장 해석·개념 연결: hybrid3.concepts.extract / finding_state (v4 graphs 경유, HPO 사전 + 정의 개념)
  - 다질환 언급: hybrid5.concepts.find_disease_mentions (MI·ACS·불안정협심증·심낭염. STATE 개념은 질환으로 세지 않음)
  - 수치 관측: hybrid5.observations.extract
  - 질환 지식그래프 A: hybrid4.graphs.DiseaseKG / normalized_relations / association_rows
읽는 열: sct_test 의 encounterkey·differential_1..5·evidence_1..5, sct_reasoning 의 encounterkey·differential·evidence, 1단계 연결표의 연결 상태 열.
읽지 않는 열: dxupdate(점수)·rationale(근거 설명)·dxtrajectory(순위)·방문 종료 진단·진료기록.
방향 판단(지지·약화)은 만들지 않는다. G = E(전문의 검증 관계) 그리고 F(적용 조건 확인). 기존 코드에는 이 자료에서 F 를 확인하는 경로가 없어 F·G 는 구조적으로 0 이다(측정값이 아님).
판단 보류는 전문가 점수 0(변화 없음)이 아니다.
공개 출력 = 집계만. 행 단위 결과(원문 없음)는 봉인 폴더.
사용: python er2_coverage.py <RUN_ID> <s1 RUN_ID>
"""
from __future__ import annotations

import re
import sys
from collections import Counter

import polars as pl

from er_common import DATA, EXP, OUT, SEALED, dump, mask_dist, norm, pc

for d in ("hybrid_reassessment_v4", "hybrid_reassessment_v5_1"):
    if str(EXP / d) not in sys.path:
        sys.path.insert(0, str(EXP / d))

DISEASE_KINDS = {"DISEASE", "DISEASE_SUBTYPE", "DISEASE_EPISODE_QUALIFIER"}
V5_DISEASE_KINDS = {"DISEASE", "DISEASE_SPECTRUM"}
# 실패 사유 분류는 정규식 근사(사람 검토 전). 기존 사전이 지원하는 질환의 약어·전체 어구에만 '지원 질환' 사유를 준다.
SUPPORTED_ABBR = {"PE", "MI", "ACS", "STEMI", "NSTEMI", "TB", "VTE"}
R_ABBR = re.compile(r"[A-Z0-9][A-Z0-9/\-]{1,5}")
R_SUPPORTED_PHRASE = re.compile(r"pulmonary\s+(?:thrombo)?embol|myocardial\s+infarct|coronary\s+syndrome|(?<!ludwig's )(?<!ludwigs )(?<!ludwig )\bangina\b|pericardit|myocardit|tubercul", re.I)
FUNNEL = ("A_linked", "B1_candidate_recognized", "B2_candidate_disease_concept", "C_evidence_extracted", "D_directional_relation_exists", "E_clinician_verified_relation",
          "F_conditions_checkable", "G_direction_generated")
DIRECTIONAL = ("UNVALIDATED_RELATION", "VERIFIED_APPLICABLE", "VERIFIED_CONDITION_UNKNOWN", "VERIFIED_NOT_APPLICABLE")
_M = {}


def mods():
    """기존 모듈 지연 적재."""
    if not _M:
        from hybrid4.graphs import CP, DiseaseKG, association_rows, normalized_relations
        from hybrid5 import concepts as H5C, observations as OB
        rels = normalized_relations()
        _M.update(CP=CP, H5C=H5C, OB=OB, rels=rels, kg=DiseaseKG(rels), assoc=association_rows())
    return _M


def is_clinician_verified(status: str) -> bool:
    s = (status or "").upper()
    return "CLINICIAN" in s and "NOT" not in s and "PENDING" not in s and "UNVERIFIED" not in s


def classify_candidate(text: str) -> dict:
    m = mods()
    text = text or ""
    recs = m["CP"].extract(text)
    v5 = [r for r in m["H5C"].find_disease_mentions(text) if m["H5C"].CONCEPTS[r["concept_id"]]["kind"] in V5_DISEASE_KINDS]
    v5_state = [r for r in m["H5C"].find_disease_mentions(text) if m["H5C"].CONCEPTS[r["concept_id"]]["kind"] not in V5_DISEASE_KINDS]
    nodes = {r["concept_id"] for r in v5}
    whole = any(norm(r["surface"]) == norm(text) for r in v5)
    for r in recs:
        if r["link_status"] == "LINKED" and r["concept_kind"] in DISEASE_KINDS and r["concept"]:
            nodes.add(m["CP"].LX.graph_node(r["concept"]) or r["concept"])
            whole = whole or norm(r["surface"]) == norm(text)
    hpo = [r for r in recs if r["link_status"] == "LINKED" and str(r["concept"]).startswith("HP:")]
    rel_nodes = {r["target_diagnosis"] for r in m["rels"]}
    recognized = bool(nodes) or bool(v5_state) or any(r["link_status"] == "LINKED" for r in recs)
    s = text.strip()
    if nodes:
        fail = ""
    elif s in SUPPORTED_ABBR:
        fail = "SUPPORTED_DISEASE_ABBREVIATION(맥락 없는 약어는 연결 안 함)"
    elif R_SUPPORTED_PHRASE.search(text):
        fail = "OTHER_EXPRESSION_OF_SUPPORTED_DISEASE"
    elif v5_state:
        fail = "STATE_CONCEPT_ONLY(질환 아님)"
    elif hpo:
        fail = "PHENOTYPE_TERM_ONLY(질환 개념 아님)"
    elif R_ABBR.fullmatch(s):
        fail = "OTHER_ABBREVIATION(뜻 미확인 — 미지원)"
    else:
        fail = "UNSUPPORTED_DISEASE"
    return {"recognized": recognized, "disease_nodes": sorted(nodes), "disease_concept": bool(nodes), "disease_whole_string": bool(nodes) and whole,
            "multi_disease": len(nodes) >= 2, "ambiguous": any(r["link_status"] == "AMBIGUOUS" for r in recs), "hpo_any": bool(hpo),
            "hpo_whole_string": any(norm(r["surface"]) == norm(text) for r in hpo), "has_relation_node": bool(nodes & rel_nodes), "fail": fail}


def classify_evidence(text: str) -> dict:
    m = mods()
    CP = m["CP"]
    PS = CP.PS
    text = text or ""
    recs = CP.extract(text)
    linked = [r for r in recs if r["link_status"] == "LINKED" and r["role"] == "MENTION"]
    fs = [CP.finding_state(r) for r in linked]
    findings = sorted({f["finding"] for f in fs if f.get("finding")})
    obs = m["OB"].extract(text, "p", "e", "r", 0, 0)
    kinds = Counter(r["concept_kind"] for r in linked)
    asserts = Counter(r["assertion"] for r in linked)
    return {"sentence_parsed": bool(PS.split_clauses(text)), "n_linked": len(linked), "any_linked": bool(linked),
            "symptom": any(str(r["concept"]).startswith("HP:") for r in linked), "test_name": kinds.get("TEST", 0) > 0,
            "unsupported_test_name": any(r["link_status"] == "UNSUPPORTED" for r in recs), "result_state": bool(findings), "findings": findings,
            "concept_without_any_relation": any(f.get("reason") == "NO_VERIFIED_RELATION" for f in fs),
            "assert_present": asserts.get(PS.PRESENT, 0) > 0, "assert_negated": asserts.get(PS.NEGATED, 0) > 0, "assert_pending_or_ordered": asserts.get(PS.PENDING, 0) + asserts.get(PS.ORDERED, 0) > 0,
            "assert_other": any(a not in (PS.PRESENT, PS.NEGATED, PS.PENDING, PS.ORDERED) for a in asserts),
            "numeric": any(o.numeric_value is not None for o in obs), "unit": any(bool(o.unit) for o in obs), "n_observations": len(obs),
            "ambiguous": any(r["link_status"] == "AMBIGUOUS" for r in recs), "multi_info": len({r["concept"] for r in linked}) + len(obs) >= 2,
            "graph_nodes": sorted({r["graph_node"] for r in linked if r.get("graph_node")}),
            "concept_or_value_extracted": bool(linked) or bool(obs), "extracted": bool(linked) or bool(obs)}


def relation_status(cand: dict, ev: dict) -> dict:
    """후보 질환 ↔ 근거 사이의 기존 지식그래프 관계. 방향은 만들지 않고 상태만 분류.
    UNMAPPED: 후보 또는 근거의 개념 연결 실패 / NO_RESULT_STATE: 개념은 연결됐으나 관계 조회에 필요한 결과 상태를 추출하지 못함(추출 쪽 한계) /
    NO_RELATION: 결과 상태 또는 관계 없는 개념이 있고 해당 질환과의 방향 관계 없음 / UNVALIDATED_RELATION: 관계는 있으나 전문의 미검증 / VERIFIED_*: 전문의 검증 관계."""
    m = mods()
    base = {"relation_ids": [], "graph_equals_flat": True, "types": [], "assoc_display": False}
    if not cand["disease_concept"] or not ev["concept_or_value_extracted"]:
        return {**base, "status": "UNMAPPED"}
    g_ids, f_ids, types, stat = [], [], [], []
    for node in cand["disease_nodes"]:
        for f in ev["findings"]:
            hit = m["kg"].relations_for(f, node)
            g_ids += [h["norm"]["relation_id"] for h in hit]
            types += [h["norm"]["relation_type"] for h in hit]
            stat += [h["norm"]["verification_status"] for h in hit]
            f_ids += [r["relation_id"] for r in m["rels"] if r["finding"] == f and r["target_diagnosis"] == node]
    same = sorted(g_ids) == sorted(f_ids)
    assoc = any(a["diagnosis"] in cand["disease_nodes"] and a["concept_node"] in ev["graph_nodes"] for a in m["assoc"])
    out = {"relation_ids": sorted(set(g_ids)), "graph_equals_flat": same, "types": sorted(set(types)), "assoc_display": assoc}
    if g_ids:
        # 전문의 검증 관계라도 이 자료에서 적용 조건을 확인하는 경로가 기존 코드에 없음 → VERIFIED_APPLICABLE 은 만들지 않는다
        return {**out, "status": "VERIFIED_CONDITION_UNKNOWN" if any(is_clinician_verified(s) for s in stat) else "UNVALIDATED_RELATION"}
    if ev["findings"] or ev["concept_without_any_relation"]:
        return {**out, "status": "NO_RELATION"}
    return {**out, "status": "NO_RESULT_STATE"}


def row_result(link_status: str, cand: dict, ev: dict, rel: dict) -> dict:
    a = link_status in ("LINKED", "LINKED_BY_SLOT")
    d = rel["status"] in DIRECTIONAL
    e = rel["status"].startswith("VERIFIED")
    f = rel["status"] == "VERIFIED_APPLICABLE"
    r = {"A_linked": a, "B1_candidate_recognized": cand["recognized"], "B2_candidate_disease_concept": cand["disease_concept"], "C_evidence_extracted": ev["extracted"],
         "D_directional_relation_exists": d, "E_clinician_verified_relation": e, "F_conditions_checkable": f, "G_direction_generated": e and f,
         "Dprime_association_display_only": rel["assoc_display"] and not d}
    if not a:
        why = "평가 행 연결 실패"
    elif not cand["disease_concept"]:
        why = "의료 개념 연결 실패(진단 후보)"
    elif not ev["concept_or_value_extracted"]:
        why = "정보 추출 실패(근거에서 개념·수치 미추출)"
    elif rel["status"] == "NO_RESULT_STATE":
        why = "결과 상태 미추출(추출 한계 또는 지식 범위 밖 — 관계 조회 불가)"
    elif rel["status"] == "NO_RELATION":
        why = "의학 관계 부재"
    elif rel["status"] == "UNVALIDATED_RELATION":
        why = "관계 미검증"
    elif rel["status"] in ("VERIFIED_CONDITION_UNKNOWN", "VERIFIED_NOT_APPLICABLE"):
        why = "적용 조건 누락"
    else:
        why = "기타 확인 불가"
    r["hold_reason"] = "" if r["G_direction_generated"] else why
    r["medmap_output"] = "방향 판단" if r["G_direction_generated"] else "판단 보류(UNKNOWN) — 0점(변화 없음)이 아님"
    return r


def funnel_table(R: pl.DataFrame) -> dict:
    """순차 깔때기. 분모 3종: 전체 행 기준(누적 통과), 직전 단계 통과 집단 기준, 그 단계 단독 통과(전체 행 기준)."""
    n, out, cur = R.height, {}, R
    for k in FUNNEL:
        prev = cur.height
        cur = cur.filter(pl.col(k))
        alone = int(R[k].sum())
        out[k] = {"rows_passing_all_previous_and_this": cur.height, "pct_of_all_rows": pc(cur.height, n), "pct_of_previous_stage": pc(cur.height, prev) if prev else None,
                  "rows_passing_this_alone": alone, "pct_alone_of_all_rows": pc(alone, n)}
    return out


def bottleneck(funnel: dict, n_rows: int) -> dict:
    """사전 고정 규칙: 실측 단계 A~D 중 직전 단계 대비 통과율이 가장 낮은 단계 = 1차 병목.
    E(전문의 검증 관계 0개 — 사전에 알려진 구조적 0)와 F·G 는 비교에서 제외하고 따로 표기한다.
    판정은 가리기 전 원 통과 행 수로 한다(가린 문자열을 판정에 쓰지 않음). 동률이면 앞 단계. 직전 단계 통과가 0 이면 그 뒤는 판정하지 않는다."""
    best, prev = None, n_rows
    for k in FUNNEL:
        if k[0] not in "ABCD" or prev == 0:
            break
        cur = funnel[k]["rows_passing_all_previous_and_this"]
        rate = cur / prev
        if best is None or rate < best[1]:
            best = (k, rate, cur, prev)
        prev = cur
    if best is None:
        return {"stage": None}
    return {"stage": best[0], "pct_of_previous_stage": pc(best[2], best[3]), "passed": best[2], "of_previous": best[3]}


def structure_check(st: pl.DataFrame) -> dict:
    """4-6·4-7: 평가 문제의 구조를 그래프(v4 Graph 컨테이너)와 평면 표로 각각 표현하고 같은 정보를 담는지 확인(성능 비교 아님)."""
    from hybrid4.graphs import Graph
    same, n_edges, n_rows = 0, 0, 0
    for i, r in enumerate(st.iter_rows(named=True)):
        g, flat = Graph(f"sct_{i}"), []
        g.node("ENC", "ENCOUNTER")
        g.node("SUM", "PATIENT_SUMMARY", source="sct_test.One_Sentence_Extracted")
        g.edge("ENC", "HAS_SUMMARY", "SUM")
        for k in range(1, 6):
            d, e = r[f"differential_{k}"], r[f"evidence_{k}"]
            if d is None and e is None:
                continue
            g.node(f"STEP{k}", "EVALUATION_STEP", order=k, order_meaning="전문가 평가용 제시 순서(실제 진료 시각 아님)")
            g.edge("ENC", "HAS_STEP", f"STEP{k}")
            if d is not None:
                g.node(f"CAND{k}", "DIAGNOSIS_CANDIDATE", source=f"sct_test.differential_{k}", authored_by="EXPERT_FOR_EVALUATION(담당 의사의 초기 가설 아님)")
                g.edge(f"STEP{k}", "EVALUATES_CANDIDATE", f"CAND{k}")
            if e is not None:
                g.node(f"EVID{k}", "NEW_EVIDENCE", source=f"sct_test.evidence_{k}")
                g.edge(f"STEP{k}", "PRESENTS_EVIDENCE", f"EVID{k}")
            flat.append({"step": k, "has_candidate": d is not None, "has_evidence": e is not None})
        steps = sorted(v["order"] for v in g.nodes.values() if v["kind"] == "EVALUATION_STEP")
        gc = [(k, bool(g.outs(f"STEP{k}", "EVALUATES_CANDIDATE")), bool(g.outs(f"STEP{k}", "PRESENTS_EVIDENCE"))) for k in steps]
        same += gc == [(x["step"], x["has_candidate"], x["has_evidence"]) for x in flat]
        n_edges += g.stats()["edges"]
        n_rows += len(flat)
    return {"encounters": st.height, "graph_equals_flat": same, "graph_edges_total": n_edges, "flat_rows_total": n_rows,
            "representable_in_both": ["환자 요약(출처만)", "진단 후보", "평가 단계 순서", "새 근거", "원본 출처(파일·열)"],
            "graph_only_information": "없음 — 같은 정보의 다른 표현",
            "existing_patient_graph_limit": "v4 PatientGraph 는 synthetic=True 만 허용. 이 제약을 풀지 않았고, 실제 평가 문제는 식별자·출처만 담는 새 구조로 표현(원문 미저장)",
            "kg_edge_attribute_caveat": "DiseaseKG 간선 속성 verified 는 '출처 문구 확인'이면 참 — 전문의 임상 검증을 뜻하지 않음. 이 실험은 그 속성을 쓰지 않고 verification_status 문자열로 판정"}


def main(run: str, s1_run: str):
    out, sealed = OUT / f"s2_{run}", SEALED / f"s2_{run}"
    if out.exists() or sealed.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    sealed.mkdir(parents=True, mode=0o700)
    tcols = ["encounterkey"] + [f"{a}_{i}" for i in range(1, 6) for a in ("differential", "evidence")]
    st = pl.read_csv(DATA / "sct_test.csv", infer_schema_length=0, columns=tcols)
    sr = pl.read_csv(DATA / "sct_reasoning.csv", infer_schema_length=0, columns=["encounterkey", "differential", "evidence"])
    link = pl.read_parquet(SEALED / f"s1_{s1_run}" / "sct_link.parquet", columns=["row", "encounterkey", "patientdurablekey", "status", "diff_idx"])
    T = {r["encounterkey"]: r for r in st.iter_rows(named=True)}
    cache, rows = {}, []
    for pos, r in enumerate(sr.iter_rows(named=True)):
        lk = link.row(pos, named=True)
        assert lk["row"] == pos and lk["encounterkey"] == r["encounterkey"]
        status = lk["status"]
        if status == "MULTI_EVIDENCE" and lk["diff_idx"] is not None and norm(T[r["encounterkey"]][f"evidence_{lk['diff_idx']}"]) == norm(r["evidence"]):
            status = "LINKED_BY_SLOT"                                     # 같은 번호 칸의 근거와 완전 일치 → 추측 없이 확정
        raw = r["differential"] or ""
        if raw not in cache:                                              # 약어 규칙이 대소문자를 구분하므로 원문 표기 단위로 분류
            cache[raw] = classify_candidate(raw)
        c, e = cache[raw], classify_evidence(r["evidence"])
        rel = relation_status(c, e)
        rows.append({"row": pos, "encounterkey": r["encounterkey"], "patientdurablekey": lk["patientdurablekey"], "link_status": status, "cand_key": norm(raw),
                     **{f"cand_{k}": (",".join(v) if isinstance(v, list) else v) for k, v in c.items()},
                     **{f"ev_{k}": (",".join(v) if isinstance(v, list) else v) for k, v in e.items()},
                     "rel_status": rel["status"], "rel_ids": ",".join(rel["relation_ids"]), "rel_types": ",".join(rel["types"]), "rel_graph_equals_flat": rel["graph_equals_flat"],
                     **row_result(status, c, e, rel)})
    R = pl.DataFrame(rows)
    R.drop("cand_key").write_parquet(sealed / "coverage_rows.parquet")
    n = R.height
    S = lambda c, df=R: int(df[c].sum())  # noqa: E731
    funnel = funnel_table(R)
    bcols = ["cand_recognized", "cand_disease_concept", "cand_disease_whole_string", "cand_has_relation_node", "cand_hpo_whole_string", "cand_multi_disease", "cand_ambiguous"]
    variants_disagree = int((R.group_by("cand_key").agg(pl.col("cand_disease_concept").n_unique().alias("u"))["u"] > 1).sum())
    U = R.group_by("cand_key").agg(*[pl.col(c).max() for c in bcols], pl.col("cand_fail").min().alias("cand_fail"), pl.len().alias("rows"), pl.col("patientdurablekey").n_unique().alias("patients"))
    P = R.group_by("patientdurablekey").agg(pl.col("cand_disease_concept").any().alias("any_dc"), pl.col("D_directional_relation_exists").any().alias("any_d"))
    by_node = Counter(x for v in R.filter(pl.col("cand_disease_concept"))["cand_disease_nodes"].to_list() for x in v.split(","))
    freq = U.filter(pl.col("patients") >= 10).sort("rows", descending=True)
    m = mods()
    kg_dx = sorted(k for k, v in m["kg"].g.nodes.items() if v["kind"] == "DISEASE")
    v5_dx = sorted(k for k, v in m["H5C"].CONCEPTS.items() if v["kind"] in V5_DISEASE_KINDS)
    lv = lambda c: {"unique": S(c, U), "pct_unique": pc(S(c, U), U.height), "rows": S(c), "pct_rows": pc(S(c), n)}  # noqa: E731
    row_dc, uniq_dc = 100 * S("cand_disease_concept") / n, 100 * S("cand_disease_concept", U) / U.height
    res = {"run_id": run, "experiment": "EXP-MAI-005", "rows": n, "encounters": R["encounterkey"].n_unique(), "patients": R["patientdurablekey"].n_unique(),
           "all_numbers_are": "기술 통계(검정 없음, 다중성 보정 대상 아님). 행 787개는 환자 192명·내원 194건에 군집 — 독립 표본 아님",
           "columns_read": {"sct_test": tcols, "sct_reasoning": ["encounterkey", "differential", "evidence"], "s1 연결표": ["row", "encounterkey", "patientdurablekey", "status", "diff_idx"]},
           "label_columns_read": "없음(dxupdate·rationale·dxtrajectory 미적재)",
           "medmap_inventory": {"lexicon_terms": len(m["CP"].table()), "defined_non_hpo_concepts": len({v[0] for v in m["CP"].table().values() if not v[0].startswith("HP:")}),
                                "disease_concepts_in_kg": kg_dx, "disease_concepts_v5": v5_dx, "n_disease_concepts": len(set(kg_dx) | set(v5_dx)),
                                "directional_relations": len(m["rels"]), "relations_by_disease": dict(Counter(r["target_diagnosis"] for r in m["rels"])),
                                "relations_by_verification": dict(Counter(r["verification_status"] for r in m["rels"])),
                                "clinician_verified_relations": sum(is_clinician_verified(r["verification_status"]) for r in m["rels"])},
           "link": {"status": mask_dist(dict(R["link_status"].value_counts().iter_rows())), "evaluable_rows(A)": S("A_linked"), "pct": pc(S("A_linked"), n)},
           "candidates": {"unique_candidates": U.height, "candidate_keys_whose_spelling_variants_disagree": variants_disagree,
                          "level1_recognized(사전의 어떤 용어든 알아봄 — 질환 지원을 뜻하지 않음)": lv("cand_recognized"),
                          "level2_disease_concept(질환 개념으로 정규화, 부분 일치 포함)": lv("cand_disease_concept"),
                          "level2_whole_string(후보 전체가 그 질환 표현)": lv("cand_disease_whole_string"),
                          "level3_disease_with_directional_relations(방향 관계가 있는 질환)": lv("cand_has_relation_node"),
                          "level3_clinician_verified": {"unique": 0, "rows": 0, "note": "전문의 검증 관계 0개"},
                          "phenotype_term_whole_string(HPO 용어로만 일치 — 질환 개념 아님)": lv("cand_hpo_whole_string"),
                          "multi_concept": lv("cand_multi_disease"), "ambiguous": lv("cand_ambiguous"),
                          "patients_with_any_disease_concept_candidate": {"patients": S("any_dc", P), "pct": pc(S("any_dc", P), P.height)},
                          "fail_reason_method": "정규식 근사, 사람 검토 전",
                          "fail_reason_unique": mask_dist(dict(U.filter(~pl.col("cand_disease_concept"))["cand_fail"].value_counts().iter_rows())),
                          "fail_reason_rows": mask_dist(dict(R.filter(~pl.col("cand_disease_concept"))["cand_fail"].value_counts().iter_rows())),
                          "rows_by_medmap_disease": mask_dist(dict(by_node)),
                          "frequent_candidates(서로 다른 환자 10명 이상, rows = 평가 행 수)": [{"candidate": k, "rows": rws, "recognized": a, "disease_concept": b, "phenotype_whole": c_, "has_relations": d_, "fail": f}
                                                                 for k, a, b, _, d_, c_, _, _, f, rws, _ in freq.iter_rows()]},
           "evidence": {k: {"rows": S(c), "pct": pc(S(c), n)} for k, c in (
               ("문장 인식", "ev_sentence_parsed"), ("개념 1개 이상 연결", "ev_any_linked"), ("증상(HPO) 추출", "ev_symptom"), ("검사 이름 추출(사전에 있는 검사)", "ev_test_name"),
               ("사전에 없는 검사 이름 감지(연결 안 함)", "ev_unsupported_test_name"), ("검사 결과 상태 추출", "ev_result_state"), ("있음 판정 포함", "ev_assert_present"),
               ("없음(부정) 판정 포함", "ev_assert_negated"), ("대기·주문 판정 포함", "ev_assert_pending_or_ordered"), ("그 밖의 판정(과거력·타인·조건·검사 목적) 포함", "ev_assert_other"),
               ("수치 추출", "ev_numeric"), ("단위 추출", "ev_unit"), ("약어·모호 용어 미해소", "ev_ambiguous"), ("한 문장에 정보 2개 이상 추출", "ev_multi_info"),
               ("추출 성공(개념 또는 수치 1개 이상)", "ev_extracted"))},
           "evidence_note": "추출 '성공'은 무언가 연결됐다는 뜻. 옳게 추출됐는지는 사람 검토 없이 미평가",
           "evidence_linked_mentions_per_row": {"median": float(R["ev_n_linked"].median()), "mean": round(float(R["ev_n_linked"].mean()), 2), "zero_rows": int((R["ev_n_linked"] == 0).sum())},
           "evidence_clinical_context": "NOT_EVALUATED — 기존 맥락 추출(hybrid3.context)은 PE 전용 키(검사 전 확률·D-dimer 분석법·혈역학 등)만 지원",
           "relations": {"status": mask_dist(dict(R["rel_status"].value_counts().iter_rows())), "status_pct": {k: pc(v, n) for k, v in R["rel_status"].value_counts().iter_rows()},
                         "unvalidated_relation_types": mask_dist(dict(Counter(t for v in R.filter(pl.col("rel_status") == "UNVALIDATED_RELATION")["rel_types"].to_list() for t in v.split(",") if t))),
                         "Dprime_association_display_only_rows": S("Dprime_association_display_only"),
                         "VERIFIED_APPLICABLE": "구조적 0(이 자료에서 적용 조건을 확인하는 경로가 기존 코드에 없음)", "VERIFIED_CONDITION_UNKNOWN": int((R["rel_status"] == "VERIFIED_CONDITION_UNKNOWN").sum()),
                         "graph_lookup_equals_flat_lookup_rows": S("rel_graph_equals_flat"),
                         "patients_with_any_directional_relation_row": {"patients": S("any_d", P), "pct": pc(S("any_d", P), P.height)},
                         "note": "출처 문구 확인(SOURCE_TEXT_CHECKED)은 전문의 임상 검증이 아님 → UNVALIDATED_RELATION. 방향 생성에 쓰지 않음"},
           "funnel": funnel,
           "funnel_note": "F·G 는 측정값이 아니라 구조적 0: 전문의 검증 관계가 0개이고, 검증 관계가 있어도 이 자료의 적용 조건을 확인하는 구현이 없음. 구간을 붙이지 않음. 실측 병목은 A~D 에서 판정(E 도 검증 관계 0개로 사전에 알려진 0)",
           "primary": {"G_direction_generated_rows": S("G_direction_generated"), "of": n, "kind": "구조적 0(설계상 예정된 값)" if S("G_direction_generated") == 0 else "측정값",
                       "statement": "전문의 검증 관계를 요구하는 규칙 아래에서 방향 판단 생성 행 수"},
           "interpretation(사전 고정 규칙)": {
               "bottleneck_by_largest_conditional_drop(실측 단계 A~D)": bottleneck(funnel, n),
               "E_F_G": "구조적 0 — 전문의 검증 관계 0개(사전에 알려짐), 조건 확인 구현 없음. 병목 비교에서 제외",
               "disease_concept_rate": {"row_basis_pct_of_787": pc(S("cand_disease_concept"), n), "unique_candidate_basis_pct": pc(S("cand_disease_concept", U), U.height),
                                        "below_50_row_basis": row_dc < 50, "below_50_unique_basis": uniq_dc < 50,
                                        "conclusion": "질환 범위 부족" if row_dc < 50 and uniq_dc < 50 else "질환 범위 충분" if row_dc >= 50 and uniq_dc >= 50 else "결론 보류(행 기준과 고유 후보 기준이 엇갈림)"},
               "E_zero": S("E_clinician_verified_relation") == 0, "E_zero_meaning": "관계의 전문의 검증이 선행 조건",
               "post_hoc": "50% 기준과 병목 규칙은 1단계에서 후보 이름 빈도를 본 뒤 정함"},
           "hold": {"rows_held": n - S("G_direction_generated"), "pct_held": 100.0 if S("G_direction_generated") == 0 else pc(n - S("G_direction_generated"), n),
                    "reasons": mask_dist(dict(R["hold_reason"].value_counts().iter_rows())), "reasons_pct": {k: pc(v, n) for k, v in R["hold_reason"].value_counts().iter_rows()},
                    "policy": "판단 보류는 전문가 점수 0(변화 없음)이 아님. 보류 행에 점수를 채우지 않음"},
           "structure_check": structure_check(st),
           "masking": "정수 1~9 는 '<10', 분자·보수 1~9 인 비율은 '<10건', 한 칸만 가려진 분포는 최소 공개 칸도 가림. 깔때기는 행 단위 처리 상태(환자 속성 아님)라 단계 간 차이는 추가로 가리지 않음",
           "icd_concept_match": "NOT_EVALUATED — 기존 MedMap 개념의 표준 코드는 UMLS·MeSH·MONDO 뿐이고 ICD-10 연결표가 없음 → CONCEPT_MATCH·AMBIGUOUS 판정 불가"}
    dump(res, out / "s2_coverage.json")
    print("wrote", out / "s2_coverage.json")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
