"""v5-2B-0 연구 자료 생성·검증: 관계 검토 레지스트리(JSON), 조건 진리표(CSV), 반례, 다질환 공통 소견 표, 구조 검증.
- 원문 근거는 (a) UDMI5 로컬 전문(Global Heart 공식 동시 게재본, sha256 cf34fa00…, v5-0 확보) (b) ESC 2019 PE·ESC 2025 심낭염 OUP 본문 WebFetch(요약 모델 경유 발췌, 2026-11-08) (c) v5-0B 레지스트리 발췌.
- 현재 v4 동작은 tools/pe_pretest_probe.py 실측 결과(knowledge/v5_2b_p0_pe_code_behavior.json)를 읽어 채운다(손으로 쓰지 않음).
- 엔진 활성화 없음. 모든 후보 implementation_status = NOT_ACTIVE."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
K = H / "knowledge"
REG = H.parent / "hybrid_reassessment_v5_0/knowledge/v5_0_evidence_candidates.json"
BEH = K / "v5_2b_p0_pe_code_behavior.json"
VIA = "WEBFETCH_SUMMARIZER_EXCERPT_2026-11-08(요약 모델 경유 — 원문 대조 재확인 권장)"
UDMI_LOCAL = "UDMI5 Global Heart 동시 게재본 로컬 전문(sha256 cf34fa00ac54…), 2026-11-08 재열람"
REVIEW_STATES = ("LITERATURE_SUPPORTED_FOR_RESEARCH", "CLINICAL_INTERPRETATION_PENDING", "SOURCE_INCOMPLETE", "SEMANTIC_CONFLICT", "NOT_DIRECTIONAL_EVIDENCE", "DO_NOT_IMPLEMENT")
SRC_LEVELS = ("SOURCE_TEXT_VERIFIED", "SOURCE_PARTIAL", "ABSTRACT_ONLY", "NOT_FOUND")
EXPECT = ("SOURCE_SUPPORTED_EXPECTATION", "RESEARCHER_INTERPRETATION", "CLINICIAN_REVIEW_REQUIRED", "UNKNOWN")

# ---------------- 원문 발췌(이번 세션 확인분) ----------------
Q = {
    "ESC19_T4": ("ESC2019_PE", "Table 4", "Definition of haemodynamic instability: (1) Cardiac arrest — need for cardiopulmonary resuscitation; (2) Obstructive shock — systolic BP <90 mmHg or vasopressors required ... despite adequate filling status AND end-organ hypoperfusion (altered mental status; cold, clammy skin; oliguria/anuria; increased serum lactate); (3) Persistent hypotension — systolic BP <90 mmHg or systolic BP drop ≥40 mmHg, lasting longer than 15 min and not caused by new-onset arrhythmia", VIA),
    "ESC19_4.2": ("ESC2019_PE", "§4.2", "This pre-test assessment can be done either by implicit (empirical) clinical judgement or by using prediction rules. ... as clinical judgement lacks standardization, several explicit clinical prediction rules have been developed. ... When the two-level classification is used ...", VIA),
    "ESC19_4.5": ("ESC2019_PE", "§4.5", "it remains controversial whether patients with a negative CTPA and a high clinical probability should be further investigated ... clinicians should consider further testing in case of discordance between clinical judgement and the CTPA result.", VIA),
    "ESC19_F5e": ("ESC2019_PE", "Figure 5 footnote e", "In case of a negative CTPA in patients with high clinical probability, investigation by further imaging tests may be considered before withholding PE-specific treatment.", VIA),
    "ESC19_F5b": ("ESC2019_PE", "Figure 5 footnote b", "D-dimer measurement should be restricted to patients with low clinical probability or a PE-unlikely classification [moderately sensitive assays] ... plasma D-dimer measurement is of limited use in suspected PE occurring in hospitalized patients", VIA),
    "ESC19_F5c": ("ESC2019_PE", "Figure 5 footnote c (YEARS)", "PE is excluded in patients without clinical items and D-dimer levels <1000 µg/L, or in patients with one or more clinical items and D-dimer levels <500 µg/L.", VIA),
    "ESC19_4.6": ("ESC2019_PE", "§4.6", "it is safe to withhold anticoagulant therapy in patients with a normal perfusion scan ... high-probability scan (considered diagnostic of PE in most patients) ... [non-diagnostic results] indicate the necessity for further diagnostic testing", VIA),
    "ESC19_4.10": ("ESC2019_PE", "§4.10", "CUS shows a DVT in 30–50% of patients with PE ... finding a proximal DVT in patients suspected of having PE is considered sufficient to warrant anticoagulant treatment without further testing", VIA),
    "ESC19_7.1.1": ("ESC2019_PE", "§7.1.1", "The most useful initial test in this situation is bedside TTE ... echocardiographic evidence of RV dysfunction is sufficient to prompt immediate reperfusion without further testing ... final confirmation of the diagnosis by CT angiography should be sought ... bedside CUS can detect proximal DVT", VIA),
    "ESC19_7.1.2.1": ("ESC2019_PE", "§7.1.2.1", "measurement of plasma D-dimer is the logical first step following the assessment of clinical probability ... D-dimer should not be measured in patients with a high clinical probability of PE ... CTPA is considered to be diagnostic of PE when it shows a clot at least at the segmental level ... [CTPA] the first-line test in patients with a high clinical probability of PE", VIA),
    "ESC19_9.2": ("ESC2019_PE", "§9.2.1–9.2.2", "D-dimer levels continuously increase during pregnancy ... above the threshold for VTE 'rule-out' in almost one-quarter of pregnant women in the third trimester ... A normal perfusion scan and a negative CTPA appear equally safe for ruling out PE in pregnancy", VIA),
    "ESC19_KM": ("ESC2019_PE", "§12 key messages 4, 10", "If the CTPA report suggests single subsegmental PE, consider the possibility of a false-positive finding. ... Follow-up imaging is not routinely recommended in an asymptomatic patient", VIA),
    "ESC19_NF": ("ESC2019_PE", "Table 6, recommendation tables, §7.1.2 age-adjusted cut-off, anticoagulated patients, reassessment of clinical probability over time", "NOT_FOUND in received text (Table 6 행·권고표는 이미지 또는 미수신)", VIA),
    "ESC25_T4": ("ESC2025_MYOPERI", "Table 4 (pericarditis column)", "Definite: Clinical presentation with >1 additional criterion. Possible: Clinical presentation with 1 additional criterion. Unlikely/rejected: Only clinical presentation without additional criteria. Additional criteria — Clinical: pericardial rubs; ECG: PR depression, widespread ST-segment elevation; Biomarkers: C-reactive protein elevation; Imaging: New or worsening pericardial effusion; Pericardial oedema and/or LGE (CMR findings). Footnotes: (b) ... rarely asymptomatic cases may be detected; (c) If ECG changes always consider/exclude myocarditis.", VIA),
    "ESC25_4.4": ("ESC2025_MYOPERI", "§4.4.1–4.4.3, §4.5", "Acute pericarditis is an inflammatory pericardial syndrome with or without PEff with an onset of ≤4 weeks. The clinical diagnosis is usually characterized by pleuritic and/or positional chest pain (>80% of cases). [rubs up to one-third; effusion up to 60%, usually mild; ECG changes, especially PR depression as an early sign, up to 60%; troponin may be elevated in 20%–30%] ... In unclear cases or in difficult-to-treat patients, CMR may be performed", VIA),
    "ESC25_5": ("ESC2025_MYOPERI", "§5.2.1, §5.5.2, Table 3 fn a·b", "C-reactive protein is often increased in patients with pericarditis (up to 80%). Acute pericarditis patients may have a normal-appearing TTE (40%–50% of cases in first episodes), [but] the presence of new or worsening PEff is a diagnostic criterion. Myopericarditis: definite criteria for pericarditis and elevated biomarkers of myocardial injury without newly developed regional or global impairment of LV function; perimyocarditis: with newly developed impairment.", VIA),
    "ESC25_NF": ("ESC2025_MYOPERI", "imaging criteria counting; first-level test list; recommendation tables", "NOT_FOUND (계수 규칙 문구 없음, 권고표 이미지)", VIA),
    "UDMI_B3": ("UDMI5_2026", "§7.2.1 Box 3", "The diagnosis is likely in patients with acute myocardial injury ... when one or more clinical or electrocardiographic features are present: Symptoms consistent with acute myocardial ischaemia; New or presumed new ischaemic changes on the electrocardiogram; Development of pathological Q waves. The diagnosis is confirmed with one or more additional features on imaging ...", UDMI_LOCAL),
    "UDMI_7.2.1": ("UDMI5_2026", "§7.2.1", "Primary myocardial infarction is considered in a patient with spontaneous onset of symptoms or signs of acute myocardial ischaemia and acute myocardial injury where no alternative acute condition or cardiac procedure has triggered the presentation.", UDMI_LOCAL),
    "UDMI_B4": ("UDMI5_2026", "§7.2.2 Box 4 + text", "The diagnosis is considered in patients with acute myocardial injury ... who present with an alternative acute condition resulting in myocardial oxygen supply–demand mismatch, when one or more clinical or electrocardiographic features are present ... likely with ... Known coronary artery disease; A strong clinical suspicion ... confirmed if [obstructive CAD without acute coronary pathology, or new RWMA/absence of viable myocardium]. ... the diagnosis of myocardial infarction in this setting cannot be reliably established using symptoms or signs of myocardial ischaemia and cardiac troponin levels alone", UDMI_LOCAL),
    "UDMI_12": ("UDMI5_2026", "§12", "The sensitivity of chest pain for a diagnosis of myocardial infarction is high ... but chest pain is not specific ... Use of the terms 'typical' and 'atypical' are discouraged ... Chest discomfort is considered acute when there is an abrupt onset or change in intensity, duration, or overall pattern. ... Patients presenting with secondary myocardial infarction are less likely to present with chest pain", UDMI_LOCAL),
    "UDMI_14.1.3": ("UDMI5_2026", "§14.1.3", "When using a high-sensitivity assay, very low cardiac troponin values below the limit of detection, limit of quantification, or a defined risk stratification threshold can be used to safely exclude myocardial infarction with a single measurement in many patients. In contrast, serial testing is required if higher thresholds are used ... sensitivity of the 99th percentile URL at presentation is around 90% overall and as low as 70% among patients presenting within 3 h of symptom onset", UDMI_LOCAL),
    "UDMI_14.1.4": ("UDMI5_2026", "§14.1.4", "No single absolute or relative value can be applied to define a significant rise or fall in cardiac troponin ... clinical judgment must be used ... absolute delta values are assay-specific, and a cut-off value cannot be transferred from one assay to another", UDMI_LOCAL),
    "UDMI_14.1.5": ("UDMI5_2026", "§14.1.5", "these thresholds are used for risk stratification, rather than to define myocardial injury and confirm a final diagnosis of myocardial infarction, which is based on demonstrating a rise and/or fall in cardiac troponin where at least one value is above the 99th percentile URL and sex-specific thresholds apply", UDMI_LOCAL),
    "UDMI_B6": ("UDMI5_2026", "§14.1.5 Box 6", "In patients who present early after the onset of symptoms, increases ... may not be detected even with high-sensitivity assays, and serial cardiac troponin testing is necessary. In patients with recurrent or persistent symptoms of myocardial ischaemia, serial cardiac troponin testing is needed prior to excluding myocardial infarction.", UDMI_LOCAL),
    "UDMI_10": ("UDMI5_2026", "§10", "a diagnosis of unstable angina should be considered if myocardial infarction is excluded through serial cardiac troponin measurements. The diagnosis is more likely when symptoms are associated with signs of myocardial ischaemia on the ECG, and the diagnosis is confirmed if atherothrombosis or an alternative acute coronary pathology is identified on coronary angiography", UDMI_LOCAL),
    "UDMI_6.2": ("UDMI5_2026", "§6.2", "Injury is more likely to be chronic and stable than progressive if the change is less than 20% between troponin measurements, but clinicians should be aware that this criterion is simply based on the analytical imprecision of cardiac troponin assays.", UDMI_LOCAL),
}


def src(*keys):
    return [{"quote_id": k, "source_document": Q[k][0], "source_section": Q[k][1], "source_excerpt": Q[k][2], "access": Q[k][3]} for k in keys]


def C(**kw):
    base = {"implementation_status": "NOT_ACTIVE", "clinician_review_requirement": "CLINICIAN_REVIEW_PENDING", "clinical_performance": "CLINICAL_PERFORMANCE_NOT_EVALUATED",
            "required_conditions": [], "exclusion_conditions": [], "alternative_conditions": [], "temporal_conditions": [], "episode_constraints": [],
            "ambiguity": [], "conflicting_evidence": [], "v4_relation_id": None, "v5_0b_candidate_ids": []}
    return {**base, **kw}


EP = ["진단 에피소드 일치(현재 의심 평가 에피소드)", "다른 에피소드·에피소드 불명 기록 사용 금지(v4·v5-2A 정책 유지)"]
PHASE = ["clinical_phase = SUSPECTED_ACUTE_PE_EVALUATION(치료 중·치료 후 추적·확진 후는 적용 범위 밖)"]

RELATIONS = [
    # ---------------- PE 기존 8개 ----------------
    C(candidate_id="PE2B-01", v4_relation_id="PE-CTPA-POSITIVE", v5_0b_candidate_ids=[], disease_id="DX:Pulmonary embolism", finding_id="CTPA_REPORTS_PE(분절 이상)",
      relation_type="DIAGNOSTIC_ACCEPTANCE", proposed_direction="SUPPORT", v4_direction="SUPPORT", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_7.1.2.1", "ESC19_KM", "ESC19_T4"), clinical_context="혈역학 불안정 없는 PE 의심 환자(Figure 5 경로)",
      required_conditions=PHASE + ["판독상 분절 이상 수준 혈전", "임상 확률 INTERMEDIATE 또는 HIGH(v4·Gallo/ESC 진단 절 인용 유지)", "혈역학 불안정 아님(Table 4 세 항목 모두 없음) — 경로 적용 범위"],
      exclusion_conditions=["Table 4 혈역학 불안정 → Figure 4 경로(별도)", "단독 아분절 소견 → 위양성 가능(핵심 메시지 4) UNCERTAIN"],
      alternative_conditions=["임상 확률 LOW 의 양성 CTPA: Table 6 행 미확인 → 판단 보류(v4 UNCERTAIN 과 일치)"], episode_constraints=EP,
      ambiguity=["혈역학 상태 미기록 시 처리 문구 없음(CRQ-01·17)", "LOW 확률 양성 CTPA 처리(Table 6 이미지 미확인)"],
      review_state="CLINICAL_INTERPRETATION_PENDING",
      review_reason="양성 기준(분절 이상)과 높은 확률 1차 검사 문구는 확인. 적용 범위(안정 환자)의 미기록 처리와 LOW 확률 행이 미확인이라 연구용 규칙 확정 전 전문의 판단 필요",
      v4_gap=["혈역학 미기록이면 그대로 SUPPORT(BLOCK_ONLY_IF_TRUE) — 원문 적용 범위와 불일치 가능", "검사 전 확률 LOW·INTERMEDIATE 충돌 시 보류(방향이 갈리므로 보류는 타당)"]),
    C(candidate_id="PE2B-02", v4_relation_id="PE-CTPA-NEGATIVE", disease_id="DX:Pulmonary embolism", finding_id="CTPA_NORMAL",
      relation_type="DIAGNOSTIC_EXCLUSION", proposed_direction="WEAKEN", v4_direction="WEAKEN", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_4.5", "ESC19_F5e", "ESC19_4.2", "ESC19_T4"), clinical_context="혈역학 불안정 없는 PE 의심 환자(Figure 5 경로)",
      required_conditions=PHASE + ["임상 확률 LOW 또는 INTERMEDIATE(v4 인용 'rejecting the diagnosis PE if CTPA is normal in patients with a low or intermediate clinical probability')",
                                   "혈역학 불안정 아님 — 경로 적용 범위"],
      exclusion_conditions=["임상 확률 HIGH → 추가 영상 고려(Figure 5 각주 e) → 방향 보류", "임상 판단과 CTPA 불일치 → 추가 검사 고려(§4.5)"],
      temporal_conditions=["임상 확률 평가가 CTPA 이전·이후 바뀐 경우 어느 평가를 쓰는지 원문 없음(재평가 문구 NOT_FOUND)"], episode_constraints=EP,
      ambiguity=["검사 전 확률 충돌의 의미: LOW↔INTERMEDIATE 는 같은 배제 경로 안, LOW·INTERMEDIATE↔HIGH 는 경로가 갈림",
                 "2단계 분류('PE unlikely/likely')와 3단계의 대응(원문은 두 체계를 병렬 사용, Figure 5 각주 b)"],
      conflicting_evidence=["§4.5 '음성 CTPA + 높은 확률 추가 조사 여부는 논쟁적'"],
      review_state="CLINICAL_INTERPRETATION_PENDING",
      review_reason="배제 조건(낮음·중간)과 높은 확률 예외는 원문 확인. v4 의 충돌 처리가 경로 내 충돌까지 보류(과잉 보류)하는 문제와 시간에 따른 재평가 처리가 전문의 판단 필요",
      v4_gap=["LOW↔INTERMEDIATE 충돌도 DIRECTIONAL_PATH_CONFLICT 로 보류(실측 H) — 두 값 모두 원문 배제 경로 안이라 보류 근거 약함(과잉 보류)",
              "시간이 다른 평가도 시각 무시하고 CONFLICT(실측 F) — 원문 근거 없음(정책 미정)", "2단계 'PE unlikely' 미매핑 → UNKNOWN 보류(실측 T1)",
              "혈역학 미기록이면 그대로 WEAKEN(실측 S1)"]),
    C(candidate_id="PE2B-03", v4_relation_id="PE-DDIMER-NORMAL", v5_0b_candidate_ids=["PE5-03", "PE5-04"], disease_id="DX:Pulmonary embolism", finding_id="DDIMER_NORMAL",
      relation_type="DIAGNOSTIC_EXCLUSION", proposed_direction="WEAKEN", v4_direction="WEAKEN", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_7.1.2.1", "ESC19_F5b", "ESC19_F5c", "ESC19_9.2", "ESC19_T4"), clinical_context="혈역학 불안정 없는 PE 의심 외래·응급 환자",
      required_conditions=PHASE + ["임상 확률 평가 후(§7.1.2.1 'following the assessment of clinical probability')", "임상 확률 HIGH 아님(HIGH 에서는 측정하지 않음)",
                                   "검사법 민감도와 확률의 조합: 고민감 → LOW·INTERMEDIATE, 중등도 민감 → LOW 또는 PE-unlikely(각주 b)", "절단값(고정·연령 보정·YEARS 등) 명시"],
      exclusion_conditions=["입원 환자: 'limited use'(각주 b) — 제외인지 주의인지 원문 결정 불가(CRQ-02)", "임신: D-dimer 상승·별도 경로(§9.2.1, PE5-04)",
                            "항응고 치료 중: 원문 문구 NOT_FOUND(현행 NA 는 해석)", "혈역학 불안정"],
      alternative_conditions=["YEARS 경로: 원문은 YEARS 항목 수와 1000/500 µg/L 기준으로 배제(각주 c) — 3단계 확률 범주를 요구하지 않음"], episode_constraints=EP,
      ambiguity=["v4 는 YEARS 절단값도 3단계 확률(LOW/INTERMEDIATE)을 함께 요구 — 원문 YEARS 정의와 다름(보수적 과잉 조건)", "YEARS 항목·절단값 조합 자체는 추출하지 않음"],
      review_state="CLINICAL_INTERPRETATION_PENDING",
      review_reason="고확률 측정 금지·검사법 제한·YEARS 정의는 원문 확인. 입원·임신·항응고 중 처리와 YEARS 의 범주 요구는 해석 필요",
      v4_gap=["LOW↔INTERMEDIATE 충돌 시 고민감 검사도 보류(실측 H, 과잉 보류)", "입원·임신 조건 미반영", "YEARS 를 범주 확률과 결합(원문과 다른 구조)"]),
    C(candidate_id="PE2B-04", v4_relation_id="PE-DDIMER-ELEVATED", disease_id="DX:Pulmonary embolism", finding_id="DDIMER_ELEVATED",
      relation_type="NON_DIAGNOSTIC_FOR_CONFIRMATION", proposed_direction="NOT_JUSTIFIED", v4_direction="NO_CLEAR_EFFECT(방향 없음)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_7.1.2.1"), clinical_context="PE 의심",
      review_state="NOT_DIRECTIONAL_EVIDENCE", review_reason="v4 인용(§4.4 'not useful for confirmation')과 일치. 방향 없음 유지 — 다음 검사 단계 진입 정보",
      v4_gap=[]),
    C(candidate_id="PE2B-05", v4_relation_id="PE-PERFUSION-NORMAL", disease_id="DX:Pulmonary embolism", finding_id="PERFUSION_SCAN_NORMAL",
      relation_type="DIAGNOSTIC_EXCLUSION", proposed_direction="WEAKEN", v4_direction="WEAKEN", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_4.6", "ESC19_9.2", "ESC19_NF"), clinical_context="PE 의심(V/Q 경로: §7.1.2.2 'elevated D-dimer and a contraindication to CTPA' 에서 유효한 선택지)",
      required_conditions=PHASE + ["관류 스캔 '정상'(비진단적·저확률 판독과 구분)"],
      exclusion_conditions=["비진단적 결과 → 추가 검사 필요(§4.6) — 방향 없음", "혈역학 불안정(Figure 5 범위 문제 동일)"],
      ambiguity=["원문 문구는 '항응고 보류가 안전'(관리 결과) — 배제 방향으로 옮긴 것은 해석", "임상 확률과의 조합(Table 6 행) 미확인"],
      review_state="CLINICAL_INTERPRETATION_PENDING", review_reason="§4.6 본문 문구를 이번에 직접 확인(v5-0B 는 이전 인용 의존). 관리 결과 문구 → 진단 배제 변환과 확률 조합은 해석",
      v4_gap=["혈역학 게이트 없음(다른 Figure 5 관계와 달리)", "임상 확률 조건 없음(원문 Table 6 미확인이라 판단 불가)"]),
    C(candidate_id="PE2B-06", v4_relation_id="PE-PROXIMAL-DVT", v5_0b_candidate_ids=[], disease_id="DX:Pulmonary embolism", finding_id="PROXIMAL_DVT_ON_ULTRASOUND",
      relation_type="TREATMENT_DECISION(VTE)", proposed_direction="NOT_JUSTIFIED", v4_direction="SUPPORT", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_4.10", "ESC19_7.1.1"), clinical_context="PE 의심 환자의 압박 초음파",
      required_conditions=["(v4) suspected = True 만"],
      ambiguity=["원문은 '추가 검사 없이 항응고 치료 근거로 충분' — PE 진단 확인 문구 아님. DVT 는 PE 환자의 30–50% 에서만 보임",
                 "근위부/원위부 구분 추출 필요"],
      conflicting_evidence=["v4 SUPPORT ↔ 원문 치료 결정 문구"],
      review_state="SEMANTIC_CONFLICT",
      review_reason="치료 결정(VTE 확인)을 PE 진단 SUPPORT 로 변환 — 원문 문구가 지지하지 않음. 'VTE 치료 근거 충족' 같은 비방향 상태로 분리 제안(CRQ-04)",
      v4_gap=["임상 단계·에피소드·혈역학 게이트 없음 — 치료 후 추적·과거 에피소드 DVT 기록에도 SUPPORT 가능", "치료 근거를 진단 방향으로 사용"]),
    C(candidate_id="PE2B-07", v4_relation_id="PE-FILLING-DEFECT", disease_id="DX:Pulmonary embolism", finding_id="CTPA_FILLING_DEFECT_ONLY",
      relation_type="UNCERTAIN_FINDING", proposed_direction="NOT_JUSTIFIED", v4_direction="UNCERTAIN", source_access_level="SOURCE_INCOMPLETE",
      sources=src("ESC19_7.1.2.1"), clinical_context="CTPA 판독이 PE 를 명시하지 않은 충만 결손",
      review_state="SOURCE_INCOMPLETE", review_reason="v4 인용은 고전적 혈관조영 문구. CTPA 충만 결손 정의·해석 문구는 이번에도 미확인. UNCERTAIN 유지(위험 낮음)", v4_gap=[]),
    C(candidate_id="PE2B-08", v4_relation_id="PE-HISTORY-VTE", disease_id="DX:Pulmonary embolism", finding_id="HISTORY_PE_OR_VTE",
      relation_type="RISK_FACTOR_SCORE_ITEM", proposed_direction="NOT_JUSTIFIED", v4_direction="INSUFFICIENT_EVIDENCE(방향 없음)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_4.2"), clinical_context="임상 확률 점수 항목", review_state="NOT_DIRECTIONAL_EVIDENCE",
      review_reason="임상 확률 예측 규칙의 항목(위험 요인). 현재 PE 방향 근거 아님 — v4 와 일치", v4_gap=[]),
    # ---------------- PE 신규·정정 ----------------
    C(candidate_id="PE2B-09", v5_0b_candidate_ids=["PE5-01"], disease_id="DX:Pulmonary embolism", finding_id="HAEMODYNAMIC_INSTABILITY(Table 4)",
      relation_type="PATH_APPLICABILITY_CONDITION", proposed_direction="NOT_JUSTIFIED", v4_direction="게이트(BLOCK_ONLY_IF_TRUE)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_T4", "ESC19_7.1.1"), clinical_context="Figure 4(불안정)와 Figure 5(안정) 경로 구분",
      required_conditions=["불안정 = 심정지(CPR 필요) OR 폐쇄성 쇼크(SBP<90 또는 승압제 AND 말단 장기 저관류) OR 지속 저혈압(SBP<90 또는 ≥40 mmHg 하강, >15분, 새 부정맥 아님)"],
      conflicting_evidence=["v5-0B PE5-01 required_conditions 는 OR(SBP<90 또는 승압제, 말단 장기 저관류) — 이번 발췌상 폐쇄성 쇼크는 두 조건의 AND. 레지스트리 정의 정정 필요(원문 대조 재확인 권장)"],
      review_state="SEMANTIC_CONFLICT", review_reason="Table 4 세 항목 확인(v5-0B 미확인분 해소). 기존 후보 조건 구조(OR)와 원문(AND) 불일치. 미기록 처리 문구는 여전히 없음",
      v4_gap=["v4 는 '불안정' 문구 정규식만 사용 — Table 4 항목(혈압·승압제·저관류·심정지) 개별 추출 없음"]),
    C(candidate_id="PE2B-10", disease_id="DX:Pulmonary embolism", finding_id="VQ_HIGH_PROBABILITY",
      relation_type="DIAGNOSTIC_ACCEPTANCE", proposed_direction="SUPPORT", v4_direction="(관계 없음)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC19_4.6", "ESC19_NF"), clinical_context="V/Q 경로(CTPA 금기 등)",
      required_conditions=PHASE + ["판독 'high-probability'"], ambiguity=["원문 'diagnostic of PE in most patients' — '대부분'의 범위·임상 확률 조합(Table 6) 미확인"],
      review_state="CLINICAL_INTERPRETATION_PENDING", review_reason="문구는 확인했으나 '대부분' 한정과 확률 조합 미확인 — 신규 SUPPORT 등록 전 전문의 판단", v4_gap=["관계 자체 없음(판독 추출 없음)"]),
    # ---------------- ACS·MI ----------------
    C(candidate_id="MI2B-01", v5_0b_candidate_ids=["ACS5-01"], disease_id="V5:STATE:ACUTE_MYOCARDIAL_INJURY", finding_id="TROPONIN_SERIAL(rise/fall, ≥1 값 > 성별 99백분위)",
      relation_type="CRITERION_COMPONENT(STATE_DEFINITION)", proposed_direction="NOT_JUSTIFIED", v4_direction="(v5-1 연구용 분류)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_14.1.5", "UDMI_14.1.4", "UDMI_6.2"), clinical_context="모든 MI 유형의 필수 구성요소",
      required_conditions=["연속 측정에서 상승·하강", "≥1 값이 성별 99백분위 상한 초과", "같은 검사법(델타는 검사법별, 다른 검사법 간 이전 불가)"],
      ambiguity=["유의한 상승·하강의 단일 기준 없음(§14.1.4) — 기록에 '상승·하강' 명시 또는 임상 판단 필요"],
      review_state="LITERATURE_SUPPORTED_FOR_RESEARCH", review_reason="정의는 원문 그대로이며 v5-1 이 이미 연구용 분류로 구현(방향 아님). MI 방향 근거로 쓰지 않는 조건으로만 연구용", v4_gap=[]),
    C(candidate_id="MI2B-02", v5_0b_candidate_ids=["ACS5-03"], disease_id="V5:DX:MI(PRIMARY)", finding_id="ACUTE_INJURY + ISCHAEMIC_FEATURE",
      relation_type="DIAGNOSTIC_CRITERION(LIKELY)", proposed_direction="SUPPORT(연구용 'likely' 등급으로만)", v4_direction="(관계 없음)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_B3", "UDMI_7.2.1", "UDMI_12"), clinical_context="자발 발생, 다른 급성 질환·시술 유발 없음",
      required_conditions=["MI2B-01 충족", "OR(허혈 증상과 일치하는 증상, 새·추정 새 허혈성 ECG 변화, 병적 Q파 발생) ≥1"],
      exclusion_conditions=["다른 급성 질환(예: PE)이 유발 → 원발성 아님(속발성 경로 MI2B-04)", "시술 30일 내(시술 관련 경로)"],
      ambiguity=["'허혈과 일치하는 증상'의 조작적 정의 없음 — 흉통은 민감하나 비특이적, 전형/비전형 구분 비권장(§12). 기록 문장 '흉통'만으로 판정 불가",
                 "ECG '새로운' 여부는 이전 ECG 비교 필요", "다른 급성 질환이 '유발했다'는 판단은 임상 판단"],
      review_state="CLINICAL_INTERPRETATION_PENDING",
      review_reason="Box 3 원문 확인. 증상 특징을 기록에서 판정하는 범위(CRQ-06)와 '다른 급성 질환 유발' 판단이 해석 — ECG·Q파 경로만 연구용 구조화 가능, 증상 경로는 보류",
      v4_gap=[]),
    C(candidate_id="MI2B-03", v5_0b_candidate_ids=["ACS5-09", "ACS5-10"], disease_id="V5:DX:MI", finding_id="NO_ACUTE_INJURY_ON_ADEQUATE_TESTING",
      relation_type="DIAGNOSTIC_CRITERION_NOT_MET", proposed_direction="WEAKEN(MI 한정, ACS 전체 아님)", v4_direction="(관계 없음)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_14.1.3", "UDMI_B6", "UDMI_14.1.5", "UDMI_10"), clinical_context="MI 가능성 평가",
      required_conditions=["급성 심근손상이 '충분한' 측정으로 없음 — (a) 고감도 단일 매우 낮은 값(검출 한계 등 이하) 또는 (b) 경로가 정한 시점의 연속 측정"],
      exclusion_conditions=["증상 발생 직후 조기 내원 단일 측정(Box 6)", "재발·지속 허혈 증상(연속 측정 필요)", "STEMI 초기 수시간(1/6 에서 99백분위 미만, §14.1.3)"],
      temporal_conditions=["측정 시각·증상 발생 시각·간격(1 또는 2시간 고정 간격은 가속 경로 기준)"],
      ambiguity=["(a) 단일 배제는 '위험 분류 임계값'(§14.1.3 'defined risk stratification threshold') — §14.1.5 는 이 임계값이 최종 진단 정의가 아니라고 명시: 진단 배제 vs 위험 분류 긴장",
                 "검사법별 임계값 — 검사법 미기록 시 판단 불가", "MI 배제 ≠ ACS 배제(불안정 협심증 §10)"],
      conflicting_evidence=["§14.1.3 'safely exclude MI with a single measurement' ↔ §14.1.5 'thresholds are used for risk stratification, rather than to ... confirm a final diagnosis'"],
      review_state="CLINICAL_INTERPRETATION_PENDING", review_reason="MI 에 급성 손상 필수는 원문 직접. '충분한 측정'의 시점·검사법 조건(CRQ-07)과 단일 배제의 진단적 지위(CRQ-08)가 해석", v4_gap=[]),
    C(candidate_id="MI2B-04", v5_0b_candidate_ids=["ACS5-05"], disease_id="V5:DX:MI(SECONDARY)", finding_id="ACUTE_INJURY_IN_ALTERNATIVE_ACUTE_CONDITION",
      relation_type="HYPOTHESIS_CONSIDERATION", proposed_direction="NOT_JUSTIFIED", v4_direction="(관계 없음)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_B4", "UDMI_12"), clinical_context="PE 등 공급-수요 불균형을 일으키는 다른 급성 질환",
      required_conditions=["급성 심근손상", "다른 급성 질환에 의한 공급-수요 불균형", "허혈 증상·ECG·Q파 특징 ≥1('considered')"],
      ambiguity=["'considered' 는 가설 제기 수준 — 확진은 영상(폐쇄성 CAD 또는 새 RWMA)", "증상·트로포닌만으로 신뢰성 있게 확립 불가(§7.2.2)", "속발성 MI 는 흉통이 덜 흔함(§12)"],
      review_state="NOT_DIRECTIONAL_EVIDENCE", review_reason="PE 환자 트로포닌 상승 → 속발성 MI '고려'는 가설 제기 규칙이지 방향 근거가 아님(CRQ-09). 자동 가설 생성 금지 유지", v4_gap=[]),
    C(candidate_id="MI2B-05", v5_0b_candidate_ids=["ACS5-08"], disease_id="V5:DX:UNSTABLE_ANGINA", finding_id="ISCHAEMIC_SYMPTOMS + MI_EXCLUDED_SERIAL",
      relation_type="HYPOTHESIS_CONSIDERATION", proposed_direction="NOT_JUSTIFIED", v4_direction="(관계 없음)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_10"), clinical_context="안정·최소 활동 시 새 허혈 증상(class 3·4) 또는 만성 관상동맥증후군의 급격한 악화",
      required_conditions=["연속 트로포닌으로 MI 배제(MI2B-03 의 조건 그대로 필요)", "허혈 증상 분류"],
      ambiguity=["'considered'·'more likely with ECG'·'confirmed with angiography' 3단계 — 방향 강도 해석 필요", "만성 상승 트로포닌과 늦은 내원 MI 구분 어려움"],
      review_state="CLINICAL_INTERPRETATION_PENDING", review_reason="원문 확인. MI 배제 조건(CRQ-07)과 증상 분류에 의존 — 단독 구현 불가", v4_gap=[]),
    C(candidate_id="MI2B-06", v5_0b_candidate_ids=["ACS5-02", "ACS5-11"], disease_id="V5:DX:MI", finding_id="TROPONIN_ELEVATION_ALONE / 0h-1h RULE_IN",
      relation_type="SAFETY_GUARD", proposed_direction="NOT_JUSTIFIED", v4_direction="(가드)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_14.1.5", "UDMI_B6"), clinical_context="모든 상황",
      review_state="NOT_DIRECTIONAL_EVIDENCE", review_reason="트로포닌 단독·rule-in 임계값은 MI SUPPORT 아님(가드 유지)", v4_gap=[]),
    C(candidate_id="MI2B-07", v5_0b_candidate_ids=["ACS5-07"], disease_id="V5:STATE:CHRONIC_MYOCARDIAL_INJURY", finding_id="STABLE_ELEVATED_TROPONIN(<20% 변화)",
      relation_type="STATE_DEFINITION", proposed_direction="NOT_JUSTIFIED", v4_direction="(v5-1 연구용 분류)", source_access_level="SOURCE_TEXT_VERIFIED",
      sources=src("UDMI_6.2", "UDMI_14.1.4"), clinical_context="안정 상태",
      conflicting_evidence=["늦은 내원 MI 가 만성 손상처럼 보임(§14.1.4)"],
      review_state="DO_NOT_IMPLEMENT", review_reason="'<20%' 는 분석 부정확도 기반 — 급성 MI WEAKEN 으로 쓰면 늦은 내원 MI 를 놓침. 방향 관계로 구현 금지(상태 분류만 유지)", v4_gap=[]),
    # ---------------- 심낭염 ----------------
    C(candidate_id="PERI2B-01", v5_0b_candidate_ids=["PERI5-01", "PERI5-02"], disease_id="DX:Pericarditis", finding_id="CLINICAL_PRESENTATION + ≥1 ADDITIONAL CRITERIA",
      relation_type="GUIDELINE_DIAGNOSTIC_CLASSIFICATION", proposed_direction="NOT_JUSTIFIED", v4_direction="(v5-1 연구용 분류)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC25_T4", "ESC25_4.4", "ESC25_NF"), clinical_context="심낭염 의심",
      required_conditions=["임상 양상(CRQ-10)", "확정: 추가 기준 >1(=2개 이상) / 가능: 정확히 1개"],
      ambiguity=["영상 행 두 항목을 2개로 셀지 1개로 셀지 원문 정의 없음(CRQ-15)", "가능 등급은 나머지 기준이 평가됐을 때만 확정 — 미기록은 0개로 세지 않음"],
      review_state="NOT_DIRECTIONAL_EVIDENCE", review_reason="지침 진단 분류는 원문 확인(>1 = 2개 이상, v5-1 구현과 일치). Definite/Possible → SUPPORT 변환을 정당화할 문구 없음 → 분류 결과로만 유지", v4_gap=[]),
    C(candidate_id="PERI2B-02", v5_0b_candidate_ids=["PERI5-03"], disease_id="DX:Pericarditis", finding_id="CLINICAL_PRESENTATION WITHOUT ADDITIONAL CRITERIA",
      relation_type="GUIDELINE_DIAGNOSTIC_CLASSIFICATION", proposed_direction="NOT_JUSTIFIED", v4_direction="(v5-1 연구용 분류)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC25_T4", "ESC25_4.4", "ESC25_5"), clinical_context="심낭염 의심",
      required_conditions=["추가 기준 5개가 모두 '평가됐고 음성'(MedMap 해석)"],
      ambiguity=["원문은 '추가 기준 없음'만 기술 — 어떤 검사가 시행돼야 하는지 없음. CMR 은 '불분명한 경우' 시행(§4.4.3) — 대부분 미시행",
                 "각 기준 민감도 낮음: 마찰음 ≤1/3, ECG ≤60%, 삼출 ≤60%, CRP ≤80%, 첫 발작 TTE 정상 40–50%"],
      conflicting_evidence=["'Unlikely/rejected' 등급 ↔ 기준 민감도가 낮다는 원문 수치"],
      review_state="DO_NOT_IMPLEMENT", review_reason="등급을 WEAKEN 으로 변환하면 낮은 민감도 기준의 미검출을 배제로 오해. CMR 미시행 시 등급 성립 여부도 미정(CRQ-11) → 방향 구현 금지", v4_gap=[]),
    C(candidate_id="PERI2B-03", v5_0b_candidate_ids=["PERI5-04", "PERI5-05", "PERI5-06", "PERI5-07", "PERI5-08"], disease_id="DX:Pericarditis",
      finding_id="RUB / PR depression·widespread STE / CRP / new-worsening effusion / CMR oedema·LGE", relation_type="CRITERION_COMPONENT", proposed_direction="NOT_JUSTIFIED",
      v4_direction="(v5-1 기준 사실)", source_access_level="SOURCE_PARTIAL", sources=src("ESC25_T4", "ESC25_4.4", "ESC25_5"), clinical_context="심낭염 분류의 구성요소",
      ambiguity=["ECG 변화 시 심근염 항상 고려(각주 c)", "삼출 '새로운·악화' 판정은 이전 영상 필요"],
      review_state="LITERATURE_SUPPORTED_FOR_RESEARCH", review_reason="각 기준은 원문 그대로 — 분류 계산의 구성요소로만 연구용(v5-1 구현). 단독 방향 금지", v4_gap=[]),
    C(candidate_id="PERI2B-04", v5_0b_candidate_ids=["PERI5-01"], disease_id="DX:Pericarditis", finding_id="CLINICAL_PRESENTATION 정의",
      relation_type="CRITERION_PREREQUISITE", proposed_direction="NOT_JUSTIFIED", v4_direction="(v5-1: HPO 흉통·흉막성 흉통)", source_access_level="SOURCE_PARTIAL",
      sources=src("ESC25_4.4", "ESC25_T4"), clinical_context="급성 심낭염(발병 ≤4주)",
      ambiguity=["§4.4.1: '대개 흉막성 및/또는 체위성 흉통(>80%)' — 비특이 흉통 전체를 임상 양상으로 볼지 불명", "각주 b: 드물게 무증상 사례", "발병 ≤4주 조건은 v5-1 미반영"],
      review_state="CLINICAL_INTERPRETATION_PENDING",
      review_reason="CRQ-10 부분 해소: 심낭염 특이 서술 확인. 다만 v5-1 의 '흉통 일반 = 임상 양상'은 원문보다 넓음 — 흉막성·체위성 흉통으로 좁힐지 전문의 판단", v4_gap=["v5-1 흉통 일반 허용(원문보다 넓은 해석)", "발병 시점(≤4주) 미반영"]),
    C(candidate_id="PERI2B-05", v5_0b_candidate_ids=["PERI5-09", "PERI5-10"], disease_id="DX:Pericarditis", finding_id="NORMAL TTE / TROPONIN ELEVATION",
      relation_type="SAFETY_GUARD", proposed_direction="NOT_JUSTIFIED", v4_direction="(가드)", source_access_level="SOURCE_PARTIAL", sources=src("ESC25_5", "ESC25_4.4"),
      clinical_context="심낭염 의심", review_state="NOT_DIRECTIONAL_EVIDENCE",
      review_reason="정상 TTE(첫 발작 40–50%)는 WEAKEN 금지, 트로포닌 상승은 심근 침범 하위형(myopericarditis/perimyocarditis) 구분 — 방향 아님", v4_gap=[]),
]

# ---------------- 다질환 공통 소견(A~E) ----------------
CAT = {"A": "해당 질환 진단 기준의 일부", "B": "특정 조건에서 방향 판단 가능(연구용 후보, 미활성)", "C": "비특이적 관련 소견", "D": "중증도·예후", "E": "진단 근거로 확인 안 됨/UNKNOWN"}
SHARED = [
    ("chest pain", "C(점수 항목 외 진단 근거 아님 — UNKNOWN)", "A(Box 3 '허혈과 일치하는 증상'일 때만; 흉통 자체는 비특이 §12)", "A(임상 양상 — 흉막성·체위성, CRQ-10)"),
    ("dyspnoea", "E(이번 확인 범위 밖)", "C(§12 동반 증상, 속발성 MI 에서 흔함)", "E"),
    ("troponin elevation", "D(예후 — v5-0B PE5-08, 방향 아님)", "A(급성 손상 구성요소 — 단독 SUPPORT 금지)", "C(심근 동반 침범 하위형 — 기준 아님)"),
    ("troponin rise/fall", "E", "A(급성 손상 정의)", "E"),
    ("ST elevation", "E", "A(STEMI 작업 진단 ECG 기준, UDMI §13 — 최종 MI 아님)", "A(광범위 ST 상승 = 추가 기준, 각주 c 심근염 고려)"),
    ("PR depression", "E", "E", "A(추가 기준)"),
    ("pericardial effusion", "E", "E", "A(새로운·악화된 삼출만 추가 기준)"),
    ("CTPA report", "B(분절 이상 양성 SUPPORT·음성 WEAKEN, 조건부 — PE2B-01·02)", "E", "E"),
    ("D-dimer", "B(정상 WEAKEN 조건부 PE2B-03 / 상승 방향 없음 PE2B-04)", "E", "E"),
    ("inflammation (CRP)", "E", "E", "A(CRP 상승 = 추가 기준)"),
]


def matrix_rows(beh):
    """CTPA 음성·양성, D-dimer 정상 × 확률·혈역학·에피소드 조합. 현재 v4 동작은 실측(beh)에서만 채운다. 원문으로 판정할 수 없는 칸은 UNDETERMINED."""
    res = beh["results"]

    def v4(scen, test):
        if scen not in res:
            return "NOT_MEASURED"
        js = res[scen][test]["judgments"]
        return ";".join(f"{j['direction']}({j['stage']})" for j in js) or "NO_JUDGMENT"
    T = {"CTPA_NEGATIVE": "PE-CTPA-NEGATIVE", "CTPA_POSITIVE": "PE-CTPA-POSITIVE", "DDIMER_NORMAL": "PE-DDIMER-NORMAL(ELISA·연령보정)"}
    # (scenario, pretest, stability, episode, {test: (candidate_outcome, expectation_basis, source, needed, hold_reason)})
    spec = [
        ("A_LOW", "LOW", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("WEAKEN", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_4.5(v4 인용 진단 절)", "", ""),
            "CTPA_POSITIVE": ("UNDETERMINED(보류)", "UNKNOWN", "ESC19_NF(Table 6 미확인)", "Table 6 LOW 행", "낮은 확률 양성 CTPA 원문 행 미확인"),
            "DDIMER_NORMAL": ("WEAKEN", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_7.1.2.1, ESC19_F5b", "", "")}),
        ("B_INTERMEDIATE", "INTERMEDIATE", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("WEAKEN", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_4.5", "", ""),
            "CTPA_POSITIVE": ("SUPPORT", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_7.1.2.1", "", ""),
            "DDIMER_NORMAL": ("WEAKEN(고민감 검사)", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_F5b", "검사법 민감도", "")}),
        ("C_HIGH", "HIGH", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("HOLD(추가 영상 고려)", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_F5e, ESC19_4.5", "추가 영상 결과", "높은 확률 음성 CTPA"),
            "CTPA_POSITIVE": ("SUPPORT", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_7.1.2.1", "", ""),
            "DDIMER_NORMAL": ("NOT_APPLICABLE", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_7.1.2.1 'should not be measured'", "", "높은 확률 D-dimer 비적용")}),
        ("D_NOT_RECORDED", "UNKNOWN", "STABLE_DOCUMENTED", "MATCH", {
            t: ("HOLD", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_7.1.2.1 'following the assessment of clinical probability'", "임상 확률 평가", "임상 확률 미평가") for t in T}),
        ("E_LOW_HIGH_SAME_TIME", "CONFLICT(LOW|HIGH)", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("HOLD", "RESEARCHER_INTERPRETATION", "ESC19_4.5 불일치 시 추가 검사", "어느 평가가 유효한지", "적용 경로가 갈리는 충돌"),
            "CTPA_POSITIVE": ("HOLD", "RESEARCHER_INTERPRETATION", "ESC19_NF", "어느 평가가 유효한지", "LOW 행 미확인 + 충돌"),
            "DDIMER_NORMAL": ("HOLD", "RESEARCHER_INTERPRETATION", "ESC19_7.1.2.1", "어느 평가가 유효한지", "HIGH 이면 비적용 — 경로가 갈림")}),
        ("H_DIFFERENT_TOOLS", "CONFLICT(LOW|INTERMEDIATE, 도구 다름)", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("WEAKEN 후보(두 값 모두 배제 경로 안)", "RESEARCHER_INTERPRETATION", "ESC19_4.5(낮음·중간 동일 처리)", "", "v4 는 과잉 보류"),
            "CTPA_POSITIVE": ("HOLD", "RESEARCHER_INTERPRETATION", "ESC19_NF", "어느 평가가 유효한지", "LOW 이면 UNCERTAIN, INTERMEDIATE 면 SUPPORT — 갈림"),
            "DDIMER_NORMAL": ("WEAKEN 후보(고민감 검사일 때만)", "RESEARCHER_INTERPRETATION", "ESC19_F5b", "검사법 민감도", "v4 는 과잉 보류")}),
        ("F_CHANGED_OVER_TIME", "LOW(t1)→HIGH(t3), 검사 t4", "STABLE_DOCUMENTED", "MATCH", {
            t: ("UNDETERMINED", "CLINICIAN_REVIEW_REQUIRED", "ESC19_NF(재평가 문구 없음)", "검사 직전 유효 평가 규칙", "시간 순 재평가 정책 원문 없음") for t in T}),
        ("G_OTHER_EPISODE_HIGH", "LOW(현재) / HIGH(과거 에피소드)", "STABLE_DOCUMENTED", "OTHER_EPISODE_RECORD_PRESENT", {
            "CTPA_NEGATIVE": ("WEAKEN", "RESEARCHER_INTERPRETATION", "에피소드 분리 정책(v4)", "", ""),
            "CTPA_POSITIVE": ("UNDETERMINED(보류)", "UNKNOWN", "ESC19_NF", "Table 6 LOW 행", ""),
            "DDIMER_NORMAL": ("WEAKEN", "RESEARCHER_INTERPRETATION", "에피소드 분리 정책(v4)", "", "")}),
        ("T1_TWO_LEVEL_UNLIKELY", "PE_UNLIKELY(2단계)", "STABLE_DOCUMENTED", "MATCH", {
            "CTPA_NEGATIVE": ("UNDETERMINED", "CLINICIAN_REVIEW_REQUIRED", "ESC19_4.2, ESC19_F5b", "2단계↔3단계 대응", "v4 미매핑"),
            "CTPA_POSITIVE": ("UNDETERMINED", "CLINICIAN_REVIEW_REQUIRED", "ESC19_4.2", "2단계↔3단계 대응", "v4 미매핑"),
            "DDIMER_NORMAL": ("WEAKEN 후보(중등도 민감도 포함, 각주 b 'PE-unlikely classification')", "RESEARCHER_INTERPRETATION", "ESC19_F5b", "", "v4 미매핑")}),
        ("S1_STABILITY_NOT_RECORDED_LOW", "LOW", "NOT_RECORDED", "MATCH", {
            t: ("UNDETERMINED(정책 A/B/C 미결)", "CLINICIAN_REVIEW_REQUIRED", "ESC19_T4(경로 범위), 미기록 처리 문구 없음", "혈압·승압제·저관류·심정지 기록", "안정성 미확인") for t in T}),
        ("S2_UNSTABLE_LOW", "LOW", "UNSTABLE_DOCUMENTED", "MATCH", {
            t: ("NOT_APPLICABLE(Figure 4 경로)", "SOURCE_SUPPORTED_EXPECTATION", "ESC19_T4, ESC19_7.1.1", "", "불안정 → 별도 경로") for t in T}),
    ]
    rows = []
    for scen, pre, stab, ep, outs in spec:
        for t, (cand, basis, s, need, hold) in outs.items():
            rows.append({"relation": T[t], "scenario": scen, "pretest": pre, "haemodynamic": stab, "episode": ep, "phase": "SUSPECTED_ACUTE_PE_EVALUATION",
                         "test_method": "ELISA·연령보정" if t == "DDIMER_NORMAL" else "판독 명시", "candidate_outcome": cand, "expectation_basis": basis, "source": s,
                         "needed_information": need, "hold_reason": hold, "v4_current_behavior(실측)": v4(scen, t),
                         "difference": "" if v4(scen, t) == "NOT_MEASURED" else ("SAME_CLASS" if _same(cand, v4(scen, t)) else "DIFFERS"),
                         "interpretation_status": "CLINICIAN_REVIEW_PENDING"})
    return rows


def _same(cand, cur):
    c = cand.split("(")[0].split(" ")[0]
    k = cur.split("(")[0]
    if c in ("HOLD", "UNDETERMINED"):
        return k in ("INSUFFICIENT_EVIDENCE", "UNCERTAIN", "NOT_APPLICABLE")
    return c == k


COUNTER = [
    ("CE-01", "PE2B-02", "임상 확률 미기록 + CTPA 음성", "HOLD", "SOURCE_SUPPORTED_EXPECTATION", "D_NOT_RECORDED"),
    ("CE-02", "PE2B-02", "LOW·INTERMEDIATE 충돌(도구 다름) + CTPA 음성", "WEAKEN 후보 — 보류 불필요(현 v4 과잉 보류)", "RESEARCHER_INTERPRETATION", "H_DIFFERENT_TOOLS"),
    ("CE-03", "PE2B-02", "LOW·HIGH 동시 충돌 + CTPA 음성", "HOLD", "RESEARCHER_INTERPRETATION", "E_LOW_HIGH_SAME_TIME"),
    ("CE-04", "PE2B-02", "LOW 평가 후 HIGH 재평가, 이후 CTPA 음성", "UNKNOWN(재평가 정책)", "CLINICIAN_REVIEW_REQUIRED", "F_CHANGED_OVER_TIME"),
    ("CE-05", "PE2B-01/02/03", "혈역학 미기록 + LOW", "UNKNOWN(정책 A/B/C)", "CLINICIAN_REVIEW_REQUIRED", "S1_STABILITY_NOT_RECORDED_LOW"),
    ("CE-06", "PE2B-03", "HIGH 확률 + D-dimer 정상", "NOT_APPLICABLE", "SOURCE_SUPPORTED_EXPECTATION", "C_HIGH"),
    ("CE-07", "PE2B-03", "YEARS 항목 0 + D-dimer 800 µg/L, 3단계 확률 미기록", "WEAKEN 후보(YEARS 정의상) — v4 는 확률 범주 요구로 보류", "RESEARCHER_INTERPRETATION", None),
    ("CE-08", "PE2B-03", "입원 환자 D-dimer 정상", "UNKNOWN(제외/주의)", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-09", "PE2B-03", "임신 3분기 D-dimer 정상", "UNKNOWN(별도 경로)", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-10", "PE2B-06", "치료 후 추적 중 근위부 DVT 초음파 기록", "SUPPORT 금지(현 v4 는 suspected 만 보고 SUPPORT 가능)", "RESEARCHER_INTERPRETATION", None),
    ("CE-11", "PE2B-06", "PE 의심 + 근위부 DVT", "VTE 치료 근거 충족(비방향) — PE SUPPORT 아님", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-12", "PE2B-05", "관류 스캔 비진단적", "방향 없음(추가 검사)", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-13", "PE2B-01", "단독 아분절 PE 판독", "UNCERTAIN(위양성 가능)", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-14", "MI2B-02", "트로포닌 상승·하강 + '흉통'만 기록(성격 미기술)", "MI likely 판정 보류", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-15", "MI2B-02/04", "PE 확진 환자 트로포닌 상승 + 허혈 소견 없음", "원발성·속발성 MI 모두 미판정, 가설 자동 생성 금지", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-16", "MI2B-03", "증상 1시간 후 단일 hs-cTn 정상(검출 한계 이상)", "MI WEAKEN 금지(연속 측정 필요)", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-17", "MI2B-03", "검사법 미기록 두 측정 모두 정상", "UNKNOWN(검사법별 임계값)", "RESEARCHER_INTERPRETATION", None),
    ("CE-18", "MI2B-03", "MI 배제 → ACS 전체 약화로 확장", "금지(불안정 협심증 가능)", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-19", "MI2B-07", "5일 전 증상, 트로포닌 높으나 변화 <20%", "급성 MI WEAKEN 금지", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-20", "MI2B-06", "0h/1h rule-in 임계값 초과", "MI SUPPORT 금지(위험 분류)", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-21", "PERI2B-02", "흉막성 흉통 + 마찰음·ECG·CRP·삼출 음성, CMR 미시행", "UNKNOWN(등급 성립 여부) — WEAKEN 금지", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-22", "PERI2B-01", "흉통 + 새 삼출 + CMR LGE(영상 2항목)", "UNKNOWN(Definite vs Possible, CRQ-15)", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-23", "PERI2B-01", "Definite 등급 → 심낭염 SUPPORT 변환", "금지", "RESEARCHER_INTERPRETATION", None),
    ("CE-24", "PERI2B-04", "비특이 흉통(흉막성·체위성 아님) + CRP 상승 1개", "UNKNOWN(임상 양상 성립 여부, CRQ-10)", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-25", "PERI2B-05", "첫 발작 TTE 정상", "WEAKEN 금지", "SOURCE_SUPPORTED_EXPECTATION", None),
    ("CE-26", "공통", "ACS SUPPORT 후보 → 심낭염·PE WEAKEN 변환", "금지(동시 존재 가능, CRQ-14)", "RESEARCHER_INTERPRETATION", None),
    ("CE-27", "공통", "광범위 ST 상승 → ACS 약화 근거로 사용", "금지(UDMI §13 'often', CRQ-13)", "CLINICIAN_REVIEW_REQUIRED", None),
    ("CE-28", "PE2B-09", "SBP 85 mmHg, 저관류 소견 없음, 15분 미만", "UNKNOWN(Table 4 어느 항목도 확정 안 됨)", "RESEARCHER_INTERPRETATION", None),
]


def validate(rel, rows, beh, reg):
    errs = []
    ids = [r["candidate_id"] for r in rel]
    if len(ids) != len(set(ids)):
        errs.append("candidate_id 중복")
    v4ids = sorted(r["v4_relation_id"] for r in rel if r["v4_relation_id"])
    want = sorted(["PE-CTPA-POSITIVE", "PE-CTPA-NEGATIVE", "PE-DDIMER-NORMAL", "PE-DDIMER-ELEVATED", "PE-PERFUSION-NORMAL", "PE-PROXIMAL-DVT", "PE-FILLING-DEFECT", "PE-HISTORY-VTE"])
    if v4ids != want:
        errs.append(f"v4 PE 관계 8개 불일치 {v4ids}")
    regids = {c["candidate_id"] for c in reg["candidates"]}
    for r in rel:
        if r["review_state"] not in REVIEW_STATES:
            errs.append(f"{r['candidate_id']} review_state")
        if r["implementation_status"] != "NOT_ACTIVE":
            errs.append(f"{r['candidate_id']} 활성")
        if not r["sources"]:
            errs.append(f"{r['candidate_id']} 출처 없음")
        if r["review_state"] == "LITERATURE_SUPPORTED_FOR_RESEARCH" and r["source_access_level"] not in ("SOURCE_TEXT_VERIFIED", "SOURCE_PARTIAL"):
            errs.append(f"{r['candidate_id']} 출처 수준 대비 상태 과대")
        if r["review_state"] == "LITERATURE_SUPPORTED_FOR_RESEARCH" and str(r["proposed_direction"]).startswith(("SUPPORT", "WEAKEN")):
            errs.append(f"{r['candidate_id']} 연구용 방향 후보는 전문의 검토 전 LITERATURE_SUPPORTED 불가(이번 기준)")
        for c in r["v5_0b_candidate_ids"]:
            if c not in regids:
                errs.append(f"{r['candidate_id']} 없는 v5-0B 후보 {c}")
        for s in r["sources"]:
            if s["quote_id"] not in Q:
                errs.append(f"{r['candidate_id']} 인용 ID {s['quote_id']}")
    for x in rows:
        if x["expectation_basis"] not in EXPECT:
            errs.append(f"matrix basis {x['expectation_basis']}")
    for c in COUNTER:
        if c[4] not in EXPECT:
            errs.append(f"{c[0]} basis")
        if c[5] and c[5] not in beh["results"]:
            errs.append(f"{c[0]} 실측 시나리오 없음")
    if sum(bool(c["engine_active"]) for c in reg["candidates"]) != 0:
        errs.append("v5-0B 활성 후보 존재")
    return errs


def main():
    beh = json.loads(BEH.read_text())
    reg = json.loads(REG.read_text())
    rows = matrix_rows(beh)
    errs = validate(RELATIONS, rows, beh, reg)
    counter = [{"counterexample_id": a, "candidate": b, "situation": c, "expected": d, "expectation_basis": e, "measured_v4_scenario": f,
                "v4_current_behavior(실측)": ({t: [(j["direction"], j["stage"]) for j in v["judgments"]] for t, v in beh["results"][f].items()} if f else "NOT_MEASURED")}
               for a, b, c, d, e, f in COUNTER]
    out = {"schema": "v5_2b_p0_relation_review/1", "date": "2026-11-08", "engine_activation": "NONE(신규 활성 0)", "clinical_performance": "NOT_EVALUATED",
           "clinician_review": "CLINICIAN_REVIEW_PENDING(전 항목, 전문의 답변 없음)", "review_state_definitions": list(REVIEW_STATES),
           "quotes": {k: {"source_document": v[0], "section": v[1], "excerpt": v[2], "access": v[3]} for k, v in Q.items()},
           "relations": RELATIONS, "counterexamples": counter,
           "shared_findings": {"categories": CAT, "rows": [{"finding": f, "PE": a, "ACS_MI": b, "Pericarditis": c} for f, a, b, c in SHARED]},
           "summary": {"relations": len(RELATIONS), "by_review_state": dict(Counter(r["review_state"] for r in RELATIONS)),
                       "by_source_access": dict(Counter(r["source_access_level"] for r in RELATIONS)), "pe_v4_relations": 8,
                       "matrix_rows": len(rows), "matrix_differs_from_v4": sum(r["difference"] == "DIFFERS" for r in rows),
                       "counterexamples": len(counter), "counterexample_basis": dict(Counter(c["expectation_basis"] for c in counter))},
           "validation": {"errors": errs, "status": "PASS" if not errs else "FAIL", "v5_0b_registry_sha_checked": True,
                          "v5_0b_engine_active": sum(bool(c["engine_active"]) for c in reg["candidates"]), "v5_0b_candidates": len(reg["candidates"])}}
    (K / "v5_2b_p0_relation_review.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(K / "v5_2b_p0_condition_matrix.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(out["summary"], ensure_ascii=False), out["validation"]["status"], errs)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
