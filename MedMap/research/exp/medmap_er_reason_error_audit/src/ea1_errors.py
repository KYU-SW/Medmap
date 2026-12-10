"""1단계: EXP-MAI-006 저장 예측의 오류 분석(재학습 없음). EXP-MAI-007, 1차 심사 반영본.
입력: 봉인 predictions.parquet + 같은 규칙으로 읽은 후보·근거 문장(bl1_models.load — 내부 처리만, 출력 안 함) + 공개 s1_models.json(무결성 대조).
공개 = 집계(정수 칸은 2차원 역산까지 막도록 비율·구간 위주, 작은 칸 가림). 봉인 = 행 번호·정답·예측·특징·오류(원문·환자 키 없음, 0600).
예외 발생 시 예외 종류 이름만 남긴다(메시지·추적에 원문이 섞일 수 있으므로).
사용: python ea1_errors.py <RUN_ID>
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import polars as pl

from ea_common import BL_PUBLIC, BL_SEALED_RUN, EA_SEALED, FEATURES, OUT, SC, ClusterBoot, dump, err_type, mask_dist, sign, small, small_or, words

PR = "exact_of_all(보류=오답)"
ETYPES = ("방향 반대", "변화 없음 혼동", "강도")
N_COMPARISONS_NOTE = "비교 셀 약 {n}개, 다중 비교 보정 없음, 가설 생성용. 사전 지정 주 기술값은 1개(D 오답 중 오류 유형 비중)뿐. 특정 셀만 골라 서술하지 않음"


def integrity(P: pl.DataFrame, pub: dict) -> dict:
    from er3_eval import metrics
    y = P["y"].to_list()
    out, ok = {}, True
    for m in ("A", "B", "C", "D"):
        p = P[f"pred_{m}"].to_list()
        mt = metrics(y, p)
        raw = {"exact": mt[PR], "direction": mt["direction_of_all(보류=오답)"], "mae": mt["mae_among_answered"]}
        pubm = pub["methods"][m]
        same = all(round(raw[k], 2) == pubm[k] for k in raw)
        dist = mask_dist({str(s): int((P[f"pred_{m}"] == s).sum()) for s in SC}) == pubm["prediction_distribution"]
        folds = [round(sum(1 for i in range(len(y)) if P["fold"][i] == k and y[i] == p[i]) / max(1, sum(1 for i in range(len(y)) if P["fold"][i] == k)), 2) for k in range(5)]
        fold_ok = all(isinstance(a, str) or a == b for a, b in zip(pubm["per_fold_exact"], folds))
        ok &= same and dist and fold_ok
        out[m] = {"exact_direction_mae_equal_at_0.01": same, "prediction_distribution_equal": dist, "per_fold_exact_equal": fold_ok}
    top = {"rows": P.height == pub["rows"], "patients": P["patientdurablekey"].n_unique() == pub["patients"], "encounters": P["encounterkey"].n_unique() == pub["encounters"],
           "label_distribution": mask_dist({str(s): int((P["y"] == s).sum()) for s in SC}) == pub["label_distribution"]}
    ok &= all(top.values())
    return {"rows": P.height, "patients": P["patientdurablekey"].n_unique(), "encounters": P["encounterkey"].n_unique(), "top": top, "methods": out, "all_match": bool(ok),
            "rule": "공개값(0.01 단위)과 저장 예측 재계산값을 0.01 반올림 후 정확히 비교"}


def share_block(counts: dict, den: int) -> dict:
    """합이 1 인 비중 묶음: 하나라도 분자·보수 1~9 면 전부 가림. 공개 비중은 0.05 단위(정수 역산 방지)."""
    if den == 0 or any(small(v, den) for v in counts.values()):
        return {k: "가림(작은 칸 포함)" for k in counts}
    return {k: round(round(v / den / 0.05) * 0.05, 2) for k, v in counts.items()}


C_HIDDEN_SCORES = ("-1", "0")   # EXP-MAI-006 공개본이 C 예측 분포에서 가린 칸 — 재현율·정밀도 모두 비공개


def rate_ci(cb, num, den):
    k, n = int(np.sum(num)), int(np.sum(den))
    r = small_or(k, n)
    return {"rate": r, "ci95": cb.ratio(num, den) if isinstance(r, float) else None}


def run(run_id: str):
    out, sealed = OUT / f"s1_{run_id}", EA_SEALED / f"s1_{run_id}"
    if out.exists() or sealed.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    P = pl.read_parquet(BL_SEALED_RUN / "predictions.parquet")
    pub = json.loads(BL_PUBLIC.read_text(encoding="utf-8"))
    integ = integrity(P, pub)
    if not integ["all_match"]:
        out.mkdir(parents=True)
        dump({"run_id": run_id, "integrity": integ, "status": "STOP — 저장 예측과 공개 결과 불일치. 새 분석 확정 안 함"}, out / "s1_errors.json")
        raise SystemExit("integrity mismatch")
    from bl1_models import load  # EXP-MAI-006 과 같은 연결·정답·ev_has_final 규칙(읽기 전용)
    L = load().select("row", "encounterkey", "patientdurablekey", "y", "ev_has_final", "evidence")
    J = P.join(L, on="row", how="left", suffix="_L")
    assert J.height == P.height == 782 and J["evidence"].null_count() == 0
    for c in ("encounterkey", "patientdurablekey", "y", "ev_has_final"):
        assert (J[c] == J[f"{c}_L"]).all(), "row alignment"
    EA_SEALED.mkdir(mode=0o700, exist_ok=True)
    sealed.mkdir(mode=0o700)
    y, pc, pd_ = np.array(J["y"].to_list()), np.array(J["pred_C"].to_list()), np.array(J["pred_D"].to_list())
    n = len(y)
    pats = J["patientdurablekey"].to_list()
    cb = ClusterBoot(pats)
    ev = J["evidence"].to_list()
    feats = {k: np.array([f(t) for t in ev]) for k, f in FEATURES.items()}
    nw = np.array([words(t) for t in ev])
    del ev, L
    et_c, et_d = np.array([err_type(a, b) for a, b in zip(y, pc)]), np.array([err_type(a, b) for a, b in zip(y, pd_)])
    assert len(et_d) == n and set(et_d) <= {"정답", *ETYPES}
    rowfile = sealed / "row_features_errors.parquet"
    pl.DataFrame({"row": J["row"], "y": y, "pred_C": pc, "pred_D": pd_, "err_C": et_c, "err_D": et_d, "n_words": nw, **{k: v for k, v in feats.items()}}).write_parquet(rowfile)
    os.chmod(rowfile, 0o600)
    ones = np.ones(n)
    res = {"run_id": run_id, "experiment": "EXP-MAI-007", "source": "EXP-MAI-006 봉인 예측(s1_20261112_01) — 재학습 없음. 겹 밖 예측은 겹마다 다른 5개 모델의 합",
           "integrity": integ,
           "reading_limits": ["전문가 점수는 가능성 변화 평가이며 확진 정답이 아님", "후보는 평가 문항이며 담당 의사 가설이 아님", "정확 일치는 임상 진단 정확도가 아님",
                              "구간은 환자 군집 부트스트랩(유의성 판정에 쓰지 않음)", "행은 독립이 아님(환자당 약 4행)",
                              "텍스트 특징은 정규식 표현 포함 여부(의미 분류 아님, 사람 검토 없음)", "특징끼리 겹치고 특징별 점수 분포가 달라 정확도 차이는 기저 분포 차이를 반영할 수 있음"]}
    # 점수별(공개는 비율만 — 정수는 봉인)
    ps = {}
    for m, p in (("C", pc), ("D", pd_)):
        ps[m] = {}
        for s in SC:
            t, q = (y == s), (p == s)
            hit = t & q
            if m == "C" and str(s) in C_HIDDEN_SCORES:
                ps[m][str(s)] = "비공개(EXP-MAI-006 에서 가린 예측 칸)"
                continue
            ps[m][str(s)] = {"recall": rate_ci(cb, hit, t) if t.sum() else "계산 불가",
                             "precision": rate_ci(cb, hit, q) if q.sum() else "계산 불가(예측 0건)"}
    res["per_score(비율만 공개, 정수는 봉인)"] = ps
    # 0점 분석
    z = (y == 0)
    zp = {str(s): int(((pd_ == s) & z).sum()) for s in SC}
    res["zero_analysis_D"] = {"true_zero_rows": int(z.sum()), "recall": rate_ci(cb, z & (pd_ == 0), z),
                              "precision": rate_ci(cb, z & (pd_ == 0), pd_ == 0) if (pd_ == 0).sum() else "계산 불가",
                              "true_zero_predicted_as(가림)": mask_dist(zp), "true_zero_predicted_as_plus1_share": rate_ci(cb, z & (pd_ == 1), z),
                              "note": "정답 0점 행 수(77)는 EXP-MAI-006 공개 정답 분포와 같은 값. 맞힌 수·0 으로 잘못 예측한 수의 정수는 역산 방지를 위해 공개하지 않음"}
    res["zero_analysis_C"] = "비공개(C 의 0 예측 수가 EXP-MAI-006 에서 가려진 칸 — 재현율로 역산 가능)"
    # 오류 유형(주 기술값)
    def etab(et, nm):
        wrong = et != "정답"
        cnt = {k: int((et == k).sum()) for k in ETYPES}
        sh = share_block(cnt, int(wrong.sum()))
        tab = {"share(0.05 단위)": sh}
        if all(isinstance(v, float) for v in sh.values()):
            ci = {k: cb.ratio(et == k, wrong) for k in ETYPES}
            tab["ci95"] = ci
            order = sorted(ETYPES, key=lambda k: -cnt[k])
            k1, k2 = order[0], order[1]
            tab["largest"] = k1 if (ci[k1] and ci[k2] and ci[k1][0] > ci[k2][1]) else f"근소({k1}·{k2} 구간 겹침)"
        else:
            tab["largest"] = "비공개(작은 칸 포함)"
        return tab
    res["error_types"] = {"definition": "상호 배타(우선순위 정답→방향 반대→변화 없음 혼동→강도). 분모 = 해당 모델 오답 행. 구간이 겹치면 순위 결론 금지",
                          "C": etab(et_c, "C"), "D": etab(et_d, "D")}
    flows = {}
    for a, b in zip(y, pd_):
        if sign(a) != sign(b):
            k = f"{['감소', '변화 없음', '증가'][sign(a) + 1]}→{['감소', '변화 없음', '증가'][sign(b) + 1]}"
            flows[k] = flows.get(k, 0) + 1
    res["direction_flows_D"] = flows if not any(0 < v < 10 for v in flows.values()) and len(flows) == 6 else "10 미만 칸이 있어 비공개(주변합과 연립 복원 방지)"
    # 텍스트 특징: 보유/비보유 비교
    tab = {}
    for k, v in feats.items():
        has, no = v, ~v
        row = {"prevalence": small_or(int(has.sum()), n)}
        if has.sum() >= 10 and no.sum() >= 10:
            for m, p in (("C", pc), ("D", pd_)):
                hit = (y == p)
                row[f"{m}_exact_with"] = rate_ci(cb, hit & has, has)
                row[f"{m}_exact_without"] = rate_ci(cb, hit & no, no)
            hit = (y == pd_)
            ok_cells = all(not small(int(x.sum()), int(d.sum())) for x, d in ((hit & has, has), (hit & no, no)))
            row["D_with_minus_without"] = {"diff": round(float((hit & has).sum() / has.sum() - (hit & no).sum() / no.sum()), 2) if ok_cells else "가림",
                                           "ci95": cb.diff(hit & has, has, hit & no, no) if ok_cells else None}
            wr = (et_d != "정답") & has
            row["D_error_type_share_with(0.05 단위)"] = share_block({e: int(((et_d == e) & has).sum()) for e in ETYPES}, int(wr.sum()))
        else:
            row["note"] = "보유 또는 비보유 행이 10 미만 — 비교 비공개"
        tab[k] = row
    q = np.quantile(nw, [1 / 3, 2 / 3])
    for lab, lo, hi in (("짧은 문장(하위 1/3)", -1, q[0]), ("중간", q[0], q[1]), ("긴 문장(상위 1/3)", q[1], 1e9)):
        g = (nw > lo) & (nw <= hi)
        tab[f"길이: {lab}"] = {"share_of_rows": small_or(int(g.sum()), n), "C_exact": rate_ci(cb, (y == pc) & g, g), "D_exact": rate_ci(cb, (y == pd_) & g, g)}
    n_cells = len(FEATURES) * 7 + 3 * 2 + len(FEATURES) + 10
    res["text_features"] = {"method": "결과 집계 전 고정 정규식(기존 분석기 정규식 재사용 포함)으로 문장 전체의 표현 포함 여부만 탐지 — 의미 분류 아님, 사람 검토 없음. 한 행이 여러 특징에 속함",
                            "word_count_terciles": [float(q[0]), float(q[1])], "multiple_comparisons": N_COMPARISONS_NOTE.format(n=n_cells), "table": tab}
    # 0점 원인 후보(사전 고정 수치 기준)
    prev_diff = {}
    for k, v in feats.items():
        d = float(v[z].mean() - v[~z].mean())
        prev_diff[k] = {"diff_zero_minus_nonzero": round(d, 2), "ci95": cb.diff(v & z, z, v & ~z, ~z),
                        "_hide": small(int((v & z).sum()), int(z.sum())) or small(int((v & ~z).sum()), int((~z).sum()))}
    strong = [k for k, d in prev_diff.items() if abs(d["diff_zero_minus_nonzero"]) >= 0.10 and d["ci95"] and (d["ci95"][0] > 0 or d["ci95"][1] < 0)]
    prev_pub = {k: ({"diff_zero_minus_nonzero": "가림", "ci95": "가림"} if d["_hide"] else {kk: vv for kk, vv in d.items() if kk != "_hide"}) for k, d in prev_diff.items()}
    zero_share, plus1_gap = float(z.mean()), float((pd_ == 1).mean() - (y == 1).mean())
    res["zero_cause_candidates"] = {
        "criteria(사전 고정)": {"A": "정답 0점 비율 < 0.15 → 관찰 증거", "B": "모든 특징에서 0점·비0점 보유율 차이 |d|<0.10 또는 구간이 0 포함 → '텍스트 차이 약함' 관찰 증거, 하나라도 |d|≥0.10 이고 구간이 0 제외 → 반대 증거",
                                "C": "D 예측 +1 비율 − 정답 +1 비율 ≥ 0.10 이고 0점 정답의 최다 예측이 +1(동률 포함) → 관찰 증거", "D·E": "모델·확률 미저장 → 미확인"},
        "known_before_run": "A 의 정답 0점 비율과 C 의 앞부분(D +1 예측 비율 − 정답 +1 비율)은 EXP-MAI-006 공개값으로 이미 알려진 값",
        "A_정답 희소": {"zero_share": round(zero_share, 2), "verdict": "관찰 증거" if zero_share < 0.15 else "반대 증거"},
        "B_텍스트 차이 약함": {"feature_prevalence_diff": prev_pub, "word_count_median_zero": float(np.median(nw[z])), "word_count_iqr_zero": [float(np.percentile(nw[z], 25)), float(np.percentile(nw[z], 75))],
                          "word_count_median_nonzero": float(np.median(nw[~z])), "word_count_iqr_nonzero": [float(np.percentile(nw[~z], 25)), float(np.percentile(nw[~z], 75))],
                          "verdict": "반대 증거(차이 있는 특징: " + ", ".join(strong) + ")" if strong else "관찰 증거(사전 정의 특징에서 뚜렷한 차이 없음)"},
        "C_+1 쏠림": {"D_pred_plus1_minus_true_plus1": round(plus1_gap, 2),
                     "verdict": "관찰 증거" if plus1_gap >= 0.10 and zp["1"] == max(zp.values()) else "반대 증거" if plus1_gap < 0.10 else "부분(쏠림은 있으나 0점 정답의 최다 예측이 +1 아님)"},
        "D_문장 특징이 '변화 없음' 정보를 포착 못함 / E_소수 범주 학습": "NOT_EVALUATED — 모델·문장 특징 변환기·확률·계수가 저장되지 않음, 재학습 금지",
        "wording": "모두 '원인 후보'. 원인 확정 아님"}
    res["model_artifacts"] = {"saved_models": "없음", "saved_vectorizers": "없음", "saved_probabilities": "없음",
                              "confidence_analysis(3-5)": "NOT_EVALUATED — 확률 미저장, 재학습 금지", "coefficient_audit(3-7)": "NOT_EVALUATED — 계수 미저장, 재학습 금지"}
    pub_text = json.dumps(res, ensure_ascii=False, default=str)
    assert not any(len(t) >= 25 and t in pub_text for t in J["evidence"].to_list()), "evidence text in public output"
    assert not any(p in pub_text for p in set(pats)), "patient key in public output"
    dump(res, out / "s1_errors.json")
    cm = {m: {str(a): {str(b): int(((y == a) & (p == b)).sum()) for b in SC} for a in SC} for m, p in (("C", pc), ("D", pd_))}
    uf = sealed / "s1_errors_unmasked.json"
    dump({"confusion5": cm, "zero_pred_as": zp, "flows": flows, "error_type_counts": {m: {k: int((e == k).sum()) for k in ETYPES} for m, e in (("C", et_c), ("D", et_d))}}, uf, masked=False)
    os.chmod(uf, 0o600)
    print("wrote", out / "s1_errors.json")


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except SystemExit:
        raise
    except Exception as e:                                                     # 메시지·추적에 원문이 섞일 수 있어 예외 종류만 남김
        print("FAILED:", type(e).__name__)
        sys.exit(1)
