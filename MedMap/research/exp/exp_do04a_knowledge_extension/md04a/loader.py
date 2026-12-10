"""04A 지식 로더: 확장 YAML → md04 Module(엔진 코드 무수정 재사용). 질병별 예외문 없음 — 데이터만 해석한다.

검토 상태 → md04 지식 상태(기존 permitted_use 호환 어댑터, 공통 스키마는 바꾸지 않음):
  ACTIVE_RESEARCH → ACTIVE          (출처·적용 조건 확인, 연구용 실행 허용 — 전문가 검증 아님)
  CONFLICT_REVIEW → ACTIVE + 표시   (실행하되 반대 결론과 우선순위 없이 공존 → 논증에서 UNDECIDED/검토 요청으로 드러남)
  REFERENCE_ONLY  → REFERENCE_ONLY
  UNVALIDATED     → REFERENCE_ONLY  (실행 안 함, 별도 표시)
  PROHIBITED      → PROHIBITED
  DEPRECATED      → DEPRECATED
검증(실행 전): ACTIVE_RESEARCH·CONFLICT_REVIEW 는 sources.yaml 에 있는 출처 id + location 필수(없으면 KnowledgeError).
  sources.yaml 에 없는 출처 id·검토 상태 누락·사전에 없는 relation_type 도 거부. 같은 module_id 의 중복 규칙 id 거부.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP = ROOT.parent
D04 = EXP / "exp_do04_patient_kg_reasoning"
for _p in (str(D04), str(D04 / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from md04 import _paths  # noqa: E402,F401
from md04.model import Constraint, Module, Rule, module_from_dict  # noqa: E402

KNOW = ROOT / "knowledge"
STATUS_MAP = {"ACTIVE_RESEARCH": "ACTIVE", "CONFLICT_REVIEW": "ACTIVE", "REFERENCE_ONLY": "REFERENCE_ONLY", "UNVALIDATED": "REFERENCE_ONLY",
              "PROHIBITED": "PROHIBITED", "DEPRECATED": "DEPRECATED"}
RELATION_TYPES = {None, "TYPE_A", "TYPE_B", "TYPE_C", "TYPE_D", "TYPE_E", "TYPE_F"}
EXECUTABLE = ("ACTIVE_RESEARCH", "CONFLICT_REVIEW")


class KnowledgeError(ValueError):
    pass


def sources() -> dict:
    return {s["id"]: s for s in yaml.safe_load((KNOW / "sources.yaml").read_text(encoding="utf-8"))["sources"]}


def _validate_rule(r: dict, mid: str, src: dict) -> None:
    rs = r.get("review_status")
    if rs not in STATUS_MAP:
        raise KnowledgeError(f"{mid}/{r.get('id')}: review_status 누락·미정의 {rs}")
    s = r.get("source") or {}
    if rs in EXECUTABLE:
        if not s.get("id") or not s.get("location"):
            raise KnowledgeError(f"{mid}/{r['id']}: 실행 가능 지식에 출처 id·위치 필수")
        if s["id"] not in src:
            raise KnowledgeError(f"{mid}/{r['id']}: sources.yaml 에 없는 출처 {s['id']}")
    rt = (r.get("k") or {}).get("relation_type")
    if rt not in RELATION_TYPES:
        raise KnowledgeError(f"{mid}/{r['id']}: relation_type {rt}")


def _to_rule(r: dict, mid: str) -> Rule:
    d = module_from_dict({"module_id": mid, "rules": [dict(r, status=STATUS_MAP[r["review_status"]])]}).rules[0]
    return d


def review_index() -> dict:
    """(module_id, rule_id) → (review_status, k 메타, source) — 보고·지표용."""
    out = {}
    ext = yaml.safe_load((KNOW / "modules" / "copd_pe_ext.yaml").read_text(encoding="utf-8"))["extensions"]
    for mid, e in ext.items():
        for r in e["rules"]:
            out[(mid, r["id"])] = (r["review_status"], r.get("k") or {}, r.get("source") or {})
    for m in yaml.safe_load((KNOW / "modules" / "ckd_t2d_04a.yaml").read_text(encoding="utf-8"))["modules"]:
        for r in m["rules"]:
            out[(m["module_id"], r["id"])] = (r["review_status"], r.get("k") or {}, r.get("source") or {})
    return out


def extend_03a(base_modules: list, path: Path = KNOW / "modules" / "copd_pe_ext.yaml") -> list:
    """03A copd·pe 모듈(어댑터 변환본)에 확장 규칙을 합친다. 원 규칙은 그대로, id 충돌 시 거부."""
    src = sources()
    ext = yaml.safe_load(path.read_text(encoding="utf-8"))["extensions"]
    out = []
    for m in base_modules:
        e = ext.get(m.module_id)
        if not e:
            out.append(m)
            continue
        ids = {r.rule_id for r in m.rules}
        add = []
        for r in e["rules"]:
            _validate_rule(r, m.module_id, src)
            if r["id"] in ids:
                raise KnowledgeError(f"{m.module_id}/{r['id']}: 기존 규칙 id 와 충돌")
            ids.add(r["id"])
            add.append(_to_rule(r, m.module_id))
        out.append(replace(m, version=m.version + e.get("version_suffix", "+ext"), rules=list(m.rules) + add,
                           meta=dict(m.meta, extension=str(path.name))))
    return out


def load_new_modules(path: Path = KNOW / "modules" / "ckd_t2d_04a.yaml", with_action_constraints: bool = True) -> list:
    src = sources()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    mods = []
    for md in data["modules"]:
        seen = set()
        for r in md["rules"]:
            _validate_rule(r, md["module_id"], src)
            if r["id"] in seen:
                raise KnowledgeError(f"{md['module_id']}/{r['id']}: 중복 규칙 id")
            seen.add(r["id"])
        m = module_from_dict({**md, "rules": [dict(r, status=STATUS_MAP[r["review_status"]]) for r in md["rules"]]})
        if with_action_constraints:
            m.constraints = list(m.constraints) + action_constraints(m)
        mods.append(m)
    return mods


def action_constraints(m: Module) -> list:
    """행동 온톨로지 → 모듈 제약(행동 정의상 선행조건·같은 시점 양립 불가). 출처 = POLICY(의학 지식 아님)."""
    onto = yaml.safe_load((KNOW / "action_ontology.yaml").read_text(encoding="utf-8"))
    types = onto["types"]
    acts = {r.conclusion.lstrip("-") for r in m.rules if r.conclusion.lstrip("-").startswith("do:")}
    src = (("id", "POLICY"), ("location", "knowledge/action_ontology.yaml"))
    out, seen = [], set()
    for a in sorted(acts):
        _do, typ, target = a.split(":", 2)
        pre = (types.get(typ) or {}).get("precondition")
        if pre:
            cond = pre.replace("{target}", target)
            key = ("REQ", a)
            if key not in seen:
                seen.add(key)
                out.append(Constraint(f"ONT-REQ-{typ}-{target}", m.module_id, "REQUIRES", (a,), (cond,), src))
    targets = {a.split(":", 2)[2] for a in acts}
    for t in sorted(targets):
        for x, y in onto["mutex_when_on"]:
            ax, ay = f"do:{x}:{t}", f"do:{y}:{t}"
            if ax in acts and ay in acts:
                out.append(Constraint(f"ONT-MUTEX-{x}-{y}-{t}", m.module_id, "MUTEX", (ax, ay), (), src))
    return out


def k0_k1(base03a: list) -> dict:
    """지식 버전 묶음. K0 = 03A copd·pe + 04 part_d 0.1.0, K1 = 03A+04A 확장 copd·pe + ckd04a + t2d04a."""
    from md04.model import load_module_yaml
    d01 = load_module_yaml(D04 / "part_d" / "knowledge" / "t2d_ckd_pharmacotherapy.yaml")
    return {"K0": list(base03a) + [d01], "K1": extend_03a(base03a) + load_new_modules()}
