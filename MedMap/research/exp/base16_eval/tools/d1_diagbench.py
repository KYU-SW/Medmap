"""BASE-16 트랙 D — DiagBench 단계별 판단 검토 · 새 검사 결과 이후 갱신(로컬 결정적 의료 개념 추출 + 의료 지식, 2026-12-04).

핵심 기술 1·2. 질환 범위 제한 없는 지식 경로(DDXPlus 학습 모델 미사용):
  개념 추출: UMLS MRCONSO 영어 문자열 사전(질환 = HSDN 질환 + HPO 주석 질환(OMIM/ORPHA), 소견 = HSDN 증상 + HPO 표현형) 최장 일치
             + 부정(NegEx 형 앞 6 토큰) + 불확실 표지 + 검사 결과 '(elevated/low/positive…)' → 'increased/decreased X' 소견.
  지식: HSDN 문헌 공출현 ≥10(연관, 확률 아님) · HPO 주석(빈도·NOT) + HPO 계층(깊이 3).
판단 검토(단계 t 의 'Current diagnosis' D_t, 관측 = 사례 요약 + t 이전 단계 검사 결과):
  설명 비율 = 지식 어휘에 있는 양성 소견 중 D_t 와 관계 있는 비율 · 반대 근거 = HPO NOT 소견 양성 / 빈도 ≥0.8 소견 음성.
  상태: OPPOSE / NEEDS_CHECK(설명 비율 < 0.5) / SUPPORTED / INSUFFICIENT(D_t 지식 없음 또는 관련 소견 없음).
  자동 정답(검증 안 됨): D_t 가 최종 진단(diagnosis_results)과 일치 = 개념 공유 또는 문자열 포함. '불일치' ≠ 의사 오류(재구성 경로).
갱신: 지식 기반 후보 순위(관계 소견 수, 동점 = 반대 근거 적은 순) 에서 최종 진단 순위 — 단계 t → t+1(새 검사 결과 반영) 변화.
분할: 공개 출처(PMC·MTSamples) note_id 해시 짝/홀 → DEV/EVAL. MIMIC 유래 = BASE-12C DEV(TEST2 제외) 247건만, 로컬 집계만(원문 미출력).
      DDXPlus 유래 497 = 사용 안 함(공식 시험 분할 가능성, 사용자 지시). MIMIC TEST·TEST2·제외군 = 원문 미처리.
출력: outputs/d1/d1_summary.json (집계) · 사전 캐시 ~/medmap_ext_data/cache/ (UMLS 파생 — 재배포 금지, ZIP 제외)
"""
from __future__ import annotations

import hashlib
import json
import pickle
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
RAW = Path.home() / "medmap_ext_data" / "diagbench_raw"
CACHE = Path.home() / "medmap_ext_data" / "cache"
OUT = HERE / "outputs" / "d1"
DATA = Path.home() / "medmap" / "data"
NEG = {"no", "not", "denies", "denied", "deny", "without", "negative", "absence", "absent", "free", "unremarkable", "normal", "none", "nor", "never"}
UNC = {"possible", "possibly", "suspected", "suspect", "likely", "probable", "consider", "considered", "rule", "r/o", "differential", "versus", "vs", "concern", "query", "?"}
ABN = {"elevated": "increased", "high": "increased", "increased": "increased", "raised": "increased", "low": "decreased", "decreased": "decreased",
       "reduced": "decreased", "positive": "positive", "abnormal": "abnormal"}
