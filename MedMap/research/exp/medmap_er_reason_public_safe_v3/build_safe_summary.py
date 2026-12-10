"""ER-REASON(EXP-MAI-005~008) 외부 공유용 안전 요약 v3. 기존 공개본(006 v2, 008 v2, 005 v2)은 수정하지 않고 읽기만 한다.
배경: 008 공개 v1 의 여러 비율을 조합하면 1~9 가림 칸이 복원됐고, 006 v2 + 007 공개본만으로도 1~9 칸 3개가 폭 2 이내로 좁혀졌다(EXP-MAI-008 검증).
원칙: 외부에는 이 요약만 내보낸다. 각 방법의 정확 일치·방향 일치·MAE 점 추정과 환자 군집 95% 구간, 사전 지정 주 비교 차이만 담는다.
     예측 분포·혼동 행렬·오류 유형·겹별 값·카파·0점 세부·하위군·후보 이름은 넣지 않는다.
사용: python build_safe_summary.py  → safe_summary_v3.json (덮어쓰기 거부)
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
SRC = {"006": EXP / "medmap_er_reason_baselines/outputs/s1_20261112_01/s1_models_public_v2.json",
       "008": EXP / "medmap_er_reason_ordinal/outputs/s1_20261113_01/s1_ordinal_public_v2.json"}


def main():
    out = HERE / "safe_summary_v3.json"
    if out.exists():
        raise SystemExit("이미 있음 — 덮어쓰지 않음")
    a, b = (json.loads(p.read_text(encoding="utf-8")) for p in SRC.values())
    m6 = a["methods"]
    s = {"version": "v3", "scope": "ER-REASON v1.1.0 전문가 가능성 변화 점수(−2..+2) 예측 — 사후 설계 탐색, 단일 기관, 평가 782행·환자 192명. 임상 성능 NOT_EVALUATED",
         "license_note": "원자료·행 단위·모델 파일은 포함하지 않음. 집계만",
         "EXP-MAI-006(방법별, 환자 군집 95% 구간)": {k: {"exact": m6[k]["exact"], "exact_ci": m6[k]["exact_ci"]["ci95"], "direction": m6[k]["direction"],
                                                       "direction_ci": m6[k]["direction_ci"]["ci95"], "mae": m6[k]["mae"], "mae_ci": m6[k]["mae_ci"]["ci95"]}
                                                  for k in ("A", "B", "C", "D")},
         "EXP-MAI-006 주 비교 D−C 정확 일치": {k: a["comparisons"]["D_minus_C(새 근거 문장 추가) — 사전 지정 주 비교"]["exact"][k] for k in ("diff", "ci95")},
         "EXP-MAI-008(순서형 vs 재현 D)": {"reproduction": b["reproduction"]["status"], "mae_diff": b["primary"]["diff"], "mae_diff_ci": b["primary"]["ci95"],
                                         "final_verdict": b["final_verdict"], "case": b["case"],
                                         "ORDINAL": {"exact": b["methods"]["ORDINAL"]["exact"], "direction": b["methods"]["ORDINAL"]["direction"],
                                                     "mae": b["methods"]["ORDINAL"]["mae"], "mae_ci": b["methods"]["ORDINAL"]["mae_ci95"]}},
         "sources_sha256": {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in SRC.items()}}
    out.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
