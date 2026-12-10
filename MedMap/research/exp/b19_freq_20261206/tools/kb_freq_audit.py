"""지식 DB 빈도 정보 집계(읽기 전용). 출력 metrics/kb_freq_audit.json"""
import json, re, sys
from collections import Counter
from pathlib import Path
A = Path(__file__).resolve().parents[1]; EXP = A.parent
sys.path.insert(0, str(EXP / "b19fq_engine_20261206"))
import knowledge_b19 as K
c = K.con()
out = {}
rows = c.execute("SELECT d, x, src, origin, freq_lo, freq_hi, freq_txt FROM edge WHERE rtype='PHENOTYPE' AND neg=0").fetchall()
def kind(ft, lo):
    if ft is None or ft == "":
        return "NUMERIC_ONLY" if lo is not None else "NONE"
    if re.fullmatch(r"\d+/\d+", ft): return "N_OF_M"
    if ft.startswith("HP:"): return "HPO_CLASS"
    if re.fullmatch(r"[\d.]+%", ft): return "PERCENT"
    return "WORD:" + ft[:20]
fr = [r for r in rows if r[4] is not None or (r[6] and r[6] in ("OBLIGATE","VERY_FREQUENT","FREQUENT","OCCASIONAL","VERY_RARE"))]
out["phenotype_rows"] = len(rows); out["with_freq"] = len(fr)
out["freq_kind_by_src"] = {s: dict(Counter(kind(r[6], r[4]) if not kind(r[6], r[4]).startswith("WORD") else "WORD" for r in fr if r[2] == s)) for s in sorted({r[2] for r in fr})}
den = Counter()
for r in fr:
    if r[6] and re.fullmatch(r"\d+/\d+", r[6]):
        m = int(r[6].split("/")[1]); den["m=1" if m == 1 else "m=2" if m == 2 else "m3-9" if m < 10 else "m10-99" if m < 100 else "m>=100"] += 1
out["n_of_m_denominator"] = dict(den)
out["origin_of_optimuskg_freq"] = dict(Counter((r[3] or "")[:30] for r in fr if r[2] == "OPTIMUSKG").most_common(6))
pairs = {}
for r in fr:
    pairs.setdefault((r[0], r[1]), []).append((r[2], r[4], r[6]))
multi = [v for v in pairs.values() if len({s for s, _, _ in v}) > 1]
out["distinct_disease_finding_pairs_with_freq"] = len(pairs)
out["pairs_in_multiple_sources"] = len(multi)
out["pairs_multi_same_value"] = sum(1 for v in multi if len({(round(lo, 3) if lo is not None else None) for _, lo, _ in v}) == 1)
out["pairs_multi_by_srcset"] = dict(Counter("+".join(sorted({s for s, _, _ in v})) for v in multi))
dz = Counter(r[0] for r in fr)
out["diseases_with_freq"] = len(dz)
# 정답 질환(DEV, CUI 성분) 빈도 보유
T = [json.loads(l) for l in open(EXP / "base18_eval/outputs/g/multidx_truth_public.jsonl")]
fd = set(dz)
g_has, g_n, bins = 0, 0, Counter()
pb = json.loads((EXP / "audit_b19_80th_20261205/work/prior_bins.json").read_text())
for t in T:
    if t["split"] != "DEV": continue
    for i, comp in enumerate(t["components"]):
        if not comp["dis"]: continue
        g_n += 1
        eq = set().union(*[set(K.equiv(x)) for x in comp["dis"]])
        has = bool(eq & fd)
        g_has += has
        b = pb.get(f"{t['note_id']}#c{i}", {}).get("gold_prior_bin")
        bins[(b, has)] += 1
out["gold_cui_components"] = g_n; out["gold_with_any_freq_profile"] = g_has
out["gold_freq_by_MIMIC_record_bin(집계 구간)"] = {f"{b}|{'freq' if h else 'nofreq'}": n for (b, h), n in sorted(bins.items(), key=str)}
(A / "metrics/kb_freq_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