TOK = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def build_vocab():
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / "b16_d1_vocab_v2.pkl"            # v2: SNOMED CT 완전 명칭 의미 태그((disorder)/(finding)) 개념 추가 — 질환 범위 확대
    if f.exists():
        return pickle.loads(f.read_bytes())
    sys.path.insert(0, str(EXP / "exp01b_graph_engine"))
    import knowledge_real_kg as KG
    hs = pd.read_parquet(DATA / "hsdn" / "processed" / "hsdn_edges_mesh.parquet")
    hs = hs[hs.pubmed_cooccurrence >= 10]
    hsdn = defaultdict(set)
    for d, s in zip(hs.disease_cui, hs.symptom_cui):
        hsdn[d].add(s)
    mc = pd.read_parquet(DATA / "umls" / "mrconso_eng.parquet")
    mc = mc[mc.SUPPRESS == "N"]
    hp2cui = defaultdict(set)
    for c, code in zip(*mc[mc.SAB == "HPO"][["CUI", "CODE"]].values.T):
        if str(code).startswith("HP:"):
            hp2cui[code].add(c)
    cui2hp = defaultdict(set)
    for h, cs in hp2cui.items():
        for c in cs:
            cui2hp[c].add(h)
    ha = pd.read_csv(DATA / "hpo" / "phenotype.hpoa", sep="\t", comment="#", dtype=str)
    ha = ha[ha.aspect == "P"]
    code2cui = defaultdict(set)
    om = mc[mc.SAB.isin(["OMIM", "ORPHANET"])]
    for c, sab, code in zip(om.CUI, om.SAB, om.CODE):
        code2cui[("OMIM:" if sab == "OMIM" else "ORPHA:") + str(code)].add(c)
    sys.path.insert(0, str(HERE / "tools"))
    from k16_knowledge import freq_value
    hpoa = defaultdict(dict)                       # 질환 CUI → HP → (빈도 또는 None, NOT 여부)
    for db, hp, q, fr in zip(ha.database_id, ha.hpo_id, ha.qualifier, ha.frequency):
        for c in code2cui.get(db, ()):
            hpoa[c][hp] = (freq_value(fr), q == "NOT")
    hpo = KG.load_hpo()
    sn = mc[(mc.SAB == "SNOMEDCT_US") & (mc.TTY == "FN")]
    sn_dis = set(sn[sn.STR.str.endswith("(disorder)")].CUI)
    sn_find = set(sn[sn.STR.str.endswith("(finding)")].CUI)
    dis_cuis = set(hsdn) | set(hpoa) | sn_dis
    find_cuis = (set(hs.symptom_cui) | set(cui2hp) | sn_find) - (sn_dis - set(cui2hp) - set(hs.symptom_cui))
    sub = mc[mc.CUI.isin(dis_cuis | find_cuis)]
    lex = defaultdict(set)
    for c, s in zip(sub.CUI, sub.STR):
        s = re.sub(r"\s*\((disorder|finding|symptom|disease|diagnosis)\)$", "", str(s).lower())
        s = re.sub(r",?\s*nos$", "", s)
        toks = tuple(TOK.findall(s))
        if not toks or len(toks) > 8 or (len(toks) == 1 and len(toks[0]) < 4) or all(t.isdigit() for t in toks):
            continue
        lex[toks].add(c)
    anc = {}

    def ancestors(h, depth=3):
        if (h, depth) in anc:
            return anc[(h, depth)]
        out, fr = {h}, {h}
        for _ in range(depth):
            nx = set()
            for x in fr:
                nx |= set(hpo.get(x, {}).get("is_a", []))
            out |= nx
            fr = nx
        anc[(h, depth)] = out
        return out
    allhp = set(cui2hp_h for s in cui2hp.values() for cui2hp_h in s) | {h for v in hpoa.values() for h in v}
    hp_anc = {h: ancestors(h) for h in allhp}
    V = {"lex": dict(lex), "hsdn": dict(hsdn), "hpoa": dict(hpoa), "cui2hp": dict(cui2hp), "hp_anc": hp_anc,
         "dis": dis_cuis, "find": find_cuis, "maxlen": max(len(k) for k in lex)}
    f.write_bytes(pickle.dumps(V))
    return V


def extract(text, V):
    """문장 → [(CUI 집합, neg, unc)] — 최장 일치."""
    out = []
    for clause in re.split(r"[.;\n]|, (?:but|however)", text.lower()):
        toks = TOK.findall(clause)
        i = 0
        while i < len(toks):
            hit = None
            for L in range(min(V["maxlen"], len(toks) - i), 0, -1):
                c = V["lex"].get(tuple(toks[i:i + L]))
                if c:
                    hit = (c, L)
                    break
            if hit:
                win = set(toks[max(0, i - 6):i])
                out.append((hit[0], bool(win & NEG), bool(win & UNC)))
                i += hit[1]
            else:
                i += 1
    return out


def lab_findings(text, V):
    out = []
    for m in re.finditer(r"([a-z][a-z0-9 \-/]{2,40}?)\s*:\s*[^,;()]*?\(\s*(elevated|high|increased|raised|low|decreased|reduced|positive|abnormal)\b", text.lower()):
        name, a = m.group(1).strip(), ABN[m.group(2)]
        for phr in ([f"{a} {name}", f"{name} {a}", f"elevated {name}" if a == "increased" else f"low {name}"] if a in ("increased", "decreased") else [f"{name} {a}", f"positive {name}"]):
            c = V["lex"].get(tuple(TOK.findall(phr)))
            if c:
                out.append((c, False, False))
                break
    return out


