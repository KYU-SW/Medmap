"""04B-FIX 지식 내용 해시 + 지식 저장소 + 인덱스(호환 확장 — md04b engine.build_kb 재사용).

수정 전 재현: KB.token = (모듈 id, 버전 문자열, 규칙 수, 제약 수) → 같은 버전·같은 수에서 결론 변경(K02)·사용 금지(K04)를 못 봄,
  검사 해석 사양·행동 온톨로지·설정 미포함(K05), 같은 모듈 객체 제자리 수정(K11b) 후 기존 인덱스 사용.
수정:
  - 내용 해시 = 결정론적 정규화 직렬화(sha256): 모듈(id·버전·질병 개념·범위·합성 여부·meta(의존·적용 범위)·출처 목록·개념 매핑·개념 관계)
    + 규칙 전 필드(전제·조건·예외·우선순위·의존은 집합으로 정렬, 상태·종류·결론·출처·alert·origin)
    + 제약 전 필드 + 외부 사양(검사 해석 사양, 행동 온톨로지, 의미 영향 설정, 엔진 정책 버전).
    규칙·모듈 순서만 바뀐 지식은 같은 해시(순서 무관 — 04B 변환 불변 시험과 같은 전제).
  - KnowledgeStore: 적재·갱신 때만 해시 계산(환자마다 재계산 안 함). 적재 시 깊은 복사 → 바깥 객체 제자리 수정이 저장된 지식에 반영되지 않음.
  - 인덱스(KB)는 만든 시점의 내용 해시를 가짐. 평가 시 저장소 해시와 다르면 오래된 인덱스 → 다시 만든다(오래된 인덱스로 계산하지 않음).
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import asdict

from md04b import engine as EN

ENGINE_POLICY_VERSION = "04B-FIX@2026-11-25(actions=action_safety_v1,record=record_fix,labs=labs_v3)"
SET_FIELDS = ("premises", "conditions", "exceptions", "priority_over", "depends_on")


def _norm(v):
    if isinstance(v, dict):
        return {str(k): _norm(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (list, tuple, set, frozenset)):
        return [_norm(x) for x in v]
    if isinstance(v, float):
        return repr(v)
    return v if v is None or isinstance(v, (str, int, bool)) else repr(v)


def _rule_canon(r) -> dict:
    d = asdict(r)
    for f in SET_FIELDS:
        d[f] = sorted(d.get(f) or ())
    d["source"] = sorted(map(tuple, d.get("source") or ()))
    return _norm(d)


def _cons_canon(c) -> dict:
    d = asdict(c)
    if d.get("ctype") == "MUTEX":
        d["actions"] = sorted(d["actions"])
    d["condition"] = sorted(d.get("condition") or ())
    d["source"] = sorted(map(tuple, d.get("source") or ()))
    return _norm(d)


def module_canon(m) -> dict:
    return {"id": m.module_id, "version": m.version, "disease": m.disease_concept, "scope": m.scope, "synthetic": m.synthetic,
            "meta": _norm(m.meta), "sources": sorted(json.dumps(_norm(s), sort_keys=True) for s in (m.sources or [])),
            "map": sorted(map(list, (m.concept_map or {}).items())), "rel": sorted(map(list, m.concept_relations or [])),
            "rules": sorted((_rule_canon(r) for r in m.rules), key=lambda x: json.dumps(x, sort_keys=True)),
            "cons": sorted((_cons_canon(c) for c in m.constraints), key=lambda x: json.dumps(x, sort_keys=True))}


def content_hash(modules, extras: dict | None = None) -> str:
    payload = {"policy": ENGINE_POLICY_VERSION,
               "modules": sorted((module_canon(m) for m in modules), key=lambda x: (x["id"], json.dumps(x, sort_keys=True))),
               "extras": _norm(extras or {})}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


class StaleIndex(EN.Fallback):
    pass


class KnowledgeStore:
    """지식 적재·갱신 단위. 해시는 load/update 에서만 계산."""

    def __init__(self, modules, extras: dict | None = None):
        self.update(modules, extras)

    def update(self, modules, extras: dict | None = None):
        t = time.perf_counter()
        self.modules = copy.deepcopy(list(modules))
        self.extras = copy.deepcopy(extras or {})
        self.content_hash = content_hash(self.modules, self.extras)
        self.hash_seconds = time.perf_counter() - t
        return self

    def verify(self) -> bool:
        """감사용 전체 재계산(환자 처리 경로에서는 호출하지 않음)."""
        return content_hash(self.modules, self.extras) == self.content_hash


def build_kb(store: KnowledgeStore):
    kb = EN.build_kb(store.modules)
    kb.content_hash = store.content_hash
    kb.version_token = ("CONTENT", store.content_hash)        # 04B 토큰 자리에 내용 해시(증분 캐시 키에도 쓰임)
    return kb


def ensure_current(kb, store: KnowledgeStore):
    """오래된 인덱스 판정(O(1) 해시 비교). 다르면 다시 만든 kb 와 사유 반환."""
    if getattr(kb, "content_hash", None) == store.content_hash:
        return kb, ""
    return build_kb(store), "INDEX_REBUILT_CONTENT_CHANGED"
