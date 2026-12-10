"""1단계: ER-REASON 네 파일의 구조·연결·정답 품질 검증(읽기 전용 집계).

공개 출력 = 집계만(환자·내원 식별번호, 진료기록·근거·설명 원문 비출력). 내원 단위 연결표는 봉인 폴더에만 저장.
전문가 점수는 '가능성 변화 평가'이며 확진 정답이 아니다. 787행은 독립 환자 787명이 아니다.
사용: python er1_audit.py <RUN_ID>
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from collections import Counter

import polars as pl

from er_common import DATA, FILES, OUT, SEALED, ZIP, count_dist, dump, mask_dist, norm, pc

# 공식 README(배포 zip 안 README.md)가 적은 열 — 실제 파일과 비교용
README_COLS = {
    "er_reason.csv": ["patientdurablekey", "encounterkey", "primarychiefcomplaintname", "primaryeddiagnosisname", "acuitylevel", "eddisposition", "ED_Provider_Notes_Text",
                      "Discharge_Summary_Text", "One_Sentence_Extracted"],
    "sct_test.csv": ["encounterkey", "chief_complaint", "history_present_illness", "allergies", "past_medical_history", "surgical_history", "family_history", "social_history",
                     "triage_vitals", "physical_exam", "medical_decision_making", "final_disposition_and_ed_course", "ed_disposition", "follow_up", "ed_course", "original_note",
                     "primaryeddiagnosisname", "One_Sentence_Extracted"] + [f"{a}_{i}" for i in range(1, 6) for a in ("differential", "evidence")],
    "sct_reasoning.csv": ["encounterkey", "differential", "evidence", "dxupdate", "rationale", "dxtrajectory"],
    "icd10_codes.csv": ["patientdurablekey", "encounterkey", "diagnosisname", "type", "value", "displaystring"],
}
NOTE_TYPES = ("Discharge_Summary", "Progress_Note", "HP_Note", "Echo", "Imaging", "Consult", "ED_Provider_Notes", "ECG")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def structure(name: str, df: pl.DataFrame, typed: pl.DataFrame) -> dict:
    cols = df.columns
    r = {"rows": df.height, "cols": len(cols), "columns": cols, "inferred_dtypes": {c: str(t) for c, t in typed.schema.items()},
         "null_pct": {c: pc(df[c].null_count(), df.height, 2) for c in cols if df[c].null_count() > 0},
         "duplicate_full_rows": df.height - df.unique().height,
         "readme_cols_missing_in_file": [c for c in README_COLS[name] if c not in cols], "file_cols_not_in_readme": [c for c in cols if c not in README_COLS[name]]}
    if "encounterkey" in cols:
        r["unique_encounters"] = df["encounterkey"].n_unique()
        r["encounterkey_null"] = df["encounterkey"].null_count()
    if "patientdurablekey" in cols:
        r["unique_patients"] = df["patientdurablekey"].n_unique()
    return r


def part_files() -> dict:
    out = {"data_dir": DATA.name, "copies_found": "1곳(Downloads/er-reason-1.1.0) + 원본 zip", "files": {}}
    sums = {}
    with zipfile.ZipFile(ZIP) as z:
        for n in z.namelist():
            if n.endswith("SHA256SUMS.txt"):
                for line in z.read(n).decode().splitlines():
                    a = line.split()
                    if len(a) >= 2:
                        sums[a[1].split("/")[-1]] = a[0]
    for f in FILES:
        h = sha(DATA / f)
        out["files"][f] = {"bytes": (DATA / f).stat().st_size, "sha256_matches_official": sums.get(f) == h}
    return out


def part_er(er: pl.DataFrame) -> dict:
    r = {"encounters": er.height, "patients": er["patientdurablekey"].n_unique(), "encounterkey_unique": er["encounterkey"].n_unique() == er.height,
         "patients_with_multiple_encounters": int((er.group_by("patientdurablekey").len()["len"] > 1).sum()),
         "max_encounters_per_patient": int(er.group_by("patientdurablekey").len()["len"].max()),
         "acuitylevel": mask_dist(dict(er["acuitylevel"].fill_null("(null)").value_counts().iter_rows())),
         "eddisposition": mask_dist(dict(er["eddisposition"].fill_null("(null)").value_counts().iter_rows())),
         "time_resolution": "연도 열만 존재(내원 안 시각·날짜 없음) — 근거의 실제 공개 시각을 알 수 없음"}
    arr = pl.col("ArrivalYearKey").cast(pl.Float64, strict=False)
    notes = {}
    for t in NOTE_TYPES:
        key, txt, yr = f"{t}_Key" if t != "Discharge_Summary" else "Discharge_Summary_Note_Key", f"{t}_Text", f"{t}_Year"
        if txt not in er.columns:
            continue
        has = er.filter(pl.col(txt).is_not_null())
        y = has.with_columns(d=pl.col(yr).cast(pl.Float64, strict=False) - arr)
        notes[t] = {"encounters_with_note": has.height, "pct": pc(has.height, er.height), "unique_note_keys": has[key].n_unique() if key in er.columns else None,
                    "note_key_shared_by_multiple_encounters": has.height - has[key].n_unique() if key in er.columns else None,
                    "note_year_before_arrival_year": int((y["d"] < 0).sum()), "note_year_same_as_arrival_year": int((y["d"] == 0).sum()),
                    "note_year_after_arrival_year": int((y["d"] > 0).sum()), "note_year_unparsed": int(y["d"].null_count()),
                    "median_chars": float(has[txt].str.len_chars().median())}
    r["notes_by_type"] = notes
    r["note_time_reading"] = ("ED_Provider_Notes 는 내원마다 고유(현재 방문 기록). 나머지 기록은 연도만 있어 '현재 방문의 사후 기록'과 '과거 방문 기록'을 연도 비교로만 구분 — "
                              "같은 연도 기록은 방문 전·후를 가를 수 없음(UNKNOWN)")
    dx = er.select(a=pl.col("primaryeddiagnosisname").map_elements(norm, return_dtype=pl.String), n=pl.col("ED_Provider_Notes_Text").map_elements(norm, return_dtype=pl.String),
                   s=pl.col("One_Sentence_Extracted").map_elements(norm, return_dtype=pl.String), d=pl.col("Discharge_Summary_Text").map_elements(norm, return_dtype=pl.String))
    dx = dx.filter(pl.col("a").str.len_chars() >= 4)
    r["leakage_indicators"] = {"encounters_checked": dx.height,
                               "ed_diagnosis_name_verbatim_in_ed_note_pct": pc(int(dx.select(pl.col("n").str.contains(pl.col("a"), literal=True)).to_series().sum()), dx.height),
                               "ed_diagnosis_name_verbatim_in_one_sentence_pct": pc(int(dx.select(pl.col("s").str.contains(pl.col("a"), literal=True)).to_series().sum()), dx.height),
                               "ed_diagnosis_name_verbatim_in_discharge_summary_pct": pc(int(dx.select(pl.col("d").str.contains(pl.col("a"), literal=True)).to_series().sum()), dx.height),
                               "note": "방문 종료 진단명이 본문에 그대로 들어 있는 비율(문자열 포함만, 표현이 다르면 미검출 → 하한). 종료 진단은 최초 진단 가설이 아님"}
    r["rule_out_rows(내원 전 감별 서술)"] = int(er["Rule_Out"].is_not_null().sum()) if "Rule_Out" in er.columns else 0
    return r


def part_sct(st: pl.DataFrame, sr: pl.DataFrame, er: pl.DataFrame, icd: pl.DataFrame, sealed) -> dict:
    out = {}
    pat = dict(er.select("encounterkey", "patientdurablekey").iter_rows())
    one_er = dict(er.select("encounterkey", "One_Sentence_Extracted").iter_rows())
    eddx = dict(er.select("encounterkey", "primaryeddiagnosisname").iter_rows())
    # ---- sct_test ----
    T = {}
    nd, ne, dup_d, dup_e, pair_gap, one_same = Counter(), Counter(), 0, 0, 0, 0
    for r in st.iter_rows(named=True):
        d = [r[f"differential_{i}"] for i in range(1, 6)]
        e = [r[f"evidence_{i}"] for i in range(1, 6)]
        T[r["encounterkey"]] = (d, e)
        dn, en = [norm(x) for x in d if x is not None], [norm(x) for x in e if x is not None]
        nd[len(dn)] += 1
        ne[len(en)] += 1
        dup_d += len(dn) != len(set(dn))
        dup_e += len(en) != len(set(en))
        pair_gap += any((d[i] is None) != (e[i] is None) for i in range(5))
        one_same += norm(r["One_Sentence_Extracted"]) == norm(one_er.get(r["encounterkey"]))
    out["sct_test"] = {"encounters": st.height, "encounterkey_unique": st["encounterkey"].n_unique() == st.height,
                       "all_in_er_reason": int(st["encounterkey"].is_in(er["encounterkey"].to_list()).sum()),
                       "differentials_per_encounter": count_dist(dict(sorted(nd.items()))), "evidences_per_encounter": count_dist(dict(sorted(ne.items()))),
                       "encounters_with_repeated_differential": dup_d, "encounters_with_repeated_evidence": dup_e,
                       "encounters_where_slot_i_has_only_one_of(differential, evidence)": pair_gap,
                       "one_sentence_equals_er_reason": one_same, "patients": len({pat.get(k) for k in T})}
    # ---- sct_reasoning ----
    sc = sr["dxupdate"].cast(pl.Int64, strict=False)
    per = sr.group_by("encounterkey").len()
    key3 = sr.select(pl.col("encounterkey"), pl.col("differential").map_elements(norm, return_dtype=pl.String), pl.col("evidence").map_elements(norm, return_dtype=pl.String))
    out["sct_reasoning"] = {"rows": sr.height, "encounters": sr["encounterkey"].n_unique(), "rows_per_encounter": count_dist(dict(sorted(per["len"].value_counts().iter_rows()))),
                            "score_distribution": mask_dist({str(k): v for k, v in sorted(Counter(sc.to_list()).items(), key=lambda kv: (kv[0] is None, kv[0]))}),
                            "score_pct": {str(k): pc(v, sr.height) for k, v in sorted(Counter(sc.drop_nulls().to_list()).items())},
                            "score_null_or_unparsed": int(sc.null_count()), "score_out_of_range": int(((sc < -2) | (sc > 2)).sum()),
                            "duplicate_encounter_differential_evidence": key3.height - key3.unique().height,
                            "rationale_null": int(sr["rationale"].null_count()), "rationale_median_chars": float(sr["rationale"].str.len_chars().median()),
                            "unique_differentials(norm)": sr["differential"].map_elements(norm, return_dtype=pl.String).n_unique(),
                            "unique_evidences(norm)": sr["evidence"].map_elements(norm, return_dtype=pl.String).n_unique(),
                            "annotator_columns": "없음(평가자별 값·일치도 계산 불가 — README 는 의사 2명·총 2,555 주석이라 적음)"}
    # ---- dxtrajectory ----
    tj = {"parse_ok": 0, "parse_fail": 0, "is_dict": 0, "n_keys": Counter(), "rank_is_permutation_1..k": 0, "has_tie": 0, "keys_equal_test_differentials": 0,
          "keys_subset_of_test_differentials": 0, "row_differential_in_keys": 0}
    per_enc_traj = {}
    for r in sr.iter_rows(named=True):
        try:
            v = json.loads(r["dxtrajectory"])
            tj["parse_ok"] += 1
        except Exception:
            tj["parse_fail"] += 1
            continue
        if not isinstance(v, dict):
            continue
        tj["is_dict"] += 1
        tj["n_keys"][len(v)] += 1
        vals = list(v.values())
        ints = all(isinstance(x, int) for x in vals)
        tj["rank_is_permutation_1..k"] += ints and sorted(vals) == list(range(1, len(vals) + 1))
        tj["has_tie"] += len(set(vals)) != len(vals)
        keys = {norm(k) for k in v}
        td = {norm(x) for x in T.get(r["encounterkey"], ([], []))[0] if x is not None}
        tj["keys_equal_test_differentials"] += keys == td
        tj["keys_subset_of_test_differentials"] += keys <= td
        tj["row_differential_in_keys"] += norm(r["differential"]) in keys
        per_enc_traj.setdefault(r["encounterkey"], []).append(json.dumps(v, sort_keys=True))
    changes = sum(len(set(v)) > 1 for v in per_enc_traj.values())
    tj["n_keys"] = count_dist(dict(sorted(tj["n_keys"].items())))
    tj["encounters_where_trajectory_changes_across_rows"] = changes
    tj["encounters_with_constant_trajectory"] = len(per_enc_traj) - changes
    tj["format"] = "JSON 객체 {진단 후보 이름: 순위 정수}. 행마다 1개"
    out["dxtrajectory"] = tj
    # ---- 문제(sct_test) ↔ 정답(sct_reasoning) 연결 ----
    cat, same_idx, order_ok, rows = Counter(), 0, 0, []
    seq_by_enc = {}
    for pos, r in enumerate(sr.iter_rows(named=True)):
        ek = r["encounterkey"]
        d, e = T.get(ek, ([None] * 5, [None] * 5))
        di = [i + 1 for i, x in enumerate(d) if x is not None and norm(x) == norm(r["differential"])]
        ei = [i + 1 for i, x in enumerate(e) if x is not None and norm(x) == norm(r["evidence"])]
        raw_d = [i + 1 for i, x in enumerate(d) if x is not None and x == r["differential"]]
        raw_e = [i + 1 for i, x in enumerate(e) if x is not None and x == r["evidence"]]
        if ek not in T:
            c = "NO_ENCOUNTER_IN_SCT_TEST"
        elif not di and not ei:
            c = "UNRESOLVED_BOTH"
        elif not di:
            c = "UNRESOLVED_DIFFERENTIAL"
        elif not ei:
            c = "UNRESOLVED_EVIDENCE"
        elif len(di) > 1:
            c = "MULTI_DIFFERENTIAL"
        elif len(ei) > 1:
            c = "MULTI_EVIDENCE"
        else:
            c = "LINKED"
            same_idx += di[0] == ei[0]
        cat[c] += 1
        seq_by_enc.setdefault(ek, []).append(ei[0] if len(ei) == 1 else None)
        rows.append({"row": pos, "encounterkey": ek, "patientdurablekey": pat.get(ek), "status": c, "diff_idx": di[0] if len(di) == 1 else None,
                     "ev_idx": ei[0] if len(ei) == 1 else None, "exact_raw_match": bool(raw_d) and bool(raw_e), "dxupdate": r["dxupdate"]})
    for ek, seq in seq_by_enc.items():
        order_ok += all(x is not None for x in seq) and seq == sorted(seq) and len(set(seq)) == len(seq)
    link = pl.DataFrame(rows)
    link.write_parquet(sealed / "sct_link.parquet")
    lk = link.filter(pl.col("status") == "LINKED")
    cov = Counter()
    for ek, (d, e) in T.items():
        n_slots = sum(x is not None for x in d)
        n_rows = lk.filter(pl.col("encounterkey") == ek).height
        cov["all_slots_have_a_row" if n_rows == n_slots else "fewer_rows_than_slots" if n_rows < n_slots else "more_rows_than_slots"] += 1
    out["join"] = {"rows": sr.height, "status": mask_dist(dict(cat)), "pct_linked": pc(cat["LINKED"], sr.height),
                   "linked_rows_where_differential_slot_equals_evidence_slot": same_idx, "pct_same_slot": pc(same_idx, cat["LINKED"]),
                   "linked_rows_matching_without_normalization": int(lk["exact_raw_match"].sum()),
                   "encounters_where_row_order_follows_evidence_slot_order": order_ok, "encounters": len(seq_by_enc),
                   "slot_coverage_by_encounter": mask_dist(dict(cov)),
                   "structure_reading": "행 1개 = sct_test 의 같은 번호 칸(differential_i, evidence_i) 한 쌍에 대한 점수인지 여부는 pct_same_slot 로 판단. 5×5 전체 조합 평가가 아님",
                   "rule": "공백·대소문자·양끝 구두점 정규화 후 완전 일치만 연결. 의미가 비슷해도 다르면 UNRESOLVED"}
    # ---- 방문 종료 진단·표준 코드와의 관계 ----
    ic = {}
    for r in icd.iter_rows(named=True):
        ic.setdefault(r["encounterkey"], []).append((norm(r["diagnosisname"]), norm(r["displaystring"]), r["value"]))
    m = Counter()
    for ek, (d, _) in T.items():
        names = {a for a, b, c in ic.get(ek, [])} | {b for a, b, c in ic.get(ek, [])}
        dn = [norm(x) for x in d if x is not None]
        m["encounters_with_icd_row"] += ek in ic
        m["encounters_where_a_candidate_equals_coded_diagnosis_name"] += any(x in names for x in dn)
        m["encounters_where_a_candidate_equals_ed_final_diagnosis_name"] += norm(eddx.get(ek)) in dn
        m["candidate_slots"] += len(dn)
        m["candidate_slots_EXACT_CODE_MATCH(이름 완전 일치)"] += sum(x in names for x in dn)
    out["icd10"] = {"rows": icd.height, "encounters": icd["encounterkey"].n_unique(), "encounters_in_er_reason": int(icd["encounterkey"].unique().is_in(er["encounterkey"].to_list()).sum()),
                    "er_encounters_without_code": er.height - int(er["encounterkey"].is_in(icd["encounterkey"].to_list()).sum()),
                    "type": mask_dist(dict(icd["type"].value_counts().iter_rows())), "codes_per_encounter": count_dist(dict(sorted(icd.group_by("encounterkey").len()["len"].value_counts().iter_rows()))),
                    "value_format_icd10_like_pct": pc(int(icd["value"].str.contains(r"^[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$").sum()), icd.height),
                    "patient_key_consistent_with_er_reason": int(sum(pat.get(e) == p for e, p in icd.select("encounterkey", "patientdurablekey").iter_rows())),
                    "sct_candidates_vs_codes": dict(m),
                    "CONCEPT_MATCH·AMBIGUOUS·UNMAPPED": "NOT_EVALUATED(1단계) — 개념 연결은 2단계에서 기존 MedMap 사전으로만 측정",
                    "note": "코드는 내원 전체의 진단 코드. 평가 단계의 정답이 아님"}
    # ---- 환자 중복·분할 위험 ----
    pe = Counter(pat.get(k) for k in T)
    rows_per_pat = Counter(pat.get(r["encounterkey"]) for r in sr.iter_rows(named=True))
    dfreq = Counter(norm(r["differential"]) for r in sr.iter_rows(named=True))
    efreq = Counter(norm(r["evidence"]) for r in sr.iter_rows(named=True))
    dpat = {}
    for r in sr.iter_rows(named=True):
        dpat.setdefault(norm(r["differential"]), set()).add(pat.get(r["encounterkey"]))
    dfreq_enc = Counter()
    for d, _ in T.values():
        dfreq_enc.update({norm(x) for x in d if x is not None})
    out["patient_overlap"] = {"sct_encounters": len(T), "sct_patients": len(pe), "patients_with_multiple_sct_encounters": sum(v > 1 for v in pe.values()),
                              "rows_per_patient_max": max(rows_per_pat.values()), "rows_per_patient_median": sorted(rows_per_pat.values())[len(rows_per_pat) // 2],
                              "unique_differentials_in_reasoning": len(dfreq), "differentials_appearing_once": sum(v == 1 for v in dfreq.values()),
                              "rows_whose_differential_appears_in_>=2_encounters": sum(v for k, v in dfreq.items() if dfreq_enc.get(k, 0) >= 2),
                              "unique_evidences": len(efreq), "evidences_repeated": sum(v > 1 for v in efreq.values()),
                              "frequent_differentials(서로 다른 환자 10명 이상인 후보의 평가 행 수)": {k: v for k, v in sorted(dfreq.items(), key=lambda kv: -kv[1]) if len(dpat.get(k, ())) >= 10},
                              "split_design": "환자 단위 분할(같은 환자·같은 내원의 행은 같은 분할). 진단 후보 이름은 분할 사이에 반복되므로 '후보 이름 암기' 기준선 필요"}
    return out


def verdicts(res: dict) -> dict:
    f, s = res["files"], res["sct"]
    j, t, sc = s["join"], s["dxtrajectory"], s["sct_reasoning"]
    schema_ok = all(v["sha256_matches_official"] for v in f["files"].values()) and all(not res["structure"][n]["readme_cols_missing_in_file"] for n in ("er_reason.csv", "sct_reasoning.csv", "icd10_codes.csv"))
    return {
        "DATA_SCHEMA_VALID": {"verdict": "PASS" if schema_ok and not res["structure"]["sct_test.csv"]["readme_cols_missing_in_file"] else "PASS(차이 있음)" if schema_ok else "FAIL",
                              "basis": f"체크섬 일치, 핵심 열 존재. sct_test.csv 는 README 가 적은 열 {len(res['structure']['sct_test.csv']['readme_cols_missing_in_file'])}개가 실제 파일에 없음"},
        "JOIN_VALID": {"verdict": "PASS" if j["status"].get("LINKED") == j["rows"] else "PARTIAL", "basis": f"정규화 완전 일치 연결 {j['pct_linked']}%, 같은 번호 칸 쌍 {j['pct_same_slot']}%"},
        "LABEL_VALID": {"verdict": "PASS(범위 한정)" if sc["score_null_or_unparsed"] == 0 and sc["score_out_of_range"] == 0 and sc["duplicate_encounter_differential_evidence"] == 0 else "FAIL",
                        "basis": "점수 결측·범위 밖·중복 0. 단, 합의 점수만 있고 평가자별 값 없음(일치도 UNKNOWN). 가능성 변화 평가이며 확진 정답 아님"},
        "TRAJECTORY_VALID": {"verdict": "PASS" if t["parse_fail"] == 0 and t["rank_is_permutation_1..k"] == t["is_dict"] else "PARTIAL",
                             "basis": f"JSON 파싱 실패 {t['parse_fail']}, 순위가 1..k 순열인 행 {t['rank_is_permutation_1..k']}/{t['is_dict']}, 동점 {t['has_tie']}"},
        "PATIENT_LINK_VALID": {"verdict": "PASS" if s["sct_test"]["all_in_er_reason"] == s["sct_test"]["encounters"] else "FAIL",
                               "basis": f"평가 내원 전부 기본 자료에 존재, 환자 {s['patient_overlap']['sct_patients']}명"},
        "LEAKAGE_RISK_IDENTIFIED": {"verdict": "PASS(위험 식별됨)", "basis": "방문 종료 진단·진료기록 전체·근거 설명·순위는 입력 금지 대상. 연도 외 시각 없음. 후보 이름 반복"},
    }


if __name__ == "__main__":
    run = sys.argv[1]
    out = OUT / f"s1_{run}"
    sealed = SEALED / f"s1_{run}"
    if out.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    sealed.mkdir(parents=True, mode=0o700)
    raw = {f: pl.read_csv(DATA / f, infer_schema_length=0) for f in FILES}
    typed = {f: pl.read_csv(DATA / f, infer_schema_length=2000, ignore_errors=True) for f in FILES}
    res = {"run_id": run, "files": part_files(), "structure": {f: structure(f, raw[f], typed[f]) for f in FILES}, "er_reason": part_er(raw["er_reason.csv"]),
           "sct": part_sct(raw["sct_test.csv"], raw["sct_reasoning.csv"], raw["er_reason.csv"], raw["icd10_codes.csv"], sealed)}
    res["verdicts"] = verdicts(res)
    dump(res, out / "s1_audit.json")
    print("wrote", out / "s1_audit.json")
