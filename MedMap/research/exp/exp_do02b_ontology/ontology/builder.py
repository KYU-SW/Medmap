"""저장소 조립: 핵심 모듈 + 01B 마이그레이션 + 추가 질병 모듈(데이터만). 엔진 코드는 모듈 목록만 안다."""
from __future__ import annotations

from pathlib import Path

from .migrate_relations import MigrationReport, build_core_store
from .store import MODULE_DIR, OntologyStore, load_module

EXTRA_MODULES = ("lung_cancer.yaml", "ckd_iron_deficiency.yaml", "other_combinations.yaml")


def build_store(extra_modules=EXTRA_MODULES, module_dir: Path = MODULE_DIR) -> tuple[OntologyStore, MigrationReport]:
    store, rep = build_core_store()
    for m in extra_modules:
        load_module(store, Path(module_dir) / m)
    return store, rep
