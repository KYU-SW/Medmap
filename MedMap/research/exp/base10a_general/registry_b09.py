"""BASE-09 질병 지식 등록기 — 질병 지식 묶음(knowledge/diseases/*.yaml)을 검증하고 기존 04B-B0 규칙 엔진의 md04 모듈로 변환한다.
새 추론 엔진 없음: 진단 경로·반박·중증도·위험인자·설명 관계는 모두 md04 규칙(STRICT/DEFEASIBLE)이 되어 기존 엔진(EF.evaluate)이 판정한다.
질환 추가 = YAML 파일 1개(+ 필요 시 관찰 코드·카탈로그 검사 추가). 공통 코드 수정 없음 — tests/test_registration_b09.py 가 실제로 확인.

등록 시 강제(거부 사유):
  - 출처 id 가 출처 목록(B09 + 04A + BASE-03)에 없음 · 인용(quote)이 로컬 원문에 없음(공백·합자 정규화 후 정확 포함)
  - 기준 literal 이 정의되지 않음(findings·관찰 코드·기존 해석 literal·state: 중 하나여야 함)
  - 위험인자를 진단 기준에 사용 · 의사 가설(hyp:)을 전제로 사용(가설 자기 지지 금지)
  - 의사 입력 이름이 다른 개념에 이미 등록됨
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path

import yaml

import b09paths

KNOW = b09paths.KNOW
DISEASE_DIR = KNOW / "diseases"
EXP = b09paths.EXP
LEVELS = ("L0", "L1", "L2", "L3", "L4")
FINDING_KINDS = ("LAB_THRESHOLD", "LAB_REF", "LAB_REF_ANY", "COUNT_DISTINCT", "ANY", "OBS_THRESHOLD", "OBS_CATEGORY", "SERIAL_CHANGE_ASSERTED")
# 기존 해석 계층이 이미 만드는 literal(새 정의 없이 참조 가능): b04 일반 참고범위 literal, 04A Rome·검사실 기준 literal
EXISTING_LITERAL_PATTERNS = (r"^[a-z0-9_]+_(above|below)_lab_ref$", r"^rome_[a-z0-9_]+$", r"^LAB:[A-Z_]+$")


class RegistryError(ValueError):
    pass


def _norm(s: str) -> str:
    s = (s or "").replace("ﬁ", "fi").replace("ﬂ", "fl").replace(" ", " ").replace("µ", "μ")
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=1)
def sources() -> dict:
    out = {}
    for f, key in ((KNOW / "sources_b09.yaml", "sources"), (EXP / "exp_do04a_knowledge_extension/knowledge/sources.yaml", "sources"),
                   (EXP / "base03_renal_knowledge/knowledge/sources_b03.yaml", "sources")):
        for x in yaml.safe_load(f.read_text(encoding="utf-8"))[key]:
            if x["id"] in out:
                raise RegistryError(f"출처 id 중복 {x['id']}")
            out[x["id"]] = x
    return out


# 공개 저장소판(88회차): 지침 원문(저작권)은 저장소에 없다. 원문을 가진 PC 에서 만든 '인용 검증 장부'(인용문 SHA-256 만, 원문 글자 없음)로
# 같은 판정을 한다. 원문 사본(sources_local/)이 있으면 원문 대조가 우선이다.
QUOTE_LEDGER = EXP / "base10b_general" / "knowledge" / "quote_ledger.json"


@lru_cache(maxsize=1)
def _ledger() -> dict:
    import json
    return json.loads(QUOTE_LEDGER.read_text(encoding="utf-8")) if QUOTE_LEDGER.is_file() else {}


@lru_cache(maxsize=None)
def _source_text(sid: str) -> str | None:
    s = sources().get(sid) or {}
    lt = s.get("local_text")
    if not lt or not (b09paths.SRC_LOCAL / lt).is_file():          # 재현 패키지: 저작권 원문 사본 미포함 → 대조 불가(NO_LOCAL_TEXT, 실패 아님 — docs/SOURCES_FETCH 로 받으면 대조)
        return None
    return _norm((b09paths.SRC_LOCAL / lt).read_text(encoding="utf-8"))


def verify_source_files() -> list:
    """로컬 원본 해시 대조(기록과 다르면 실패)."""
    out = []
    for sid, s in sources().items():
        if s.get("local_original") and s.get("sha256_original"):
            p = b09paths.SRC_LOCAL / s["local_original"]
            h = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            if h is None:                                          # 공개 저장소판: 원문 없음 → 장부에 기록된 원본 해시로 대조
                h = (_ledger().get("original_files", {}).get(sid) or {}).get("sha256")
            out.append({"source": sid, "file": s["local_original"], "ok": h == s["sha256_original"], "sha256": h})
    return out


def verify_quote(src: dict) -> str:
    """'VERIFIED' / 'NO_QUOTE'(정책·04A 기존 확인 출처) / 'NO_LOCAL_TEXT' / 'NOT_FOUND'."""
    sid, q = src.get("id"), _norm(src.get("quote", ""))
    if sid not in sources():
        return "UNKNOWN_SOURCE"
    if not q:
        return "NO_QUOTE"
    t = _source_text(sid)
    if t is None:
        led = _ledger().get("quotes_verified", {})            # 공개 저장소판: 원문 대신 인용 검증 장부(tools/build_quote_ledger.py)
        if sid in led:
            return "VERIFIED" if hashlib.sha256(q.encode("utf-8")).hexdigest() in set(led[sid]) else "NOT_FOUND"
        return "NO_LOCAL_TEXT"
    return "VERIFIED" if q in t else "NOT_FOUND"


def _all_sources(pack):
    yield "definition", pack["definition"]["source"]
    for k, v in (pack.get("findings") or {}).items():
        yield f"findings.{k}", v.get("source") or {}
    if pack.get("window_source"):
        yield "window_source", pack["window_source"]
    for sec in ("criteria", "refuting", "weakening", "compatible", "risk_factors", "severity", "differential", "coexistence", "info_items", "safety", "applicability_exclusions"):
        for x in pack.get(sec) or []:
            yield f"{sec}.{x.get('id') or x.get('literal') or x.get('candidate') or x.get('with')}", x.get("source") or {}


def load_pack(path: Path) -> dict:
    p = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    p["_file"] = Path(path).name
    p["_sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return p


def _literals_defined(p, all_packs) -> set:
    lits = set(p.get("findings") or {}) | set(p.get("observations") or {})
    for q in all_packs:
        lits |= set(q.get("findings") or {}) | set(q.get("observations") or {}) | {f"state:{q['disease']}_CRITERIA_MET"}
    return lits


def _is_known_literal(lit, defined) -> bool:
    lit = lit.lstrip("-")
    return lit in defined or any(re.match(rx, lit) for rx in EXISTING_LITERAL_PATTERNS)


def validate(packs: list) -> dict:
    """구조·출처·인용·literal 검증. 실패 시 RegistryError. 반환 = 인용 대조 보고."""
    report, names = {}, {}
    seen_dz, seen_mod = set(), set()
    for p in packs:
        dz = p.get("disease")
        for k in ("disease", "module_id", "label_ko", "labels", "priority", "target_level", "definition", "criteria"):
            if not p.get(k):
                raise RegistryError(f"{p['_file']}: 필수 항목 없음 {k}")
        if dz in seen_dz or p["module_id"] in seen_mod:
            raise RegistryError(f"{p['_file']}: 질병·모듈 중복")
        seen_dz.add(dz)
        seen_mod.add(p["module_id"])
        if not (p.get("differential") or p.get("differential_gap")):              # BASE-10A D7: 감별 관계 또는 근거 있는 지식 부족 표시 필수
            raise RegistryError(f"{p['_file']}: 감별 관계·지식 부족 표시 둘 다 없음")
        if not (p.get("safety") or p.get("safety_scope")):
            raise RegistryError(f"{p['_file']}: 안전성 규칙·적용 범위 표시 둘 다 없음")
        if p["target_level"] not in LEVELS:
            raise RegistryError(f"{p['_file']}: target_level {p['target_level']}")
        defined = _literals_defined(p, packs)
        for k, f in (p.get("findings") or {}).items():
            if f.get("kind") not in FINDING_KINDS:
                raise RegistryError(f"{p['_file']}: finding {k} kind {f.get('kind')}")
            if f.get("kind") == "OBS_THRESHOLD" and not f.get("valid"):              # BASE-10A D1·D2: 관찰 수치는 유효 범위 필수
                raise RegistryError(f"{p['_file']}: finding {k} 유효 범위(valid) 없음")
            for sub in (f.get("of") or []):
                if not _is_known_literal(sub, defined):
                    raise RegistryError(f"{p['_file']}: finding {k} 의 하위 literal 미정의 {sub}")
        risk = {x["literal"] for x in p.get("risk_factors") or []}
        for sec in ("criteria", "refuting", "weakening", "severity", "safety"):
            for c in p.get(sec) or []:
                for lit in c.get("all_of") or []:
                    if lit.lstrip("-").startswith("hyp:"):
                        raise RegistryError(f"{p['_file']}: {sec}.{c['id']} 의사 가설 전제 금지")
                    if not _is_known_literal(lit, defined):
                        raise RegistryError(f"{p['_file']}: {sec}.{c['id']} literal 미정의 {lit}")
                    if sec == "criteria" and lit in risk:
                        raise RegistryError(f"{p['_file']}: 위험인자 {lit} 를 진단 기준에 사용 금지")
        for lab in p["labels"]:
            key = str(lab).strip().lower()
            if names.get(key, dz) != dz:
                raise RegistryError(f"{p['_file']}: 이름 '{lab}' 이 {names[key]} 에 이미 등록")
            names[key] = dz
        rows = []
        for where, src in _all_sources(p):
            st = verify_quote(src)
            if st in ("UNKNOWN_SOURCE", "NOT_FOUND"):
                raise RegistryError(f"{p['_file']}: {where} 출처 {src.get('id')} 인용 {st}: {str(src.get('quote'))[:80]}")
            rows.append({"where": where, "source": src.get("id"), "status": st})
        report[dz] = rows
    return report


def _src(s):
    return {"id": s.get("id"), "location": s.get("location"), "quote_or_paraphrase": (s.get("quote") or "")[:200]}


def compile_module(p: dict) -> dict:
    """질병 지식 묶음 → md04 모듈 dict. 규칙 id = <섹션 접두>_<id>."""
    dz = p["disease"]
    rules = []
    for c in p["criteria"]:
        rules.append({"id": f"C_{c['id']}", "kind": "STRICT", "premises": list(c["all_of"]), "conclusion": f"state:{dz}_CRITERIA_MET", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#criteria.{c['id']}"})
    for c in p.get("refuting") or []:
        rules.append({"id": f"R_{c['id']}", "kind": "STRICT", "premises": list(c["all_of"]), "conclusion": f"state:{dz}_REFUTED", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#refuting.{c['id']}"})
    for c in p.get("weakening") or []:
        rules.append({"id": f"W_{c['id']}", "kind": "DEFEASIBLE", "premises": list(c["all_of"]), "conclusion": f"weak:{dz}", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#weakening.{c['id']}"})
    for c in p.get("severity") or []:
        tag = "subtype" if c.get("kind") == "SUBTYPE" else "sev"
        rules.append({"id": f"S_{c['id']}", "kind": "DEFEASIBLE", "premises": list(c["all_of"]), "conclusion": f"{tag}:{dz}:{c['id']}", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#severity.{c['id']}"})
    for c in p.get("safety") or []:
        rules.append({"id": f"F_{c['id']}", "kind": "DEFEASIBLE", "premises": list(c["all_of"]), "conclusion": f"do:REVIEW:{p['module_id']}_{c['id'].lower()}", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#safety.{c['id']}"})
    for i, c in enumerate(p.get("risk_factors") or []):
        rules.append({"id": f"K_{i + 1}", "kind": "DEFEASIBLE", "premises": [c["literal"]], "conclusion": f"risk:{dz}", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#risk.{c['literal']}"})
    for i, c in enumerate(p.get("compatible") or []):          # 설명 가능 관계 등록(다른 질환 가설에서 '미설명' 판정·감별 연결용 — 존재 판단에 쓰지 않음)
        rules.append({"id": f"E_{i + 1}", "kind": "DEFEASIBLE", "premises": [c["literal"]], "conclusion": f"expl:{dz}:{c['literal']}", "status": "ACTIVE",
                      "source": _src(c["source"]), "origin": f"{p['_file']}#compatible.{c['literal']}"})
    return {"module_id": p["module_id"], "version": p.get("version", "0"), "disease_concept": dz, "rules": rules,
            "meta": {"pack_file": p["_file"], "pack_sha256": p["_sha256"]}}


@lru_cache(maxsize=1)
def packs() -> tuple:
    ps = [load_pack(f) for f in sorted(DISEASE_DIR.glob("*.yaml"))]
    validate(ps)
    return tuple(ps)


def pack_by_concept() -> dict:
    return {p["disease"]: p for p in packs()}


def modules():
    from md04.model import module_from_dict
    return [module_from_dict(compile_module(p)) for p in packs()]


def names() -> dict:
    base = yaml.safe_load((KNOW / "names_b09.yaml").read_text(encoding="utf-8"))["names"]
    out = {str(k).strip().lower(): v for k, v in base.items()}
    for p in packs():
        for lab in p["labels"]:
            k = str(lab).strip().lower()
            if out.get(k, p["disease"]) != p["disease"]:
                raise RegistryError(f"이름 충돌 '{lab}': {out[k]} vs {p['disease']}")
            out[k] = p["disease"]
    return out


def catalog_b09() -> dict:
    """b05 카탈로그 + BASE-09 추가분(개념 이름 중복 금지)."""
    import labresult_b04 as LR
    b05 = LR.load_catalog(EXP / "base05_dx_review/knowledge/lab_catalog_b05.yaml")
    add = yaml.safe_load((KNOW / "lab_catalog_b09_add.yaml").read_text(encoding="utf-8"))
    dup = set(add["concepts"]) & set(b05["concepts"])
    if dup:
        raise RegistryError(f"카탈로그 개념 중복 {sorted(dup)}")
    cat = dict(b05)
    cat["concepts"] = {**b05["concepts"], **add["concepts"]}
    cat["version"] = f"{b05['version']}+{add['version']}"
    return LR._resolve(cat)