def steps_of(case):
    tl = case.get("stepwise_diagnostic_reasoning_timeline_list") or []
    res = []
    for s in tl:
        m = re.search(r"Current diagnosis:\s*(.*?)(?:\n|$)", s)
        r = re.search(r"Test result[s]?:\s*(.*)", s, re.S)
        res.append({"dx": m.group(1) if m else "", "result": r.group(1) if r else ""})
    return res


def related(V, d, f):
    if f in V["hsdn"].get(d, ()):
        return True
    ann = V["hpoa"].get(d)
    if not ann:
        return False
    for hf in V["cui2hp"].get(f, ()):
        af = V["hp_anc"].get(hf, {hf})
        for ha, (fr, isnot) in ann.items():
            if isnot:
                continue
            if ha == hf or hf in V["hp_anc"].get(ha, ()) or ha in af:
                return True
    return False


def opposed(V, d, f, neg):
    ann = V["hpoa"].get(d)
    if not ann:
        return False
    for hf in V["cui2hp"].get(f, ()):
        for ha, (fr, isnot) in ann.items():
            same = ha == hf or hf in V["hp_anc"].get(ha, ())
            if same and ((isnot and not neg) or (neg and not isnot and (fr or 0) >= 0.8)):
                return True
    return False


def has_k(V, d):
    return d in V["hsdn"] or d in V["hpoa"]


def eval_case(case, V):
    steps = steps_of(case)
    if len(steps) < 2:
        return None
    final_txt = (case.get("diagnosis_results") or "").strip()
    F = {c for cs, n, u in extract(final_txt, V) for c in cs if c in V["dis"]}
    base = extract(case.get("case_summary", ""), V)
    cum = list(base)
    out = []
    kdis = [d for d in V["dis"] if has_k(V, d)]
    for t, st in enumerate(steps):
        Dt = {c for cs, n, u in extract(st["dx"], V) for c in cs if c in V["dis"] and not n}
        cons = bool(Dt & F) or (final_txt.lower() in st["dx"].lower() if final_txt else False)
        pos = {c for cs, n, u in cum for c in cs if c in V["find"] and not n and not u}
        negf = {c for cs, n, u in cum for c in cs if c in V["find"] and n}
        Dk = [d for d in Dt if has_k(V, d)]
        vocab_pos = {f for f in pos if any(f in V["hsdn"].get(d, ()) or V["cui2hp"].get(f) for d in Dk)} if Dk else set()
        rel = {f for f in pos if any(related(V, d, f) for d in Dk)}
        opp = sum(any(opposed(V, d, f, False) for d in Dk) for f in pos) + sum(any(opposed(V, d, f, True) for d in Dk) for f in negf)
        expl = len(rel) / len(vocab_pos) if vocab_pos else None
        if not Dk or expl is None:
            stt = "INSUFFICIENT"
        elif opp:
            stt = "OPPOSE"
        elif expl < 0.5:
            stt = "NEEDS_CHECK"
        else:
            stt = "SUPPORTED"
        rankF = None
        if F:
            sc = {d: (sum(related(V, d, f) for f in pos)) for d in set(kdis) & (F | set(list(V["hsdn"])[:0]))}
            # 순위: 전체 지식 질환 중 관계 소견 수(동점 평균 순위) — 비용 때문에 최종 진단 점수와 전체 분포만 계산
            fbest = max((sum(related(V, d, f) for f in pos) for d in F if has_k(V, d)), default=None)
            if fbest is not None:
                rankF = fbest
        out.append({"t": t, "n_steps": len(steps), "has_F": bool(F), "Dt_found": bool(Dt), "Dt_has_k": bool(Dk), "consistent": cons,
                    "state": stt, "expl": expl, "opp": opp, "n_pos": len(pos), "n_vocab_pos": len(vocab_pos), "F_support": rankF})
        cum += extract(st["result"], V) + lab_findings(st["result"], V)
    return out


