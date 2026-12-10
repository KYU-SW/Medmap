"""질병 지식 모듈 형식 v2 로더·검증기(BASE-03). 04A 로더(md04a.loader)의 검증·변환 함수를 그대로 재사용하고, 등록 지식 층만 더한다.

등록(knowledge) ≠ 실행(rules): 등록 항목은 execution.status 로 EXECUTABLE / PARTIAL / REGISTERED_ONLY 를 밝히고, 실행이 아니면 사유가 필수다.
실행 규칙 출처는 정식 발행 지침(publication_status FINAL) 또는 04A 출처만 — 공개 검토 초안·연구자 조작적 정의(B03-OPDEF)는 실행 규칙 출처로 거부한다.
관계 구분(relation): 위험인자 ≠ 진단 근거, 존재 ≠ 중증도, 원인 ≠ 결과, 검사 이상 ≠ 확진, 근거 부재 ≠ 반박, 판단 불가 ≠ 배제 — 어휘로 강제.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import yaml

import b03paths  # noqa: F401
from md04a import loader as LD   # 04A 로더(재사용, 수정 없음)
from md04.model import module_from_dict

HERE = Path(__file__).resolve().parent
KNOW = HERE / "knowledge"
KINDS = ("DEFINITION", "CAUSE", "RISK_FACTOR", "SYMPTOM_SIGN", "TEST_INTERPRETATION", "DIAGNOSTIC_CRITERION", "SUPPORTING_EVIDENCE", "REFUTING_EVIDENCE",
         "EXCLUSION_CONDITION", "UNKNOWN_INFORMATION", "DIFFERENTIAL", "SUBTYPE", "SEVERITY_STAGE", "FOLLOWUP_QUESTION", "FOLLOWUP_TEST", "SAFETY",
         "TEMPORAL_REASSESSMENT", "APPLICABILITY")
RELATIONS = {
    "DIAGNOSTIC_CRITERION": "진단 기준(존재 판단)", "STAGING_ONLY": "중증도·병기(존재와 분리 — 존재가 먼저 성립해야 함)",
    "RISK_FACTOR_NOT_DIAGNOSTIC": "위험인자(risk: 결론만 — 진단 지지 금지)", "CAUSE_OF": "원인(원인 평가 권고 — 확정 아님)",
    "CAUSE_EVALUATION": "원인 감별 검사·질문", "BASELINE_SELECTION": "기저치 선택", "RETROSPECTIVE_INFERENCE": "소급 추론",
    "REASSESSMENT": "재평가 조건", "CHRONICITY": "만성성(시간 조건)", "SINGLE_MEASUREMENT_NOT_CHRONIC": "단일 이상 ≠ 만성 질환",
    "INTERPRETATION_LIMIT": "검사 해석 제한", "EGFR_EQUATION": "eGFR 계산식", "TESTING": "검사 권고", "COEXISTENCE_ALLOWED": "공존 가능(상호 배타 아님)",
    "CONTRAST": "조영 안전성", "DOSING": "약물 용량 검토", "EGFR_VS_CRCL": "eGFR ≠ CrCl", "ABSENCE_NOT_REFUTING": "근거 부재 ≠ 반박, 판단 불가 ≠ 배제",
    "NOT_DIAGNOSTIC": "진단 기준 아님",
    "COMPLICATION_EVALUATION": "합병증 평가(치료 자동 결정 아님 — BASE-04)",
}
EXEC_STATUS = ("EXECUTABLE", "PARTIAL", "REGISTERED_ONLY")
RULE_SOURCE_OK = ("FINAL",)


class ModuleV2Error(ValueError):
    pass


EXTRA_SOURCE_FILES: list = []          # BASE-04 이후: 추가 출처 파일(같은 형식) — 등록 시 중복 id 거부


def sources() -> dict:
    s = dict(LD.sources())
    for f in [KNOW / "sources_b03.yaml"] + list(EXTRA_SOURCE_FILES):
        for x in yaml.safe_load(Path(f).read_text(encoding="utf-8"))["sources"]:
            if x["id"] in s:
                raise ModuleV2Error(f"출처 id 중복 {x['id']}")
            s[x["id"]] = x
    return s


def doc() -> dict:
    return yaml.safe_load((KNOW / "renal_modules_v2.yaml").read_text(encoding="utf-8"))


def _check_rule_source(r, mid, src):
    sid = (r.get("source") or {}).get("id")
    st = src.get(sid, {}).get("publication_status")
    if st is not None and st not in RULE_SOURCE_OK:
        raise ModuleV2Error(f"{mid}/{r['id']}: 실행 규칙 출처 {sid} 는 {st} — 정식 지침만 허용")


def validate(d: dict | None = None) -> dict:
    """형식 v2 검증. 반환 요약(항목 수·실행 상태별 수)."""
    d = d or doc()
    if d.get("format_version") != "disease-module-v2":
        raise ModuleV2Error("format_version")
    src = sources()
    summ = {"knowledge": 0, "by_status": {}, "rules": 0}
    blocks = [(m["module_id"], m) for m in d["modules"]] + [(e["target_module"], e) for e in d.get("extends", [])]
    for mid, m in blocks:
        rule_ids = {r["id"] for r in m.get("rules", [])}
        for k, v in (m.get("parameters") or {}).items():
            if not v.get("source") or v["source"] not in src:
                raise ModuleV2Error(f"{mid}/param {k}: 출처 없음·미등록 {v.get('source')}")
        seen = set()
        for it in m.get("knowledge", []):
            for f in ("id", "kind", "relation", "content", "source", "execution"):
                if f not in it:
                    raise ModuleV2Error(f"{mid}/{it.get('id')}: 필드 {f} 없음")
            if it["id"] in seen:
                raise ModuleV2Error(f"{mid}/{it['id']}: 중복")
            seen.add(it["id"])
            if it["kind"] not in KINDS:
                raise ModuleV2Error(f"{mid}/{it['id']}: kind {it['kind']}")
            if it["relation"] not in RELATIONS:
                raise ModuleV2Error(f"{mid}/{it['id']}: relation {it['relation']}")
            if it["source"].get("id") not in src or not it["source"].get("location"):
                raise ModuleV2Error(f"{mid}/{it['id']}: 출처 id·위치")
            ex = it["execution"]
            if ex.get("status") not in EXEC_STATUS:
                raise ModuleV2Error(f"{mid}/{it['id']}: execution.status")
            if ex["status"] != "EXECUTABLE" and not ex.get("reason"):
                raise ModuleV2Error(f"{mid}/{it['id']}: 실행 아님 사유 필수")
            for rid in ex.get("rules", []):
                if ":" not in str(rid) and rid not in rule_ids:
                    raise ModuleV2Error(f"{mid}/{it['id']}: 대응 규칙 {rid} 없음")
            if it["relation"] == "RISK_FACTOR_NOT_DIAGNOSTIC":
                for rid in ex.get("rules", []):
                    r = next((x for x in m.get("rules", []) if x["id"] == rid), None)
                    if r and not r["conclusion"].startswith("risk:"):
                        raise ModuleV2Error(f"{mid}/{rid}: 위험인자 규칙이 진단 결론 {r['conclusion']}")
            if it["relation"] == "STAGING_ONLY":
                for rid in ex.get("rules", []):
                    r = next((x for x in m.get("rules", []) if x["id"] == rid), None)
                    if r and r["conclusion"].startswith(("sup:", "cue:", "rec:")):
                        raise ModuleV2Error(f"{mid}/{rid}: 병기 규칙이 진단 지지 결론")
            summ["knowledge"] += 1
            summ["by_status"][ex["status"]] = summ["by_status"].get(ex["status"], 0) + 1
        for r in m.get("rules", []):
            LD._validate_rule(r, mid, src)
            _check_rule_source(r, mid, src)
            if any(str(x).lstrip("-").startswith("hyp:") for x in r.get("premises", []) + r.get("conditions", [])) and \
                    r["conclusion"].startswith(("sup:", "cue:", "rec:", "state:")):
                raise ModuleV2Error(f"{mid}/{r['id']}: 의사 가설을 진단 지지 전제로 사용(자기 지지)")
            summ["rules"] += 1
    return summ


def new_modules(d: dict | None = None) -> list:
    d = d or doc()
    validate(d)
    out = []
    for md in d["modules"]:
        m = module_from_dict({"module_id": md["module_id"], "version": md["version"], "disease_concept": md["disease_concept"],
                              "rules": [dict(r, status=LD.STATUS_MAP[r["review_status"]]) for r in md["rules"]]})
        m.constraints = list(m.constraints) + LD.action_constraints(m)
        out.append(m)
    return out


def extend(base_modules: list, d: dict | None = None) -> list:
    """기존 모듈에 확장 규칙 추가(원 규칙 유지). 04A extend_03a 와 같은 방식."""
    d = d or doc()
    ext = {e["target_module"]: e for e in d.get("extends", [])}
    out = []
    for m in base_modules:
        e = ext.get(m.module_id)
        if not e:
            out.append(m)
            continue
        ids = {r.rule_id for r in m.rules}
        add = []
        for r in e["rules"]:
            if r["id"] in ids:
                raise ModuleV2Error(f"{m.module_id}/{r['id']}: 기존 규칙 id 충돌")
            ids.add(r["id"])
            add.append(LD._to_rule(r, m.module_id))
        nm = replace(m, version=m.version + e.get("version_suffix", "+ext"), rules=list(m.rules) + add, meta=dict(getattr(m, "meta", {}) or {}, extension="renal_modules_v2.yaml"))
        nm.constraints = list(m.constraints) + [c for c in LD.action_constraints(nm) if c.cid not in {x.cid for x in m.constraints}]
        out.append(nm)
    missing = set(ext) - {m.module_id for m in base_modules}
    if missing:
        raise ModuleV2Error(f"확장 대상 모듈 없음 {missing}")
    return out


def knowledge_rows(d: dict | None = None) -> list:
    """지식 ↔ 실행 규칙 대응표 행."""
    d = d or doc()
    rows = []
    blocks = [(m["module_id"], m) for m in d["modules"]] + [(e["target_module"] + "(확장)", e) for e in d.get("extends", [])]
    for mid, m in blocks:
        for it in m.get("knowledge", []):
            ex = it["execution"]
            rows.append({"module": mid, "knowledge_id": it["id"], "kind": it["kind"], "relation": it["relation"], "content": it["content"],
                         "source_id": it["source"]["id"], "source_location": it["source"]["location"], "has_quote": bool(it["source"].get("quote")),
                         "execution_status": ex["status"], "rules": ";".join(map(str, ex.get("rules", []))), "reason_or_note": ex.get("reason") or ex.get("note", "")})
    return rows
