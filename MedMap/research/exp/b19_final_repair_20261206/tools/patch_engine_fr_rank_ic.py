"""b19fr 순위 실험(한 가지 변경): 서열 지지 등급에 소견 특이도(정규화 정보량, Phenomizer 계열) 가중 — 속성 fr_rank_variant='ic' 일 때만.
가중 대상 = 소견 기반 지지(match EXACT·HIER·DATA_CC). 질환 직접 언급·진단 기준·BASE-05 지지는 1(불변). 반대 근거 −3 불변.
w(f) = ln(N / n_f) / ln(N), N = 지식 DB 질환 개념 수, n_f = 그 소견(동의·1단계 계층)에 문헌 외 관계로 이어진 질환 수(knowledge_b19.diseases_with_finding)."""
import sys
from pathlib import Path

ENG = Path(__file__).resolve().parents[2] / "b19fr_engine_20261206" / "engine_b19.py"
s = ENG.read_text(encoding="utf-8")
old_def = ("        def ordinal(d):\n            c = comp[d]\n            return sum(g for _, g, _, _ in c[\"support\"]) - 3 * len(c[\"oppose\"])\n"
           "        for i, a in enumerate(ids):")
new_def = ("        _fr_ic = getattr(self, \"fr_rank_variant\", None) == \"ic\"\n\n"
           "        def ordinal(d):\n            c = comp[d]\n"
           "            if _fr_ic:   # b19fr 순위 실험: 소견 기반 지지만 특이도 가중\n"
           "                return sum(g * (_fr_ic_w(f) if m in (\"EXACT\", \"HIER\", \"DATA_CC\") else 1.0) for f, g, m, _ in c[\"support\"]) - 3 * len(c[\"oppose\"])\n"
           "            return sum(g for _, g, _, _ in c[\"support\"]) - 3 * len(c[\"oppose\"])\n"
           "        for i, a in enumerate(ids):")
old_hdr = "def _related_hier(a: str, b: str, depth: int = 2) -> bool:"
new_hdr = ("from functools import lru_cache as _fr_lru\n\n\n"
           "@_fr_lru(maxsize=1)\ndef _fr_n_disease():\n"
           "    return K.con().execute(\"SELECT count(*) FROM concept WHERE kind='disease'\").fetchone()[0]\n\n\n"
           "@_fr_lru(maxsize=200_000)\ndef _fr_ic_w(f):\n"
           "    \"\"\"b19fr: 소견 특이도 = 정규화 정보량 ln(N/n_f)/ln(N) ∈ (0,1]. n_f = 문헌 외 관계로 이어진 질환 수(최소 1).\"\"\"\n"
           "    n = len({d for d, rk, _m in K.diseases_with_finding(f) if rk not in (\"LIT\", \"PHENO_NOT\")})\n"
           "    N = _fr_n_disease()\n"
           "    return math.log(N / max(n, 1)) / math.log(N)\n\n\n"
           "def _related_hier(a: str, b: str, depth: int = 2) -> bool:")
for o in (old_def, old_hdr):
    if s.count(o) != 1:
        sys.exit(f"일치 {s.count(o)}회 — 중단: {o[:60]!r}")
s = s.replace(old_def, new_def).replace(old_hdr, new_hdr)
tmp = ENG.with_suffix(".py.tmp")
tmp.write_text(s, encoding="utf-8")
tmp.replace(ENG)
print("patched rank ic")
