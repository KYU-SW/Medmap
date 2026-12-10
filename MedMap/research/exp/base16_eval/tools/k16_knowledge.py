"""BASE-16 트랙 A — 의료 지식 관계를 '의미별'로 구분한 질환 × 증거 지식표(2026-12-04, 77회차).

목적(핵심 기술 1·3): 의사 판단 검토(지지/반대/미확인)와 감별 질문 우선순위에 직접 쓰기 위한 관계 종류 구분.
재사용: BASE-15 k0(HSDN 문헌 공출현·DisMech 표현형) · STEP15 질환 프로필(사실 종류·양성/음성) · HPO phenotype.hpoa 빈도(UMLS CUI→OMIM/ORPHA 경유)
        · STEP20 증거→HP 대응(exp01b ddxplus_adapter.build_mapping).
관계 종류(질환 d, 증거 e):
  ASSOC_LIT      : HSDN 문헌 공출현(연관일 뿐 — 확률·지지 아님)
  SUPPORT_PHENO  : DisMech 표현형 / STEP15 프로필 증상·징후·진찰 소견(질환에서 나타나는 소견)
  RISK           : STEP15 프로필 위험요인·병력
  TIME           : STEP15 프로필 발병·기간·진행(현재 DDXPlus 예/아니오 문항과 직접 대응되는 것만)
  OPPOSE         : STEP15 프로필 음성 사실(해당 소견이 없다/다르다는 근거) — 양성 관측 시 반대 근거
  FREQ           : HPO 주석 빈도(실제 값). 매우 흔함(≥80%) 소견의 '없음' 확인 = 반대 근거 후보
  (없음)         : 관계 미확인 = 지식 없음(반대 근거 아님)
출력: outputs/k16/k16_table.json · outputs/k16/k16_coverage.json
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(EXP / "exp01b_graph_engine"))
import ddxplus_adapter as DA  # noqa: E402
import knowledge_real_kg as KG  # noqa: E402

OUT = HERE / "outputs" / "k16"
S15 = EXP / "step15_disease_profile_pilot"
HPOA = Path.home() / "medmap" / "data" / "hpo" / "phenotype.hpoa"
MRCONSO = Path.home() / "medmap" / "data" / "umls" / "mrconso_eng.parquet"
FREQ_HP = {"HP:0040280": 1.0, "HP:0040281": 0.895, "HP:0040282": 0.545, "HP:0040283": 0.17, "HP:0040284": 0.025, "HP:0040285": 0.0}
PHENO_REL = {"has_symptom", "has_sign", "exam_finding", "possible_sign", "has_symptom_severe", "less_common_symptom", "occurs_with",
             "baseline_copd_symptom", "radiates_to", "pain_character", "suggests_viral_etiology"}
RISK_REL = {"risk_factor", "family_history", "requires_history_of", "caused_by", "caused_by_ingestion_of", "triggered_by", "precipitants",
            "onset_after_exposure", "associated_condition", "comorbidity_to_assess", "risk_indicator", "preceded_by"}
TIME_REL = {"onset_pattern", "episode_duration", "symptom_duration", "defined_by_duration", "time_of_day", "pattern", "pattern_change",
            "occurs_at_rest", "normal_between_episodes"}


def freq_value(s: str):
    if not isinstance(s, str) or not s:
        return None
    if s in FREQ_HP:
        return FREQ_HP[s]
    m = re.fullmatch(r"(\d+)/(\d+)", s)
    if m and int(m.group(2)) > 0:
        return int(m.group(1)) / int(m.group(2))
    m = re.fullmatch(r"([\d.]+)%", s)
    return float(m.group(1)) / 100 if m else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    k0 = json.loads((EXP / "base15_eval" / "outputs" / "k0" / "kmap.json").read_text(encoding="utf-8"))
    table = defaultdict(lambda: defaultdict(dict))      # d → e → {type: detail}
    for d, links in k0.items():
        for e, srcs in links.items():
            if "HSDN_LIT_COOC" in srcs:
                table[d][e]["ASSOC_LIT"] = "HSDN"
            if "DISMECH_PHENOTYPE" in srcs:
                table[d][e]["SUPPORT_PHENO"] = "DisMech"
    # STEP15 프로필
    facts = {r["fact_id"]: r for r in csv.DictReader(open(S15 / "01_disease_profile_facts.csv", encoding="utf-8"))}
    n_prof = defaultdict(int)
    for r in csv.DictReader(open(S15 / "04_ddxplus_profile_mapping.csv", encoding="utf-8")):
        if r["match_status"] == "NO_MATCH":
            continue
        d, e = r["ddxplus_original_name"], r["evidence_id"]
        for fid in re.findall(r"F\d{3}", r["matched_fact_id"]):
            f = facts.get(fid)
            if not f:
                continue
            rel = f["relation"]
            tag = f"STEP15:{fid}:{r['match_status']}"
            if f["positive_or_negative"] == "negative":
                table[d][e]["OPPOSE"] = tag
            elif rel in PHENO_REL:
                table[d][e]["SUPPORT_PHENO"] = table[d][e].get("SUPPORT_PHENO", "") + "|" + tag
            elif rel in RISK_REL:
                table[d][e]["RISK"] = tag
            elif rel in TIME_REL:
                table[d][e]["TIME"] = tag
            else:
                table[d][e].setdefault("OTHER_PROFILE", tag)
            n_prof[d] += 1
    # HPO 빈도: 질환 CUI → OMIM/ORPHA → hpoa
    hpo = KG.load_hpo()

    def anc(hp, depth=4):
        out, fr = {hp}, {hp}
        for _ in range(depth):
            nx = set()
            for x in fr:
                nx |= set(hpo.get(x, {}).get("is_a", []))
            out |= nx
            fr = nx
        return out

    rows = list(csv.DictReader(open(KG.STEP9_MAP, encoding="utf-8")))
    cui2d = {r["umls_cui"]: r["ddxplus_disease"] for r in rows}
    mc = pd.read_parquet(MRCONSO, columns=["CUI", "SAB", "CODE"])
    mc = mc[mc.CUI.isin(cui2d) & mc.SAB.isin(["OMIM", "ORPHANET"])]
    d2ids = defaultdict(set)
    for c, sab, code in zip(mc.CUI, mc.SAB, mc.CODE):
        d2ids[cui2d[c]].add(("OMIM:" if sab == "OMIM" else "ORPHA:") + code)
    ha = pd.read_csv(HPOA, sep="\t", comment="#", dtype=str)
    emap = {e: v for e, v in DA.build_mapping().items() if v.get("used") and v.get("hp_ids")}
    n_freq = defaultdict(int)
    for d, ids in d2ids.items():
        sub = ha[ha.database_id.isin(ids) & (ha.aspect == "P")]
        for hp, q, fr in zip(sub.hpo_id, sub.qualifier, sub.frequency):
            fv = freq_value(fr)
            for e, v in emap.items():
                if any(eh in anc(hp) for eh in v["hp_ids"]):      # 주석 HP 가 증거 HP 와 같거나 더 구체
                    if q == "NOT":
                        table[d][e]["OPPOSE"] = f"HPO_NOT:{hp}"
                    elif fv is not None:
                        prev = table[d][e].get("FREQ")
                        if prev is None or fv > prev:
                            table[d][e]["FREQ"] = fv
                        n_freq[d] += 1
                    else:
                        table[d][e]["SUPPORT_PHENO"] = table[d][e].get("SUPPORT_PHENO", "") + f"|HPO:{hp}"
    out = {d: {e: dict(v) for e, v in es.items()} for d, es in table.items()}
    types = ["ASSOC_LIT", "SUPPORT_PHENO", "RISK", "TIME", "OPPOSE", "FREQ", "OTHER_PROFILE"]
    cov = {"diseases_with_any": sum(1 for v in out.values() if v),
           "pairs_by_type": {t: sum(t in x for v in out.values() for x in v.values()) for t in types},
           "diseases_by_type": {t: sum(any(t in x for x in v.values()) for v in out.values()) for t in types},
           "diseases_with_nonassoc": sorted(d for d, v in out.items() if any(set(x) - {"ASSOC_LIT"} for x in v.values())),
           "step15_profile_links": dict(n_prof), "hpo_freq_links": dict(n_freq),
           "evidence_hp_mapped": len(emap),
           "note": "관계 없음 = 지식 없음(반대 근거 아님). ASSOC_LIT 는 문헌 연관(확률 아님). FREQ 는 HPO 주석 실제 값(범주는 구간 중앙값)."}
    (OUT / "k16_table.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "k16_coverage.json").write_text(json.dumps(cov, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in cov.items() if k != "note"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
