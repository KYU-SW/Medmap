"""BASD 학습 자료 준비(BASE-11). DDXPlus release_train_patients 만 사용(시험·검증 분할 = STEP16B 봉인, 미사용).
분할: STEP16B 규칙 holdout(키 해시 %10<2) — 학습 = holdout 아님(80%). holdout 을 다시 키 해시 2번째 구간 짝·홀로 나눔: 짝 = BASD 조기 종료용 검증, 홀 = MedMap·BASD 비교 평가 후보군."""
import hashlib, sys
import pandas as pd
from pathlib import Path
import os
SRC = Path(os.environ.get("DDXPLUS_DIR", str(Path.home() / "medmap/data/ddxplus/en"))) / "release_train_patients"
OUT = Path(sys.argv[1])
df = pd.read_csv(SRC)
k = [hashlib.sha256(f"{i}|{a}|{s}|{p}|{e}".encode()).hexdigest() for i, (a, s, p, e) in enumerate(zip(df.AGE, df.SEX, df.PATHOLOGY, df.EVIDENCES))]
ho = pd.Series([int(x[:8], 16) % 10 < 2 for x in k])
half = pd.Series([int(x[8:16], 16) % 2 for x in k])
df["ROW"] = range(len(df))
tr, va, te = df[~ho], df[ho & (half == 0)], df[ho & (half == 1)]
cols = [c for c in df.columns if c != "ROW"]
tr[cols].to_csv(OUT / "basd_train80.zip", index=False, compression={"method": "zip", "archive_name": "release_train_patients.csv"})
va[cols].to_csv(OUT / "basd_val_holdoutA.zip", index=False, compression={"method": "zip", "archive_name": "release_validate_patients.csv"})
te.to_csv(OUT / "compare_pool_holdoutB.csv", index=False)
print(len(df), len(tr), len(va), len(te))
