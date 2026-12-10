"""이전 공개 집계와의 역산 점검: 서로 다른 공개본의 정수 칸 쌍 중 차이가 1~9 인 것(작은 집단이 드러날 수 있는 쌍)을 모두 나열. 점검 결과만 출력(공개본 수정 없음)."""
import json, sys
from itertools import product
from pathlib import Path
H = Path(__file__).resolve().parents[1]
files = {"B03_RUN01": H.parent / "base03_renal_knowledge/outputs/avail_public_RUN_B03AVAIL_01.json",
         "B04_RUN01": H / "outputs/avail_v2_public_RUN_B04AVAIL_01.json", "B04_RUN02": H / "outputs/avail_v2_public_RUN_B04AVAIL_02.json"}
def ints(o, pre=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from ints(v, f"{pre}/{k}")
    elif isinstance(o, int) and not isinstance(o, bool):
        yield pre, o
vals = {n: dict(ints(json.loads(p.read_text(encoding="utf-8")))) for n, p in files.items() if p.exists()}
names = sorted(vals)
bad = []
for i, a in enumerate(names):
    for b in names[i + 1:]:
        for (ka, va), (kb, vb) in product(vals[a].items(), vals[b].items()):
            if 0 < abs(va - vb) < 10:
                bad.append((a, ka, va, b, kb, vb))
out = {"releases": names, "n_small_diff_pairs": len(bad), "pairs": bad[:200]}
(H / "outputs" / "cross_release_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(bad)); [print(x) for x in bad[:40]]
