"""EXP-DO-02A 임상 개념 사전(산출물 3). 파일 I/O 없음.

원칙
  - 개념 ID 는 로컬 hp.obo(data-version hp/releases/2026-09-01)에서 id·name 을 직접 확인한 HPO ID 만 쓴다
    (HPO_VERIFIED). 확인하지 못한 개념은 'UNMAPPED:<key>' 로 보존하고 삭제하지 않는다.
  - mapping_status 는 SKOS 방향: '원 표현(source) 대비 온톨로지 개념(target)' 의 관계.
      EXACT_MATCH  : 같은 의미(HPO 이름·HPO EXACT 동의어, 또는 연구자 어휘 — lexicon_source 로 구분)
      BROAD_MATCH  : HPO 개념이 원 표현보다 넓다(예: 'malignancy' → HP:0002664 Neoplasm(양성 포함))
      RELATED_MATCH: 관련 개념일 뿐 같은 의미 아님(HPO RELATED 동의어 등). 판정 연결 금지(02B/엔진은 EXACT 만 사용 권장)
  - lexicon_source 는 표현의 출처: HPO_NAME / HPO_SYNONYM_EXACT / HPO_SYNONYM_RELATED / HPO_DEFINITION /
    EXP01A_CC_RX(01A 주호소 정규식) / RESEARCHER_LEXICON_UNVERIFIED(연구자 어휘, 검증 전).
  - 일반 흉통 → 흉막성 흉통 승격 금지(01B KNOWLEDGE_AUDIT 항목 8: is_a 방향). 호흡 시 악화는 속성(STEP4)으로만 기록하고
    HP:0033771 은 '후보(RELATED_MATCH, 전문가 검토 필요)' 로 provenance 에 남긴다.
  - 모든 혈액 표현 ≠ 객혈: 토혈(HP:0002248)·비출혈(HP:0000421)·'피를 뱉음'(모호, UNMAPPED)을 분리한다.
  - 일반 부종 → 일측 부종 변환 금지: 좌우는 STEP4 가 원문에 명시된 경우에만 붙인다.
  - 검사 전 확률(Wells·Geneva)은 '기록된 값'만 추출한다. 점수 생성 금지(연구 계산은 pretest_research.py 에 분리).
  - target_outcome=True: 이 연구의 결과 정답(PE)과 같은 개념. 현재 PE 는 어떤 시점에도 입력 금지(PROHIBITED_FOR_REASONING).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

HPO_VERSION = "hp/releases/2026-09-01"
ONTOLOGY_VERSION = f"HPO:{HPO_VERSION}"
CONCEPT_DICT_VERSION = "do02a-concepts-0.1.0"

# 로컬 hp.obo 에서 id·name 을 직접 확인한 것(2026-11-24). tests/test_concepts_hpo.py 가 hp.obo 와 대조한다.
HPO_VERIFIED: dict[str, str] = {
    "HP:0100749": "Chest pain",
    "HP:0033771": "Pleuritic chest pain",
    "HP:0031352": "Chest tightness",
    "HP:0002094": "Dyspnea",
    "HP:0002875": "Exertional dyspnea",
    "HP:0002105": "Hemoptysis",
    "HP:0002248": "Hematemesis",
    "HP:0000421": "Epistaxis",
    "HP:0012514": "Lower limb pain",
    "HP:0010741": "Pedal edema",          # EXACT 동의어: Leg edema, Lower leg swelling, Edema of the lower limbs
    "HP:0012398": "Peripheral edema",
    "HP:0002625": "Deep venous thrombosis",
    "HP:0002204": "Pulmonary embolism",
    "HP:0002664": "Neoplasm",
    "HP:0006510": "Chronic pulmonary obstruction",   # EXACT 동의어: COPD, Chronic obstructive pulmonary disease
    # 수식어(속성 코드)
    "HP:0012833": "Unilateral",
    "HP:0012832": "Bilateral",
    "HP:0012834": "Right",
    "HP:0012835": "Left",
    "HP:0011009": "Acute",                # def: Sudden appearance of disease manifestations over a short period of time
    "HP:0003676": "Progressive",
}
LATERALITY_HPO = {"LEFT": "HP:0012835", "RIGHT": "HP:0012834", "BILATERAL": "HP:0012832"}
UNILATERAL_HPO = "HP:0012833"


@dataclass(frozen=True)
class SurfaceForm:
    pattern: str                         # 정규식(소문자 정규화 텍스트에 적용, 단어 경계 포함)
    lexicon_source: str
    mapping_status: str | None = None    # None → 개념 기본값
    note: str = ""


@dataclass(frozen=True)
class ConceptDef:
    key: str
    group: str                           # A~G (사양 개념 묶음), X = 보조(COPD·PE)
    concept_type: str                    # 02B 스키마 개념 종류
    name: str
    hpo_id: str | None                   # None → UNMAPPED
    default_mapping: str                 # EXACT_MATCH / BROAD_MATCH / RELATED_MATCH / UNMAPPED
    forms: tuple[SurfaceForm, ...]
    target_outcome: bool = False
    value_pattern: str | None = None     # 기록된 수치 캡처(그룹 1)
    attrs: tuple[str, ...] = ()          # STEP4 에서 찾을 속성 종류
    definition_source: str = ""
    notes: str = ""

    @property
    def concept_id(self) -> str:
        return self.hpo_id if self.hpo_id else f"UNMAPPED:{self.key.lower()}"


H, HS, HR, HD, CC, RL = ("HPO_NAME", "HPO_SYNONYM_EXACT", "HPO_SYNONYM_RELATED", "HPO_DEFINITION", "EXP01A_CC_RX",
                         "RESEARCHER_LEXICON_UNVERIFIED")
LEG = r"(?:leg|legs|calf|calves|lower extremit(?:y|ies)|lower limbs?|thigh)"
SIDE = r"(?:(?:left|right|l|r|bilateral|both|b/l)\s+)?"

CONCEPTS: tuple[ConceptDef, ...] = (
    # ── A 흉통 ──
    ConceptDef("CHEST_PAIN", "A", "Symptom", "Chest pain", "HP:0100749", "EXACT_MATCH", (
        SurfaceForm(r"chest pain", H),
        SurfaceForm(r"pain in (?:the |his |her )?chest", RL),
        SurfaceForm(r"\bcp\b", CC, note="01A 주호소 약어. 문서 본문에서는 오탐 가능 — 검증 대상"),
        SurfaceForm(r"chest discomfort", RL, "RELATED_MATCH", "불편감 ≠ 통증"),
    ), attrs=("onset", "duration", "severity", "aggravation", "change"),
        definition_source="hp.obo HP:0100749"),
    ConceptDef("PLEURITIC_CHEST_PAIN", "A", "Symptom", "Pleuritic chest pain", "HP:0033771", "EXACT_MATCH", (
        SurfaceForm(r"pleuritic (?:chest )?pain", H),
        SurfaceForm(r"pleuritic", RL, note="'pleuritic' 단독 수식어(예: 'pain is pleuritic')"),
    ), attrs=("onset", "duration", "severity"),
        definition_source="hp.obo HP:0033771 def(PMID:28925655); is_a HP:0100749",
        notes="명시적 'pleuritic' 만 EXACT. 호흡 시 악화는 CHEST_PAIN 의 속성 + 후보로만"),
    ConceptDef("CHEST_TIGHTNESS", "A", "Symptom", "Chest tightness", "HP:0031352", "EXACT_MATCH", (
        SurfaceForm(r"chest tightness|tightness in (?:the |his |her )?chest", H),
    ), definition_source="hp.obo HP:0031352", notes="흉통과 다른 개념(흉통으로 합치지 않음)"),
    # ── B 호흡곤란 ──
    ConceptDef("DYSPNEA", "B", "Symptom", "Dyspnea", "HP:0002094", "EXACT_MATCH", (
        SurfaceForm(r"dyspnea|dyspnoea", H),
        SurfaceForm(r"shortness of breath|short of breath|difficulty breathing|trouble breathing|breathing difficulty|"
                    r"difficult to breathe", HS),
        SurfaceForm(r"\bsob\b|\bdib\b", CC),
        SurfaceForm(r"breathless(?:ness)?", RL),
    ), attrs=("onset", "duration", "severity", "change", "exertion"), definition_source="hp.obo HP:0002094"),
    ConceptDef("EXERTIONAL_DYSPNEA", "B", "Symptom", "Exertional dyspnea", "HP:0002875", "EXACT_MATCH", (
        SurfaceForm(r"exertional dyspnea|dyspnea (?:on|with) exertion|\bdoe\b", H),
        SurfaceForm(r"(?:shortness of breath|short of breath|\bsob\b) (?:on|with) (?:exertion|activity)", RL),
    ), attrs=("onset", "duration", "severity", "change"), definition_source="hp.obo HP:0002875"),
    # ── C 객혈과 감별 표현 ──
    ConceptDef("HEMOPTYSIS", "C", "Symptom", "Hemoptysis", "HP:0002105", "EXACT_MATCH", (
        SurfaceForm(r"hemoptysis|haemoptysis", H),
        SurfaceForm(r"cough(?:ing|ed|s)? up (?:of )?blood", HS),
        SurfaceForm(r"blood[- ](?:streaked|tinged|stained) (?:sputum|mucus|phlegm)|bloody (?:sputum|phlegm)|"
                    r"blood in (?:the |his |her )?(?:sputum|phlegm)", HR, "RELATED_MATCH",
                    "HPO 정의에 'blood-streaked sputum' 포함, 동의어는 RELATED — 동의어로 승격하지 않음"),
    ), attrs=("onset", "duration", "severity", "change"), definition_source="hp.obo HP:0002105"),
    ConceptDef("HEMATEMESIS", "C", "Symptom", "Hematemesis", "HP:0002248", "EXACT_MATCH", (
        SurfaceForm(r"hematemesis|haematemesis", H),
        SurfaceForm(r"vomit(?:ing|ed|s)? (?:up )?blood", HS),
        SurfaceForm(r"coffee[- ]ground emesis", RL, "RELATED_MATCH"),
    ), definition_source="hp.obo HP:0002248", notes="객혈 아님"),
    ConceptDef("EPISTAXIS", "C", "Symptom", "Epistaxis", "HP:0000421", "EXACT_MATCH", (
        SurfaceForm(r"epistaxis|nose ?bleeds?|bleeding from (?:the |his |her )?nose", H),
    ), definition_source="hp.obo HP:0000421", notes="객혈 아님"),
    ConceptDef("BLOOD_FROM_MOUTH_AMBIGUOUS", "C", "ClinicalFinding", "Blood from mouth, source unspecified", None,
               "UNMAPPED", (
        SurfaceForm(r"spit(?:ting|s)? (?:up )?blood|blood in (?:the |his |her )?mouth", RL),
    ), notes="객혈·토혈·구강 출혈 구분 불가 — 판정 연결 금지"),
    # ── D 하지 ──
    ConceptDef("LOWER_LIMB_PAIN", "D", "Symptom", "Lower limb pain", "HP:0012514", "EXACT_MATCH", (
        SurfaceForm(rf"{SIDE}{LEG} pain", H),
        SurfaceForm(rf"pain in (?:the |his |her )?{SIDE}{LEG}", RL),
    ), attrs=("laterality", "onset", "duration"), definition_source="hp.obo HP:0012514"),
    ConceptDef("LOWER_LIMB_EDEMA", "D", "Sign", "Pedal edema (leg edema)", "HP:0010741", "EXACT_MATCH", (
        SurfaceForm(rf"{SIDE}(?:{LEG}|ankle|ankles|pedal) (?:edema|oedema|swelling)", HS),
        SurfaceForm(rf"swollen {SIDE}{LEG}|swelling (?:of|in) (?:the |his |her )?{SIDE}{LEG}", HS),
        SurfaceForm(r"\b(?:lle|rle|ble|le)\s+(?:edema|oedema|swelling)", RL, note="LLE/RLE/BLE 약어 — 좌우 포함"),
    ), attrs=("laterality", "onset", "duration", "severity"),
        definition_source="hp.obo HP:0010741 synonyms 'Leg edema','Lower leg swelling' EXACT"),
    ConceptDef("PERIPHERAL_EDEMA", "D", "Sign", "Peripheral edema", "HP:0012398", "EXACT_MATCH", (
        SurfaceForm(r"peripheral (?:edema|oedema)", H),
        SurfaceForm(r"(?<!pulmonary )(?<!cerebral )(?<!interstitial )(?<!macular )(?<!alveolar )(?<!airway )"
                    r"(?<!laryngeal )(?<!mucosal )\b(?:edema|oedema)\b", RL, "BROAD_MATCH",
                    "부위 없는 'edema' — 하지 부종으로 바꾸지 않음"),
    ), attrs=("laterality", "severity"), definition_source="hp.obo HP:0012398"),
    ConceptDef("DVT_EXAM_SIGN", "D", "Sign", "DVT-suggestive leg exam finding", None, "UNMAPPED", (
        SurfaceForm(r"calf tenderness|tender(?:ness)? (?:of|in|over) (?:the )?calf|homan'?s'? sign|palpable cord", RL),
    ), attrs=("laterality",), notes="HP:0002625(DVT)는 확진 개념이라 징후에 쓰지 않음(01B 항목 9)"),
    # ── E 검사 전 확률(기록값만) ──
    ConceptDef("WELLS_SCORE", "E", "DiagnosticAssessment", "Wells score (documented)", None, "UNMAPPED", (
        SurfaceForm(r"wells(?:'s?)?(?: score| criteria| criterion)?", RL),
    ), value_pattern=r"wells(?:'s?)?(?: score| criteria)?(?: for (?:pe|dvt|pulmonary embolism))?\s*(?:of|is|was|=|:)?\s*"
                     r"(\d{1,2}(?:\.\d)?)\b",
        notes="문서에 적힌 점수만. 미기록이면 NOT_MENTIONED. 점수 생성·재계산 금지"),
    ConceptDef("GENEVA_SCORE", "E", "DiagnosticAssessment", "Revised Geneva score (documented)", None, "UNMAPPED", (
        SurfaceForm(r"(?:revised |simplified )?geneva(?: score)?", RL),
    ), value_pattern=r"geneva(?: score)?\s*(?:of|is|was|=|:)?\s*(\d{1,2})\b"),
    ConceptDef("PRETEST_PROBABILITY", "E", "DiagnosticAssessment", "Pretest probability of PE (documented)", None,
               "UNMAPPED", (
        SurfaceForm(r"(?:low|intermediate|moderate|high)[- ](?:pre-?test|clinical) probability", RL),
        SurfaceForm(r"pre-?test probability", RL),
    ), value_pattern=r"(low|intermediate|moderate|high)[- ](?:pre-?test|clinical) probability|"
                     r"pre-?test probability (?:is |was |of )?(?:pe )?(?:is |was )?(low|intermediate|moderate|high|\d{1,3} ?%)"),
    # ── F 악성종양 ──
    ConceptDef("MALIGNANCY", "F", "MedicalHistory", "Malignancy", "HP:0002664", "BROAD_MATCH", (
        SurfaceForm(r"(?:cancer|carcinoma|adenocarcinoma|malignancy|malignant neoplasm|lymphoma|leukemia|leukaemia|sarcoma|"
                    r"melanoma|myeloma)", RL),
        SurfaceForm(r"metastatic disease|metastases", RL),
    ), attrs=("cancer_status",), definition_source="hp.obo HP:0002664(양성 포함 → BROAD)",
        notes="코드만으로 활성 판단 금지. 상태(과거/활성/치료 중/완료/재발/전이/불명)는 STEP4"),
    # ── G VTE·위험요인 ──
    ConceptDef("DVT", "G", "MedicalHistory", "Deep venous thrombosis", "HP:0002625", "EXACT_MATCH", (
        SurfaceForm(r"deep (?:vein|venous) thromboses?|deep (?:vein|venous) thrombosis", HS),
        SurfaceForm(r"\bdvts?\b", RL),
    ), attrs=("laterality",), definition_source="hp.obo HP:0002625"),
    ConceptDef("PULMONARY_EMBOLISM", "G", "Disease", "Pulmonary embolism", "HP:0002204", "EXACT_MATCH", (
        SurfaceForm(r"pulmonary embol(?:ism|i|us)", H),
        SurfaceForm(r"\bpes?\b(?!\s*[:=])(?! exam)", RL, note="'PE:'(신체검사 머리말)은 제외"),
    ), target_outcome=True, definition_source="hp.obo HP:0002204",
        notes="현재 PE = 결과 정답 → 입력 금지. 과거력(HISTORICAL)만 위험요인으로 쓸 수 있음"),
    ConceptDef("VTE", "G", "MedicalHistory", "Venous thromboembolism", None, "UNMAPPED", (
        SurfaceForm(r"venous thromboembolism|\bvte\b", RL),
    )),
    ConceptDef("RECENT_SURGERY", "G", "RiskFactor", "Recent surgery", None, "UNMAPPED", (
        SurfaceForm(r"recent (?:surgery|operation)|post-?operative|\bpod ?#?\d+|surgery (?:\d+|one|two|three|several) "
                    r"(?:days?|weeks?) ago", RL),
    ), attrs=("onset",)),
    ConceptDef("RECENT_FRACTURE", "G", "RiskFactor", "Recent fracture", None, "UNMAPPED", (
        SurfaceForm(r"recent fracture|fracture (?:\d+|one|two|three) (?:days?|weeks?) ago", RL),
    )),
    ConceptDef("IMMOBILIZATION", "G", "RiskFactor", "Immobilization", None, "UNMAPPED", (
        SurfaceForm(r"immobiliz(?:ed|ation)|immobility|bed ?bound|bedridden|prolonged bed ?rest", RL),
        SurfaceForm(r"long[- ](?:haul )?(?:flight|car ride|travel|drive)", RL, "RELATED_MATCH"),
    )),
    ConceptDef("ANTICOAGULATION", "G", "Treatment", "Anticoagulant therapy", None, "UNMAPPED", (
        SurfaceForm(r"anticoagula(?:tion|nts?|ted)|warfarin|coumadin|apixaban|eliquis|rivaroxaban|xarelto|"
                    r"dabigatran|enoxaparin|lovenox|heparin gtt|heparin drip", RL),
    ), notes="확진 후 시작한 항응고제는 결과 누수(시간 정책이 판정)"),
    # ── X 보조: 만성질환(COPD) ──
    ConceptDef("COPD", "X", "Disease", "Chronic obstructive pulmonary disease", "HP:0006510", "RELATED_MATCH", (
        SurfaceForm(r"\bcopd\b|chronic obstructive pulmonary disease", HS),
        SurfaceForm(r"emphysema", RL),
    ), definition_source="hp.obo HP:0006510 synonym COPD EXACT",
        notes="HPO 는 표현형(Chronic pulmonary obstruction) — 질병 COPD 와 정확히 같지 않아 RELATED"),
    ConceptDef("COPD_EXACERBATION", "X", "Disease", "COPD exacerbation (documented)", None, "UNMAPPED", (
        SurfaceForm(r"copd exacerbation|exacerbation of (?:his |her )?copd|aecopd", RL),
    ), notes="의사 기록 진단/가설 — 보유(COPD)와 분리. T 이후 문서면 결과 누수"),
)

BY_KEY: dict[str, ConceptDef] = {c.key: c for c in CONCEPTS}
TARGET_CONCEPTS = frozenset(c.key for c in CONCEPTS if c.target_outcome)


@dataclass(frozen=True)
class CompiledForm:
    concept: ConceptDef
    form: SurfaceForm
    rx: re.Pattern
    value_rx: re.Pattern | None = field(default=None)


def compiled_forms() -> list[CompiledForm]:
    out = []
    for c in CONCEPTS:
        vrx = re.compile(c.value_pattern, re.I) if c.value_pattern else None
        for f in c.forms:
            out.append(CompiledForm(c, f, re.compile(rf"(?<![a-z0-9])(?:{f.pattern})(?![a-z0-9])", re.I), vrx))
    return out


def validate_dictionary() -> list[str]:
    """사전 자체 검사: 미확인 HPO ID 사용, UNMAPPED 정합, 매핑 상태 값."""
    errs = []
    allowed = {"EXACT_MATCH", "BROAD_MATCH", "NARROW_MATCH", "RELATED_MATCH", "UNMAPPED"}
    for c in CONCEPTS:
        if c.hpo_id and c.hpo_id not in HPO_VERIFIED:
            errs.append(f"{c.key}: HPO id {c.hpo_id} not verified")
        if (c.hpo_id is None) != (c.default_mapping == "UNMAPPED"):
            errs.append(f"{c.key}: UNMAPPED mismatch")
        for f in c.forms:
            if (f.mapping_status or c.default_mapping) not in allowed:
                errs.append(f"{c.key}: bad mapping {f.mapping_status}")
            re.compile(f.pattern)
    return errs
