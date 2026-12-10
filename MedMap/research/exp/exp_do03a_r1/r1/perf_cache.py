"""§22 성능 개선 — 정확성 불변(판정·출처·활성 규칙·충돌·경고가 바이트 수준으로 같아야 함) 개선만, 원본 코드 무수정 독립 모듈.

병목(perf/profile_r1.py 실측, docs/PERF_AUDIT.md)
  (1) 03A integrate_m3 → residual_01b → knowledge_loader.load_relations(): 호출마다 relations.yaml 을 YAML 재파싱.
      03A run_m0 도 같은 함수를 호출 → 환자·시점마다 2회 재파싱.
  (2) 02B build_patient_kg → store.version_hash(): 환자 KG 마다 저장소 전체(개념·단언·출처) 정규화 JSON SHA-256 재계산.
개선
  A cached_relations(): load_relations 를 '파일 경로 + 파일 내용 SHA-256' 키 메모로 감싼다(파일 내용이 바뀌면 다시 읽음 → 결과 동일).
     반환 객체는 공유되므로 호출자가 KB 를 바꾸면 안 된다 — 테스트가 전후 kb_structure 동일을 확인(현재 M3·PCT 는 읽기만).
  B HashCachedStore: OntologyStore 하위 클래스. version_hash() 를 한 번 계산해 저장하고, 저장소 변경 API(add_concept·add_source·
     add_assertion·remove_assertion)가 호출되면 무효화. 사전(dict) 직접 수정은 API 밖이므로 verify() 로 전체 재계산 대조(실행 끝 1회).
의미가 바뀌는 최적화(규칙 생략·근사·순서 변경)는 하지 않는다.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from pathlib import Path

from . import _paths  # noqa: F401
from ontology.store import OntologyStore  # noqa: E402


class HashCachedStore(OntologyStore):
    def __init__(self, name: str = "medmap-do02b"):
        super().__init__(name)
        self._vh = None
        self.n_hash_computed = 0
        self.n_hash_served = 0

    @classmethod
    def from_store(cls, store: OntologyStore) -> "HashCachedStore":
        s = cls(store.name)
        for c in store.concepts.values():
            s.add_concept(c)
        for src in store.sources.values():
            s.add_source(src)
        for k, v in store.source_citation_variants.items():
            s.source_citation_variants[k] |= v
        for a in store.assertions.values():
            s.add_assertion(a)
        s.modules = list(store.modules)
        s.built_from = dict(store.built_from)
        s._vh = None
        return s

    def _inv(self):
        self._vh = None

    def add_concept(self, c):
        self._inv()
        return super().add_concept(c)

    def add_source(self, s):
        self._inv()
        return super().add_source(s)

    def add_assertion(self, a):
        self._inv()
        return super().add_assertion(a)

    def remove_assertion(self, assertion_id):
        self._inv()
        return super().remove_assertion(assertion_id)

    def version_hash(self) -> str:
        if self._vh is None:
            self._vh = super().version_hash()
            self.n_hash_computed += 1
        else:
            self.n_hash_served += 1
        return self._vh

    def verify(self) -> bool:
        """캐시 값 = 전체 재계산 값(API 밖 직접 수정 검출)."""
        return self._vh is None or self._vh == OntologyStore.version_hash(self)


@contextmanager
def cached_relations():
    """knowledge_loader.load_relations 를 내용 SHA 메모로 잠시 교체(종료 시 원복). 통계를 yield."""
    import knowledge_loader as KL
    orig = KL.load_relations
    memo, stat = {}, {"parsed": 0, "served": 0}

    def load(path: Path = KL.RELATIONS_PATH):
        key = (str(Path(path).resolve()), hashlib.sha256(Path(path).read_bytes()).hexdigest())
        if key not in memo:
            memo[key] = orig(path)
            stat["parsed"] += 1
        else:
            stat["served"] += 1
        return memo[key]
    KL.load_relations = load
    try:
        yield stat
    finally:
        KL.load_relations = orig
