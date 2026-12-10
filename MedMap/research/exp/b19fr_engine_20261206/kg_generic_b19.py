"""BASE-19 C — EXP-DO-04 환자 그래프 일반화 어댑터 (2026-12-05, 79회차, 사용자 지시 6항).

문제: EXP-DO-04(md04)는 질환별 지침 규칙 묶음(YAML, 10여 질환)이 있을 때만 환자 그래프·논증을 만든다 → 묶음 밖 후보에는 미적용.
방법(기존 md04 코드 무수정, 이 파일이 입력만 만든다):
  환자 기록 = 엔진 상태(st)의 실제 확보 근거만 md04 Event 로(소견 PRESENT/ABSENT/UNCERTAIN, 검사 상태, 과거 질환 HISTORICAL, 의사 판단 HYPOTHESIS·PHYSICIAN).
    가용 시각(available_at)이 있으면 그대로 — md04 PatientRecord 가 판단 시점 이후 근거를 입력에서 뺀다. 사후 진단(퇴원 진단)은 넣지 않는다.
  질환 모듈 = 후보 질환마다 통합 지식(knowledge_b19.disease_profile)의 관계를 '약한 규칙(DEFEASIBLE)'으로 자동 생성:
    환자 소견 f 가 질환 d 의 표현형 관계(빈도·표현형·UMLS 소견·기전 경로)와 정확/상하위 1단계로 맞으면  f ⇒ hyp:d
    명시적 배제 관계(PHENO_NOT·UMLS_EXCLUDES, 정확 일치)면  f ⇒ ¬hyp:d
    지식에서 빈도 ≥ 80% 인 소견이 '명시적 없음'으로 기록되면  ¬f ⇒ ¬hyp:d
    문헌 연관(HSDN·MEDLINE)은 규칙으로 만들지 않는다(확률·인과 아님). 관계 미확인 = 규칙 없음(반대 아님).
    지식에 출처 있는 예외·우선순위가 없으므로 예외·우선순위는 만들지 않는다(md04 규칙 검사: 출처 없는 예외·우선순위 금지).
  추론 = md04.pipeline.run_method('B5')(통합 그래프 위 논증, grounded) — 지지·반대 규칙이 맞서면 UNDECIDED 로 남는다(억지로 정하지 않음).
기능: 현재/과거 구분(HISTORICAL) · 새 정보(record.with_events — 이전 기록 보존) · 판단 시점 변경(record.at) · 의사 판단 변경(HYPOTHESIS) ·
      검사 결과(LAB) · 재검토 = 이전 대비 주장 상태 변화(diff). 정정·철회는 04B 기록 계층 연결 전까지 엔진 상태 병합(prev·retract) 결과를 그대로 받는다.
범위 표시: 규칙은 엔진 근거 비교(compare)와 같은 지식에서 나오므로 점수에 다시 더하지 않는다(같은 근거 이중 계산 방지) — 출력은 '논증 상태'(충돌·미결) 표시용.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
D04 = EXP / "exp_do04_patient_kg_reasoning"
if str(D04) not in sys.path:
    sys.path.insert(0, str(D04))
sys.path.insert(0, str(HERE))
import knowledge_b19 as K  # noqa: E402

SUP_KINDS = {"PHENO_FREQ", "PHENO", "UMLS_FINDING", "MECH_PATH", "PHENO_STRONG"}
NOT_KINDS = {"PHENO_NOT", "UMLS_EXCLUDES"}
FAR_FUTURE = datetime(2999, 1, 1)


def _md04():
    from md04 import model as M, patient as P, pipeline as PL
    return M, P, PL


def record_from_state(st: dict, doctor: list, pid: str = "P", as_of: datetime | None = None, avail: dict | None = None):
    """엔진 상태 → md04 PatientRecord. avail: 근거 id → 가용 시각(없으면 시각 미상 = 포함)."""
    M, P, PL = _md04()
    avail = avail or {}
    evs, n = [], 0

    def add(concept, status, kind, eid, **kw):
        nonlocal n
        n += 1
        evs.append(P.Event(event_id=f"e{n}:{eid}", patient_id=pid, concept=concept, status=status, kind=kind,
                           available_at=avail.get(eid), source_event_key=str(eid) if eid else None, **kw))
    for f, eid in st["present"].items():
        add(f, "PRESENT", "FINDING", eid)
    for f, eid in st["absent"].items():
        add(f, "ABSENT", "FINDING", eid)
    for f, eid in st["uncertain"].items():
        add(f, "UNCERTAIN", "FINDING", eid)
    for g, (state, val, unit, eid) in st["labs"].items():
        if state:
            add(f"LAB:{g}:{state}", "PRESENT", "LAB", eid, value=val, unit=unit)
    for h in st["history"]:
        add(h, "PRESENT", "HISTORY", f"hist:{h}", temporality="HISTORICAL")
    for d in doctor:
        add(f"hyp:{d}", "PRESENT", "HYPOTHESIS", f"doc:{d}", hyp_origin="PHYSICIAN")
    return P.PatientRecord(pid, as_of or FAR_FUTURE, tuple(evs))


def module_for(d: str, st: dict):
    """질환 d 의 지식 관계 → 이 환자 소견에 해당하는 약한 규칙만(환자에 없는 소견 규칙은 활성 부분 그래프에서 어차피 빠짐 — 계산량 절약)."""
    M, P, PL = _md04()
    prof = K.disease_profile(d)
    rules, k = [], 0
    for f in st["present"]:
        ex, gen = K.finding_family(f)
        best = None
        for match, fam in (("EXACT", ex), ("HIER", gen)):
            for x in fam:
                rels = prof.get(x) or ()
                kinds = {r["kind"] for r in rels}
                if kinds & NOT_KINDS and match == "EXACT":
                    k += 1
                    rules.append(M.Rule(rule_id=f"n{k}", module_id=f"KB:{d}", kind="DEFEASIBLE", premises=(f,), conclusion=f"-hyp:{d}",
                                        source=(("kb_relation", "|".join(sorted(kinds & NOT_KINDS))), ("match", match), ("kb_concept", x)), origin=x))
                if kinds & SUP_KINDS and best is None:
                    best = (match, x, kinds & SUP_KINDS)
            if best:
                break
        if best:
            k += 1
            rules.append(M.Rule(rule_id=f"s{k}", module_id=f"KB:{d}", kind="DEFEASIBLE", premises=(f,), conclusion=f"hyp:{d}",
                                source=(("kb_relation", "|".join(sorted(best[2]))), ("match", best[0]), ("kb_concept", best[1])), origin=best[1]))
    for f in st["absent"]:
        ex, _ = K.finding_family(f)
        for x in ex:
            for r in prof.get(x, ()):
                if r["kind"] == "PHENO_FREQ":
                    from engine_b19 import _band_p
                    p = _band_p(r)
                    if p and p[0] >= 0.8:
                        k += 1
                        rules.append(M.Rule(rule_id=f"a{k}", module_id=f"KB:{d}", kind="DEFEASIBLE", premises=(f"-{f}",), conclusion=f"-hyp:{d}",
                                            source=(("kb_relation", "PHENO_FREQ>=0.8_absent"), ("kb_concept", x)), origin=x))
                        break
    return M.Module(module_id=f"KB:{d}", version="kb-b19", disease_concept=d, rules=rules, scope="BASE-19 통합 지식 자동 생성(약한 규칙)",
                    meta={"generated": "kg_generic_b19", "rules": len(rules)})


def assess(st: dict, cands: list, doctor: list, as_of: datetime | None = None, avail: dict | None = None, prev_claims: dict | None = None):
    """후보 질환들의 논증 상태. 반환 {'claims': {d: 상태}, 'n_rules': {d: n}, 'changed': [(d, 이전, 현재)]}."""
    M, P, PL = _md04()
    rec = record_from_state(st, doctor, as_of=as_of, avail=avail)
    mods = [m for m in (module_for(d, st) for d in cands) if m.rules]
    claims = {}
    if mods:
        res = PL.run_method("B5", mods, rec)
        for m in mods:
            claims[m.disease_concept] = res.claims.get(f"hyp:{m.disease_concept}", "NOT_APPLICABLE")
    for d in cands:
        claims.setdefault(d, "NO_KB_RULE")
    changed = []
    if prev_claims:
        changed = [(d, prev_claims.get(d, "NONE"), s) for d, s in claims.items() if prev_claims.get(d, "NONE") != s]
    return {"claims": claims, "n_rules": {m.disease_concept: len(m.rules) for m in mods}, "changed": changed,
            "excluded_after_as_of": len(rec.excluded_after_as_of), "merged_duplicates": len(rec.merged_duplicates)}
