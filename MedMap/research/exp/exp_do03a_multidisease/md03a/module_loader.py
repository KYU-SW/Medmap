"""질병 모듈 파일(데이터) 로더 + 모듈별 지식 선택. 엔진 공통 — 질병 이름·관계 id 하드코딩 없음.

모듈 = (질병 개념, 버전, 참조할 관계 id 목록, 참조할 02B 데이터 모듈, 검증된 배제 규칙, 상태 활성 조건).
지식 본문은 02B OntologyStore 의 KnowledgeAssertion(01B 46관계 마이그레이션 + 02B 모듈)이며 여기서는 '선택'만 한다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import _paths

MODULE_DIR = _paths.MODULE_DIR
REQUIRED = ("module_id", "disease_concept", "version", "relation_ids", "from_02b_modules", "exclusion_rules", "state_activation")
ACTIVATION_KINDS = ("DIAGNOSIS_RECORD", "STATE_OBSERVATION", "HYPOTHESIS")


class ModuleError(ValueError):
    pass


@dataclass(frozen=True)
class DiseaseModule:
    module_id: str
    disease_concept: str
    version: str
    relation_ids: tuple
    from_02b_modules: tuple
    exclusion_rules: tuple
    state_activation: tuple            # ((state_concept, (kinds...), basis), ...)
    description: str = ""
    path: str = ""
    file_sha256: str = ""

    def activation(self) -> dict:
        return {s: (tuple(k), b) for s, k, b in self.state_activation}


def load_module_file(path: Path) -> DiseaseModule:
    import yaml
    raw = Path(path).read_bytes()
    d = yaml.safe_load(raw.decode("utf-8"))
    for k in REQUIRED:
        if k not in d:
            raise ModuleError(f"{path}: 필드 없음 {k}")
    acts = []
    for s, v in sorted((d.get("state_activation") or {}).items()):
        kinds = tuple(v.get("by") or ())
        if not kinds or any(k not in ACTIVATION_KINDS for k in kinds) or not str(v.get("basis", "")).strip():
            raise ModuleError(f"{path}: state_activation {s} 형식(by·basis 필수)")
        acts.append((s, kinds, str(v["basis"])))
    for ex in d["exclusion_rules"] or ():
        if not isinstance(ex, dict) or not ex.get("assertion_id") or not ex.get("basis"):
            raise ModuleError(f"{path}: exclusion_rules 항목은 assertion_id·basis 필수")
    return DiseaseModule(str(d["module_id"]), str(d["disease_concept"]), str(d["version"]), tuple(str(x) for x in d["relation_ids"] or ()),
                         tuple(str(x) for x in d["from_02b_modules"] or ()), tuple(tuple(sorted(x.items())) for x in d["exclusion_rules"] or ()),
                         tuple(acts), str(d.get("description", "")), str(path), hashlib.sha256(raw).hexdigest())


def load_modules(paths=None) -> list[DiseaseModule]:
    paths = paths if paths is not None else sorted(MODULE_DIR.glob("*.yaml"))
    mods = [load_module_file(p) for p in paths]
    ids = [m.module_id for m in mods]
    if len(set(ids)) != len(ids):
        raise ModuleError(f"중복 module_id {ids}")
    return mods


def default_modules() -> list[DiseaseModule]:
    """COPD·PE(기본 2 모듈)."""
    return load_modules([MODULE_DIR / "copd.yaml", MODULE_DIR / "pe.yaml"])


def extra_module_paths() -> list[Path]:
    return sorted((MODULE_DIR / "extra").glob("*.yaml"))


def select_assertions(store, module: DiseaseModule) -> list:
    """모듈이 참조하는 단언(원 관계 순서·sub_index 정렬). 참조 관계 id 가 저장소에 없으면 중단(조용한 누락 금지)."""
    if module.disease_concept not in store.concepts:
        raise ModuleError(f"{module.module_id}: 질병 개념 {module.disease_concept} 이 저장소에 없음")
    out, missing = [], []
    for rid in module.relation_ids:
        aids = store.by_relation.get(rid, ())
        if not aids:
            missing.append(rid)
        out.extend(store.assertions[a] for a in aids)
    if missing:
        raise ModuleError(f"{module.module_id}: 저장소에 없는 관계 id {missing}")
    if module.from_02b_modules:
        out.extend(a for a in store.assertions.values() if a.module in module.from_02b_modules)
    seen, uniq = set(), []
    for a in sorted(out, key=lambda a: (a.leg("order", 10 ** 9), a.leg("sub_index", 0), a.assertion_id)):
        if a.assertion_id not in seen:
            seen.add(a.assertion_id)
            uniq.append(a)
    return uniq


def knowledge_hash(module: DiseaseModule, assertions: list) -> str:
    """모듈 단위 지식 버전: 모듈 선언 + 선택 단언 정규화 JSON 의 SHA-256(다른 모듈·저장소 전체 해시와 무관)."""
    h = hashlib.sha256()
    h.update(json.dumps({k: v for k, v in asdict(module).items() if k not in ("path", "file_sha256")}, sort_keys=True,
                        ensure_ascii=False, default=str).encode())
    for a in sorted(assertions, key=lambda x: x.assertion_id):
        h.update(json.dumps(asdict(a), sort_keys=True, ensure_ascii=False, default=str).encode())
    return h.hexdigest()


@dataclass
class ModuleIndex:
    module: DiseaseModule
    assertions: list = field(default_factory=list)
    khash: str = ""


def index_modules(store, modules) -> list[ModuleIndex]:
    out = []
    for m in modules:
        a = select_assertions(store, m)
        out.append(ModuleIndex(m, a, knowledge_hash(m, a)))
    return out
