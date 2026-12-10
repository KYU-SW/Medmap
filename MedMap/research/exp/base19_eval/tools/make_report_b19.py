"""BASE-19 보고서 생성(표·숫자는 결과 파일에서만, 2026-12-04). 출력: REPORT_BASE19.md"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
O = HERE / "outputs"
KBS = Path.home() / "medmap_ext_data" / "cache" / "b19_kb"


def J(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def f(x, n=3):
    return "없음" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


def main():
    md = ["# BASE-19 결과 보고서 (자동 생성 — 숫자는 outputs/*.json 에서만)", ""]
    s0 = J(O / "s0/reachability_recalc.json")
    if s0:
        c = s0["counts"]
        md += ["## S0 기존 후보 도달 집계 재계산(같은 정의, 코드 저장)", "",
               "| 집합 | 재계산 | BASE-18 보고 |", "|---|---|---|"]
        old = s0["old_reported"]
        for k, ok in (("MISS", "missing_component_exists"), ("REPR", "missing_component_representable_in_DisMech"),
                      ("ANY", "missing_component_in_any_knowledge_candidate"), ("TOP20_exD", "missing_component_in_top20_knowledge_candidates")):
            md.append(f"| {k} | {c[k]} | {old.get(ok)} |")
        md += ["", f"포함 관계: {s0['nesting']}", f"성분 단위 첫 실패 단계: {s0['component_causes(first_failing_stage)']}", ""]
    kb = J(KBS / "build_summary.json")
    if kb:
        md += ["## S1 통합 지식 저장소", "", f"- 개념 {kb['concepts_total']:,} (종류별 {kb['concepts_by_kind']}) · 비-UMLS 개념 {kb['non_umls_concepts']:,} · 용어 {kb['terms']:,}",
               f"- 관계(종류|출처): {kb['edges_by_type_src']}", f"- 교차 연결: {kb['crel']}", f"- DisMech 연결: {kb['dismech']}", ""]
        ln = J(KBS / "link_summary.json")
        if ln:
            md += [f"- 이름 연결(불확실): {ln['name_link']} · 그룹: {ln['groups']}", ""]
        lb = J(KBS / "labs_summary.json")
        if lb:
            md += [f"- 검사 항목 공통 개념: {lb['lab_concepts']} (연결 {lb['map']})", ""]
    pe = J(O / "s2/extpe_eval.json")
    if pe:
        md += ["## S2-A 추출: MIMIC-IV-Ext-PE 문서 단위(의사 2인 판정, EXTPE_DEV, 독립 아님 — 구역 규칙은 DEV 결과 확인 후 수정)", "",
               f"문서 {pe['n_docs']} · 정답 분포 {pe['gold_dist']}", "", "| 방법 | 민감도 | 특이도 | 정밀도 | F1 | kappa |", "|---|---|---|---|---|---|"]
        for m, v in pe["methods"].items():
            b = v["binary(acute+subseg vs negative)"]
            md.append(f"| {m} | {f(b['sens'])} | {f(b['spec'])} | {f(b['prec'])} | {f(b['f1'])} | {f(b['kappa'])} |")
        md.append("")
    lk = J(O / "s2/linking_eval.json")
    if lk:
        md += ["## S2-B 개념 연결: 진단명 → ICD 코드(기관 코드 = 진단명↔코드 시험 정답)", "", "| 자료 | 방법 | 정확(고유) | 3자리(고유) | 오연결(고유) | 연결 없음(고유) | 정확(행 가중) |", "|---|---|---|---|---|---|---|"]
        for ds, r in lk["datasets"].items():
            for m in ("B19", "D1"):
                u, w = r[m]["unique"], r[m]["row_weighted"]
                md.append(f"| {ds} | {m} | {f(u.get('EXACT'))} | {f(u.get('SAME3'))} | {f(u.get('WRONG'))} | {f(u.get('NO_LINK'))} | {f(w.get('EXACT'))} |")
        md.append("")
    db = J(O / "s8/diagbench_eval.json")
    if db:
        md += ["## S8-A DiagBench 공개 — 독립 MedMap 엔진(외부 모델 미사용)", "", "변형: nf=수치 우선 · ef=근거 우선 · pc=사전 상한 · off=기록 빈도 끔. 변형 선택은 DEV, EVAL 은 같은 변형 보고.", ""]
        for sp in ("DEV", "EVAL"):
            S = db["splits"].get(sp)
            if not S:
                continue
            md += [f"### {sp}", "", "| 변형 | 상위1 | 상위3 | 상위10 | 상위20 | 상위50 | 순위 목록 전체 | 전체 후보(약한 포함) | 평균 순위 후보 | 복합 빠진 성분 상위20 | 검토 민감도 | 표시율 | 정밀도 |",
                   "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for t, v in S.items():
                r = v["recall@K"]
                rv = v["review"]
                mm = v["multi_missing_recall@K"]
                md.append(f"| {t} | {f(r['1'] if '1' in r else r.get(1))} | {f(r.get('3', r.get(3)))} | {f(r.get('10', r.get(10)))} | {f(r.get('20', r.get(20)))} | {f(r.get('50', r.get(50)))} | "
                          f"{f(v['recall_ranked_all'])} | {f(v['recall_all_candidates(incl. weak lit)'])} | {f(v['mean_ranked'])} | {f(mm.get('20', mm.get(20)))} | "
                          f"{f(rv['sensitivity'])} | {f(rv['flag_rate'])} | {f(rv['precision'])} |")
            md.append("")
    ge = J(O / "s7/graph_eval.json")
    if ge:
        md += ["## S7 그래프 G0~G8 (DiagBench 공개, 매개변수 DEV 선택)", "", f"G6 제약 발동 사례: {ge['G6_constraint_cases']} · G8 구성(DEV 에서 G0 보다 F1 높은 단독): {ge['G8_components']}", "",
               "| 구성 | DEV F1 | EVAL F1 | EVAL 추가 정확 | EVAL 유지 | EVAL 완전 일치 | EVAL 단일 잘못 추가 |", "|---|---|---|---|---|---|---|"]
        for g in ge["EVAL"]:
            d, e = ge["DEV"][g] or {}, ge["EVAL"][g] or {}
            md.append(f"| {g} | {f(d.get('F1'))} | {f(e.get('F1'))} | {f(e.get('multi_add_correct'))} | {f(e.get('multi_keep'))} | {f(e.get('multi_exact'))} | {f(e.get('single_false_add'))} |")
        md.append("")
    sc = J(O / "s8/erreason_sct_eval.json")
    if sc:
        md += ["## S8-B ER-REASON SCT — 새 정보 후 가설 갱신 방향(전문의 합의 정답, 개발 사용 이력 → 독립 아님)", "",
               f"항목 {sc['n_items']} · 정답 분포 {sc['gold_dist']} · 가설 연결 실패 {sc['hypothesis_link_fail']}", "",
               "| 방법 | 3분류 정확도 | macro-F1 | 방향 일치(정답≠0) | Spearman |", "|---|---|---|---|---|"]
        for m, v in sc["methods"].items():
            md.append(f"| {m} | {f(v['acc3'])} | {f(v['macroF1_3'])} | {f(v['dir_agree_nonzero_gold'])} | {f(v.get('spearman_delta_vs_dxupdate'))} |")
        md.append("")
    (HERE / "REPORT_BASE19.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md)[:6000])


if __name__ == "__main__":
    main()
