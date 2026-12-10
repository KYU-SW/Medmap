"""EXP-MAI-006: ER-REASON 전문가 가능성 변화 점수 예측 — 단순 기준선과 '새 근거 문장' 효과(사후 설계 탐색 실험). 1차 심사 반영본.

방법(모두 같은 환자 단위 5겹, 같은 겹 정의)
  A 항상 0 / B 학습 겹 최빈 점수 / C 후보 이름만 / D 후보 이름 + 같은 칸 근거 문장
  음성 대조 D_shuf: 각 시험 겹 안에서 근거 문장을 무작위로 섞어 학습된 D 모델에 입력, 순열 100회(원래 결과와 분리 보고)
  E(요약 추가): 실행 전 감사에서 요약의 방문 종료 진단명 포함(하한 9.8% 내원)을 해결할 수 없어 차단.
모델(C·D 동일, 고정 설정 — 조정 없음): 열별 TF-IDF(단어 1~2gram, 소문자, sublinear_tf, min_df=1) → 다항 로지스틱 회귀(C=1.0, lbfgs, max_iter=5000).
  특징 추출기와 모델은 각 학습 겹에서만 적합.
사전 지정 민감도: (1) 분할 반복 — salt 만 바꾼 5겹 10회, (2) 근거 문장에 종료 진단명이 문자열로 들어 있는 행 제외(필터에만 사용).
정답: sct_reasoning.dxupdate. 연결된 행만. 공개 출력 = 집계(가림). 행 단위 예측·가리지 않은 결과는 봉인 폴더.
사용: python bl1_models.py <RUN_ID> <preaudit RUN_ID>
"""
from __future__ import annotations

import json
import os
import sys
import time

import numpy as np
import polars as pl
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from bl0_preaudit import linked_rows
from bl_common import BL_SEALED, DATA, EV, OUT, dump, mask_dist, norm, small

K, SEED, NBOOT, NPERM, NREP = 5, 20261112, 2000, 100, 10
SALT = "EXP-MAI-005"
SC = (-2, -1, 0, 1, 2)
TFIDF = dict(analyzer="word", ngram_range=(1, 2), lowercase=True, sublinear_tf=True, min_df=1)
LR = dict(C=1.0, solver="lbfgs", max_iter=5000)
PRIMARY = "exact_of_all(보류=오답)"
DIRK = "direction_of_all(보류=오답)"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def make_model(cols: list) -> Pipeline:
    return Pipeline([("feat", ColumnTransformer([(c, TfidfVectorizer(**TFIDF), c) for c in cols])), ("clf", LogisticRegression(**LR))])


def load() -> pl.DataFrame:
    R = linked_rows()
    y = pl.read_csv(DATA / "sct_reasoning.csv", infer_schema_length=0, columns=["dxupdate"])["dxupdate"].cast(pl.Int64, strict=False)
    er = pl.read_csv(DATA / "er_reason.csv", infer_schema_length=0, columns=["encounterkey", "primaryeddiagnosisname"])
    fin = {k: norm(v) for k, v in er.iter_rows()}
    R = R.with_columns(y=y).filter(pl.col("linked"))
    R = R.with_columns(cand_n=pl.col("candidate").map_elements(norm, return_dtype=pl.String),
                       ev_has_final=pl.struct("encounterkey", "evidence").map_elements(
                           lambda r: len(fin.get(r["encounterkey"], "")) >= 4 and fin[r["encounterkey"]] in norm(r["evidence"]), return_dtype=pl.Boolean))
    assert R["y"].null_count() == 0 and R["y"].is_in(list(SC)).all()
    assert R["patientdurablekey"].null_count() == 0
    return R


def with_folds(R: pl.DataFrame, salt: str) -> pl.DataFrame:
    return R.with_columns(fold=pl.col("patientdurablekey").map_elements(lambda p: EV.patient_fold(p, K, salt), return_dtype=pl.Int64))


