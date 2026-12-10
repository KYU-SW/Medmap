"""b19fp 패치(엔진 사본 b19fp_engine_20261206 에만, 기본 꺼짐).
P1 fq_profnorm(속성): 소견 기반 지지 합에 질환 쪽 관계 수 보정 min(1, sqrt(중앙 n_prof / n_prof_d)) — 관계가 많은 질환의 우연 일치 이득 축소(중앙보다 작은 질환은 올리지 않음).
H  B19FP_KB_ONLY_HPO=1(환경): 지식 관계를 HPO 출처로만(후보 생성·질환 프로필). UMLS 관계·문헌·DisMech 감별·약물 적응증 제외. 환자 통계(검사·기록 빈도)와 질환 직접 언급·의사 판단은 유지."""
import sys
from pathlib import Path
ENG = Path(__file__).resolve().parents[2] / "b19fp_engine_20261206"
def patch(fn, pairs):
    p = ENG / fn; s = p.read_text(encoding="utf-8")
    for o, n in pairs:
        if s.count(o) != 1: sys.exit(f"{fn} 일치 {s.count(o)}회: {o[:60]!r}")
        s = s.replace(o, n)
    t = p.with_suffix(".py.tmp"); t.write_text(s, encoding="utf-8"); t.replace(p); print("patched", fn)
patch("knowledge_b19.py", [
 ("_FR_DET = _os.environ.get(\"B19FR_DETERM\", \"0\") == \"1\"", "_FR_DET = _os.environ.get(\"B19FR_DETERM\", \"0\") == \"1\"\n_FP_HPO = _os.environ.get(\"B19FP_KB_ONLY_HPO\", \"0\") == \"1\"   # b19fp: 지식 관계 HPO 출처만"),
 ("    for d, x, rtype, src, origin, lo, hi, ftxt, neg, evid, onset, extra in c.execute(f\"SELECT * FROM edge WHERE d IN ({q})\", ids):\n",
  "    for d, x, rtype, src, origin, lo, hi, ftxt, neg, evid, onset, extra in c.execute(f\"SELECT * FROM edge WHERE d IN ({q})\", ids):\n        if _FP_HPO and src != \"HPO\":\n            continue\n"),
 ("    for c1, rela, c2, sab in c.execute(f\"SELECT c1, rela, c2, sab FROM urel WHERE (c1 IN ({q}) OR c2 IN ({q})) AND rela IN ({','.join('?' * len(FIND_RELA))})\",",
  "    for c1, rela, c2, sab in ([] if _FP_HPO else c.execute(f\"SELECT c1, rela, c2, sab FROM urel WHERE (c1 IN ({q}) OR c2 IN ({q})) AND rela IN ({','.join('?' * len(FIND_RELA))})\","),
 ("                                       ids + ids + list(FIND_RELA)):", "                                       ids + ids + list(FIND_RELA))):"),
 ("        for d, rtype, src, lo, ftxt, neg in c.execute(f\"SELECT d, rtype, src, freq_lo, freq_txt, neg FROM edge WHERE x IN ({q}) AND rtype IN ('PHENOTYPE','LIT_COOCCUR')\", ids):\n            out.append((d, _rel_kind(rtype, src, lo, ftxt, neg), match))\n        for c1, rela, c2 in c.execute(",
  "        for d, rtype, src, lo, ftxt, neg in c.execute(f\"SELECT d, rtype, src, freq_lo, freq_txt, neg FROM edge WHERE x IN ({q}) AND rtype IN ('PHENOTYPE','LIT_COOCCUR')\" + (\" AND src='HPO'\" if _FP_HPO else \"\"), ids):\n            out.append((d, _rel_kind(rtype, src, lo, ftxt, neg), match))\n        if _FP_HPO:\n            continue\n        for c1, rela, c2 in c.execute("),
 ("def differentials(dcid: str) -> tuple:\n", "def differentials(dcid: str) -> tuple:\n    if _FP_HPO:\n        return ()\n"),
 ("def drug_indications(drug_cid: str) -> tuple:\n", "def drug_indications(drug_cid: str) -> tuple:\n    if _FP_HPO:\n        return ()\n"),
])
patch("engine_b19.py", [
 ("        _fq_any = _fq_cont or _fq_pair or _fq_nohier\n", "        _fq_prof = getattr(self, \"fq_profnorm\", False)\n        _fq_any = _fq_cont or _fq_pair or _fq_nohier or _fq_prof\n        _fq_med = (sorted(max(comp[d].get(\"n_prof\", 0), 1) for d in ids)[len(ids) // 2] if (_fq_prof and ids) else 1)\n"),
 ("                for f, g, m, _ in comp[d][\"support\"]:\n                    cf[f] += _fq_g(d, f, g, m)\n",
  "                _pf = min(1.0, math.sqrt(_fq_med / max(comp[d].get(\"n_prof\", 0), 1))) if _fq_prof else 1.0   # b19fp P1: 관계 많은 질환 보정\n                for f, g, m, _ in comp[d][\"support\"]:\n                    cf[f] += _fq_g(d, f, g, m) * (_pf if m in (\"EXACT\", \"HIER\", \"DATA_CC\") else 1.0)\n"),
])
