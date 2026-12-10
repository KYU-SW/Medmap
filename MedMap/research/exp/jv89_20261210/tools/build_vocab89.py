"""89회차 1번: 통합 증상 어휘 + 역할형 증상 관계(DDXPlus·HPO) 빌드.

입력(읽기 전용):
  knowledge/symptom_concepts89.yaml          수작업 개념표
  DDXPlus release_conditions.json · release_evidences.json   (CC-BY 4.0)
  HPO hp.obo · phenotype.hpoa                                (HPO 라이선스, 출처 표기)
  웹 terminology_ko.json(DDXPlus 한국어 짧은 이름) · friendSymptoms.json(환자 앱 105)
  발화 해석기 lexicon87.FINDINGS(64) · 엔진 관찰 목록(support.json — 실행 중 서버 /cdss/support 저장본)
출력:
  outputs/vocab89.json        이름 → 개념 · 개념 → 엔진/해석기/HPO/DDXPlus 코드 (웹이 그대로 읽음)
  outputs/relations89.json    질환 ↔ 개념 역할 관계(MAY_PRESENT · RISK_FACTOR · CRITERION_FINDING · GUIDELINE_COMPATIBLE · GUIDELINE_RISK) + 출처
  outputs/coverage89.json     연결 수 집계(분모 포함)
원칙: DDXPlus·HPO 관계는 진단 기준에 넣지 않는다(역할 관계만, 출처 따로). 확률·가중치를 만들지 않는다
      (HPO 빈도는 원문 값 그대로 보존만).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import runpy
import sys
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
HOME = Path.home()
DEF = {
    "concepts": HERE / "knowledge/symptom_concepts89.yaml",
    "ddx_dir": HOME / "medmap/data/ddxplus/en",
    "hpo_dir": HOME / "medmap/data/hpo",
    "term_ko": HOME / "medmap-github/MedMap/code/medmap-web/src/generated/terminology_ko.json",
    "friend": HOME / "medmap-github/MedMap/code/medmap-web/src/consult/friendSymptoms.json",
    "lexicon": HOME / "medmap-worktrees/main-ai/exp/jv87_20261209/speech/lexicon87.py",
    "support": HERE / "outputs/engine_support_snapshot.json",
    "packs_root": HERE.parent / "jv87_20261209",
    "out": HERE / "outputs",
}

# DDXPlus 질환 ↔ 판단 엔진 10질환. match: SAME(같은 질환) · NARROWER(DDXPlus 쪽이 더 좁은 한 형태) · BROADER(DDXPlus 쪽이 더 넓음)
DDX_TO_MM = {
    "Pulmonary embolism": ("MM:PE", "SAME"),
    "Pneumonia": ("MM:PNEUMONIA", "SAME"),
    "Acute COPD exacerbation / infection": ("MM:COPD_EXACERBATION", "SAME"),
    "Possible NSTEMI / STEMI": ("MM:MYOCARDIAL_INFARCTION", "SAME"),
    "Pulmonary neoplasm": ("MM:LUNG_CANCER", "SAME"),
    "Acute pulmonary edema": ("MM:HEART_FAILURE", "NARROWER"),
    "Anemia": ("MM:IRON_DEFICIENCY_ANEMIA", "BROADER"),
}
# HPO 질환 주석(희귀질환 중심) ↔ 10질환. 이름으로 찾은 것만, 대응 성격을 표시.
HPO_TO_MM = {
    "OMIM:125853": ("MM:T2D", "SAME"),            # Diabetes mellitus, noninsulin-dependent
    "OMIM:211980": ("MM:LUNG_CANCER", "SUSCEPTIBILITY"),  # Lung cancer, susceptibility to
}


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s)).strip().lower()


def load_obo(path: Path):
    """HP 이름·정확 동의어 → HP id, id → (이름, is_a 부모)."""
    name2id, info = {}, {}
    cur = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line == "[Term]":
            cur = {"id": None, "name": None, "syn": [], "is_a": [], "obsolete": False}
            continue
        if line.startswith("[") and line != "[Term]":
            cur = None
            continue
        if cur is None:
            continue
        if line.startswith("id: "):
            cur["id"] = line[4:].strip()
            info[cur["id"]] = cur
        elif line.startswith("name: "):
            cur["name"] = line[6:].strip()
        elif line.startswith("synonym: ") and " EXACT" in line:
            m = re.match(r'synonym: "(.*)" EXACT', line)
            if m:
                cur["syn"].append(m.group(1))
        elif line.startswith("is_a: "):
            cur["is_a"].append(line[6:].split(" ! ")[0].strip())
        elif line.startswith("is_obsolete: true"):
            cur["obsolete"] = True
    for t in info.values():
        if t["obsolete"] or not t["id"] or not t["id"].startswith("HP:"):
            continue
        for n in [t["name"], *t["syn"]]:
            if n:
                name2id.setdefault(n.lower(), t["id"])
    return name2id, info


def ancestors(hid: str, info: dict) -> set[str]:
    out, stack = set(), [hid]
    while stack:
        x = stack.pop()
        for p in info.get(x, {}).get("is_a", []):
            if p not in out:
                out.add(p)
                stack.append(p)
    return out


def build(a) -> dict:
    cfg = yaml.safe_load(Path(a.concepts).read_text(encoding="utf-8"))
    ddx_dir, hpo_dir = Path(a.ddx_dir), Path(a.hpo_dir)
    conds = json.loads((ddx_dir / "release_conditions.json").read_text(encoding="utf-8"))
    evid = json.loads((ddx_dir / "release_evidences.json").read_text(encoding="utf-8"))
    term = json.loads(Path(a.term_ko).read_text(encoding="utf-8"))
    ev_ko = term["evidence_short"]
    dis_ko = term["diseases"]
    friend = json.loads(Path(a.friend).read_text(encoding="utf-8"))["names"]
    findings = runpy.run_path(str(a.lexicon))["FINDINGS"]
    support = json.loads(Path(a.support).read_text(encoding="utf-8"))
    engine_obs = {}
    crit = defaultdict(list)
    for dcode, d in support["observations_by_disease"].items():
        for o in d["observations"]:
            engine_obs.setdefault(o["code"], o["label"])
            crit[dcode].append(o["code"])
    mm_label = {k: v["label"] for k, v in support["observations_by_disease"].items()}
    name2hp, hpinfo = load_obo(hpo_dir / "hp.obo")

    concepts, alias, problems = {}, {}, []
    ddx2concept = defaultdict(list)
    ddx_use = defaultdict(int)  # 한 DDXPlus 증거가 두 개념에 걸치면(예: E_181 코막힘·맑은 콧물) 그 한국어 이름은 별칭으로 쓰지 않는다
    for r in cfg["symptoms"] + cfg["risk_factors"]:
        for e in r.get("ddx", []):
            ddx_use[e] += 1

    def add_alias(name, cid, src):
        k = norm(name)
        if not k:
            return
        if k in alias and alias[k]["id"] != cid:
            problems.append(f"별칭 충돌 '{name}': {alias[k]['id']} vs {cid} — 먼저 등록된 것 유지")
            return
        alias.setdefault(k, {"id": cid, "src": src})

    for kind, rows in (("SYMPTOM", cfg["symptoms"]), ("RISK_FACTOR", cfg["risk_factors"])):
        for r in rows:
            cid = r["id"]
            if cid in concepts:
                problems.append(f"개념 id 중복 {cid}")
            eng = r.get("engine")
            if eng and eng not in engine_obs:
                problems.append(f"{cid}: engine {eng} 가 엔진 관찰 목록에 없음 → null 처리")
                eng = None
            interp = r.get("interp") or (eng if eng in findings else None)
            if interp and interp not in findings:
                problems.append(f"{cid}: interp {interp} 가 해석기 FINDINGS 에 없음")
            hp = r.get("hpo") or (name2hp.get(r["en"].lower()) if r.get("en") else None)
            c = {"id": cid, "kind": kind, "ko": r["ko"], "en": r.get("en"), "engine": eng, "interp": interp,
                 "hpo": hp, "hpo_name": hpinfo[hp]["name"] if hp else None, "ddx": r.get("ddx", []),
                 "implies": r.get("implies", []), "change": bool(r.get("change"))}
            concepts[cid] = c
            add_alias(r["ko"], cid, "concept")
            for x in r.get("aliases", []):
                add_alias(x, cid, "curated")
            for e in c["ddx"]:
                if e not in evid:
                    problems.append(f"{cid}: DDXPlus {e} 없음")
                    continue
                ddx2concept[e].append(cid)
                if e in ev_ko and ddx_use[e] == 1:
                    add_alias(ev_ko[e], cid, f"ddxplus:{e}")
    for c in concepts.values():
        for p in c["implies"]:
            if p not in concepts:
                problems.append(f"{c['id']}: implies {p} 없음")
    # 나머지 DDXPlus 선행요인 → RF:DDX_E_nn (관계 그래프용, 엔진 미반영)
    for e, v in evid.items():
        if v["is_antecedent"] and e not in ddx2concept:
            cid = f"RF:DDX_{e}"
            concepts[cid] = {"id": cid, "kind": "RISK_FACTOR", "ko": ev_ko.get(e, e), "en": v["question_en"], "engine": None,
                             "interp": None, "hpo": None, "hpo_name": None, "ddx": [e], "implies": [], "auto": True}
            ddx2concept[e].append(cid)
            if e in ev_ko:   # 89회차 점검에서 누락 발견: 자동 위험 요인도 한국어 이름으로 찾을 수 있어야 함
                add_alias(ev_ko[e], cid, f"ddxplus:{e}")

    # ---- 관계 ----
    rel = []
    def R(disease, disease_src_label, mm, match, cid, role, source, extra=None):
        rel.append({"disease": disease, "disease_label": disease_src_label, "mm": mm, "match": match, "concept": cid,
                    "role": role, "source": source, **(extra or {})})

    for cname, cv in conds.items():
        mm, match = DDX_TO_MM.get(cname, (None, None))
        label = dis_ko.get(cname, cname)
        for part, role in (("symptoms", "MAY_PRESENT"), ("antecedents", "RISK_FACTOR")):
            for e in cv[part]:
                cids = ddx2concept.get(e)
                if not cids:
                    R(f"DDX:{cname}", label, mm, match, f"DDX_ATTR:{e}", role, "DDXPlus", {"evidence": e, "unmapped": True})
                    continue
                for cid in cids:
                    R(f"DDX:{cname}", label, mm, match, cid, role, "DDXPlus", {"evidence": e})
    # HPO 질환 주석 → 개념(개념 HP 코드와 같거나 개념이 그 주석의 상위어일 때). 원문 빈도 보존.
    hp2c = defaultdict(list)
    for c in concepts.values():
        if c["hpo"]:
            hp2c[c["hpo"]].append(c["id"])
    hpo_hits = defaultdict(int)
    for line in (hpo_dir / "phenotype.hpoa").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or line.startswith("database_id"):
            continue
        f = line.split("\t")
        if len(f) < 11 or f[0] not in HPO_TO_MM or f[2] == "NOT" or f[10] != "P":
            continue
        mm, match = HPO_TO_MM[f[0]]
        hid = f[3]
        targets = {cid for h in ({hid} | ancestors(hid, hpinfo)) for cid in hp2c.get(h, [])}
        hpo_hits[f[0]] += 1
        for cid in sorted(targets):
            R(f"HPO:{f[0]}", f[1], mm, match, cid, "MAY_PRESENT", "HPO",
              {"hpo_term": hid, "hpo_term_name": hpinfo.get(hid, {}).get("name"), "via": "exact" if concepts[cid]["hpo"] == hid else "ancestor",
               "frequency_raw": f[7] or None, "reference": f[4]})
    # 판단 지식(지침 YAML) 역할별 칸에서 그대로 — 엔진 '질환별 관찰 목록'(입력 전체)을 진단 기준으로 부르지 않는다(89회차 점검에서 고침).
    #   CRITERION_FINDING   : 진단 기준 논리식(criteria)에 실제로 들어간 관찰 코드
    #   GUIDELINE_COMPATIBLE: compatible 칸(지침상 이 병에서 나타날 수 있는 소견, 인용 포함)
    #   GUIDELINE_RISK      : risk_factors 칸(지침상 위험 요인, 인용 포함)
    eng2c = defaultdict(list)
    for c in concepts.values():
        if c["engine"]:
            eng2c[c["engine"]].append(c["id"])
    sys.path.insert(0, str(Path(a.packs_root)))
    from vcore import mds as _mds   # jv87 판단 지식(공개 코어와 같은 파일)
    seen_rel = set()
    for pk in {id(p): p for p in _mds.packs().values()}.values():
        mm = pk["disease"]
        if mm not in mm_label:
            continue
        root, leaves = _mds.build_tree(pk, "criteria")
        crit_codes = {(m.get("code") or n) for n, m in leaves.items() if m["kind"] == "CODE" and n in _mds.leaf_names(root)}
        rows = [(code, "CRITERION_FINDING", (pk.get("criteria") or [{}])[0].get("source") or {}) for code in sorted(crit_codes)]
        rows += [(x["literal"], "GUIDELINE_COMPATIBLE", x.get("source") or {}) for x in pk.get("compatible") or []]
        rows += [(x["literal"], "GUIDELINE_RISK", x.get("source") or {}) for x in pk.get("risk_factors") or []]
        for code, role, src in rows:
            for cid in eng2c.get(code, []):
                k = (mm, cid, role)
                if k in seen_rel:
                    continue
                seen_rel.add(k)
                R(f"MM:{mm}", mm_label[mm], mm, "SAME", cid, role, "진료 지침(MedMap 판단 지식)",
                  {"engine_code": code, "guideline": src.get("id"), "location": src.get("location"), "quote": src.get("quote")})

    # ---- 집계 ----
    def resolve(n):
        return alias.get(norm(n), {}).get("id")
    sym_ev = [e for e, v in evid.items() if not v["is_antecedent"]]
    ant_ev = [e for e, v in evid.items() if v["is_antecedent"]]
    qualifier = [e for e in sym_ev if e not in ddx2concept]  # 통증 양상·위치 등 속성 질문
    friend_res = {n: resolve(n) for n in friend}
    sym_concepts = [c for c in concepts.values() if c["kind"] == "SYMPTOM"]
    find_to_c = defaultdict(list)
    for c in concepts.values():
        for k in {c["engine"], c["interp"]} - {None}:
            find_to_c[k].append(c["id"])
    mm_rel = defaultdict(lambda: defaultdict(set))
    for r in rel:
        if r["mm"] and not r["concept"].startswith("DDX_ATTR"):
            mm_rel[r["mm"]][f"{r['source']}:{r['role']}"].add(r["concept"])
    cov = {
        "friend_app_names": {"total": len(friend), "mapped": sum(1 for v in friend_res.values() if v),
                             "unmapped": [n for n, v in friend_res.items() if not v],
                             "to_engine_code": sum(1 for v in friend_res.values() if v and concepts[v]["engine"])},
        "ddxplus_evidences": {"total": len(evid), "symptom": len(sym_ev), "symptom_mapped": len(sym_ev) - len(qualifier),
                              "symptom_attribute_unmapped": qualifier, "antecedent": len(ant_ev),
                              "antecedent_curated": sum(1 for e in ant_ev if not any(c.startswith("RF:DDX_") for c in ddx2concept[e])),
                              "antecedent_auto": sum(1 for e in ant_ev if any(c.startswith("RF:DDX_") for c in ddx2concept[e]))},
        "ddxplus_names_resolvable": {"symptom": sum(1 for e in sym_ev if e in ev_ko and alias.get(norm(ev_ko[e]))), "antecedent": sum(1 for e in ant_ev if e in ev_ko and alias.get(norm(ev_ko[e]))),
                                     "symptom_total_named": sum(1 for e in sym_ev if e in ev_ko), "antecedent_total_named": sum(1 for e in ant_ev if e in ev_ko)},
        "interpreter_findings": {"total": len(findings), "linked": sum(1 for k in findings if k in find_to_c),
                                 "unlinked": [k for k in findings if k not in find_to_c]},
        "engine_observations": {"total": len(engine_obs), "linked": sum(1 for k in engine_obs if k in find_to_c),
                                "linked_codes": sorted(k for k in engine_obs if k in find_to_c)},
        "concepts": {"symptom": len(sym_concepts), "risk_curated": len(cfg["risk_factors"]),
                     "risk_auto": sum(1 for c in concepts.values() if c.get("auto")),
                     "with_hpo": sum(1 for c in sym_concepts if c["hpo"]),
                     "without_hpo": [c["id"] for c in sym_concepts if not c["hpo"]],
                     "with_engine": sum(1 for c in concepts.values() if c["engine"])},
        "relations": {"total": len(rel), "by_source_role": {k: sum(1 for r in rel if f"{r['source']}:{r['role']}" == k)
                                                            for k in sorted({f"{r['source']}:{r['role']}" for r in rel})},
                      "ddx_conditions": len(conds), "ddx_mapped_to_mm": {k: list(v) for k, v in DDX_TO_MM.items()},
                      "hpo_annotation_rows_used": dict(hpo_hits)},
        "per_mm_disease": {mm: {k: len(v) for k, v in sorted(d.items())} for mm, d in sorted(mm_rel.items())},
        "mm_diseases_without_external_relation": sorted(set(mm_label) - {m for m, d in mm_rel.items() if any(k.startswith(("DDXPlus", "HPO")) for k in d)}),
        "problems": problems,
    }
    src_hash = {k: hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16] for k, p in
                {"concepts": a.concepts, "conditions": ddx_dir / "release_conditions.json", "evidences": ddx_dir / "release_evidences.json",
                 "hp_obo": hpo_dir / "hp.obo", "hpoa": hpo_dir / "phenotype.hpoa", "terminology_ko": a.term_ko, "friend": a.friend}.items()}
    vocab = {"schema": "medmap.symptom_vocab/89", "generated_by": "exp/jv89_20261210/tools/build_vocab89.py",
             "note": "생성물 — 직접 편집 금지. engine = 판단 엔진 관찰 코드(없으면 엔진 미반영). implies 는 '있음'일 때만 적용.",
             "sources": src_hash, "concepts": concepts, "alias": {k: v["id"] for k, v in sorted(alias.items())}}
    relations = {"schema": "medmap.symptom_relations/89",
                 "note": "역할 관계(DDXPlus·HPO 는 진단 기준 아님). MAY_PRESENT=나타날 수 있음(DDXPlus) · RISK_FACTOR=위험 요인(DDXPlus) · CRITERION_FINDING=지침 진단 기준 논리식 안의 관찰 · GUIDELINE_COMPATIBLE=지침상 나타날 수 있는 소견 · GUIDELINE_RISK=지침상 위험 요인. "
                         "확률·가중치 없음(HPO 빈도는 원문 값 보존만). DDXPlus(CC-BY 4.0, Fansi Tchango et al. 2022) · HPO(hpo.jax.org).",
                 "sources": src_hash, "relations": rel}
    return {"vocab": vocab, "relations": relations, "coverage": cov}


def main():
    ap = argparse.ArgumentParser()
    for k, v in DEF.items():
        ap.add_argument(f"--{k.replace('_', '-')}", default=str(v))
    a = ap.parse_args()
    res = build(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for k, fn in (("vocab", "vocab89.json"), ("relations", "relations89.json"), ("coverage", "coverage89.json")):
        (out / fn).write_text(json.dumps(res[k], ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    c = res["coverage"]
    print(json.dumps({k: c[k] for k in ("friend_app_names", "interpreter_findings", "engine_observations", "concepts")}, ensure_ascii=False)[:3000])
    print("relations", c["relations"]["total"], c["relations"]["by_source_role"])
    print("per_mm", json.dumps(c["per_mm_disease"], ensure_ascii=False))
    print("no_external", c["mm_diseases_without_external_relation"])
    print("problems", len(c["problems"]), c["problems"][:20])


if __name__ == "__main__":
    main()
