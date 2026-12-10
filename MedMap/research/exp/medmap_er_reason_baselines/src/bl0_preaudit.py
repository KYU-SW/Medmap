"""실행 전 읽기 전용 점검(정답 점수 미적재).
1) 연결 재확인: 1단계 연결표 + 같은 번호 칸 완전 일치만 확정. 의미 유사 연결 없음.
2) 요약 누수 감사: sct_test 한 문장 요약에 방문 종료 진단명·해당 후보 이름이 문자열로 들어 있는 비율(하한).
3) 반복 표현: 후보 이름·근거 문장이 여러 환자에 반복되는 정도.
공개 출력 = 집계만. 사용: python bl0_preaudit.py <RUN_ID>
"""
from __future__ import annotations

import sys
from collections import Counter

import polars as pl

from bl_common import DATA, OUT, S1_RUN, SEALED, count_dist, dump, mask_dist, norm, pc


def linked_rows() -> pl.DataFrame:
    """평가 행 연결(1단계 정규화 완전 일치 + 같은 번호 칸 근거 완전 일치). 점수 열은 읽지 않는다."""
    tcols = ["encounterkey", "One_Sentence_Extracted"] + [f"{a}_{i}" for i in range(1, 6) for a in ("differential", "evidence")]
    st = pl.read_csv(DATA / "sct_test.csv", infer_schema_length=0, columns=tcols)
    sr = pl.read_csv(DATA / "sct_reasoning.csv", infer_schema_length=0, columns=["encounterkey", "differential", "evidence"])
    lk = pl.read_parquet(SEALED / f"s1_{S1_RUN}" / "sct_link.parquet", columns=["row", "encounterkey", "patientdurablekey", "status", "diff_idx", "ev_idx"])
    T = {r["encounterkey"]: r for r in st.iter_rows(named=True)}
    rows = []
    for pos, r in enumerate(sr.iter_rows(named=True)):
        l = lk.row(pos, named=True)
        assert l["row"] == pos and l["encounterkey"] == r["encounterkey"]
        st_ = l["status"]
        slot = l["diff_idx"]
        if st_ == "MULTI_EVIDENCE" and slot is not None and norm(T[r["encounterkey"]][f"evidence_{slot}"]) == norm(r["evidence"]):
            st_ = "LINKED_BY_SLOT"
        ok = st_ in ("LINKED", "LINKED_BY_SLOT")
        t = T.get(r["encounterkey"], {})
        rows.append({"row": pos, "encounterkey": r["encounterkey"], "patientdurablekey": l["patientdurablekey"], "link_status": st_, "linked": ok, "slot": slot if ok else None,
                     "candidate": t.get(f"differential_{slot}") if ok else None, "evidence": t.get(f"evidence_{slot}") if ok else None,
                     "summary": t.get("One_Sentence_Extracted") if ok else None})
    return pl.DataFrame(rows)


def main(run):
    out = OUT / f"s0_{run}"
    if out.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    R = linked_rows()
    L = R.filter(pl.col("linked"))
    er = pl.read_csv(DATA / "er_reason.csv", infer_schema_length=0, columns=["encounterkey", "primaryeddiagnosisname"])
    fin = dict(er.iter_rows())
    enc = L.unique("encounterkey")
    s_has_final = [norm(fin.get(e)) in norm(s) for e, s in enc.select("encounterkey", "summary").iter_rows() if len(norm(fin.get(e))) >= 4]
    s_has_cand = [norm(c) in norm(s) for c, s in L.select("candidate", "summary").iter_rows() if len(norm(c)) >= 4]
    e_has_final = [norm(fin.get(e)) in norm(v) for e, v in L.select("encounterkey", "evidence").iter_rows() if len(norm(fin.get(e))) >= 4]
    # 반복 표현
    pc_ = {}
    for c, p in L.select("candidate", "patientdurablekey").iter_rows():
        pc_.setdefault(norm(c), set()).add(p)
    pe = {}
    for v, p in L.select("evidence", "patientdurablekey").iter_rows():
        pe.setdefault(norm(v), set()).add(p)
    res = {"run_id": run, "rows_total": R.height, "rows_linked": L.height, "link_status": mask_dist(dict(R["link_status"].value_counts().iter_rows())),
           "encounters_linked": L["encounterkey"].n_unique(), "patients_linked": L["patientdurablekey"].n_unique(),
           "label_columns_read": "없음(점수·근거 설명·순위 미적재)",
           "summary_leakage_audit": {
               "encounters_checked": len(s_has_final), "summary_contains_ed_final_diagnosis_name": sum(s_has_final), "pct": pc(sum(s_has_final), len(s_has_final)),
               "rows_checked": len(s_has_cand), "summary_contains_current_candidate_name": sum(s_has_cand), "pct_rows": pc(sum(s_has_cand), len(s_has_cand)),
               "evidence_contains_ed_final_diagnosis_name(참고)": sum(e_has_final), "evidence_rows_checked": len(e_has_final),
               "method": "정규화 문자열 포함(대소문자·공백만). 표현이 다르면 미검출 → 하한",
               "note": "요약은 같은 내원의 모든 평가 칸에 공통 — 요약 작성 시점이 평가 단계보다 앞서는지 자료로 확인 불가(UNKNOWN)"},
           "repetition": {"unique_candidates": len(pc_), "candidates_in_>=2_patients": sum(len(v) >= 2 for v in pc_.values()),
                          "rows_with_candidate_in_>=2_patients": sum(len(pc_[norm(c)]) >= 2 for c in L["candidate"].to_list()),
                          "unique_evidences": len(pe), "evidences_in_>=2_patients": sum(len(v) >= 2 for v in pe.values()),
                          "rows_with_evidence_in_>=2_patients": sum(len(pe[norm(v)]) >= 2 for v in L["evidence"].to_list())}}
    dump(res, out / "s0_preaudit.json")
    print("wrote", out / "s0_preaudit.json")


if __name__ == "__main__":
    main(sys.argv[1])
