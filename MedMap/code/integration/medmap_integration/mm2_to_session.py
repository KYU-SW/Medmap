"""MM2 구조화 인계(검사 통과한 ClinicalHandoffV2) → 제품 세션 medmap-session-v1 변환.

지키는 의미(팀 MM2 규격·제품 PatientState 규칙 모두):
  - 기록에 없는 증상 = '언급 안 함' → 제품 UNASKED(세션에 넣지 않음). 음성으로 만들지 않는다.
  - present → POSITIVE, uncertain → UNKNOWN, absent → NEGATIVE(아래 조건을 모두 만족할 때만).
      · 제품 intake 음성 정책(negative_policy.json)이 그 evidence 의 음성을 허용
      · 다대일 매핑이 아님(예: "흉통 없음"을 E_53 '어딘가 통증' 전체의 음성으로 쓰지 않음)
    조건을 못 넘으면 넣지 않고 abstained 로 보고한다.
  - 같은 증상이 여러 기록에 다르게 나오면 가장 늦은 기록(recordedAt)을 쓰고 conflicts 에 이력을 남긴다.
    recordedAt 은 앱 저장 시각이지 증상 시작 시각이 아니다.
  - 과거력은 '있음'만 전송되므로 POSITIVE 로만, 의미가 다른 이름은 매핑하지 않는다(mappings/*.json).
  - 복용약·알레르기·주변 사람 증상·정리 못 한 표현은 DDXPlus 입력이 아니므로 표시 전용으로만 돌려준다.
  - 나이·성별이 없으면 세션을 만들지 않는다(기본값으로 채우지 않음).
  - initial_evidence(주호소)는 자동으로 고르지 않는다. 호출자가 고른 값만 쓰고, 후보 목록만 돌려준다.
  - 원문(transcript)·근거 구절(source_text)은 결과에 넣지 않고 로그에도 남기지 않는다(개수만 로그).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from medmap.evidence import EvidenceCatalog
from medmap.patient_state import Answer, AnswerStatus, PatientState
from medmap.serialization import deserialize_session, serialize_patient_state

LOG = logging.getLogger("medmap.integration.mm2")
CONVERSION_SCHEMA_VERSION = "medmap-integration-mm2-conversion-v1"
MAP_DIR = Path(__file__).resolve().parent / "mappings"
NEGATIVE_POLICY_JSON = Path(__file__).resolve().parents[2] / "medmap" / "intake" / "negative_policy.json"
_STATUS = {"present": AnswerStatus.POSITIVE, "absent": AnswerStatus.NEGATIVE, "uncertain": AnswerStatus.UNKNOWN}


def _load(name: str) -> dict:
    return json.loads((MAP_DIR / name).read_text(encoding="utf-8"))


def _negative_allowed() -> frozenset:
    spec = json.loads(NEGATIVE_POLICY_JSON.read_text(encoding="utf-8"))
    return frozenset(e["evidence_id"] for e in spec["evidence"] if e["negative_allowed"])


def _ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@dataclass
class ConversionResult:
    session: dict | None
    blocked: list = field(default_factory=list)
    mapped: list = field(default_factory=list)
    abstained: list = field(default_factory=list)
    unmapped_symptoms: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    display_only: dict = field(default_factory=dict)
    initial_eligible_candidates: list = field(default_factory=list)
    session_shape: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    symptom_report: list = field(default_factory=list)
    history_report: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"schema_version": CONVERSION_SCHEMA_VERSION, "session": self.session, "blocked": self.blocked,
                "mapped": self.mapped, "abstained": self.abstained, "unmapped_symptoms": self.unmapped_symptoms,
                "conflicts": self.conflicts, "display_only": self.display_only,
                "initial_eligible_candidates": self.initial_eligible_candidates,
                "session_shape": self.session_shape, "provenance": self.provenance,
                "symptom_report": self.symptom_report, "history_report": self.history_report}


class MM2Converter:
    def __init__(self, catalog: EvidenceCatalog | None = None, *, symptom_map: dict | None = None,
                 history_map: dict | None = None, negative_allowed: frozenset | None = None,
                 initial_ids: frozenset | None = None):
        self.catalog = catalog or EvidenceCatalog()
        self.symptom_map = (symptom_map or _load("mm2_symptom_ddxplus.json"))["symptoms"]
        hp = history_map or _load("mm2_history_profile_ddxplus.json")
        self.history_map, self.profile_map = hp["history"], hp["profile"]
        self.negative_allowed = negative_allowed if negative_allowed is not None else _negative_allowed()
        self.initial_ids = initial_ids or frozenset()

    # ------------------------------------------------------------------
    def _latest_symptoms(self, records: list, result: ConversionResult) -> dict:
        """증상 이름 → (상태, recordedAt). 같은 기록 안 상충은 보류, 기록 간 변화는 최신 사용 + 이력."""
        history: dict[str, list] = {}
        for rec in sorted(records, key=lambda r: _ts(r["recordedAt"])):
            seen_here: dict[str, set] = {}
            for s in rec["intake"]["symptoms"]:
                seen_here.setdefault(s["name"], set()).add(s["status"])
            for name, statuses in seen_here.items():
                history.setdefault(name, []).append((rec["recordedAt"], statuses))
        latest = {}
        for name, items in history.items():
            when, statuses = items[-1]
            if len(statuses) > 1:
                result.conflicts.append({"name": name, "kind": "SAME_RECORD_DISAGREE",
                                         "history": [{"recordedAt": w, "statuses": sorted(s)} for w, s in items], "used": None})
                continue
            status = next(iter(statuses))
            all_statuses = {st for _, ss in items for st in ss}
            if len(all_statuses) > 1:
                result.conflicts.append({"name": name, "kind": "CHANGED_OVER_TIME",
                                         "history": [{"recordedAt": w, "statuses": sorted(s)} for w, s in items], "used": status})
            latest[name] = (status, when)
        return latest

    def convert(self, handoff: dict, *, initial_evidence: str | None = None, model_context: str = "k3",
                as_of: str | None = None) -> ConversionResult:
        result = ConversionResult(session=None)
        records = handoff["records"]
        if as_of is not None:
            cut = _ts(as_of)
            records = [r for r in records if _ts(r["recordedAt"]) <= cut]
        result.provenance = {"handoff_id_present": bool(handoff.get("handoffId")), "clinically_verified": False,
                             "source": "patient_confirmed_entry", "records_used": len(records),
                             "records_total": len(handoff["records"]), "as_of": as_of,
                             "time_basis": "recordedAt(앱 저장 시각, 증상 시작 시각 아님)"}
        if not records:
            result.blocked.append("NO_RECORDS_AS_OF")

        # 1) 증상
        proposals: dict[str, list] = {}       # evidence_id → [(AnswerStatus, origin)]
        report: dict[str, dict] = {}          # 증상 이름 → 매핑 상태 6종 보고(원본 이름·보고 상태 보존)
        latest = self._latest_symptoms(records, result)
        for c in result.conflicts:
            if c.get("kind") == "SAME_RECORD_DISAGREE":
                report[c["name"]] = {"name": c["name"], "reported_status": None, "mapping_status": "FORMAT_ERROR",
                                     "evidence_id": None, "used_by_model": False, "model_input": None,
                                     "reason": "SAME_RECORD_DISAGREE"}
        for name, (status, when) in sorted(latest.items()):
            row = self.symptom_map.get(name)
            eid = row and row.get("evidence_id")
            entry = {"name": name, "reported_status": status, "recorded_at": when, "evidence_id": eid,
                     "used_by_model": False, "model_input": None, "reason": None}
            report[name] = entry
            if not eid:
                source = (row or {}).get("source", "NOT_IN_VOCABULARY")
                result.unmapped_symptoms.append({"name": name, "status": status, "reason": source})
                entry["reason"] = source
                if source in ("CONFLICT", "AMBIGUOUS_ALIAS"):
                    entry["mapping_status"] = "SYNONYM_MAPPABLE"           # 후보 코드는 있으나 사람 확인 전 미사용
                    entry["candidates"] = sorted({c for c in [row.get("team_code"), *row.get("product_alias", [])] if c})
                elif source == "TEAM_CODE_INVALID":
                    entry["mapping_status"] = "FORMAT_ERROR"
                else:
                    entry["mapping_status"] = "MODEL_UNSUPPORTED"          # 원본 보존, 음성으로 바꾸지 않음
                continue
            ans = _STATUS[status]
            entry["mapping_status"] = {"present": "MAPPED", "absent": "EXPLICIT_NEGATIVE", "uncertain": "UNCERTAIN"}[status]
            if ans is AnswerStatus.NEGATIVE:
                if row.get("many_to_one"):
                    result.abstained.append({"name": name, "evidence_id": eid, "status": status, "reason": "NEGATIVE_MANY_TO_ONE"})
                    entry["reason"] = "NEGATIVE_MANY_TO_ONE"
                    continue
                if eid not in self.negative_allowed:
                    result.abstained.append({"name": name, "evidence_id": eid, "status": status, "reason": "NEGATIVE_POLICY_ABSTAIN"})
                    entry["reason"] = "NEGATIVE_POLICY_ABSTAIN"
                    continue
            proposals.setdefault(eid, []).append((ans, f"symptom:{name}"))

        # 2) 과거력(POSITIVE 만)
        history_names = sorted({h for r in records for h in r["intake"].get("medical_history") or []})
        unmapped_history = []
        for h in history_names:
            row = self.history_map.get(h)
            if not row or not row.get("evidence_id"):
                unmapped_history.append({"name": h, "reason": (row or {}).get("reason", "NOT_IN_TABLE")})
                result.history_report.append({"name": h, "mapping_status": "MODEL_UNSUPPORTED", "evidence_id": None,
                                              "used_by_model": False, "reason": (row or {}).get("reason", "NOT_IN_TABLE")})
                continue
            result.history_report.append({"name": h, "mapping_status": "MAPPED", "evidence_id": row["evidence_id"],
                                          "used_by_model": None, "reason": None})
            proposals.setdefault(row["evidence_id"], []).append((AnswerStatus.POSITIVE, f"history:{h}"))

        # 3) 기본 정보(구조화 답)
        profile = handoff.get("profile") or {}
        for key, table in self.profile_map.items():
            if key in profile:
                for eid, st in table.get(profile[key], {}).items():
                    proposals.setdefault(eid, []).append((AnswerStatus(st), f"profile:{key}"))

        # 4) evidence 별 합치기
        final: dict[str, tuple] = {}
        for eid, items in proposals.items():
            q = self.catalog.questions.get(eid)
            if q is None or self.catalog.is_excluded(eid) or q.answer_type != "BINARY":
                result.abstained.append({"evidence_id": eid, "origins": [o for _, o in items], "reason": "NOT_A_USABLE_BINARY_EVIDENCE"})
                continue
            kinds = {a for a, _ in items}
            if AnswerStatus.POSITIVE in kinds:
                chosen = AnswerStatus.POSITIVE
                if AnswerStatus.NEGATIVE in kinds:
                    result.conflicts.append({"evidence_id": eid, "kind": "POSITIVE_AND_NEGATIVE_SOURCES",
                                             "origins": [o for _, o in items], "used": "POSITIVE"})
            elif AnswerStatus.UNKNOWN in kinds:
                chosen = AnswerStatus.UNKNOWN
            else:
                chosen = AnswerStatus.NEGATIVE
            final[eid] = (chosen, sorted({o for _, o in items}))

        # 5) 부모 gate
        observed: dict[str, Answer] = {}
        for eid in sorted(final, key=lambda e: (self.catalog.parent.get(e) is not None, int(e[2:]))):
            parent = self.catalog.parent.get(eid)
            if parent is not None and not (parent in final and final[parent][0] is AnswerStatus.POSITIVE):
                result.abstained.append({"evidence_id": eid, "origins": final[eid][1], "reason": "PARENT_NOT_POSITIVE"})
                continue
            observed[eid] = Answer(final[eid][0])
            result.mapped.append({"evidence_id": eid, "status": final[eid][0].value, "origins": final[eid][1]})

        # 5b) 증상·과거력 보고에 실제 모델 입력 반영(abstain 된 매핑 대상은 형식 오류로)
        dropped = {a["evidence_id"]: a["reason"] for a in result.abstained
                   if a.get("reason") in ("NOT_A_USABLE_BINARY_EVIDENCE", "PARENT_NOT_POSITIVE")}
        for entry in report.values():
            eid = entry.get("evidence_id")
            if not eid or entry["mapping_status"] in ("SYNONYM_MAPPABLE", "MODEL_UNSUPPORTED", "FORMAT_ERROR"):
                continue
            if eid in dropped:
                entry.update(mapping_status="FORMAT_ERROR", reason=dropped[eid])
            elif eid in observed and entry["reason"] is None:
                st = observed[eid].status
                entry["model_input"] = st.value
                entry["used_by_model"] = st in (AnswerStatus.POSITIVE, AnswerStatus.NEGATIVE)
                if entry["mapping_status"] == "UNCERTAIN":
                    entry["reason"] = "UNKNOWN_SETS_NO_FEATURE"
        for entry in result.history_report:
            if entry["mapping_status"] == "MAPPED":
                eid = entry["evidence_id"]
                if eid in dropped:
                    entry.update(mapping_status="FORMAT_ERROR", used_by_model=False, reason=dropped[eid])
                else:
                    entry["used_by_model"] = eid in observed and observed[eid].status is AnswerStatus.POSITIVE
        result.symptom_report = sorted(report.values(), key=lambda e: e["name"])

        result.initial_eligible_candidates = sorted(e for e, a in observed.items()
                                                    if a.status is AnswerStatus.POSITIVE and e in self.initial_ids)
        result.display_only = {
            "medications": sorted({m for r in records for m in r["intake"]["medications"]}),
            "allergies": sorted({m for r in records for m in r["intake"]["allergies"]}),
            "medical_history_unmapped": unmapped_history,
            "others_reports_count": sum(len(r["intake"].get("others_symptoms") or []) for r in records),
            "unrecognized_fragments_count": sum(len(r["intake"]["unrecognized_fragments"]) for r in records),
            "medication_current_use": "unknown",
        }

        # 6) 세션
        age, sex = profile.get("age"), {"female": "F", "male": "M"}.get(profile.get("sex"))
        if age is None:
            result.blocked.append("PROFILE_AGE_MISSING")
        if sex is None:
            result.blocked.append("PROFILE_SEX_MISSING")
        if initial_evidence is not None:
            if initial_evidence not in result.initial_eligible_candidates:
                result.blocked.append("INITIAL_EVIDENCE_NOT_ELIGIBLE")
        if not result.blocked:
            state = PatientState.new(int(age), sex, initial_evidence,
                                     {e: a for e, a in observed.items() if e != initial_evidence})
            session = serialize_patient_state(state, model_context)
            deserialize_session(session, self.catalog)        # 제품 계약 재검증(엔진 입력 변환 오류를 여기서 잡음)
            result.session = session
            k = int(model_context[1:])
            result.session_shape = {
                "model_context": model_context, "k": k, "n_additional": state.n_additional,
                "initial_evidence_set": initial_evidence is not None,
                "model_context_match": state.n_additional == k,
                "note": ("가져온 관측 수가 모델 학습 조건(k)과 다르다. 제품 API 는 k 초과분을 '이미 쓴 질문'으로 센다"
                         " — PROPOSED_PATCHES/01 참조" if state.n_additional != k else "학습 조건과 같은 관측 수"),
            }
        LOG.info("mm2 convert records=%d mapped=%d abstained=%d unmapped=%d conflicts=%d blocked=%d",
                 len(records), len(result.mapped), len(result.abstained), len(result.unmapped_symptoms),
                 len(result.conflicts), len(result.blocked))
        return result
