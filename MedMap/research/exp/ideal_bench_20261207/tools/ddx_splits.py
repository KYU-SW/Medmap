"""이상적 입력 벤치(2026-12-07) DDXPlus 분할 — 실행 전 고정.

출처: DDXPlus release_train_patients 의 STEP16B holdout(k10 진단 모델 학습 제외 20%).
- TRAIN_L : holdout A(BASD 조기 종료용, k10 미학습) 중 BASE-15 DEV 를 뺀 행 → 소규모 학습 모델 학습용 4,000
- VAL_L   : holdout A 중 위 둘과 겹치지 않는 1,000 → 학습 모델 선택·조기 종료
- DEV_I   : BASE-15 DEV 1,500(기존 개발 자료, 문턱 결정용 — 이전에도 문턱 결정에 사용됨)
- EVAL_I  : holdout B 에서 이전 실험(BASE-11·12D·14·15·16·17) 사용 행을 모두 뺀 새 표본 2,000
중복: 내용 키(AGE·SEX·PATHOLOGY·EVIDENCES·INITIAL_EVIDENCE)가 다른 분할·k10 학습 80% 와 같은 행은 EVAL_I·VAL_L 에서 제외(수 보고).
DDXPlus 는 합성 — '환자 단위' = 행 단위(같은 환자 여러 행 개념 없음), 내용 중복만 확인.
DDXPlus 공식 test·validate 미사용(봉인).
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import pandas as pd

EXT = Path.home() / "medmap_b11_external" / "data"
EXP = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parents[1] / "outputs" / "splits"
SEED = 20261207
COLS = ["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]


def key(df):
    return df[COLS].astype(str).agg("|".join, axis=1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    B = pd.read_csv(EXT / "compare_pool_holdoutB.csv")
    A = pd.read_csv(EXT / "basd_val_holdoutA.zip")
    A["IDX"] = range(len(A))
    TR = pd.read_csv(EXT / "basd_train80.zip", usecols=COLS)
    used_rows = set(pd.read_csv(EXT / "compare_sample.csv").ROW)
    for f in ["base14_eval/outputs/e1/set_S7.csv", "base14_eval/outputs/e1/set_SN.csv", "base15_eval/outputs/f1/set_EVAL.csv",
              "base16_eval/outputs/b16/set_EVAL16.csv"]:
        used_rows |= set(pd.read_csv(EXP / f).ROW)
    e2 = pd.read_csv(EXP / "base14_eval/outputs/e2/cases_EVAL.csv")
    used_rows |= set(pd.to_numeric(e2["src"], errors="coerce").dropna().astype(int))
    # 내용 기준 사용 이력(행 번호가 없는 파일 포함): data/*.zip 중 학습·풀 원본 제외 전부
    used_keys = set()
    for z in sorted(EXT.glob("*.zip")):
        if z.name in ("basd_train80.zip", "basd_val_holdoutA.zip"):
            continue
        d = pd.read_csv(z)
        if set(COLS) <= set(d.columns):
            used_keys |= set(key(d))
    b12d = EXP / "base12d_ddxplus/outputs"
    rep = {"holdoutB": len(B), "holdoutA": len(A), "used_rows": len(used_rows), "used_content_keys": len(used_keys)}
    trk = set(key(TR))
    kB = key(B)
    poolB = B[~B.ROW.isin(used_rows) & ~kB.isin(used_keys)]
    rep["poolB_after_used"] = len(poolB)
    poolB_nodup = poolB[~key(poolB).isin(trk)]
    rep["poolB_dup_with_k10_train_removed"] = len(poolB) - len(poolB_nodup)
    dev = pd.read_csv(EXP / "base15_eval/outputs/f1/set_DEV.csv")
    kdev = set(key(dev))
    kA = key(A)
    poolA = A[~kA.isin(kdev) & ~kA.isin(used_keys)]
    poolA_nodup = poolA[~key(poolA).isin(trk)]
    rep["poolA_after_dev_used"] = len(poolA)
    rep["poolA_dup_with_k10_train_removed"] = len(poolA) - len(poolA_nodup)
    rnd = random.Random(SEED)
    ev = poolB_nodup.loc[rnd.sample(sorted(poolB_nodup.index), 2000)].reset_index(drop=True)
    idx = rnd.sample(sorted(poolA_nodup.index), 5000)
    tr = poolA_nodup.loc[idx[:4000]].reset_index(drop=True)
    va = poolA_nodup.loc[idx[4000:]].reset_index(drop=True)
    # 분할 간 내용 중복 0 확인
    ks = {n: set(key(d)) for n, d in (("TRAIN_L", tr), ("VAL_L", va), ("DEV_I", dev), ("EVAL_I", ev))}
    names = list(ks)
    rep["cross_split_content_overlap"] = {f"{a}~{b}": len(ks[a] & ks[b]) for i, a in enumerate(names) for b in names[i + 1:]}
    rep["within_split_dup"] = {n: int(len(d) - len(set(key(d)))) for n, d in (("TRAIN_L", tr), ("VAL_L", va), ("DEV_I", dev), ("EVAL_I", ev))}
    for n, d in (("TRAIN_L", tr), ("VAL_L", va), ("DEV_I", dev), ("EVAL_I", ev)):
        d.to_csv(OUT / f"{n}.csv", index=False)
        rep[f"n_{n}"] = len(d)
        rep[f"pathologies_{n}"] = int(d.PATHOLOGY.nunique())
    rep["b12d_note"] = "BASE-12D 합성 복합 사례는 holdout B 행을 조합 — 사용 행 목록 파일 없음 → 내용 키 대조 불가 시 확인 필요" if not any(b12d.glob("*.csv")) else "b12d outputs 존재(내용 키는 data/*.zip 으로 대조)"
    (OUT / "split_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