def run_cv(R: pl.DataFrame, nperm: int = 0, seed: int = SEED) -> tuple[dict, list, list]:
    """겹 밖 예측. 반환: (방법별 예측, 순열별 D_shuf 예측 목록, 겹별 정보). 모든 행이 정확히 한 번 시험됨."""
    n = R.height
    pred = {m: [None] * n for m in ("A", "B", "C", "D")}
    perms = [[None] * n for _ in range(nperm)]
    info = []
    rng = np.random.default_rng(seed)
    folds = R["fold"].to_numpy()
    y = R["y"].to_numpy()
    for k in range(K):
        te, tr = np.where(folds == k)[0], np.where(folds != k)[0]
        Xtr, Xte = R[tr].to_pandas(), R[te].to_pandas()
        b = EV.baseline_train_mode([int(v) for v in y[tr]], len(te))
        mc, md = make_model(["candidate"]).fit(Xtr, y[tr]), make_model(["candidate", "evidence"]).fit(Xtr, y[tr])
        pc_, pd_ = mc.predict(Xte), md.predict(Xte)
        for j, i in enumerate(te):
            pred["A"][i], pred["B"][i], pred["C"][i], pred["D"][i] = 0, int(b[j]), int(pc_[j]), int(pd_[j])
        ev = Xte["evidence"].to_numpy()
        for q in range(nperm):
            sh = Xte.copy()
            sh["evidence"] = ev[rng.permutation(len(te))]
            ps = md.predict(sh)
            for j, i in enumerate(te):
                perms[q][i] = int(ps[j])
        seen = set(R["cand_n"].to_numpy()[tr])
        info.append({"fold": str(k), "test_rows": int(len(te)), "train_rows": int(len(tr)), "test_patients": int(R[te]["patientdurablekey"].n_unique()),
                     "train_classes": ",".join(str(int(v)) for v in sorted(set(y[tr]))), "train_mode": str(b[0]),
                     "test_rows_candidate_seen_in_train": int(sum(c in seen for c in R["cand_n"].to_numpy()[te]))})
    assert all(v is not None for p in pred.values() for v in p)
    return pred, perms, info


def r2(x):
    return None if x is None else round(float(x), 2)


def masked_rate(k, n):
    """분자 또는 보수가 1~9 면 비율 가림(0.01 단위)."""
    if n == 0:
        return None
    return "<10건" if small(k, n) else round(k / n, 2)


def ci_pack(c, nd=2):
    """공개는 0.01 단위. 판정은 반올림 전 원 구간으로(verdict 에 원값 전달)."""
    return {"ci95": [round(float(v), nd) for v in c["ci95"]] if c and c["ci95"] else None, "n_valid": c["n_valid"] if c else None}


def verdict(ci):
    if not ci:
        return "구간 없음"
    return "개선(구간 하한 > 0)" if ci[0] > 0 else "악화(구간 상한 < 0)" if ci[1] < 0 else "차이 불확실(구간이 0 포함)"


def agree_rule(main_v: str, n_imp: int, n_worse: int) -> bool:
    half = NREP / 2
    if main_v.startswith("개선"):
        return n_imp > half
    if main_v.startswith("악화"):
        return n_worse > half
    return n_imp <= half and n_worse <= half


def dir3(v):
    return "증가" if v > 0 else "감소" if v < 0 else "변화 없음"


def confusion3(y, p) -> dict:
    """3×3(방향) 혼동 행렬. 1~9 칸이 하나라도 있으면 공개하지 않음(행·열 합·비율과 연립 복원 방지)."""
    labs = ("감소", "변화 없음", "증가")
    m = {a: {b: 0 for b in labs} for a in labs}
    for a, b in zip(y, p):
        m[dir3(a)][dir3(b)] += 1
    if any(0 < v < 10 for r in m.values() for v in r.values()):
        return {"note": "10 미만 칸이 있어 미공개(봉인 파일에만)"}
    return m


def group_exact(keys, y, p) -> dict:
    acc = {}
    for g, a, b in zip(keys, y, p):
        acc.setdefault(g, []).append(a == b)
    a = np.array([np.mean(v) for v in acc.values()])
    return {"groups": len(acc), "median": r2(np.median(a)), "q25": r2(np.quantile(a, 0.25)), "q75": r2(np.quantile(a, 0.75))}


def subset_rates(idx, y, pred, methods) -> dict:
    out = {"rows": int(len(idx)) if len(idx) >= 10 else "<10"}
    for m in methods:
        k = sum(y[i] == pred[m][i] for i in idx)
        out[m] = masked_rate(k, len(idx)) if len(idx) >= 10 else "<10건"
    return out


