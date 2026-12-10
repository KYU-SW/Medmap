"""합성 지식 픽스처 — 의학 지식이 아니다(SYNTHETIC_FIXTURE). 논리 검증 전용. 실데이터 평가에는 knowledge/relations.yaml 만 쓴다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "exp_do01_overshadowing"))
import asof_adapter as A  # noqa: E402
from knowledge_loader import KnowledgeBase  # noqa: E402

S = "SYNTHETIC_FIXTURE(의학 출처 아님)"
FIXTURE = [
    {"id": "F01", "status": "USE", "subject": "CC_DYSPNEA", "predicate": "EXPLAINED_BY_STATE", "object": "COPD_PRESENT", "source": S},
    {"id": "F02", "status": "USE", "subject": "SPO2", "predicate": "EXPLAINED_BY_STATE", "object": "COPD_EXACERBATION", "source": S},
    {"id": "F03", "status": "USE", "subject": "HR", "predicate": "EXPLAINED_BY_STATE", "object": "COPD_EXACERBATION", "source": S},
    {"id": "F04", "status": "USE", "subject": "RR", "predicate": "EXPLAINED_BY_STATE", "object": "COPD_EXACERBATION", "source": S},
    {"id": "F05", "status": "USE", "subject": "HX_VTE", "predicate": "RISK_FACTOR_FOR", "object": "PE", "source": S},
    {"id": "F06", "status": "USE", "subject": "CC_LEG_PAIN_OR_SWELLING", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": S},
    {"id": "F07", "status": "USE", "subject": "CC_HEMOPTYSIS", "predicate": "SUPPORTS_DISEASE", "object": "PE", "source": S},
    {"id": "F08", "status": "USE", "subject": "DDIMER", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": S},
    {"id": "F09", "status": "USE", "subject": "CC_SYNCOPE", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": S},
    {"id": "F10", "status": "USE", "subject": "CC_SYNCOPE", "predicate": "DEPENDS_ON", "object": "CC_LEG_PAIN_OR_SWELLING", "source": S},
    {"id": "F11", "status": "USE", "subject": "BNP", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": S,
     "qualifier": {"threshold": [">=", 500, "pg/mL"]}},
    {"id": "F12", "status": "HOLD", "subject": "CC_COUGH", "predicate": "SUPPORTS_DISEASE", "object": "PE", "source": S},
    {"id": "F13", "status": "USE", "subject": "HP:0002105", "predicate": "SUPPORTS_DISEASE", "object": "PE", "source": S},
    {"id": "F15", "status": "USE", "subject": "CC_DYSPNEA", "predicate": "SUPPORTS_DISEASE", "object": "PE", "source": S},
]
# 어댑터에 없는 개념의 구별 관계(T7 흉막성 흉통)는 기본 픽스처에 넣지 않는다(넣으면 모든 사례에서 '기록 없음' 구별 근거가 된다).
EXT_PLEURITIC = {"id": "F14", "status": "USE", "subject": "CC_PLEURITIC_CHEST_PAIN", "predicate": "DISCRIMINATES_FOR", "object": "PE", "source": S}
# 픽스처는 의학 지식이 아니다. 관계 유형은 논리 경로를 시험하려는 자리표시자이며 실제 관계 유형·출처는 knowledge/relations.yaml 이 정한다.
DISCRIMINATORS = ("CC_LEG_PAIN_OR_SWELLING", "DDIMER", "CC_SYNCOPE", "BNP")


def kb():
    return KnowledgeBase.from_dicts(FIXTURE, "SYNTHETIC_FIXTURE")


HYP = (A.Hypothesis("COPD exacerbation", "EXPERIMENTAL_ASSIGNED"),)


def R(i, c, t="2100-01-01T10:00", **k):
    k.setdefault("available_at", t)
    return dict(case_key="S1", row_id=str(i), concept=c, **k)


def P(i, c, t="2100-01-01T10:00"):
    return R(i, c, t, value_category="PRESENT")


def AB(i, c, t="2100-01-01T09:00"):
    return R(i, c, t, value_category="ABSENT")


def V(i, c, v, unit, t="2100-01-01T10:00"):
    return R(i, c, t, performed_at=t, value=v, unit=unit)


def LAB(i, c, cat, t="2100-01-01T10:00", value="1", unit="x"):
    return R(i, c, t, performed_at=t, value=value, unit=unit, value_category=cat)


def asof(rows, t="2100-01-01T11:00"):
    return A.build_asof("S1", rows, t, HYP)


def all_disc_negative(start=50):
    """모든 구별 근거를 확인 음성으로 만드는 행(합성)."""
    return [AB(start, "HX_VTE"), AB(start + 1, "CC_LEG_PAIN_OR_SWELLING"), LAB(start + 2, "DDIMER", "NORMAL"), AB(start + 3, "CC_SYNCOPE"),
            LAB(start + 4, "BNP", "NORMAL", value="100", unit="pg/mL")]


def extra(concept, state, t="2100-01-01T10:00", eid=None):
    """01B 확장 소견(어댑터에 없는 개념) — 01A AsOfItem 형식."""
    from datetime import datetime, timezone
    at = datetime.fromisoformat(t).replace(tzinfo=timezone.utc) if t else None
    return {concept: A.AsOfItem(concept, state, None, None, None, None, at, at, eid or f"S1:{concept}:x", f"S1:{concept}:x")}
