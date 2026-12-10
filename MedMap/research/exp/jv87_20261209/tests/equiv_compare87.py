"""87회차 대조. 기본: 내용 비교(목록 순서 무시 — 원 코드가 실행마다 집합 순서가 달라 나열 순서가 바뀜, -I 실행이 PYTHONHASHSEED 를 무시).
--strict: 순서까지 비교."""
import json, sys


def canon(x):
    if isinstance(x, dict):
        return {k: canon(v) for k, v in x.items()}
    if isinstance(x, list):
        return sorted((canon(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True, ensure_ascii=False))
    return x


args = [a for a in sys.argv[1:] if not a.startswith("--")]
strict = "--strict" in sys.argv
a, b = json.load(open(args[0])), json.load(open(args[1]))
ka, kb = set(a["results"]), set(b["results"])
f = (lambda x: x) if strict else canon
diff = [k for k in sorted(ka & kb) if json.dumps(f(a["results"][k]), sort_keys=True) != json.dumps(f(b["results"][k]), sort_keys=True)]
print(f"{a['config']} vs {b['config']} ({'순서 포함' if strict else '내용(순서 무시)'}): 공통 {len(ka & kb)} · 한쪽만 {len(ka ^ kb)} · 불일치 {len(diff)} {diff[:10]}")
sys.exit(1 if diff or (ka ^ kb) else 0)
