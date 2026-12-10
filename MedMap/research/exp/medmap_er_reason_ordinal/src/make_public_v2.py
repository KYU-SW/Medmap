"""EXP-MAI-008 공개 집계 v2 (재학습·재계산 없음). 독립 검증(FAILED_VERIFICATION, 2026-11-13 14:50)에서
공개 v1(s1_ordinal.json)의 여러 점 추정을 정수 계획으로 묶으면 1~9 가림 칸(0점 맞힘, 007 의 D 0→+2)이 복원됨이 확인돼,
v1 의 값을 줄이거나 거칠게 만든 v2 를 새 파일로 만든다. v1 은 보존(덮어쓰지 않음, SUPERSEDED 표시).

v2 원칙: 정수 칸을 다시 정하는 '전체 행 기준 점 추정'을 최소화.
- 모델별: 정확 일치·방향 일치·MAE 점 추정과 구간만(006 이 이미 공개한 지표). 카파·겹별 MAE·오답률·오류 유형 비율 점 추정 제거(구간은 유지).
- 예측 분포: 0.05 단위 비중(정수 아님). 0점 재현율·정밀도: 'NOT_EVALUATED(분자 10 미만)'만.
- 보조 짝 차이: 정확 일치·방향 일치는 점 추정+구간, 방향 반대·강도·변화 없음 혼동은 구간만, 0점 재현율·정밀도 차이 제거.
- 예측 변경: 변경 행 비율(0.05 단위)만, 정답↔오답·방향 반대 제거·생성 건수 제거. 환자 집중도는 0.05 단위 비중.
입력: 공개 v1 JSON 만(봉인 미사용). 사용: python make_public_v2.py <RUN_ID>
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

OR = Path(__file__).resolve().parents[1]


def r05(x: float) -> float:
    return round(round(x / 0.05) * 0.05, 2)


def main(run: str):
    d = OR / "outputs" / f"s1_{run}"
    src, dst = d / "s1_ordinal.json", d / "s1_ordinal_public_v2.json"
    if dst.exists():
        raise SystemExit("v2 이미 있음 — 덮어쓰지 않음")
    v1 = json.loads(src.read_text(encoding="utf-8"))
    v = copy.deepcopy(v1)
    n = v1["rows"]
    v["public_version"] = "v2 — 공개 v1 의 역산 경로 제거(재학습·재계산 없음). v1 은 SUPERSEDED"
    for m in ("BASE", "ORDINAL"):
        M = v["methods"][m]
        for k in ("weighted_kappa(점 추정만, 보조)", "per_fold_mae(독립 반복 아님)"):
            M.pop(k, None)
        E = v1["errors"][m]
        dist = E["prediction_distribution"]
        v["errors"][m] = {
            "type_rate_of_all_rows": "점 추정 비공개(v2) — 03 보조 짝 차이 구간 참조",
            "prediction_share(0.05 단위)": {s: (r05(c / n) if isinstance(c, int) else "가림") for s, c in dist.items()},
            "zero_recall": "NOT_EVALUATED(맞힘 10건 미만 — 가림)" if E["zero_recall"] == "<10건" else E["zero_recall"],
            "zero_precision": "NOT_EVALUATED(분자 10건 미만 — 가림)" if E["zero_precision"] == "<10건" else E["zero_precision"],
            "gold_zero_rows": E["gold_zero_rows"],
            "detail": "3×3·5×5·오류 유형 세부·0점 세부·점수별 재현율 — 봉인"}
    sk = [k for k in v if k.startswith("secondary_paired")][0]
    sec = v[sk]
    for k in ("reversal_of_all", "strength_of_all", "zero_confusion_of_all"):
        sec[k] = {"diff(ORDINAL−BASE)": "점 추정 비공개(v2)", "ci95": sec[k]["ci95"]}
    for k in ("zero_recall", "zero_precision"):
        sec[k] = "NOT_EVALUATED(분자 10건 미만 — v2 에서 구간도 비공개)"
    q = v1["prediction_change(Q8)"]
    chg = q["rows_prediction_changed"]
    v["prediction_change(Q8)"] = {
        "rows_prediction_changed_share(0.05 단위)": r05(chg / n) if isinstance(chg, int) else "가림",
        "raw_cumulative_monotonicity_violations(PAVA 전, 행)": q["raw_cumulative_monotonicity_violations(PAVA 전, 행)"],
        "max_pava_adjustment": q["max_pava_adjustment"], "mean_max_prob": q["mean_max_prob"], "mean_expected_score": q["mean_expected_score"],
        "switch_counts": "v2 비공개(정답↔오답·방향 반대 전환 건수는 칸 역산에 쓰임)"}
    v["primary"]["rows_prediction_changed"] = v["prediction_change(Q8)"]["rows_prediction_changed_share(0.05 단위)"]
    v["primary"]["rows_prediction_changed_note"] = "비율(0.05 단위)"
    pk = [k for k in v if k.startswith("patient_concentration")][0]
    pc = v1[pk]
    tot = sum(x for x in pc.values() if isinstance(x, int)) if all(isinstance(x, int) for x in pc.values()) else None
    v[pk] = {k: r05(x / tot) for k, x in pc.items()} if tot else {"note": "봉인"}
    v[pk + "_unit"] = "환자 비중 0.05 단위(v2)"
    dst.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "SUPERSEDED_v1.txt").write_text("s1_ordinal.json(공개 v1)은 역산 위험으로 SUPERSEDED — 공개·인용은 s1_ordinal_public_v2.json 만. "
                                         "근거: .research-guardian/audits/EXP-MAI-008/verify/20261113_145044_FAILED_VERIFICATION.md\n", encoding="utf-8")
    print("wrote", dst)


if __name__ == "__main__":
    main(sys.argv[1])
