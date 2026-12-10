"""BASE-11 외부 CDSS 비교 표본(사전 고정). holdout B(BASD 학습·검증·MODEL_k10 학습에 쓰지 않은 행)에서 공통 7조건 × 200 + 그 밖 400(seed 20261202).
출력: compare_full.zip(공식 입력 — 환자 전체 증거) · compare_common.zip(공통 입력 — BASE-10A 대응표 EVMAP 로 MedMap 이 읽을 수 있는 증거만, 양쪽 동일)
      compare_sample.csv(표본 행). 공통 입력에서 대응 증거 0개 환자는 제외(수 보고). 첫 증거(INITIAL_EVIDENCE)가 대응 밖이면 대응 증거 중 코드 사전순 첫 번째로."""
import ast, json, random, sys
import pandas as pd
from pathlib import Path
D = Path(sys.argv[1])
TARGET = ["Pulmonary embolism", "Pneumonia", "Acute COPD exacerbation / infection", "Possible NSTEMI / STEMI", "Pulmonary neoplasm", "Anemia", "Acute pulmonary edema"]
EVMAP = {"E_66", "E_64", "E_45", "E_201", "E_14", "E_109", "E_123", "E_31", "E_79", "E_191", "E_159", "E_77"}   # eval_ddxplus_b10a.EVMAP 키(실행 전 고정, 무수정)
pool = pd.read_csv(D / "compare_pool_holdoutB.csv")
rnd = random.Random(20261202)
pick = []
for t in TARGET:
    pick += rnd.sample(sorted(pool.index[pool.PATHOLOGY == t]), 200)
pick += rnd.sample(sorted(pool.index[~pool.PATHOLOGY.isin(TARGET)]), 400)
s = pool.loc[pick].reset_index(drop=True)
s.to_csv(D / "compare_sample.csv", index=False)
cols = [c for c in s.columns if c != "ROW"]
s[cols].to_csv(D / "compare_full.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
rows, dropped = [], 0
for r in s.itertuples():
    ev = [e for e in ast.literal_eval(r.EVIDENCES) if e.split("_@_")[0] in EVMAP]
    if not ev:
        dropped += 1
        continue
    init = r.INITIAL_EVIDENCE if r.INITIAL_EVIDENCE in {e.split("_@_")[0] for e in ev} else sorted({e.split("_@_")[0] for e in ev})[0]
    rows.append({**{c: getattr(r, c) for c in cols}, "EVIDENCES": str(ev), "INITIAL_EVIDENCE": init, "ROW": r.ROW})
c = pd.DataFrame(rows)
c[cols].to_csv(D / "compare_common.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
c[["ROW", "PATHOLOGY"]].to_csv(D / "compare_common_rows.csv", index=False)
print(len(s), "common", len(c), "dropped_no_mapped", dropped)
