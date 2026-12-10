"""EXP-MAI-008: EXP-MAI-006 모델 D 재현 + 누적 이진 로지스틱 순서형 출력 구조 비교(사후 설계 탐색 실험).

단계
  1) 재현: EXP-MAI-006 과 같은 적재·연결(bl1_models.load)·같은 환자 겹(salt EXP-MAI-005)·같은 모델(bl1_models.make_model D)을 재학습,
     봉인된 006 겹 밖 예측(pred_D)과 건별 비교. 0건 불일치 + 겹·정답 일치일 때만 REPRODUCED_EXACT.
  2) 순서형: 같은 겹·같은 TF-IDF 변환기 위의 경계별 이진 로지스틱 4개(or_model). 단조성 보정 = PAVA(사전 고정).
  3) 비교: 주 지표 = ORDINAL − BASE 평균 절대 오차(환자 짝지은 군집 부트스트랩 2,000, seed 20261112). 개선 = 95% 구간 상한 < 0.
  4) 저장: 겹별 BASE·ORDINAL·변환기(joblib, 자체 생성 파일만 불러옴), 행별 확률·예측, 설정·버전·코드 해시 — 봉인 폴더.
  5) 재현성(같은 프로세스 2회 실행 비교), 분할 반복 10회(salt EXP-MAI-006-rep1..10), 근거 속 종료 진단 행 제외 민감도.
입력 = 진단 후보 + 같은 칸 근거 문장만. 공개 출력 = 집계(가림). 행 단위·모델·가리지 않은 결과 = 봉인(700).
사용: python or1_run.py <RUN_ID>
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time

import joblib
import numpy as np
import pandas as pd
import polars as pl
import sklearn

from or_common import (BL, BL_PUBLIC, BL_SEALED_RUN, EV, NBOOT, NREP, N_ROWS, OR, OR_SEALED, OUT, PRE_RUN, REP_SALT, SC, SEED, PairedBoot, dump,
                       err_type, mask_dist, sha256_file, small, small_or)
from or_model import CUTS, CumulativeBinaryOrdinal, argmax_score, n_ties

MAE = "mae_among_answered"
EXACT = "exact_of_all(보류=오답)"
DIRK = "direction_of_all(보류=오답)"
INPUTS = ["candidate", "evidence"]
SYNTH = pd.DataFrame({"candidate": ["sepsis", "pulmonary embolism", "appendicitis", "zzunseen candidate", ""],
                      "evidence": ["lactate elevated and fever", "no hypoxia, d-dimer negative", "rlq pain with rebound", "zzunseen words only", ""]})


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ints(a) -> list:
    """er3_eval.sign 은 numpy 정수에서 불리언 뺄셈 오류 → 파이썬 int 목록으로 변환."""
    return [int(v) for v in a]


def r2(x):
    return None if x is None else round(float(x), 2)


def ci2(c):
    return [round(float(v), 2) for v in c] if c else None


DELTA = 0.05                                                       # 사전 고정 최소 실용 효과(MAE 점수 단위). 결과 보기 전 1차 심사 반영으로 고정


def verdict_lower_better(ci):
    """평균 절대 오차·오류율처럼 '낮을수록 좋음' 지표의 차이(ORDINAL − BASE). 구간만 보는 3단계(보조·민감도용)."""
    if not ci:
        return "구간 없음"
    return "개선(구간 상한 < 0)" if ci[1] < 0 else "악화(구간 하한 > 0)" if ci[0] > 0 else "차이 불확실(구간이 0 포함)"


def verdict_primary(diff, ci, delta: float = DELTA) -> str:
    """주 지표 4단계(사전 고정): 상한<0 이고 점 추정 ≤ −δ → 개선 / 상한<0 이지만 점 추정 > −δ → 통계적으로만 구분됨 /
    하한>0 → 악화 / 그 외 차이 불확실(동등·효과 없음 아님)."""
    if not ci or diff is None:
        return "구간 없음"
    if ci[1] < 0:
        return "개선(구간 상한 < 0, 점 추정 ≤ −δ)" if diff <= -delta else "통계적으로만 구분됨(구간 상한 < 0, 점 추정 > −δ — 실용 차이 미확인)"
    if ci[0] > 0:
        return "악화(구간 하한 > 0)"
    return "차이 불확실(구간이 0 포함 — 동등·효과 없음 아님)"


def agree_rule(main_v: str, rep_verdicts: list, nrep: int = NREP) -> bool:
    """EXP-MAI-006 과 같은 과반 규칙(엄격히 > nrep/2)을 4단계 판정에 적용.
    주 판정이 개선·악화·통계적으로만이면 같은 판정 반복 > 절반일 때 일치. 차이 불확실이면 개선·악화 반복이 모두 ≤ 절반일 때 일치."""
    half = nrep / 2
    head = main_v.split("(")[0]
    if head in ("개선", "악화", "통계적으로만 구분됨"):
        return sum(v.split("(")[0] == head for v in rep_verdicts) > half
    return sum(v.startswith("개선") for v in rep_verdicts) <= half and sum(v.startswith("악화") for v in rep_verdicts) <= half


def final_verdict(main_v: str, agree: bool) -> str:
    return main_v if agree else "분할 민감 — 불확실"


def decide_case(final_v: str, rev_ci, verify_ok: bool) -> str:
    """CASE 는 최종 결론(final_v, 분할 반복 반영) 기준(1차 심사 반영). 방향 반대 오류율 차이는 최종 개선일 때만 보는 고정 순서 2차 단계."""
    if not verify_ok:
        return "CASE E — 재현 또는 실행 검증 실패"
    if final_v.startswith("개선"):
        if rev_ci and rev_ci[0] > 0:
            return "CASE B — MAE 개선, 방향 반대 오류율 증가(구간 하한 > 0, 이 분할 조건부)"
        return "CASE A — MAE 개선, 방향 반대 오류율 증가 확인 안 됨(구간 하한 ≤ 0 — 비악화 증명 아님, 이 분할 조건부)"
    if final_v.startswith("악화"):
        return "CASE D — MAE 악화"
    if final_v.startswith("통계적으로만"):
        return "CASE C — 통계적으로만 구분됨(실용 차이 미확인)"
    if final_v.startswith("분할 민감"):
        return "CASE C — 분할 민감(최종 불확실)"
    return "CASE C — MAE 차이 불확실"


def bundle(d: dict) -> dict:
    """합이 다른 공개 값과 묶이는 정수 묶음: 1~9 칸이 하나라도 있으면 묶음 전체 봉인(뺄셈 역산 방지). 아니면 그대로."""
    if any(isinstance(v, (int, np.integer)) and 0 < int(v) < 10 for v in d.values()):
        return {"note": "1~9 칸 포함 묶음 — 봉인 파일에만"}
    return {k: int(v) for k, v in d.items()}


def fit_fold(R: pl.DataFrame, tr, te, y):
    Xtr, Xte = R[tr].select(INPUTS).to_pandas(), R[te].select(INPUTS).to_pandas()   # 입력 두 열만 넘김(정답·요약 열 물리적 배제)
    base = BL.make_model(INPUTS).fit(Xtr, y[tr])
    assert [t[0] for t in base.named_steps["feat"].transformers] == INPUTS and base.named_steps["feat"].remainder == "drop"
    assert list(base.classes_) == list(SC), base.classes_
    ordm = CumulativeBinaryOrdinal(base.named_steps["feat"], BL.LR).fit(Xtr, y[tr])
    Po, raw, q = ordm.predict_proba(Xte)
    return base, ordm, base.predict_proba(Xte), np.asarray(base.predict(Xte)), Po, raw, q


def run_cv(R: pl.DataFrame, keep_models: bool = False) -> dict:
    n = R.height
    folds, y = R["fold"].to_numpy(), R["y"].to_numpy()
    o = {"P_base": np.full((n, 5), np.nan), "P_ord": np.full((n, 5), np.nan), "raw": np.full((n, 4), np.nan), "q": np.full((n, 4), np.nan),
         "pred_base_predict": np.zeros(n, int), "models": [], "info": []}
    for k in range(BL.K):
        te, tr = np.where(folds == k)[0], np.where(folds != k)[0]
        base, ordm, Pb, pp, Po, raw, q = fit_fold(R, tr, te, y)
        o["P_base"][te], o["P_ord"][te], o["raw"][te], o["q"][te], o["pred_base_predict"][te] = Pb, Po, raw, q, pp
        o["info"].append({"fold": k, "test_rows": int(len(te)), "train_rows": int(len(tr)), "test_patients": int(R[te]["patientdurablekey"].n_unique()),
                          "train_class_counts": {str(s): int((y[tr] == s).sum()) for s in SC},
                          "base_n_iter": [int(v) for v in np.ravel(base.named_steps["clf"].n_iter_)],
                          "ord_n_iter": {str(c): int(np.ravel(ordm.clfs[c].n_iter_)[0]) for c in CUTS}})
        if keep_models:
            o["models"].append({"fold": k, "base": base, "ordinal": ordm})
    assert not np.isnan(o["P_base"]).any() and not np.isnan(o["P_ord"]).any()
    o["pred_base"], o["pred_ord"] = argmax_score(o["P_base"]), argmax_score(o["P_ord"])
    return o


def rates(y, p) -> dict:
    """행 단위 지표 벡터(분자, 분모). 모두 '합/합' 비율."""
    y, p = np.asarray(y), np.asarray(p)
    one = np.ones(len(y))
    sy, sp = np.sign(y), np.sign(p)
    return {"mae": (np.abs(y - p), one), "exact": ((y == p) * 1.0, one), "direction": ((sy == sp) * 1.0, one),
            "reversal_of_all": ((sy * sp == -1) * 1.0, one),
            "strength_of_all": (((sy == sp) & (sy != 0) & (y != p)) * 1.0, one),
            "zero_confusion_of_all": (((y != p) & ((y == 0) | (p == 0)) & (sy * sp != -1)) * 1.0, one),
            "zero_recall": (((y == 0) & (p == 0)) * 1.0, (y == 0) * 1.0),
            "zero_precision": (((y == 0) & (p == 0)) * 1.0, (p == 0) * 1.0)}


def per_score(y, p) -> dict:
    y, p = np.asarray(y), np.asarray(p)
    out = {}
    for s in SC:
        tp = int(((y == s) & (p == s)).sum())
        out[str(s)] = {"recall": small_or(tp, int((y == s).sum())), "precision": small_or(tp, int((p == s).sum())) if (p == s).sum() else "예측 없음"}
    return out


def cnt(k: int):
    return "<10" if 0 < k < 10 else k


def errs_counts(y, p) -> dict:
    y, p = np.asarray(y), np.asarray(p)
    return {"gold0": int((y == 0).sum()), "pred0": int((p == 0).sum()), "hit0": int(((y == 0) & (p == 0)).sum())}


def error_profile(y, p) -> tuple[dict, dict]:
    """(공개, 봉인) 오류 분석."""
    y, p = np.asarray(y), np.asarray(p)
    n = len(y)
    types = [err_type(int(a), int(b)) for a, b in zip(y, p)]
    nerr = sum(t != "정답" for t in types)
    tc = {t: types.count(t) for t in ("방향 반대", "변화 없음 혼동", "강도")}
    z = y == 0
    zero = {"gold_zero_rows": int(z.sum()), "zero_hit": int((z & (p == 0)).sum()), "zero_to_+1": int((z & (p == 1)).sum()), "zero_to_-1": int((z & (p == -1)).sum()),
            "zero_to_±2": int((z & (np.abs(p) == 2)).sum()), "nonzero_to_0": int((~z & (p == 0)).sum()), "pred_zero_rows": int((p == 0).sum())}
    strength = {"-2→-1": int(((y == -2) & (p == -1)).sum()), "-1→-2": int(((y == -1) & (p == -2)).sum()),
                "+1→+2": int(((y == 1) & (p == 2)).sum()), "+2→+1": int(((y == 2) & (p == 1)).sum())}
    rev = {"감소→증가(정답 −, 예측 +)": int(((y < 0) & (p > 0)).sum()), "증가→감소(정답 +, 예측 −)": int(((y > 0) & (p < 0)).sum())}
    sealed = {"errors": nerr, "type_counts": tc, "zero": zero, "strength": strength, "reversal": rev,
              "confusion5(행=정답, 열=예측)": {str(a): {str(b): int(((y == a) & (p == b)).sum()) for b in SC} for a in SC}}
    c3 = BL.confusion3(ints(y), ints(p))
    c3_hidden = "note" in c3
    # 공개 정책(1차 심사 반영): 오류 건수 nerr 은 공개하지 않음(비율만). 합 제약 묶음은 bundle(1~9 칸 있으면 묶음 봉인).
    # 3×3 이 숨겨진 모델은 3×3 칸을 다시 정하는 세부(방향 반대 쪽별·강도 혼동·0점 세부·유형 건수 비율)를 공개하지 않음.
    zero_family = {k: zero[k] for k in ("zero_hit", "zero_to_+1", "zero_to_-1", "zero_to_±2", "nonzero_to_0", "pred_zero_rows")}
    pub = {"error_rate_of_all_rows": round(nerr / n, 2) if n else None,
           "type_share_of_errors(모델 간 비중 차이를 오류 증감으로 해석 금지 — 분모 다름)":
               {t: small_or(c, nerr) for t, c in tc.items()} if not c3_hidden else "3×3 비공개 모델 — 봉인",
           "type_rate_of_all_rows": {t: small_or(c, n) for t, c in tc.items()},
           "gold_zero_rows": zero["gold_zero_rows"],
           "zero_detail": bundle(zero_family) if not c3_hidden else {"note": "3×3 비공개 모델 — 봉인"},
           "zero_recall": small_or(zero["zero_hit"], zero["gold_zero_rows"]),
           "zero_precision": small_or(zero["zero_hit"], zero["pred_zero_rows"]) if zero["pred_zero_rows"] else "0 예측 없음",
           "strength_confusions": bundle(strength) if not c3_hidden else {"note": "3×3 비공개 모델 — 봉인"},
           "reversal_by_side": bundle(rev) if not c3_hidden else {"note": "3×3 비공개 모델 — 봉인"},
           "prediction_distribution": mask_dist({str(s): int((p == s).sum()) for s in SC}),
           "confusion3(행=정답 방향, 열=예측 방향)": c3,
           "per_score": per_score(y, p) if not c3_hidden and "note" not in bundle(strength) else
           "봉인(3×3 비공개 또는 강도 혼동 묶음 봉인 — 점수별 재현율의 TP 가 칸을 다시 정함)"}
    return pub, sealed


def synthetic_reload_check(models: list, mdir) -> dict:
    """저장한 모델을 다시 불러와 합성 입력에서 확률이 비트 단위로 같은지 확인(자체 생성 파일만 로드)."""
    res = []
    for m in models:
        f = mdir / f"fold{m['fold']}.joblib"
        joblib.dump({"fold": m["fold"], "base": m["base"], "ordinal": m["ordinal"], "inputs": INPUTS, "score_order": list(SC), "cuts": list(CUTS)}, f)
        os.chmod(f, 0o600)
        back = joblib.load(f)
        a1, a2 = m["base"].predict_proba(SYNTH), back["base"].predict_proba(SYNTH)
        b1, b2 = m["ordinal"].predict_proba(SYNTH)[0], back["ordinal"].predict_proba(SYNTH)[0]
        res.append({"fold": m["fold"], "base_equal": bool(np.array_equal(a1, a2)), "ordinal_equal": bool(np.array_equal(b1, b2)),
                    "shared_transformer_after_load": back["ordinal"].feat is back["base"].named_steps["feat"], "sha256": sha256_file(f)})
    return {"folds": res, "all_equal": all(r["base_equal"] and r["ordinal_equal"] for r in res)}


def main(run: str):
    out, sealed = OUT / f"s1_{run}", OR_SEALED / f"s1_{run}"
    if out.exists() or sealed.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    OR_SEALED.mkdir(mode=0o700, exist_ok=True)
    os.chmod(OR_SEALED, 0o700)
    sealed.mkdir(mode=0o700)
    (sealed / "models").mkdir(mode=0o700)
    pre = json.loads((BL.OUT / f"s0_{PRE_RUN}" / "s0_preaudit.json").read_text(encoding="utf-8"))
    R = BL.with_folds(BL.load(), BL.SALT)
    assert R.height == pre["rows_linked"] == N_ROWS, (R.height, pre["rows_linked"])
    y = R["y"].to_numpy()
    pats = R["patientdurablekey"].to_list()
    ov = EV.fold_overlap(pats, R["encounterkey"].to_list(), BL.K)
    assert ov["patients_in_multiple_folds"] == 0 and ov["encounters_in_multiple_folds"] == 0
    log("loaded", R.height)

    # ---------- 1) 재현 + 순서형 (같은 학습 루프) ----------
    A = run_cv(R, keep_models=True)
    log("cv run 1 done")
    B2 = run_cv(R)
    log("cv run 2 done")
    determinism = {"pred_base_equal": bool(np.array_equal(A["pred_base"], B2["pred_base"])), "pred_ord_equal": bool(np.array_equal(A["pred_ord"], B2["pred_ord"])),
                   "max_abs_prob_diff_base": float(np.abs(A["P_base"] - B2["P_base"]).max()), "max_abs_prob_diff_ord": float(np.abs(A["P_ord"] - B2["P_ord"]).max())}
    determinism["PASS"] = determinism["pred_base_equal"] and determinism["pred_ord_equal"] and determinism["max_abs_prob_diff_base"] == 0.0 and determinism["max_abs_prob_diff_ord"] == 0.0

    old = pl.read_parquet(BL_SEALED_RUN / "predictions.parquet", columns=["row", "patientdurablekey", "fold", "y", "pred_D"])
    assert old.height == R.height
    same_rows = old["row"].to_list() == R["row"].to_list()
    same_pat = old["patientdurablekey"].to_list() == pats
    same_fold = old["fold"].to_list() == R["fold"].to_list()
    same_y = old["y"].to_list() == R["y"].to_list()
    oldD = old["pred_D"].to_numpy()
    mism = np.where(oldD != A["pred_base_predict"])[0]
    mism_argmax = np.where(oldD != A["pred_base"])[0]
    repro_ok = same_rows and same_pat and same_fold and same_y and len(mism) == 0
    rep_sealed = {"same_row_order": same_rows, "same_patient_keys": same_pat, "same_folds": same_fold, "same_gold": same_y,
                  "mismatch_rows_vs_006_predict": int(len(mism)), "mismatch_rows_vs_006_argmax_rule": int(len(mism_argmax)),
                  "mismatch_by_gold": {str(s): int((y[mism] == s).sum()) for s in SC} if len(mism) else {},
                  "mismatch_pairs(006→new)": {f"{int(oldD[i])}→{int(A['pred_base_predict'][i])}": 0 for i in mism},
                  "predict_vs_argmax_rule_disagree": int((A["pred_base_predict"] != A["pred_base"]).sum()),
                  "ties_base": n_ties(A["P_base"]), "ties_ord": n_ties(A["P_ord"])}
    for i in mism:
        rep_sealed["mismatch_pairs(006→new)"][f"{int(oldD[i])}→{int(A['pred_base_predict'][i])}"] += 1
    status = "REPRODUCED_EXACT" if repro_ok else "REPRODUCTION_FAILED"
    log("reproduction", status, cnt(int(len(mism))))

    # ---------- 2) 저장 ----------
    reload = synthetic_reload_check(A["models"], sealed / "models")
    cols = {"row": R["row"], "encounterkey": R["encounterkey"], "patientdurablekey": R["patientdurablekey"], "fold": R["fold"], "y": R["y"],
            "ev_has_final": R["ev_has_final"], "pred_D_006": oldD, "pred_base_predict": A["pred_base_predict"], "pred_base": A["pred_base"], "pred_ord": A["pred_ord"]}
    for j, s in enumerate(SC):
        cols[f"p_base_{s}"], cols[f"p_ord_{s}"] = A["P_base"][:, j], A["P_ord"][:, j]
    for j, c in enumerate(CUTS):
        cols[f"cum_raw_gt{c}"], cols[f"cum_pava_gt{c}"] = A["raw"][:, j], A["q"][:, j]
    pl.DataFrame(cols).write_parquet(sealed / "predictions.parquet")
    os.chmod(sealed / "predictions.parquet", 0o600)
    src_files = [OR / "src" / f for f in ("or_common.py", "or_model.py", "or1_run.py")] + [OR.parent / "medmap_er_reason_baselines" / "src" / f for f in
                                                                                           ("bl1_models.py", "bl0_preaudit.py", "bl_common.py")] + \
                [OR.parent / "medmap_er_reason_pilot" / "src" / f for f in ("er3_eval.py", "er_common.py")]
    config = {"run_id": run, "experiment": "EXP-MAI-008", "inputs": INPUTS, "tfidf": {**BL.TFIDF, "ngram_range": list(BL.TFIDF["ngram_range"])}, "lr": BL.LR,
              "salt": BL.SALT, "k": BL.K, "seed": SEED, "n_boot": NBOOT, "rep_salts": [REP_SALT.format(r) for r in range(1, NREP + 1)],
              "monotone_fix": "PAVA(같은 가중치, 비증가)", "prediction_rule": "확률 최대, 동점이면 더 음수 점수(np.argmax 첫 위치) — 두 모델 공통",
              "model_files": "models/fold{k}.joblib = {'base': Pipeline(feat→clf), 'ordinal': CumulativeBinaryOrdinal(feat 는 base 의 'feat' 와 같은 객체), ...}",
              "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__, "numpy": np.__version__, "polars": pl.__version__,
                           "pandas": pd.__version__, "joblib": joblib.__version__},
              "code_sha256": {str(p.relative_to(OR.parent)): sha256_file(p) for p in src_files},
              "fold_info": A["info"]}
    dump(config, sealed / "config.json", masked=False)
    os.chmod(sealed / "config.json", 0o600)
    log("saved models/predictions", reload["all_equal"])

    # ---------- 3) 비교 ----------
    yb, yo = A["pred_base"], A["pred_ord"]
    PB = PairedBoot(pats, NBOOT, SEED)
    Rb, Ro = rates(y, yb), rates(y, yo)
    prim = EV.paired_cluster_bootstrap(ints(y), ints(yo), ints(yb), pats, MAE, NBOOT, SEED)
    prim_pb = PB.diff(*Ro["mae"], *Rb["mae"])
    boot_identical = bool(prim["ci95"] and prim_pb["ci95"] and np.allclose(prim["ci95"], prim_pb["ci95"], rtol=0, atol=1e-12))
    main_v = verdict_primary(prim["diff"], prim["ci95"])
    zb, zo = errs_counts(y, yb), errs_counts(y, yo)
    sec, sec_raw = {}, {}
    for key in ("exact", "direction", "reversal_of_all", "strength_of_all", "zero_confusion_of_all", "zero_recall", "zero_precision"):
        d = PB.diff(*Ro[key], *Rb[key])
        sec_raw[key] = d
        item = {"diff(ORDINAL−BASE)": r2(d["diff"]), "ci95": ci2(d["ci95"]), "n_valid": d["n_valid"]}
        if key in ("zero_recall", "zero_precision"):
            den_b, den_o = (zb["gold0"], zo["gold0"]) if key == "zero_recall" else (zb["pred0"], zo["pred0"])
            risky = any((den == 0) or small(hit, den) for hit, den in ((zb["hit0"], den_b), (zo["hit0"], den_o)))
            if risky:                                                    # 분모 77 등 작은 분모 + 0.01 단위 → 정수 차 복원 방지
                item = {"diff(ORDINAL−BASE)": "가림(분자·보수 1~9 또는 분모 0 — 역산 방지)", "ci95": ci2(d["ci95"]), "n_valid": d["n_valid"],
                        "note": "분자 <10 — 해석 금지"}
        if not boot_identical:
            item["note_boot"] = "재표본 공유 미확인"
        sec[key] = item
    single, single_raw = {}, {}
    for name, Rm, p in (("BASE", Rb, yb), ("ORDINAL", Ro, yo)):
        mt = EV.metrics(ints(y), ints(p))
        single_raw[name] = {k: {"point": float(np.sum(Rm[k][0]) / np.sum(Rm[k][1])) if np.sum(Rm[k][1]) else None, **PB.ratio(*Rm[k])} for k in Rm}
        single[name] = {"exact": r2(mt[EXACT]), "direction": r2(mt[DIRK]), "mae": r2(mt[MAE]),
                        "weighted_kappa(점 추정만, 보조)": r2(mt["weighted_kappa_among_answered"]),
                        **{f"{k}_ci95": ci2(single_raw[name][k]["ci95"]) for k in ("mae", "exact", "direction", "reversal_of_all")},
                        "per_fold_mae(독립 반복 아님)": [r2(np.mean(np.abs(y[R["fold"].to_numpy() == k] - p[R["fold"].to_numpy() == k]))) for k in range(BL.K)]}
    log("compare", main_v.split("(")[0], r2(prim["diff"]))

    # ---------- 4) 오류 분석 ----------
    errs_pub, errs_sealed = {}, {}
    for name, p in (("BASE", yb), ("ORDINAL", yo)):
        errs_pub[name], errs_sealed[name] = error_profile(y, p)
    chg = np.where(yb != yo)[0]
    eb, eo = np.abs(y - yb), np.abs(y - yo)
    rev_b, rev_o = np.sign(y) * np.sign(yb) == -1, np.sign(y) * np.sign(yo) == -1
    raw_viol = int((np.diff(A["raw"], axis=1) > 0).any(axis=1).sum())
    change = {"rows_prediction_changed": int(len(chg)), "closer_to_gold": int((eo[chg] < eb[chg]).sum()), "farther_from_gold": int((eo[chg] > eb[chg]).sum()),
              "same_distance": int((eo[chg] == eb[chg]).sum()), "base_correct_to_ord_wrong": int(((yb == y) & (yo != y)).sum()),
              "base_wrong_to_ord_correct": int(((yb != y) & (yo == y)).sum()), "reversal_removed": int((rev_b & ~rev_o).sum()), "reversal_created": int((~rev_b & rev_o).sum()),
              "moved_toward_0": int((np.abs(yo[chg]) < np.abs(yb[chg])).sum()), "moved_away_from_0": int((np.abs(yo[chg]) > np.abs(yb[chg])).sum()),
              "moved_same_abs": int((np.abs(yo[chg]) == np.abs(yb[chg])).sum()),
              "raw_cumulative_monotonicity_violations(PAVA 전, 행)": raw_viol,
              "max_pava_adjustment": float(np.abs(A["raw"] - A["q"]).max()),
              "mean_max_prob": {"BASE": float(A["P_base"].max(1).mean()), "ORDINAL": float(A["P_ord"].max(1).mean())},
              "mean_expected_score": {"BASE": float((A["P_base"] @ np.array(SC)).mean()), "ORDINAL": float((A["P_ord"] @ np.array(SC)).mean())}}
    nchg = change["rows_prediction_changed"]
    pchg = {"rows_prediction_changed": cnt(nchg),
            "distance_to_gold(합 = 변경 행)": bundle({k: change[k] for k in ("closer_to_gold", "farther_from_gold", "same_distance")}),
            "correctness_switch": bundle({k: change[k] for k in ("base_correct_to_ord_wrong", "base_wrong_to_ord_correct")}),
            "reversal_switch": bundle({k: change[k] for k in ("reversal_removed", "reversal_created")}),
            "move_vs_0(합 = 변경 행)": bundle({k: change[k] for k in ("moved_toward_0", "moved_away_from_0", "moved_same_abs")}),
            "raw_cumulative_monotonicity_violations(PAVA 전, 행)": cnt(raw_viol),
            "max_pava_adjustment": round(change["max_pava_adjustment"], 3),
            "mean_max_prob": {k: round(v, 3) for k, v in change["mean_max_prob"].items()},
            "mean_expected_score": {k: round(v, 3) for k, v in change["mean_expected_score"].items()}}
    # 환자 단위 집중도(Q7): 환자별 평균 절대 오차 차이 부호
    dfp = pl.DataFrame({"p": pats, "d": (eo - eb).astype(float)}).group_by("p").agg(pl.col("d").mean())
    pat_conc = {"ord_better": int((dfp["d"] < 0).sum()), "ord_worse": int((dfp["d"] > 0).sum()), "same": int((dfp["d"] == 0).sum())}
    # 계수(Q8) — 단어는 원문 파생(제한 자료) → 봉인에만, 공개 보고서 금지
    coef = {}
    for m in A["models"]:
        names = m["base"].named_steps["feat"].get_feature_names_out()
        coef[str(m["fold"])] = {f"gt{c}": [str(names[i]) for i in np.argsort(-m["ordinal"].clfs[c].coef_[0])[:15]] for c in CUTS}
    conv = {"BASE_folds_hit_max_iter": sum(any(v >= BL.LR["max_iter"] for v in i["base_n_iter"]) for i in A["info"]),
            "ORDINAL_boundary_models_hit_max_iter": sum(v >= BL.LR["max_iter"] for i in A["info"] for v in i["ord_n_iter"].values())}
    log("errors done")

    # ---------- 5) 민감도 ----------
    reps, reps_raw = [], []
    for r in range(1, NREP + 1):
        Rr = BL.with_folds(R, REP_SALT.format(r))
        o = run_cv(Rr)
        d = EV.paired_cluster_bootstrap(ints(y), ints(o["pred_ord"]), ints(o["pred_base"]), pats, MAE, NBOOT, SEED)
        mb, mo = EV.metrics(ints(y), ints(o["pred_base"])), EV.metrics(ints(y), ints(o["pred_ord"]))
        reps_raw.append({"rep": r, "diff": d["diff"], "ci95": d["ci95"], "base_mae": mb[MAE], "ord_mae": mo[MAE]})
        reps.append({"rep": str(r), "BASE_mae": r2(mb[MAE]), "ORDINAL_mae": r2(mo[MAE]), "diff": r2(d["diff"]), "ci95": ci2(d["ci95"]),
                     "verdict": verdict_primary(d["diff"], d["ci95"])})
        log("rep", r, reps[-1]["diff"])
    rv = [x["verdict"] for x in reps]
    n_imp = sum(v.startswith("개선") for v in rv)
    n_stat = sum(v.startswith("통계적으로만") for v in rv)
    n_worse = sum(v.startswith("악화") for v in rv)
    diffs = np.array([x["diff"] for x in reps_raw])
    agree = agree_rule(main_v, rv, NREP)
    final_v = final_verdict(main_v, agree)
    keep = np.where(~R["ev_has_final"].to_numpy())[0]
    dk = EV.paired_cluster_bootstrap([int(y[i]) for i in keep], [int(yo[i]) for i in keep], [int(yb[i]) for i in keep], [pats[i] for i in keep], MAE, NBOOT, SEED)
    n_ex = int(len(y) - len(keep))

    # ---------- 6) 판정 ----------
    verify_ok = repro_ok and determinism["PASS"] and reload["all_equal"] and boot_identical
    case = decide_case(final_v, sec_raw["reversal_of_all"]["ci95"], verify_ok)
    central = final_v.startswith("개선") and change["moved_toward_0"] > change["moved_away_from_0"]
    ref006 = json.loads(BL_PUBLIC.read_text(encoding="utf-8"))["methods"]
    res = {"run_id": run, "experiment": "EXP-MAI-008",
           "design": "사후 설계 탐색 실험(EXP-MAI-006·007 결과를 본 뒤 작성). 같은 194 내원 반복 분석, 단일 기관, 독립 외부 검증 아님. 임상 성능 NOT_EVALUATED",
           "rows": R.height, "encounters": R["encounterkey"].n_unique(), "patients": R["patientdurablekey"].n_unique(), "rows_excluded_unlinked": pre["rows_total"] - R.height,
           "folds": {"assignment": f"sha256('{BL.SALT}|환자키') mod 5", "patients_in_multiple_folds": ov["patients_in_multiple_folds"],
                     "encounters_in_multiple_folds": ov["encounters_in_multiple_folds"], "rows_per_fold": [str(v) for v in ov["rows_per_fold"]],
                     "test_patients_per_fold": [str(i["test_patients"]) for i in A["info"]]},
           "reproduction": {"status": status, "same_row_order": same_rows, "same_patient_keys": same_pat, "same_folds": same_fold, "same_gold": same_y,
                            "mismatch_rows_vs_006": cnt(int(len(mism))), "predict_vs_argmax_rule_disagree": cnt(rep_sealed["predict_vs_argmax_rule_disagree"]),
                            "ties": {"BASE": cnt(rep_sealed["ties_base"]), "ORDINAL": cnt(rep_sealed["ties_ord"])},
                            "note": "006 봉인 pred_D(predict) 와 재학습 predict 를 행별 비교. 성능 수치 유사성으로 판정하지 않음"},
           "determinism_two_runs": determinism, "saved_model_reload": {"all_equal": reload["all_equal"], "folds": str(len(reload["folds"]))},
           "convergence(max_iter 도달 수)": {k: str(v) for k, v in conv.items()},
           "model": {"BASE": "EXP-MAI-006 D: 열별 TF-IDF " + json.dumps(BL.TFIDF) + " → LogisticRegression " + json.dumps(BL.LR) + " (다항)",
                     "ORDINAL": "같은 변환기 → 경계 −2/−1/0/+1 별 이진 LogisticRegression(같은 설정) 4개, PAVA 단조 보정, 누적→점수 확률",
                     "prediction_rule": config["prediction_rule"], "tuning": "없음(사전 고정)"},
           "primary": {"metric": "MAE(ORDINAL) − MAE(BASE), 782행(MAE 는 점수 등간격 가정 — 방향 반대 −1→+1 과 같은 방향 −2→0 이 같은 오차 2)",
                       "BASE_mae": r2(EV.metrics(ints(y), ints(yb))[MAE]), "ORDINAL_mae": r2(EV.metrics(ints(y), ints(yo))[MAE]),
                       "reference_006_constant_baselines_mae(공개값 인용)": {"A 항상 0": ref006["A"]["mae"], "B 학습 겹 최빈값": ref006["B"]["mae"]},
                       "diff": r2(prim["diff"]), "ci95": ci2(prim["ci95"]), "n_valid": prim["n_valid"], "delta": DELTA, "verdict_this_split": main_v,
                       "rows_prediction_changed": cnt(nchg),
                       "comparison_scope": "006 D 정확 재현 위의 직접 비교" if repro_ok else "REPRODUCTION_FAILED — 같은 새 환경의 탐색 비교로만(006 D 와의 직접 비교 아님)",
                       "bootstrap_identical_to_er3_eval": boot_identical},
           "secondary_paired(탐색, 비보정 — 판정 없음; 방향 반대 오류율은 최종 개선 시 CASE A/B 구분용 고정 순서 2차 단계)": sec,
           "methods": single, "errors": errs_pub,
           "prediction_change(Q8)": pchg, "patient_concentration(Q7, 기술 통계, 합 = 192)": bundle(pat_conc),
           "sensitivity_repeated_cv": {"repeats": NREP, "salts": "EXP-MAI-006-rep1..10(006 에서 이미 사용한 salt 재사용)", "diff_median": r2(np.median(diffs)),
                                       "diff_min": r2(diffs.min()), "diff_max": r2(diffs.max()), "repeats_improved": f"{n_imp}/{NREP}",
                                       "repeats_statistical_only": f"{n_stat}/{NREP}", "repeats_worse": f"{n_worse}/{NREP}",
                                       "detail": reps, "rule": "과반 = 엄격히 >5/10(006 과 같음, 4단계 판정에 적용)", "final_verdict": final_v,
                                       "note": "같은 192명 재분할 — 독립 반복·외부 검증 아님. 결과를 보고 설정 변경 안 함"},
           "sensitivity_exclude_evidence_with_final_dx": {"rows_excluded": cnt(n_ex), "diff": r2(dk["diff"]), "ci95": ci2(dk["ci95"]), "interval_only_verdict(주 판정 아님, δ 미적용)": verdict_lower_better(dk["ci95"]),
                                                          "note": "구간만 본 민감도 — 주 판정 아님. 문자열 일치 하한 — 누수 전체 규모 아님. 재학습 없이 시험 행만 제외 → 학습 측 영향 미제거"},
           "final_verdict": final_v, "case": case,
           "interpretation_rules": {"central_tendency_flag": central,
                                    "central_tendency_rule": "최종 개선이고 0 쪽 이동 > 바깥 이동이면 '중앙 쏠림에 의한 MAE 감소 가능 — 구조 효과 단정 안 함'",
                                    "uncertain_rule": "'차이 불확실'은 동등·효과 없음이 아님",
                                    "power_note": "사전 검정력 계산 없음. 같은 특징·같은 예측 규칙이라 예측 변경 행이 적으면 구간이 좁아 작은 차이도 구분될 수 있음 → δ=0.05 로 실용 차이 구분"}}
    unmasked = {"reproduction": rep_sealed, "primary": prim, "primary_pairedboot": prim_pb, "secondary": sec_raw, "single": single_raw, "errors": errs_sealed,
                "prediction_change": change, "patient_concentration": pat_conc, "reps": reps_raw, "exclude": {**dk, "rows_excluded": n_ex}, "reload": reload,
                "top_tokens_by_boundary(원문 파생 — 공개 금지)": coef, "determinism": determinism, "convergence": conv}
    dump(unmasked, sealed / "s1_unmasked.json", masked=False)
    os.chmod(sealed / "s1_unmasked.json", 0o600)
    dump(res, out / "s1_ordinal.json")
    log("DONE", case, final_v)


if __name__ == "__main__":
    main(sys.argv[1])