def main(run: str, pre_run: str):
    out, sealed = OUT / f"s1_{run}", BL_SEALED / f"s1_{run}"
    if out.exists() or sealed.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    BL_SEALED.mkdir(mode=0o700, exist_ok=True)
    os.chmod(BL_SEALED, 0o700)
    sealed.mkdir(mode=0o700)
    pre = json.loads((OUT / f"s0_{pre_run}" / "s0_preaudit.json").read_text(encoding="utf-8"))
    R = with_folds(load(), SALT)
    assert R.height == pre["rows_linked"], (R.height, pre["rows_linked"])
    y = R["y"].to_list()
    pats = R["patientdurablekey"].to_list()
    ov = EV.fold_overlap(pats, R["encounterkey"].to_list(), K)
    assert ov["patients_in_multiple_folds"] == 0 and ov["encounters_in_multiple_folds"] == 0
    pred, perms, info = run_cv(R, NPERM)
    unmasked = {}
    log("main cv done")
    pl.DataFrame({"row": R["row"], "encounterkey": R["encounterkey"], "patientdurablekey": R["patientdurablekey"], "fold": R["fold"], "y": R["y"],
                  "ev_has_final": R["ev_has_final"], **{f"pred_{m}": v for m, v in pred.items()}}).write_parquet(sealed / "predictions.parquet")
    pl.DataFrame({f"perm_{q}": v for q, v in enumerate(perms)}).write_parquet(sealed / "shuffle_predictions.parquet")
    res = {"run_id": run, "experiment": "EXP-MAI-006", "design": "사후 설계 탐색 실험(전체 점수 분포를 이미 봄). 단일 기관, 독립 외부 검증 아님",
           "rows": R.height, "encounters": R["encounterkey"].n_unique(), "patients": R["patientdurablekey"].n_unique(), "rows_excluded_unlinked": pre["rows_total"] - R.height,
           "label_distribution": mask_dist({str(s): sum(v == s for v in y) for s in SC}),
           "no_abstention_note": "모든 방법이 보류 없이 점수를 냄 → '전체 기준'과 '판단한 행 기준' 지표가 같음",
           "folds": {"k": str(K), "assignment": f"sha256('{SALT}|환자키') mod 5", "patients_in_multiple_folds": ov["patients_in_multiple_folds"],
                     "encounters_in_multiple_folds": ov["encounters_in_multiple_folds"], "rows_per_fold": [str(v) for v in ov["rows_per_fold"]], "detail": info,
                     "note": "겹별 값은 학습 행을 공유 — 독립 반복이 아님. 분할은 점수로 층화하지 않음"},
           "model": {"features": "열별 TF-IDF " + json.dumps(TFIDF), "classifier": "LogisticRegression " + json.dumps(LR), "tuning": "없음(사전 고정)",
                     "C_inputs": ["candidate"], "D_inputs": ["candidate", "evidence"],
                     "E": f"BLOCKED — 요약 누수 해결 불가(사전 감사: 요약에 방문 종료 진단명 포함 하한 {pre['summary_leakage_audit']['pct']}% 내원)",
                     "plan_note": "03 계획서의 B1'(후보 이름 암기)은 C(후보 이름만 TF-IDF+로지스틱)로 구현"},
           "methods": {}, "comparisons": {}}
    for m, p in pred.items():
        mt = EV.metrics(y, p)
        fold_m = []
        for k in range(K):
            ii = [i for i in range(len(y)) if R["fold"][i] == k]
            fold_m.append(masked_rate(sum(y[i] == p[i] for i in ii), len(ii)))
        res["methods"][m] = {"exact": r2(mt[PRIMARY]), "direction": r2(mt[DIRK]), "mae": r2(mt["mae_among_answered"]),
                             "weighted_kappa(점 추정만, 보조 지표 — 이차 가중은 등간격 가정)": r2(mt["weighted_kappa_among_answered"]),
                             "exact_ci": ci_pack(EV.cluster_bootstrap(y, p, pats, PRIMARY, NBOOT, SEED), 2),
                             "direction_ci": ci_pack(EV.cluster_bootstrap(y, p, pats, DIRK, NBOOT, SEED), 2),
                             "mae_ci": ci_pack(EV.cluster_bootstrap(y, p, pats, "mae_among_answered", NBOOT, SEED), 2),
                             "per_fold_exact": fold_m, "prediction_distribution": mask_dist({str(s): sum(v == s for v in p) for s in SC}),
                             "confusion3(행=정답 방향, 열=예측 방향)": confusion3(y, p),
                             "per_patient_exact": group_exact(pats, y, p), "per_encounter_exact": group_exact(R["encounterkey"].to_list(), y, p)}
        log("method", m, res["methods"][m]["exact"])
    # 주 비교와 탐색 비교
    for name, a, b, primary in (("D_minus_C(새 근거 문장 추가) — 사전 지정 주 비교", "D", "C", True), ("C_minus_B", "C", "B", False), ("C_minus_A", "C", "A", False),
                                ("B_minus_A", "B", "A", False)):
        raw = {k: d for k, d in (
            ("exact", EV.paired_cluster_bootstrap(y, pred[a], pred[b], pats, PRIMARY, NBOOT, SEED)),
            ("direction", EV.paired_cluster_bootstrap(y, pred[a], pred[b], pats, DIRK, NBOOT, SEED)),
            ("mae(음수가 좋음)", EV.paired_cluster_bootstrap(y, pred[a], pred[b], pats, "mae_among_answered", NBOOT, SEED)))}
        v = {k: {"diff": r2(d["diff"]), **ci_pack(d)} for k, d in raw.items()}
        v["verdict_exact"] = verdict(raw["exact"]["ci95"]) if primary else "탐색(비보정) — 판정 없음"
        unmasked.setdefault("comparisons", {})[name] = {k: {"diff": d["diff"], "ci95": d["ci95"], "n_valid": d["n_valid"]} for k, d in raw.items()}
        res["comparisons"][name] = v
        log("compare", name)
    res["comparisons"]["E_minus_D"] = "NOT_EVALUATED — E 차단"
    # 음성 대조: 근거 섞기 순열 100회
    d_exact = EV.metrics(y, pred["D"])[PRIMARY]
    pe = np.array([EV.metrics(y, q)[PRIMARY] for q in perms])
    c_exact = EV.metrics(y, pred["C"])[PRIMARY]
    res["negative_control_evidence_shuffle"] = {
        "n_permutations": NPERM, "D_exact": r2(d_exact), "shuffled_exact_mean": r2(pe.mean()), "shuffled_exact_p2_5": r2(np.percentile(pe, 2.5)),
        "shuffled_exact_p97_5": r2(np.percentile(pe, 97.5)), "permutations_with_exact_>=_D": f"{int((pe >= d_exact).sum())}/{NPERM}", "C_exact": r2(c_exact),
        "reading": "D 가 순열 분포의 97.5 백분위를 넘으면 D 의 이득이 근거 문장 내용(같은 행의 근거)과 관련됨을 지지. 순열 평균이 C 와 비슷하면 섞인 근거는 정보가 없다는 뜻",
        "D_above_p97_5": bool(d_exact > np.percentile(pe, 97.5))}
    log("shuffle done")
    # 사전 지정 민감도 (1): 분할 반복
    reps = []
    for r in range(1, NREP + 1):
        Rr = with_folds(R, f"EXP-MAI-006-rep{r}")
        pr, _, _ = run_cv(Rr, 0)
        d = EV.paired_cluster_bootstrap(y, pr["D"], pr["C"], pats, PRIMARY, NBOOT, SEED)
        reps.append({"rep": str(r), "C_exact": r2(EV.metrics(y, pr["C"])[PRIMARY]), "D_exact": r2(EV.metrics(y, pr["D"])[PRIMARY]), "D_minus_C": r2(d["diff"]),
                     "ci95": [r2(v) for v in d["ci95"]] if d["ci95"] else None, "verdict": verdict(d["ci95"])})
        unmasked.setdefault("reps", []).append({"rep": r, "diff": d["diff"], "ci95": d["ci95"]})
        log("rep", r, reps[-1]["D_minus_C"])
    diffs = np.array([x["diff"] for x in unmasked["reps"]])
    main_v = res["comparisons"]["D_minus_C(새 근거 문장 추가) — 사전 지정 주 비교"]["verdict_exact"]
    n_imp = sum(x["verdict"].startswith("개선") for x in reps)
    n_pos = int((diffs > 0).sum())
    n_worse = sum(x["verdict"].startswith("악화") for x in reps)
    agree = agree_rule(main_v, n_imp, n_worse)
    res["sensitivity_repeated_cv"] = {"repeats": NREP, "salts": "EXP-MAI-006-rep1..10", "D_minus_C_median": r2(np.median(diffs)),
                                      "D_minus_C_min": r2(diffs.min()), "D_minus_C_max": r2(diffs.max()), "repeats_worse": f"{n_worse}/{NREP}",
                                      "repeats_with_lower_bound_>0": f"{n_imp}/{NREP}", "repeats_with_positive_point": f"{n_pos}/{NREP}", "detail": reps,
                                      "rule": "과반 = 엄격히 >5/10. 주 판정 '개선'은 반복 개선 >5, '악화'는 반복 악화 >5, '차이 불확실'은 반복 개선·악화 모두 ≤5 일 때 일치. 불일치면 '분할 민감 — 불확실'",
                                      "final_verdict": main_v if agree else "분할 민감 — 불확실"}
    # 사전 지정 민감도 (2): 근거 문장에 종료 진단명이 있는 행 제외
    keep = [i for i in range(len(y)) if not R["ev_has_final"][i]]
    yk, pk = [y[i] for i in keep], [pats[i] for i in keep]
    dk = EV.paired_cluster_bootstrap(yk, [pred["D"][i] for i in keep], [pred["C"][i] for i in keep], pk, PRIMARY, NBOOT, SEED)
    unmasked["sensitivity_exclude"] = {"diff": dk["diff"], "ci95": dk["ci95"], "rows_excluded": len(y) - len(keep)}
    res["sensitivity_exclude_evidence_with_final_dx"] = {"rows_excluded": int(len(y) - len(keep)), "rows_kept": len(keep) if len(y) - len(keep) >= 10 or len(y) == len(keep) else "가림(역산 방지)",
                                                         "D_minus_C": r2(dk["diff"]), "ci95": [r2(v) for v in dk["ci95"]] if dk["ci95"] else None, "verdict": verdict(dk["ci95"]),
                                                         "note": "문자열 일치 하한 — 표현이 다르면 미검출. 모델은 재학습하지 않고 같은 겹 밖 예측에서 행만 제외"}
    # 암기·하위군(기술 통계만 — 결론 금지)
    cn = R["cand_n"].to_numpy()
    folds = R["fold"].to_numpy()
    seen = np.zeros(len(y), dtype=bool)
    for k in range(K):
        trset = set(cn[folds != k])
        for i in np.where(folds == k)[0]:
            seen[i] = cn[i] in trset
    npat = R.group_by("cand_n").agg(pl.col("patientdurablekey").n_unique().alias("np")).filter(pl.col("np") >= 10)["cand_n"].to_list()
    res["memorization(기술 통계만 — 구간 없음, 차이 해석 금지)"] = {
        "candidate_seen_in_train_fold(정규화 문자열 완전 일치 — 처음 봄 ≠ 단어 정보 없음)": subset_rates(np.where(seen)[0], y, pred, ("B", "C", "D")),
        "candidate_unseen": subset_rates(np.where(~seen)[0], y, pred, ("B", "C", "D")),
        "frequent_candidates(서로 다른 환자 10명 이상)": {c: subset_rates(np.where(cn == c)[0], y, pred, ("B", "C", "D")) for c in npat},
        "repeated_evidence_rows(2명 이상 환자)": pre["repetition"]["rows_with_evidence_in_>=2_patients"],
        "limits": "후보 이름×환자 교차 군집은 환자 부트스트랩에 반영되지 않음 — 새 후보 집합으로의 일반화 불확실성 과소추정"}
    res["preaudit"] = pre["summary_leakage_audit"]
    res["power_note"] = "사전 대략 검정력(통계 심사 추정, 가정 포함): D−C 차이 95% 구간 반폭 약 ±4.5~5%p, 80% 검정력 최소 차이 약 6~7%p — 그보다 작은 효과는 '확인 안 됨'이 될 수 있음"
    unmasked["confusion5(행=정답, 열=예측)"] = {m: {str(a): {str(b): sum(1 for yy, pp in zip(y, p) if yy == a and pp == b) for b in SC} for a in SC} for m, p in pred.items()}
    unmasked["shuffle_exact"] = pe.tolist()
    dump(unmasked, sealed / "s1_models_unmasked.json", masked=False)
    dump(res, out / "s1_models.json")
    log("DONE", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