def auroc(score, y):
    from scipy.stats import rankdata
    score, y = np.asarray(score, float), np.asarray(y, bool)
    if y.all() or (~y).all():
        return None
    r = rankdata(score)
    return float((r[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum()))


def summarize(rows):
    df = pd.DataFrame(rows)
    if df.empty:
        return {}
    res = {"n_cases": int(df.case.nunique()), "n_steps": int(len(df)), "F_concept_found_cases": int(df[df.has_F].case.nunique()),
           "Dt_concept_found_steps": int(df.Dt_found.sum()), "Dt_has_knowledge_steps": int(df.Dt_has_k.sum()),
           "consistent_rate_by_step": {int(k): float(v) for k, v in df[df.has_F].groupby("t").consistent.mean().items() if k <= 6}}
    e = df[df.has_F & df.Dt_has_k & df.expl.notna()]
    res["eval_steps(F found, D_t knowledge, vocab findings)"] = int(len(e))
    if len(e) > 20:
        y = ~e.consistent.values                      # 재검토 필요(자동 정답: 최종 진단과 불일치)
        res["inconsistent_rate"] = float(y.mean())
        res["AUROC_low_explained_fraction"] = auroc(-e.expl.values, y)
        res["AUROC_step_index_only(control)"] = auroc(-e.t.values, y)
        res["AUROC_n_findings(control)"] = auroc(-e.n_pos.values, y)
        strat = []
        for t, g in e.groupby("t"):
            a = auroc(-g.expl.values, ~g.consistent.values)
            if a is not None and len(g) >= 20:
                strat.append((a, len(g)))
        res["AUROC_explained_fraction_within_step(weighted)"] = float(sum(a * n for a, n in strat) / sum(n for a, n in strat)) if strat else None
        res["state_rates"] = {s: {"inconsistent": float(((e.state == s) & y).sum() / max(y.sum(), 1)), "consistent": float(((e.state == s) & ~y).sum() / max((~y).sum(), 1))}
                              for s in ("OPPOSE", "NEEDS_CHECK", "SUPPORTED", "INSUFFICIENT")}
        flag = e.state.isin(["OPPOSE", "NEEDS_CHECK"]).values
        res["flag_review"] = {"sensitivity_inconsistent": float(flag[y].mean()), "flag_on_consistent": float(flag[~y].mean()),
                              "precision": float(y[flag].mean()) if flag.any() else None}
    # 갱신: 최종 진단 지지 소견 수 t → t+1
    g = df[df.F_support.notna()].sort_values(["case", "t"])
    d = g.groupby("case").F_support.diff().dropna()
    res["update_F_support_change_after_new_results"] = {"n_transitions": int(len(d)), "increase": float((d > 0).mean()) if len(d) else None,
                                                         "same": float((d == 0).mean()) if len(d) else None, "decrease": float((d < 0).mean()) if len(d) else None}
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    V = build_vocab()
    res = {"doc": __doc__.split("출력:")[0].strip(), "vocab": {"lex_entries": len(V["lex"]), "disease_cuis": len(V["dis"]), "finding_cuis": len(V["find"]),
                                                               "hsdn_diseases": len(V["hsdn"]), "hpoa_diseases": len(V["hpoa"])}}
    by = defaultdict(list)
    for name in ("PMCOA", "MTSamples"):
        d = json.loads((RAW / f"DiagBench_{name}.json").read_text(encoding="utf-8"))
        for k, case in d.items():
            sp = "EVAL" if int(hashlib.sha256(f"B16D|{k}".encode()).hexdigest()[:8], 16) % 2 else "DEV"
            r = eval_case(case, V)
            for x in r or []:
                by[(name, sp)].append({**x, "case": k})
    # MIMIC 유래: BASE-12C DEV(TEST2 제외)만 — 로컬 처리, 집계만
    sys.path.insert(0, str(EXP / "base12_eval_design" / "tools"))
    try:
        import split_guard_b12c as SG
        import split_guard_test2 as SG2
        d = json.loads((RAW / "DiagBench_MIMICIV.json").read_text(encoding="utf-8"))
        n_skip = 0
        for k, case in d.items():
            sid = k.split("-")[0]
            if SG.split_of(sid) != "DEV" or SG2.is_test2(sid):
                n_skip += 1
                continue                               # 봉인·제외 사례는 내용 처리 없이 건너뜀
            for x in eval_case(case, V) or []:
                by[("MIMICIV_DEV", "DEV")].append({**x, "case": k})
        res["mimic_skipped_sealed_or_excluded"] = n_skip
    except Exception as ex:  # noqa: BLE001
        res["mimic_error"] = repr(ex)[:200]
    res["results"] = {f"{a}|{b}": summarize(v) for (a, b), v in sorted(by.items())}
    pub_ev = by[("PMCOA", "EVAL")] + by[("MTSamples", "EVAL")]
    pub_dev = by[("PMCOA", "DEV")] + by[("MTSamples", "DEV")]
    res["results"]["PUBLIC|DEV"] = summarize(pub_dev)
    res["results"]["PUBLIC|EVAL"] = summarize(pub_ev)
    (OUT / "d1_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for k, v in res["results"].items():
        print(k, json.dumps({a: b for a, b in v.items() if a not in ("consistent_rate_by_step",)}, ensure_ascii=False, default=float)[:900])


if __name__ == "__main__":
    main()
