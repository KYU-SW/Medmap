"""pyAKI 하위 프로세스(전용 venv). 표준입력 JSON [{h, creat, urineoutput, weight, rrt_status}] → 표준출력 {h: {abs, rel, uo, rrt, stage}}.
공식 tests/test_analyser.py 와 같은 호출(preprocessors=[], 기본 probe). 파일을 읽거나 쓰지 않는다."""
import json
import sys

sys.path.append(sys.argv[1])
import pandas as pd  # noqa: E402
from pyaki.kdigo import Analyser  # noqa: E402
from pyaki.utils import Dataset, DatasetType  # noqa: E402

rows = json.loads(sys.stdin.read())
d = pd.DataFrame(rows)
d["stay_id"] = 0
d["charttime"] = pd.Timestamp("2150-01-01") + pd.to_timedelta(d["h"], unit="h")
for c in ("creat", "urineoutput", "weight", "rrt_status"):
    d[c] = pd.to_numeric(d[c])
v = d.set_index(["stay_id", "charttime"])
data = [Dataset(DatasetType.URINEOUTPUT, v[["urineoutput"]]), Dataset(DatasetType.CREATININE, v[["creat"]]),
        Dataset(DatasetType.DEMOGRAPHICS, v[["weight"]].groupby("stay_id").first()), Dataset(DatasetType.RRT, v[["rrt_status"]])]
r = Analyser(data, preprocessors=[]).process_stays().reset_index()
r["h"] = ((r["charttime"] - pd.Timestamp("2150-01-01")).dt.total_seconds() // 3600).astype(int)
m = {"abs_creatinine_stage": "abs", "rel_creatinine_stage": "rel", "urineoutput_stage": "uo", "rrt_stage": "rrt", "stage": "stage"}
out = {}
for _, x in r.iterrows():
    out[int(x["h"])] = {m[c]: (None if pd.isna(x[c]) else int(x[c])) for c in m if c in r.columns}
print(json.dumps(out))
