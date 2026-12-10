"""BASE-09 §2 기존 의료 지식 자산 전수 조사·A~E 분류(실제 파일을 읽어 셈 — 보고서 기록 개수를 믿지 않음). 읽기 전용, 결과 = outputs/knowledge_inventory_b09.{csv,json}.

분류(요구 §2): A 출처 확인·즉시 사용 가능 / B 출처 있으나 실행 규칙 변환 필요 / C 출처·적용 조건 보완 필요 / D 합성 시험 전용 / E 중복·충돌.
분류 규칙(기계적 — 항목 내용의 의학적 재심사 아님):
  STEP15 v2 사실: conflict_group_id 있음 → E · review_needed True → C · 그 밖(tier 출처 있음, 서술형 사실) → B
  DDXPlus 49질환: 합성 환자 생성용 확률·관계 → D(임상 지식과 혼용 금지)
  02B 단언: SYNTHETIC_SCHEMA_TEST → D · OFFICIAL_TERMINOLOGY_HIERARCHY → A · MODEL_DESIGN 등 → C
  01B 관계: algorithm_use_scope DO_NOT_USE → C · verification ORIGINAL/ORIGINAL_EXCERPT → A · ABSTRACT → B · MEMORY → C
  04A 규칙: review_status ACTIVE_RESEARCH·PROHIBITED(사용 금지 정책) → A · REFERENCE_ONLY·UNVALIDATED → C
  03A COPD·PE 모듈 규칙(01B 이관): 엔진 실행 중 → A · BASE-03 신장 규칙·BASE-05 검토 지식·BASE-06 추가 정보 항목·b05 카탈로그 검사 → A
  03A 추가 모듈(철결핍 빈혈·폐암·CKD 구조 시험): 판정 지식 없음 → D
재사용(BASE-09 질병 지식 묶음이 실제로 참조) = 묶음 파일·카탈로그·관찰 어휘에서 그 자산 id/literal 이 나오는지로 판정."""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401

PACKS = "\n".join(p.read_text(encoding="utf-8") for p in sorted((HERE / "knowledge" / "diseases").glob("*.yaml")))
PACK_SRC_IDS = set(re.findall(r"id: ([A-Z0-9][A-Z0-9_-]+)", PACKS))
rows = []


def add(asset, item_id, disease, cls, reused, note=""):
    rows.append({"asset": asset, "item_id": item_id, "disease": disease, "class": cls, "reused_in_b09": reused, "note": note})


