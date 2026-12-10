"""BASE-12D 증상 기반 의심 경로 계층(새 계층 — 이전 단계 파일·지식 무수정).

- 지식: knowledge/suspicion_b12d.yaml(추가 규칙) + knowledge/evidence_map_b12d.yaml(DDXPlus 증거 → 관찰 어휘) + knowledge/sources_b12d.yaml(출처).
- 판정 코드: BASE-11 수정판 suspicion_b11.evaluate 를 그대로 쓴다. 실행 중에만(active 문맥) ① suspicion_b11.knowledge 를 'BASE-11 지식 + 추가 규칙' 합본으로,
  ② review_b09.lit_status 를 'B12D:* 새 어휘는 입력 관찰에서 읽기'로 감싼다(그 밖 literal 은 원래 함수 그대로). 문맥을 벗어나면 원래 함수로 복원.
- 질병 이름·개념 코드는 이 파일에 쓰지 않는다(지식 파일만 — 시험 TestNoHardcode).
- 새 어휘(B12D:*)는 양성 관찰만 PRESENT, 그 밖 UNKNOWN(음성으로 만들지 않음). 확률·가중치 없음."""
from __future__ import annotations

import copy
import hashlib
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import yaml

import b12dpaths
import registry_b09 as R
import suspicion_b11 as Q11

KNOW = b12dpaths.KNOW
PREFIX = "B12D:"
_Q11_KNOWLEDGE = Q11.knowledge          # 원래 함수(합본이 자기 자신을 부르지 않도록 import 시점에 보관)


class B12DKnowledgeError(ValueError):
    pass


def _load(name):
    return yaml.safe_load((KNOW / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sources() -> dict:
    return {s["id"]: s for s in _load("sources_b12d.yaml")["sources"]}


@lru_cache(maxsize=None)
def _text(sid):
    p = sources()[sid].get("local_text")
    if not p:
        return None
    return R._norm(Path(b12dpaths.HERE, p).resolve().read_text(encoding="utf-8", errors="ignore"))


def verify_quote(src) -> str:
    sid, q = src.get("id"), R._norm(src.get("quote", ""))
    if sid not in sources():
        return "UNKNOWN_SOURCE"
    if not q:
        return "NO_QUOTE"
    t = _text(sid)
    if t is None:
        return "NO_LOCAL_TEXT"
    return "VERIFIED" if q in t else "NOT_FOUND"


@lru_cache(maxsize=1)
def evidence_map() -> dict:
    return _load("evidence_map_b12d.yaml")


@lru_cache(maxsize=1)
def additions() -> dict:
    k = _load("suspicion_b12d.yaml")
    validate(k)
    return k


def _lits(rule):
    return [x for g in rule["all_of"] for x in (g if isinstance(g, list) else [g])]


def validate(k) -> dict:
    """추가 규칙 등록 검사: 대상 질환이 BASE-11 지식에 있어야(새 질환 개념을 몰래 만들지 않음), 새 어휘는 대응표 어휘에 있어야,
    의사 가설 literal 금지, evidence_grade·strength 필수, 모든 출처 인용 원문 대조(VERIFIED 만 허용 — 인용 없는 규칙 금지)."""
    base = _Q11_KNOWLEDGE()["diseases"]
    vocab = set(evidence_map()["vocabulary"])
    err, rep = [], {}
    for dz, d in k["add"].items():
        if dz not in base:
            err.append(f"{dz}: BASE-11 지식에 없는 질환(새 개념 추가 금지)")
        for sec in ("supporting", "against"):
            for rl in d.get(sec) or []:
                for lit in _lits(rl):
                    l0 = lit.lstrip("-")
                    if l0.startswith(("hyp:", "WD:", "state:")) or "HYPOTHESIS" in l0:
                        err.append(f"{dz}.{rl['id']}: 가설 literal 금지 {lit}")
                    if l0.startswith(PREFIX) and l0 not in vocab:
                        err.append(f"{dz}.{rl['id']}: 대응표에 없는 새 어휘 {lit}")
                if rl.get("evidence_grade") not in ("SOURCED", "OPERATIONAL"):
                    err.append(f"{dz}.{rl['id']}: evidence_grade")
                if sec == "against" and rl.get("strength") not in ("STRONG", "WEAK"):
                    err.append(f"{dz}.{rl['id']}: strength")
                q = rep[f"{dz}.{sec}.{rl['id']}"] = verify_quote(rl["source"])
                if q != "VERIFIED":
                    err.append(f"{dz}.{rl['id']}: 출처 인용 {q}")
        for i, a in enumerate(d.get("actions") or []):
            q = rep[f"{dz}.actions[{i}]"] = verify_quote(a["source"])
            if q != "VERIFIED":
                err.append(f"{dz}.actions[{i}]: 출처 인용 {q}")
            if a["kind"] not in Q11.Q10.KINDS or not set(a.get("when") or []) <= set(Q11.STATES):
                err.append(f"{dz}.actions[{i}]: 종류·when")
    if err:
        raise B12DKnowledgeError("; ".join(err))
    return rep


@lru_cache(maxsize=1)
def merged() -> dict:
    """BASE-11 지식(사본) + 추가 규칙. 원본 객체는 바꾸지 않는다."""
    k = copy.deepcopy(_Q11_KNOWLEDGE())
    for dz, d in additions()["add"].items():
        for sec in ("supporting", "against", "actions"):
            k["diseases"][dz].setdefault(sec, [])
            k["diseases"][dz][sec] = list(k["diseases"][dz][sec] or []) + copy.deepcopy(d.get(sec) or [])
    return k


def map_tokens(tokens, *, keys=None) -> dict:
    """DDXPlus 증거 토큰(양성) → {'mm': MedMap 기존 관찰 코드 집합, 'b12d': 새 어휘 집합, 'used': 대응된 증거 id 집합}.
    keys 가 주어지면 그 증거 id 만 읽는다(공통 입력 조건)."""
    m = evidence_map()
    mm, nb, used = set(), set(), set()
    for t in tokens:
        e, _, v = t.partition("_@_")
        if keys is not None and e not in keys:
            continue
        codes = []
        if e in m["binary"]:
            codes = m["binary"][e]["codes"]
        elif e in m["multi"] and v:
            codes = [c for c, vals in m["multi"][e].items() if v in vals]
        for c in codes:
            (nb if c.startswith(PREFIX) else mm).add(c)
            used.add(e)
    return {"mm": mm, "b12d": nb, "used": used}


@contextmanager
def active():
    """실행 중에만 합본 지식·새 어휘 literal 조회를 켠다. r['_b12d_atoms'] = 그 환자의 새 어휘 집합(service_b12d 가 넣음)."""
    import review_b09 as RV
    orig_k, orig_ls = Q11.knowledge, RV.lit_status
    merged()                                   # 문맥 진입 전에 합본 계산(검증 포함)

    def ls(r, lit, _depth=0):
        if isinstance(lit, str) and lit.startswith(PREFIX):
            return "PRESENT" if lit in (r.get("_b12d_atoms") or ()) else "UNKNOWN"
        return orig_ls(r, lit, _depth)
    Q11.knowledge = merged
    RV.lit_status = ls
    try:
        yield
    finally:
        Q11.knowledge = orig_k
        RV.lit_status = orig_ls


def fingerprint() -> dict:
    return {n: hashlib.sha256((KNOW / n).read_bytes()).hexdigest() for n in ("suspicion_b12d.yaml", "evidence_map_b12d.yaml", "sources_b12d.yaml")}