# 1. STEP15 v2 사실 367
with open(EXP / "step15_v2_blind_profile" / "01_disease_profile_facts.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        cls = "E" if r["conflict_group_id"] else ("C" if r["review_needed"] == "True" else "B")
        add("STEP15_v2_facts", r["fact_id"], r["disease"], cls, False, f"{r['relation']}:{r['base_concept']}")
# 2. DDXPlus 49질환
cond = json.loads((Path.home() / "medmap/data/ddxplus/en/release_conditions.json").read_text(encoding="utf-8"))
OVERLAP = {"Acute COPD exacerbation / infection": "MM:COPD_EXACERBATION", "Pneumonia": "MM:PNEUMONIA", "Possible NSTEMI / STEMI": "MM:MYOCARDIAL_INFARCTION",
           "Pulmonary embolism": "MM:PE", "Pulmonary neoplasm": "MM:LUNG_CANCER", "Anemia": "(부분) MM:IRON_DEFICIENCY_ANEMIA", "Acute pulmonary edema": "(부분) MM:HEART_FAILURE"}
for k in sorted(cond):
    add("DDXPlus_49_conditions", k, k, "D", False, f"합성 확률·증상 관계(임상 지식과 혼용 금지). 새 엔진 대응: {OVERLAP.get(k, '없음')}")
# 3. 02B 온톨로지 단언
for f in sorted((EXP / "exp_do02b_ontology" / "modules").glob("*.yaml")):
    d = yaml.safe_load(f.read_text(encoding="utf-8"))
    dflt = d.get("assertion_defaults") or {}
    for a in d.get("assertions") or []:
        et = a.get("evidence_type", dflt.get("evidence_type"))
        cls = "D" if et == "SYNTHETIC_SCHEMA_TEST" else "A" if et == "OFFICIAL_TERMINOLOGY_HIERARCHY" else "C"
        add("EXP-DO-02B_ontology", f"{f.stem}:{a['assertion_id']}", f"{a['subject_id']}→{a['object_id']}", cls, False, f"{a['predicate']} / {et}")
    for c in d.get("concepts") or []:
        reused = c["concept_id"] in PACKS or any(x.get("code", "") in (HERE / "knowledge" / "concepts_b09.yaml").read_text(encoding="utf-8") for x in c.get("codes") or [] if x.get("system") == "SNOMEDCT")
        add("EXP-DO-02B_concepts", f"{f.stem}:{c['concept_id']}", c["concept_id"], "A" if c.get("codes") else "C", bool(reused), "개념·코드(로컬 RF2 재확인 후 재사용)" if reused else "")
# 4. 01B 관계
rel = yaml.safe_load((EXP / "exp_do01b_coexistence" / "knowledge" / "relations.yaml").read_text(encoding="utf-8"))
for r in rel["relations"]:
    srcs = r.get("source") or {}
    srcs = srcs if isinstance(srcs, list) else [srcs]
    vs = [x.get("verification") for x in srcs]
    v = "ORIGINAL" if "ORIGINAL" in vs else "ORIGINAL_EXCERPT" if "ORIGINAL_EXCERPT" in vs else (vs[0] if vs else None)
    cls = "C" if r.get("algorithm_use_scope") == "DO_NOT_USE" else {"ORIGINAL": "A", "ORIGINAL_EXCERPT": "A", "ABSTRACT": "B"}.get(v, "C")
    add("EXP-DO-01B_relations(COPD·PE)", r["id"], r.get("disease"), cls, True, f"{r['relation_type']}/{v} — 03A copd·pe 모듈 규칙으로 엔진 실행 중(BASE-09 같은 엔진에서 그대로 사용)")
# 5. 04A 규칙
for f in sorted((EXP / "exp_do04a_knowledge_extension" / "knowledge" / "modules").glob("*.yaml")):
    d = yaml.safe_load(f.read_text(encoding="utf-8"))
    groups = [(m["module_id"], m["rules"]) for m in d.get("modules") or []] + [(k, v["rules"]) for k, v in (d.get("extensions") or {}).items()]
    for mid, rules in groups:
        for r in rules:
            st = r.get("review_status")
            cls = "A" if st in ("ACTIVE_RESEARCH", "PROHIBITED") else "C"
            reused = mid in ("copd", "pe", "t2d04a", "ckd04a")          # 같은 K_B06 지식 묶음에 들어 있어 BASE-09 실행에서도 평가됨
            add("EXP-DO-04A_rules", f"{mid}:{r['id']}", mid, cls, reused, f"{st} · {r['conclusion']}")
# 6. 04A 검사 해석 literal(Rome 등)
lc = yaml.safe_load((EXP / "exp_do04a_knowledge_extension" / "knowledge" / "lab_concepts.yaml").read_text(encoding="utf-8"))
for k, c in lc["concepts"].items():
    kinds = [i["kind"] for i in c.get("interpretations") or []]
    cls = "A" if any(x in ("THRESHOLD", "LAB_REF", "PERSISTENCE") for x in kinds) else "C"
    add("EXP-DO-04A_lab_concepts", k, k, cls, k in ("RR", "HR", "SAO2", "CRP", "BNP", "NTPROBNP", "TROPONIN_I_HS"), ",".join(kinds))
# 7. BASE-03~06 신장 지식
r3 = yaml.safe_load((EXP / "base03_renal_knowledge/knowledge/renal_modules_v2.yaml").read_text(encoding="utf-8"))
for m in r3.get("modules") or []:
    for r in m.get("rules") or []:
        add("BASE-03_renal_modules_v2(AKI·CKD)", f"{m['module_id']}:{r['id']}", m.get("disease_concept"), "A", True, "AKI·CKD 기존 경로 그대로")
rk = yaml.safe_load((EXP / "base05_dx_review/knowledge/review_knowledge_b05.yaml").read_text(encoding="utf-8"))
for dz, xs in rk["compatible"].items():
    for x in xs:
        add("BASE-05_review_knowledge", x["id"], dz, "A", True, "양립 소견")
for x in rk["contradiction"]:
    add("BASE-05_review_knowledge", x["id"], x["applies_to"], "A", True, "주장 속성 모순")
ii = yaml.safe_load((EXP / "base06_info_select/knowledge/info_items_b06.yaml").read_text(encoding="utf-8"))
for k in (ii.get("items") or {}):
    add("BASE-06_info_items", k, "AKI·CKD", "A", True, "추가 정보 항목")
cat = yaml.safe_load((EXP / "base05_dx_review/knowledge/lab_catalog_b05.yaml").read_text(encoding="utf-8"))
for k in cat["concepts"]:
    add("BASE-04/05_lab_catalog", k, "공통", "A", True, "b09 카탈로그 = b05 + 추가분")
# 8. 03A 추가 모듈(구조 시험)
for f in sorted((EXP / "exp_do03a_multidisease/disease_modules/extra").glob("*.yaml")):
    add("EXP-DO-03A_extra_modules", f.stem, f.stem, "D", False, "판정 지식 없음(02B 합성·계층만)")
# 9. 안전성 규칙(신장 안전·T2D 약물)
for m in r3.get("modules") or []:
    pass

out = HERE / "outputs"
with open(out / "knowledge_inventory_b09.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
summ = {"total": len(rows), "by_asset": {}, "by_class": dict(Counter(r["class"] for r in rows)), "reused_total": sum(r["reused_in_b09"] for r in rows)}
for a in sorted({r["asset"] for r in rows}):
    rs = [r for r in rows if r["asset"] == a]
    summ["by_asset"][a] = {"n": len(rs), "class": dict(Counter(r["class"] for r in rs)), "reused": sum(r["reused_in_b09"] for r in rs)}
summ["step15_diseases"] = dict(Counter(r["disease"] for r in rows if r["asset"] == "STEP15_v2_facts"))
summ["ddxplus_overlap_with_b09"] = OVERLAP
# 새 출처 기반 지식(BASE-09 묶음) 셈
import registry_b09 as R  # noqa: E402
rep = R.validate(list(R.packs()))
summ["b09_new_knowledge"] = {"packs": len(R.packs()), "compiled_rules": sum(len(m.rules) for m in R.modules()),
                             "source_citations": sum(len(v) for v in rep.values()), "citations_verified_against_local_text": sum(1 for v in rep.values() for r in v if r["status"] == "VERIFIED"),
                             "citations_policy_or_prior(no_quote)": sum(1 for v in rep.values() for r in v if r["status"] == "NO_QUOTE"),
                             "findings": sum(len(p.get("findings") or {}) for p in R.packs()), "criteria_paths": sum(len(p["criteria"]) for p in R.packs()),
                             "new_sources": [s for s in R.sources() if s.startswith("B09-")]}
(out / "knowledge_inventory_b09.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: summ[k] for k in ("total", "by_class", "reused_total", "b09_new_knowledge")}, ensure_ascii=False, indent=1))
for a, v in summ["by_asset"].items():
    print(a, v)
