"""v5-0 근거 레지스트리 생성기. 출처·후보·교차 매트릭스를 이 파일 한 곳에서 정의하고 JSON/CSV 로 내보낸다.
원칙: 원문에서 확인한 사실(source_fact)과 규칙화 해석(interpretation)을 분리. 확인 못 한 것은 추측하지 않고 상태로 남긴다.
어떤 후보도 추론 엔진에 등록하지 않는다(implementation_eligibility 는 모두 NOT_APPROVED)."""
import csv
import json
from pathlib import Path

H = Path(__file__).resolve().parents[1]
REVIEW_DATE = "2026-11-06"

# ---------------- 출처 ----------------
SOURCES = {
    "ESC2025_MYOPERI": {"title": "2025 ESC Guidelines for the management of myocarditis and pericarditis", "body": "European Society of Cardiology", "year": 2025,
                        "published": "2025-08-29 (online); Eur Heart J 46(40):3952-4041, 2025-10-21", "doi": "10.1093/eurheartj/ehaf192",
                        "urls": ["https://academic.oup.com/eurheartj/article/46/40/3952/8234479", "https://www.escardio.org/guidelines/clinical-practice-guidelines/all-esc-practice-guidelines/myocarditis-and-pericarditis"],
                        "access_level": "PARTIAL_BODY_TEXT", "access_method": "OUP 공식 본문 페이지를 WebFetch(요약 모델 경유 발췌)로 0~300,000자 구간 확인. 표·그림 이미지, 권고표 class/level 미확인",
                        "correction_notice": "읽은 구간에서 발견 안 됨(전수 확인 아님)", "user_listed": True},
    "UDMI5_2026": {"title": "Fifth Universal Definition of Myocardial Infarction (2026)", "body": "Joint ESC/ACC/AHA/WHF Task Force for the Universal Definition of Myocardial Infarction", "year": 2026,
                   "published": "2026-08-28; 동시 게재: Global Heart 21(1):64 (CC BY 4.0), Eur Heart J (10.1093/eurheartj/ehag101), Circulation (10.1161/CIR.0000000000001477), JACC 88:1314-1368 (10.1016/j.jacc.2026.07.025)",
                   "doi": "10.5334/gh.1578", "urls": ["https://globalheartjournal.com/articles/10.5334/gh.1578", "https://www.jacc.org/doi/full/10.1016/j.jacc.2026.07.025"],
                   "access_level": "FULL_TEXT", "access_method": "사용자 지정 JACC 링크는 403. 공식 동시 게재본(Global Heart, CC BY) HTML 전체를 내려받아 로컬에서 절 단위로 읽음. sha256 cf34fa00ac549cacec580c001385be4519dea060d79fcb196bafb421f99dbaa2. 그림(Figure 2~10) 이미지 내용은 캡션만",
                   "correction_notice": "본문에서 발견 안 됨", "user_listed": True},
    "ACC2025_ACS": {"title": "2025 ACC/AHA/ACEP/NAEMSP/SCAI Guideline for the Management of Patients With Acute Coronary Syndromes", "body": "ACC/AHA Joint Committee", "year": 2025,
                    "published": "2025-02-27 (online); J Am Coll Cardiol 85(22):2135-2237; Circulation 151(13):e771-e862", "doi": "10.1016/j.jacc.2024.11.009 / 10.1161/CIR.0000000000001309",
                    "urls": ["https://www.jacc.org/doi/10.1016/j.jacc.2024.11.009", "https://professional.heart.org/en/science-news/2025-guideline-for-the-management-of-patients-with-acute-coronary-syndromes"],
                    "access_level": "ABSTRACT_ONLY", "access_method": "JACC·Circulation·AHA 소개 페이지 모두 403(자동 접근 차단). Europe PMC 초록(PMID 40013746)만 확인. 본문 조건은 확인하지 않음",
                    "correction_notice": "확인 불가", "user_listed": True},
    "AHA2026_PE": {"title": "2026 AHA/ACC/ACCP/ACEP/CHEST/SCAI/SHM/SIR/SVM/SVN Guideline for the Evaluation and Management of Acute Pulmonary Embolism in Adults", "body": "AHA/ACC Joint Committee 외", "year": 2026,
                   "published": "2026-02-19 (online); J Am Coll Cardiol 87:1626-1710 (2026-04); 동시 게재 J Hosp Med (10.1002/jhm.70458)", "doi": "10.1016/j.jacc.2025.11.005",
                   "urls": ["https://www.jacc.org/doi/10.1016/j.jacc.2025.11.005", "https://professional.heart.org/en/science-news/2026-guideline-for-the-evaluation-and-management-of-acute-pulmonary-embolism-in-adults"],
                   "access_level": "ABSTRACT_ONLY", "access_method": "JACC·AHA·Wiley 모두 403. Europe PMC 초록(PMID 41712898)만 확인: de novo 지침, AHA/ACC Acute PE Clinical Categories 도입. 진단 알고리즘·조건 미확인",
                   "correction_notice": "확인 불가", "user_listed": True},
    "ESC2019_PE": {"title": "2019 ESC Guidelines for the diagnosis and management of acute pulmonary embolism", "body": "ESC (with ERS)", "year": 2019, "published": "Eur Heart J 41(4):543-603",
                   "doi": "10.1093/eurheartj/ehz405", "urls": ["https://academic.oup.com/eurheartj/article/41/4/543/5556136"],
                   "access_level": "PARTIAL_BODY_TEXT", "access_method": "OUP 본문을 WebFetch 로 확인(2026-11-05·06). 기존 P2 카탈로그 인용의 출처. 그림 4·5 는 캡션·각주만, 권고표 class/level 미확인",
                   "correction_notice": "확인 안 함", "user_listed": False},
    "ESC2023_ACS": {"title": "2023 ESC Guidelines for the management of acute coronary syndromes", "body": "ESC", "year": 2023, "published": "Eur Heart J 44(38):3720-3826", "doi": "10.1093/eurheartj/ehad191",
                    "urls": ["https://academic.oup.com/eurheartj/article/44/38/3720/7243210"], "access_level": "PARTIAL_BODY_TEXT",
                    "access_method": "사용자 지정 목록 밖 보조 공식 출처(ACC/AHA 2025 원문 접근 불가 보완). OUP 본문 0~200,000자 WebFetch 확인", "correction_notice": "확인 안 함", "user_listed": False},
    "GALLO2021": {"title": "Gallo, Valerio, Barco. The 2019 European guidelines on pulmonary embolism illustrated with the aid of an exemplary case report", "body": "Eur Heart J Case Rep", "year": 2021,
                  "published": "Eur Heart J Case Rep 5(2):ytaa542", "doi": "", "urls": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC7873787"], "access_level": "FULL_TEXT",
                  "access_method": "Europe PMC 전문 XML(기존 카탈로그 출처, 지침 요약 논문)", "correction_notice": "확인 안 함", "user_listed": False},
    "EXP01B_GRAPH": {"title": "MedMap EXP-01b 그래프(DisMech·HSDN 기반)", "body": "내부 자산", "year": 2026, "published": "-", "doi": "", "urls": [],
                     "access_level": "LOCAL_READ_ONLY", "access_method": "v3 EvidenceGraph 경유 읽기", "correction_notice": "-", "user_listed": False},
}

DEF = {"disease_subtype": "UNSPECIFIED", "diagnosis_episode_type": "ANY", "clinical_stage": "UNKNOWN_CONTEXT", "test_result_state": "", "required_conditions": None, "alternative_conditions": None,
       "exclusion_conditions": None, "time_scope": "", "interpretation_status": "INTERPRETATION_REVIEW_PENDING", "clinical_review_status": "CLINICAL_VALIDATION_PENDING",
       "implementation_eligibility": "NOT_APPROVED", "engine_status": "NOT_IMPLEMENTED", "integration_status": "NEEDS_CLINICAL_REVIEW", "priority": "PRIORITY_3", "notes": ""}


def A(key, *allowed):
    return {"op": "ATOM", "key": key, "allowed": list(allowed)}


def AND(*x):
    return {"op": "AND", "items": list(x)}


def OR(*x):
    return {"op": "OR", "items": list(x)}


def KOFN(k, *x):
    return {"op": "AT_LEAST_K", "k": k, "items": list(x)}       # v4 엔진에 없는 연산자(NEEDS_SCHEMA_EXTENSION 표시)


C = []


def cand(**kw):
    c = {**DEF, **kw}
    c["source_type"] = "OFFICIAL_GUIDELINE" if c["source_id"] not in ("EXP01B_GRAPH",) else "INTERNAL_ASSET"
    s = SOURCES[c["source_id"]]
    c.update(guideline_title=s["title"], guideline_year=s["year"], guideline_url=s["urls"][0] if s["urls"] else "")
    c["source_verified"] = {"FULL_TEXT": "SOURCE_VERIFIED_FULL_TEXT", "PARTIAL_BODY_TEXT": "SOURCE_VERIFIED_BODY_EXCERPT",
                            "ABSTRACT_ONLY": "ABSTRACT_ONLY_NOT_VERIFIED", "LOCAL_READ_ONLY": "INTERNAL_NOT_GUIDELINE"}[s["access_level"]] if not c.get("source_verified") else c["source_verified"]
    C.append(c)


# ================= PE =================
cand(candidate_id="PE5-01", disease_id="DX:Pulmonary embolism", disease_subtype="suspected high-risk PE", clinical_stage="SUSPECTED_ACUTE_PE_EVALUATION",
     finding_or_test="haemodynamic instability", test_result_state="PRESENT", evidence_category="DIAGNOSTIC_EVALUATION_CONDITION", direction_candidate="REVIEW_REQUIRED",
     required_conditions=OR(A("systolic_bp_lt_90_or_vasopressor", True), A("end_organ_hypoperfusion", True)), exclusion_conditions=None,
     source_id="ESC2019_PE", guideline_section="Table 4; §7.1 Figure 4·5 captions", table_or_figure="Table 4, Figure 4, Figure 5",
     source_locator="Table 4 'Definition of haemodynamic instability, which delineates acute high-risk pulmonary embolism'; Figure 5 caption 'without haemodynamic instability'",
     source_fact="Table 4 정의 항목에 SBP<90 mmHg 또는 승압제 필요, 말단 장기 저관류가 있음(발췌 확인). Figure 5(D-dimer·CTPA 알고리즘)는 혈역학 불안정이 없는 의심 환자 대상. Table 4 의 세 번째 항목(심정지 등)은 이번 발췌에 없음",
     interpretation="혈역학 불안정은 Figure 5 기반 관계(CTPA 음성·양성, D-dimer 정상)의 적용 범위 조건. 상태 미확인 시 처리 방법은 원문에서 확인 못 함",
     integration_status="NEEDS_CONTEXT_EXTRACTION", priority="PRIORITY_2",
     notes="v4 는 '명시된 경우만 차단(BLOCK_ONLY_IF_TRUE)'. 감사 결과 정당화 불충분(PE 감사 문서 참조). Table 4 전체 항목 미확인")
cand(candidate_id="PE5-02", disease_id="DX:Pulmonary embolism", disease_subtype="high-risk PE", clinical_stage="SUSPECTED_ACUTE_PE_EVALUATION", finding_or_test="echocardiography RV dysfunction",
     test_result_state="PRESENT", evidence_category="DIAGNOSTIC_FINDING_CONDITIONAL", direction_candidate="SUPPORT",
     required_conditions=AND(A("haemodynamic_instability", True), A("clinical_phase", "SUSPECTED_ACUTE_PE_EVALUATION"), A("ctpa_immediately_available_or_feasible", False)),
     source_id="ESC2019_PE", guideline_section="§7.1 Figure 4 footnote d", table_or_figure="Figure 4",
     source_locator="Figure 4 footnote d 'echocardiographic findings of RV dysfunction confirm high-risk PE and emergency reperfusion therapy is recommended'",
     source_fact="불안정 의심 고위험 PE 알고리즘 각주에서 RV 기능장애 소견이 고위험 PE 를 확인한다고 기술",
     interpretation="CTPA 즉시 불가 조건은 Figure 4 흐름(이미지)에서 온 추정 — 원문 흐름도 미확인. SUPPORT 의 대상은 '고위험 PE 치료 결정' 맥락",
     priority="PRIORITY_3", notes="RV 기능장애는 다른 원인도 가능. 흐름도 원문 확인 전 사용 금지")
cand(candidate_id="PE5-03", disease_id="DX:Pulmonary embolism", clinical_stage="SUSPECTED_ACUTE_PE_EVALUATION", finding_or_test="D-dimer (hospitalized patient)", test_result_state="NORMAL",
     evidence_category="DIAGNOSTIC_EVALUATION_CONDITION", direction_candidate="REVIEW_REQUIRED", exclusion_conditions=A("care_setting", "INPATIENT"),
     source_id="ESC2019_PE", guideline_section="§7.1.2.1; Figure 5 legend", table_or_figure="Figure 5",
     source_locator="'It is also less useful in hospitalized patients because the number that needs to be tested...'; Figure 5 legend 'plasma D-dimer measurement is of limited use in suspected PE occurring in hospitalized patients'",
     source_fact="입원 환자에서 D-dimer 유용성이 제한적", interpretation="'제한적'이 적용 제외인지 주의 표시인지 원문만으로 결정 불가", priority="PRIORITY_2",
     integration_status="NEEDS_CONTEXT_EXTRACTION", notes="기존 PE-DDIMER-NORMAL 에 반영 안 됨")
cand(candidate_id="PE5-04", disease_id="DX:Pulmonary embolism", clinical_stage="SUSPECTED_ACUTE_PE_EVALUATION", finding_or_test="D-dimer (pregnancy)", test_result_state="NORMAL",
     evidence_category="DIAGNOSTIC_EVALUATION_CONDITION", direction_candidate="REVIEW_REQUIRED", required_conditions=A("pregnancy_adapted_algorithm", True),
     source_id="ESC2019_PE", guideline_section="§9.2.1", table_or_figure="", source_locator="'D-dimer levels continuously increase during pregnancy'; pregnancy-adapted YEARS algorithm",
     source_fact="임신 중 D-dimer 상승, 임신 적응 YEARS 알고리즘 연구 기술", interpretation="임신 환자는 별도 경로 필요. 조건 상세 미확인", priority="PRIORITY_3",
     integration_status="NEEDS_SCHEMA_EXTENSION", notes="기존 카탈로그에 임신 조건 없음")
cand(candidate_id="PE5-05", disease_id="DX:Pulmonary embolism", clinical_stage="ANY", finding_or_test="AHA/ACC Acute PE Clinical Categories", evidence_category="RISK_STRATIFICATION",
     direction_candidate="RISK_STRATIFICATION_ONLY", source_id="AHA2026_PE", guideline_section="Abstract", table_or_figure="", source_locator="Abstract: 'introduction of the AHA/ACC Acute Pulmonary Embolism Clinical Categories'",
     source_fact="2026 지침이 중증도·예후 분류(Clinical Categories)를 도입", interpretation="진단 방향 관계 아님. 범주 정의 미확인", priority="PRIORITY_3", integration_status="UNSUPPORTED_BY_CURRENT_ENGINE",
     notes="원문 접근 불가(403). 범주 정의 확인 전 사용 금지")
cand(candidate_id="PE5-06", disease_id="DX:Pulmonary embolism", clinical_stage="RECURRENCE_EVALUATION", finding_or_test="imaging/D-dimer in suspected recurrent PE", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="INSUFFICIENT_SOURCE", source_id="ESC2019_PE", guideline_section="전체 검색", table_or_figure="", source_locator="읽은 구간에서 재발 PE 진단 문구 없음(§6.5 필터 적응증만)",
     source_fact="ESC 2019 읽은 범위에 재발 PE 진단 기준 없음. AHA 2026 원문 미확인", interpretation="재발 평가는 방향 판단 불가(현행 UNCERTAIN 유지 근거)", priority="PRIORITY_3",
     integration_status="NEEDS_CLINICAL_REVIEW")
cand(candidate_id="PE5-07", disease_id="DX:Pulmonary embolism", clinical_stage="POST_TREATMENT_FOLLOWUP", finding_or_test="routine follow-up imaging", evidence_category="FOLLOWUP",
     direction_candidate="FOLLOWUP_RELATED", source_id="ESC2019_PE", guideline_section="§10; §12 key messages 8·10", table_or_figure="Figure 8",
     source_locator="'no routine follow-up CTPA imaging is needed in such patients treated for PE'; 'Follow-up imaging is not routinely recommended in an asymptomatic patient'",
     source_fact="치료 후 무증상 환자에게 정기 추적 영상 권고하지 않음", interpretation="추적 영상은 진단 알고리즘 범위 밖이라는 v2 P2 정책을 간접 지지. 과거 확진 반증 근거 아님",
     priority="PRIORITY_1", integration_status="READY_FOR_STRUCTURAL_INTEGRATION", interpretation_status="INTERPRETATION_REVIEW_PENDING")
cand(candidate_id="PE5-08", disease_id="DX:Pulmonary embolism", clinical_stage="ANY", finding_or_test="cardiac troponin elevation", test_result_state="ELEVATED", evidence_category="RISK_STRATIFICATION",
     direction_candidate="NON_DISCRIMINATING", source_id="UDMI5_2026", guideline_section="§6.1 Table 2", table_or_figure="Table 2",
     source_locator="Table 2 Mechanisms of acute myocardial injury: Haemodynamic stress — Acute pulmonary embolism",
     source_fact="급성 PE 는 급성 심근손상(트로포닌 상승)의 비허혈성 원인 중 하나", interpretation="트로포닌 상승은 PE 진단 방향 근거 아님. PE 에서의 예후 역할은 ESC 2019 §5 제목 수준만 확인",
     priority="PRIORITY_1", integration_status="READY_FOR_STRUCTURAL_INTEGRATION", notes="안전 가드(방향 금지)로만 사용 가능")

# ================= ACS / MI =================
INJ = A("acute_myocardial_injury", True)
ISCH = OR(A("ischaemic_symptoms", True), A("new_ischaemic_ecg_change", True), A("pathological_q_waves_new", True))
cand(candidate_id="ACS5-01", disease_id="V5:DX:ACUTE_MYOCARDIAL_INJURY", disease_subtype="acute myocardial injury", finding_or_test="cardiac troponin I/T serial",
     test_result_state="RISE_AND_OR_FALL_WITH_VALUE_ABOVE_SEX_SPECIFIC_99P_URL", evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="SUPPORT",
     required_conditions=AND(A("serial_troponin_rise_or_fall", True), A("value_above_sex_specific_99p_url", True)), source_id="UDMI5_2026", guideline_section="§6.1 Box 1", table_or_figure="Box 1",
     source_locator="Box 1 'Acute myocardial injury is defined as a rise and/or fall in cardiac troponin I or T with at least one value above the sex-specific 99th percentile URL.'",
     source_fact="급성 심근손상 정의", interpretation="이 관계의 대상은 MI 가 아니라 '급성 심근손상' 상태. MI 확진 근거로 쓰면 안 됨", priority="PRIORITY_2",
     integration_status="NEEDS_CONTEXT_EXTRACTION", notes="검사법·성별 기준값·연속 측정 시각이 필요. 현재 추출기는 단일 문장 수치 해석 안 함")
cand(candidate_id="ACS5-02", disease_id="V5:DX:MI", disease_subtype="any MI", finding_or_test="cardiac troponin elevation alone", test_result_state="ELEVATED", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="NON_DISCRIMINATING", source_id="UDMI5_2026", guideline_section="§5; §6.1; Table 2; Box 6", table_or_figure="Table 2, Box 6",
     source_locator="§5 'No single criterion can confirm the diagnosis of acute myocardial infarction'; Box 6 'elevated cardiac troponin concentrations are common in multiple conditions, such as sepsis, kidney disease, or stroke'",
     source_fact="트로포닌 단독으로 MI 확진 불가, 다수 질환에서 상승", interpretation="트로포닌 상승만으로 MI·ACS SUPPORT 금지(안전 가드)", priority="PRIORITY_1",
     integration_status="READY_FOR_STRUCTURAL_INTEGRATION", interpretation_status="INTERPRETATION_REVIEW_PENDING")
cand(candidate_id="ACS5-03", disease_id="V5:DX:MI_PRIMARY", disease_subtype="primary MI (likely)", finding_or_test="acute myocardial injury + ischaemic features", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="SUPPORT", required_conditions=AND(INJ, ISCH), exclusion_conditions=OR(A("alternative_acute_condition_trigger", True), A("cardiac_procedure_within_30d", True)),
     source_id="UDMI5_2026", guideline_section="§7.2.1 Box 3; Figure 2", table_or_figure="Box 3, Figure 2",
     source_locator="Box 3 'The diagnosis is likely in patients with acute myocardial injury ... when one or more clinical or electrocardiographic features are present'; §4 'no alternative acute condition or cardiac procedure has triggered the presentation'",
     source_fact="원발성 MI 가능성 높음 = 급성 심근손상 + (허혈 증상 OR 새 허혈성 ECG 변화 OR 병적 Q파) 중 1개 이상, 다른 급성 질환·시술 유발 없음",
     interpretation="SUPPORT 강도는 'likely'. 확진(ACS5-04)과 등급 구분 필요(v4 에 등급 없음)", priority="PRIORITY_2", integration_status="NEEDS_SCHEMA_EXTENSION",
     notes="'허혈 증상'의 판정 기준(§12)은 이번에 읽지 않음")
cand(candidate_id="ACS5-04", disease_id="V5:DX:MI_PRIMARY", disease_subtype="primary MI (confirmed)", finding_or_test="coronary/cardiac imaging", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="SUPPORT", required_conditions=AND(INJ, ISCH, OR(A("imaging_acute_coronary_pathology", True), A("new_rwma_or_loss_viable_myocardium_ischaemic_pattern", True))),
     source_id="UDMI5_2026", guideline_section="§7.2.1 Box 3", table_or_figure="Box 3",
     source_locator="Box 3 'The diagnosis is confirmed with one or more additional features on imaging: Identification of an acute coronary pathology ... Development of a new or presumed new regional wall motion abnormality ...'",
     source_fact="영상 소견으로 원발성 MI 확진", interpretation="Box 3 이 '확진'이라 명시. 영상 판독문 구조화 추출 필요", priority="PRIORITY_2", integration_status="NEEDS_CONCEPT_LINKING",
     notes="영상·관상동맥조영 시행 불가 시 임상 평가만으로 최종 진단 가능(Figure 2 각주 d) — 별도 경로")
cand(candidate_id="ACS5-05", disease_id="V5:DX:MI_SECONDARY", disease_subtype="secondary MI", finding_or_test="acute myocardial injury in alternative acute condition", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="REVIEW_REQUIRED", required_conditions=AND(INJ, A("alternative_acute_condition_supply_demand", True), ISCH),
     alternative_conditions=OR(A("known_cad", True), A("strong_clinical_suspicion_extent_ischaemia", True)),
     source_id="UDMI5_2026", guideline_section="§7.2.2 Box 4", table_or_figure="Box 4",
     source_locator="Box 4 considered/likely/confirmed 3단계; confirmed: obstructive CAD ≥70% (or ≥50% flow-limiting) without acute coronary pathology, or new RWMA/absence of viable myocardium",
     source_fact="속발성 MI 는 고려-가능-확진 3단계 기준", interpretation="PE 같은 다른 급성 질환에서 트로포닌 상승 시 속발성 MI 가 가설이 될 수 있음. '강한 임상 의심'은 규칙화 어려움",
     priority="PRIORITY_3", integration_status="NEEDS_SCHEMA_EXTENSION", notes="PE 와 동시 진단 가능성 보존 필요")
cand(candidate_id="ACS5-06", disease_id="V5:DX:MI_PROCEDURE_RELATED", disease_subtype="procedure-related MI", finding_or_test="coronary complication within 30 d of cardiac procedure",
     evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="REVIEW_REQUIRED", source_id="UDMI5_2026", guideline_section="§7.2.3 Box 5", table_or_figure="Box 5",
     source_locator="Table 1 / Box 5", source_fact="시술 30일 내 관상동맥 합병증 + 급성 손상 + 특징 1개(조건에 따라 2개)", interpretation="v5 범위 밖(시술 맥락 미지원)", priority="PRIORITY_3",
     integration_status="UNSUPPORTED_BY_CURRENT_ENGINE")
cand(candidate_id="ACS5-07", disease_id="V5:DX:CHRONIC_MYOCARDIAL_INJURY", finding_or_test="persistently elevated troponin in stable setting", test_result_state="ELEVATED_STABLE",
     evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="REVIEW_REQUIRED", required_conditions=AND(A("troponin_values_above_url_count_ge2", True), A("stable_clinical_setting", True)),
     source_id="UDMI5_2026", guideline_section="§6.2 Box 2", table_or_figure="Box 2",
     source_locator="Box 2 'Chronic myocardial injury is considered if two or more cardiac troponin I or T values are above the sex-specific 99th percentile URL when testing is performed in a stable clinical setting'; §6.2 '<20% ... simply based on the analytical imprecision'",
     source_fact="만성 손상 정의. 20% 미만 변화는 만성 시사이나 분석 부정확도 기반 기준", interpretation="급성 MI 에 대한 WEAKEN 근거로 쓰면 안 됨(늦은 내원 MI 가 비슷하게 보임, §14.1.4)",
     priority="PRIORITY_3", integration_status="NEEDS_CONTEXT_EXTRACTION")
cand(candidate_id="ACS5-08", disease_id="V5:DX:UNSTABLE_ANGINA", disease_subtype="unstable angina", finding_or_test="ischaemic symptoms with MI excluded by serial troponin", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="SUPPORT", required_conditions=AND(A("new_rest_or_minimal_exertion_ischaemic_symptoms_or_crescendo", True), A("mi_excluded_by_serial_troponin", True)),
     source_id="UDMI5_2026", guideline_section="§10", table_or_figure="", source_locator="§10 'a diagnosis of unstable angina should be considered if myocardial infarction is excluded through serial cardiac troponin measurements ... confirmed if atherothrombosis or an alternative acute coronary pathology is identified on coronary angiography'",
     source_fact="불안정 협심증은 연속 트로포닌으로 MI 배제 + 허혈 증상일 때 고려, 관상동맥 병변 확인 시 확진", interpretation="'고려(consider)' 수준의 SUPPORT. 증상 분류 추출 필요",
     priority="PRIORITY_3", integration_status="NEEDS_CONTEXT_EXTRACTION", notes="ESC 2023 §2.1 정의와 일치(급성 심근세포 손상 없음)")
cand(candidate_id="ACS5-09", disease_id="V5:DX:MI", disease_subtype="acute MI", finding_or_test="no acute myocardial injury on adequately timed serial troponin", test_result_state="NO_RISE_FALL_ABOVE_URL",
     evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="WEAKEN", required_conditions=AND(A("serial_troponin_done", True), A("sampling_not_too_early_after_onset", True), A("sex_specific_url_known", True)),
     exclusion_conditions=OR(A("recurrent_or_persistent_ischaemic_symptoms", True), A("late_presentation_days", True)),
     source_id="UDMI5_2026", guideline_section="§5; Box 6; §14.1.4", table_or_figure="Box 6",
     source_locator="§5 'The clinical diagnosis of myocardial infarction requires evidence of acute myocardial injury'; Box 6 'serial cardiac troponin testing is necessary' (early presenters), 'serial cardiac troponin testing is needed prior to excluding myocardial infarction' (recurrent/persistent symptoms)",
     source_fact="MI 진단에는 급성 심근손상이 필수. 조기 내원·지속 증상은 연속 측정 필요", interpretation="급성 손상 부재가 확인되면 MI 기준 미충족 → MI 가설 약화. ACS 전체 약화 아님(불안정 협심증 가능)",
     priority="PRIORITY_2", integration_status="NEEDS_CONTEXT_EXTRACTION", notes="'너무 이른 채혈' 시간 기준은 원문에서 수치로 확인 못 함(§14.1.4 는 3시간 이내 변화가 작다고만 기술)")
cand(candidate_id="ACS5-10", disease_id="V5:DX:NSTEMI", finding_or_test="hs-cTn ESC 0h/1h or 0h/2h algorithm rule-out", test_result_state="RULE_OUT",
     evidence_category="DIAGNOSTIC_EVALUATION_CONDITION", direction_candidate="WEAKEN", required_conditions=AND(A("working_dx_not_stemi", True), A("validated_assay_specific_algorithm", True)),
     source_id="ESC2023_ACS", guideline_section="§3.3.4, §3.3.4.1, Figure 6", table_or_figure="Figure 6",
     source_locator="'The NPV for MI in patients assigned to the \"rule-out\" pathway has exceeded 99%'; 'The cut-off concentrations within the 0 h/1 h and 0 h/2 h algorithms are assay specific'",
     source_fact="rule-out 경로의 MI 음성예측도 >99%, 절단값은 검사법별", interpretation="UDMI5 §14.1.5 는 이 임계값이 위험 분류용이며 최종 진단 정의가 아님을 명시 → WEAKEN 해석은 검토 필요",
     priority="PRIORITY_3", integration_status="NEEDS_CONTEXT_EXTRACTION", notes="보조 출처. 증상 발생 후 시간 조건(Figure 6 각주)은 미확인")
cand(candidate_id="ACS5-11", disease_id="V5:DX:NSTEMI", finding_or_test="hs-cTn 0h/1h rule-in", test_result_state="RULE_IN", evidence_category="RISK_STRATIFICATION",
     direction_candidate="RISK_STRATIFICATION_ONLY", source_id="UDMI5_2026", guideline_section="§14.1.5", table_or_figure="",
     source_locator="§14.1.5 'these thresholds are used for risk stratification, rather than to define myocardial injury and confirm a final diagnosis of myocardial infarction'; ESC2023 §3.3.4.1 PPV ~70–75%",
     source_fact="rule-in 임계값은 위험 분류용, MI 확진 아님", interpretation="rule-in 을 MI SUPPORT 로 쓰지 않음(안전 가드)", priority="PRIORITY_1", integration_status="READY_FOR_STRUCTURAL_INTEGRATION")
cand(candidate_id="ACS5-12", disease_id="V5:DX:STEMI_WORKING", disease_subtype="working diagnosis STEMI / acute coronary occlusion", finding_or_test="ECG ST-segment elevation",
     test_result_state="NEW_J_POINT_STE_2_CONTIGUOUS_LEADS_ABOVE_THRESHOLD", evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="SUPPORT",
     required_conditions=AND(A("new_j_point_ste_two_contiguous_leads_meeting_sex_age_threshold", True)), exclusion_conditions=OR(A("lvh", True), A("lbbb", True)),
     source_id="UDMI5_2026", guideline_section="§13 Table 5; Figure 2 footnote b", table_or_figure="Table 5, Figure 2",
     source_locator="§13 '≥2.5 mm in men <40 years, ≥2 mm in men ≥40 years, or ≥1.5 mm in women regardless of age in leads V2–V3; and/or ≥1 mm in all other leads, in the absence of left ventricular hypertrophy or left bundle branch block'; Figure 2 b 'For patients with a working diagnosis of STEMI, acute myocardial injury is necessary to confirm the final diagnosis'",
     source_fact="STEMI 작업 진단 ECG 기준(ESC 2023 §3.2.1 도 같은 수치)", interpretation="SUPPORT 대상은 '작업 진단 STEMI'. 최종 MI 는 급성 손상 필요. ST 상승은 비특이적(심낭염·PE 등)",
     priority="PRIORITY_2", integration_status="NEEDS_CONTEXT_EXTRACTION", notes="ECG 측정값·유도 추출기 없음")
cand(candidate_id="ACS5-13", disease_id="V5:DX:MI", disease_subtype="recurrent MI", clinical_stage="RECURRENCE_EVALUATION", finding_or_test="serial troponin within first month after index MI",
     test_result_state="RISING", evidence_category="DIAGNOSTIC_FINDING_CONDITIONAL", direction_candidate="REVIEW_REQUIRED", time_scope="index MI 후 1개월 이내",
     source_id="UDMI5_2026", guideline_section="§16.1", table_or_figure="Table 4",
     source_locator="§16.1 'cardiac troponin levels often remain elevated for weeks, so serial measurements are key, as rising values suggest recurrence'; 'Coronary angiography is often required to confirm recurrent myocardial infarction'",
     source_fact="재발 MI: 상승 추세가 재발 시사, 확진엔 조영술이 흔히 필요, 증상은 심낭염 등 합병증일 수 있음", interpretation="'suggest' 수준. 에피소드 구분(지표 MI vs 재발) 필요",
     priority="PRIORITY_3", integration_status="NEEDS_SCHEMA_EXTENSION")
cand(candidate_id="ACS5-14", disease_id="V5:DX:MINOCA_WORKING", finding_or_test="myocardial injury with non-obstructive coronary arteries", evidence_category="ASSOCIATION",
     direction_candidate="REVIEW_REQUIRED", source_id="UDMI5_2026", guideline_section="§11", table_or_figure="",
     source_locator="§4 'The definition of MINOCA is updated to ‘myocardial injury with non-obstructive coronary arteries’ in recognition that this is a working rather than final diagnosis'",
     source_fact="MINOCA 는 작업 진단이며 많은 경우 심근염·타코츠보·PE 등으로 최종 진단", interpretation="최종 진단으로 다루면 안 됨", priority="PRIORITY_3", integration_status="NEEDS_SCHEMA_EXTENSION")
cand(candidate_id="ACS5-15", disease_id="V5:DX:ACS", finding_or_test="ACC/AHA 2025 ACS guideline diagnostic recommendations", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="INSUFFICIENT_SOURCE", source_id="ACC2025_ACS", guideline_section="본문 미확인", table_or_figure="", source_locator="Abstract only (PMID 40013746)",
     source_fact="초록: 2013 STEMI·2014 NSTE-ACS 지침 등을 대체, UA·NSTEMI·STEMI 급성기 관리", interpretation="본문 진단·평가 권고 미확인 → 후보 생성 불가", priority="PRIORITY_3",
     integration_status="NEEDS_CLINICAL_REVIEW", notes="원문 접근(기관 구독·수동 다운로드) 후 재검토 필요")

# ================= Pericarditis =================
CRIT = [A("pericardial_rub", True), A("pr_depression_or_widespread_ste", True), A("crp_elevated", True), A("new_or_worsening_pericardial_effusion", True), A("cmr_pericardial_oedema_or_lge", True)]
cand(candidate_id="PERI5-01", disease_id="DX:Pericarditis", disease_subtype="acute pericarditis (definite)", finding_or_test="clinical presentation + additional criteria count", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="SUPPORT", required_conditions=AND(A("pericarditis_clinical_presentation", True), KOFN(2, *CRIT)), source_id="ESC2025_MYOPERI", guideline_section="§3.3.2; Table 4", table_or_figure="Table 4",
     source_locator="Table 4 pericarditis column 'Definite: Clinical presentation with >1 additional criterion'; additional criteria: 'Pericardial rubs'; 'PR depression, widespread ST-segment elevation'; 'C-reactive protein elevation'; 'New or worsening pericardial effusion'; 'Pericardial oedema and/or LGE (CMR findings)'",
     source_fact="확정 = 임상 양상 + 추가 기준 2개 이상", interpretation="'임상 양상'의 정확한 정의 문구는 이번 발췌에서 확인 못 함(흉통으로 단정 금지). k-of-n 연산 필요",
     priority="PRIORITY_2", integration_status="NEEDS_SCHEMA_EXTENSION", notes="v4 엔진에 AT_LEAST_K 없음(OR-of-AND 로 전개 가능: C(5,2)=10 경로)")
cand(candidate_id="PERI5-02", disease_id="DX:Pericarditis", disease_subtype="acute pericarditis (possible)", finding_or_test="clinical presentation + exactly 1 additional criterion", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="SUPPORT", required_conditions=AND(A("pericarditis_clinical_presentation", True), {"op": "EXACTLY_K", "k": 1, "items": CRIT}),
     source_id="ESC2025_MYOPERI", guideline_section="Table 4", table_or_figure="Table 4", source_locator="Table 4 'Possible: Clinical presentation with 1 additional criterion'",
     source_fact="가능 = 임상 양상 + 추가 기준 1개", interpretation="'가능' 등급. 나머지 기준이 UNKNOWN 이면 '가능 이상(확정 미결)'으로 남겨야 함", priority="PRIORITY_2", integration_status="NEEDS_SCHEMA_EXTENSION")
cand(candidate_id="PERI5-03", disease_id="DX:Pericarditis", disease_subtype="acute pericarditis (unlikely/rejected)", finding_or_test="clinical presentation without any additional criterion", evidence_category="DIAGNOSTIC_CRITERION",
     direction_candidate="WEAKEN", required_conditions=AND(A("pericarditis_clinical_presentation", True), {"op": "EXACTLY_K", "k": 0, "items": CRIT}),
     source_id="ESC2025_MYOPERI", guideline_section="Table 4", table_or_figure="Table 4", source_locator="Table 4 'Unlikely/rejected: Only clinical presentation without additional criteria'",
     source_fact="임상 양상만 있고 추가 기준 없으면 가능성 낮음/배제", interpretation="5개 기준 모두 FALSE 로 확인돼야 함(UNKNOWN 은 FALSE 아님). CMR 미시행·정상 TTE(40–50%) 문제로 실제 적용 범위 좁음",
     priority="PRIORITY_3", integration_status="NEEDS_CLINICAL_REVIEW", notes="'기준 평가 완료'의 최소 범위 전문의 확인 필요")
for i, (name, loc, fact) in enumerate([("pericardial friction rub", "§3.3.2 'a pericardial friction rub (≤33% of cases)'", "추가 기준 1개, 빈도 ≤33%"),
                                       ("PR depression / widespread ST elevation", "Table 4; §3.3.2 'ECG changes imply concomitant inflammation of the myocardium'", "추가 기준 1개. ECG 변화는 심근 동반 염증 시사"),
                                       ("C-reactive protein elevation", "§3.3.2 'C-reactive protein (79%–90%)'; Table 4", "추가 기준 1개"),
                                       ("new or worsening pericardial effusion", "§5.5.2 'the presence of new or worsening PEff is a diagnostic criterion for pericarditis'", "추가 기준 1개, 대개 경미(최대 60%)"),
                                       ("CMR pericardial oedema and/or LGE", "§3.3.2; §5.6 'CMR detects thickening, oedema, and LGE of the pericardium'", "추가 기준 1개(2015 대비 신규)")], start=4):
    cand(candidate_id=f"PERI5-{i:02d}", disease_id="DX:Pericarditis", finding_or_test=name, test_result_state="PRESENT", evidence_category="DIAGNOSTIC_CRITERION",
         direction_candidate="CRITERION_COMPONENT", source_id="ESC2025_MYOPERI", guideline_section="Table 4", table_or_figure="Table 4", source_locator=loc, source_fact=fact,
         interpretation="단독 SUPPORT 금지. PERI5-01~03 의 개수 계산에만 사용", priority="PRIORITY_2", integration_status="NEEDS_CONCEPT_LINKING")
cand(candidate_id="PERI5-09", disease_id="DX:Pericarditis", finding_or_test="normal transthoracic echocardiogram", test_result_state="NORMAL", evidence_category="DIAGNOSTIC_FINDING_CONDITIONAL",
     direction_candidate="NON_DISCRIMINATING", source_id="ESC2025_MYOPERI", guideline_section="§5.5.2", table_or_figure="",
     source_locator="§5.5.2 'Acute pericarditis patients may have a normal-appearing TTE (40%–50% of cases in first episodes)'", source_fact="첫 발작의 40–50% 에서 TTE 정상",
     interpretation="정상 TTE 를 심낭염 WEAKEN 으로 쓰면 안 됨(안전 가드)", priority="PRIORITY_1", integration_status="READY_FOR_STRUCTURAL_INTEGRATION")
cand(candidate_id="PERI5-10", disease_id="DX:Pericarditis", disease_subtype="myopericarditis / perimyocarditis", finding_or_test="troponin elevation in pericarditis", test_result_state="ELEVATED",
     evidence_category="SUBTYPE_CLASSIFICATION", direction_candidate="NON_DISCRIMINATING", required_conditions=None,
     alternative_conditions=OR(AND(A("lv_function_new_impairment", False)), AND(A("lv_function_new_impairment", True))),
     source_id="ESC2025_MYOPERI", guideline_section="§4.4.1; Table 3 footnotes a·b", table_or_figure="Table 3",
     source_locator="§4.4.1 'troponin may be elevated in 20%–30% of cases, due to concomitant myocarditis (myopericarditis)'; Table 3 a 'without newly developed regional or global impairment of left ventricular function', b 'with newly developed ...'",
     source_fact="트로포닌은 심낭염 진단 기준이 아님. 심근 침범 시 상승, 좌심실 기능 새 장애 유무로 myopericarditis/perimyocarditis 구분", interpretation="심낭염 방향 근거 아님. 하위형 분류 근거",
     priority="PRIORITY_2", integration_status="NEEDS_SCHEMA_EXTENSION")
cand(candidate_id="PERI5-11", disease_id="DX:Pericarditis", finding_or_test="time course (acute/subacute/chronic/incessant/recurrent)", evidence_category="DIAGNOSIS_EPISODE_DEFINITION",
     direction_candidate="FOLLOWUP_RELATED", time_scope="acute ≤4주; subacute >1개월·<3개월; chronic >3개월; recurrent = 임상적 관해 후 새 증상·활성",
     source_id="ESC2025_MYOPERI", guideline_section="§4.1, §4.4.1–4.4.3, Table 3", table_or_figure="Table 3",
     source_locator="§4.4.1 'an onset of ≤4 weeks'; §4.4.2 '>1 month and <3 months'; §4.4.3 '>3 months'; Table 3 recurrent 'New symptoms or disease activity after clinical remission'",
     source_fact="경과별 정의", interpretation="에피소드 구분 규칙으로 사용 가능(방향 관계 아님)", priority="PRIORITY_2", integration_status="NEEDS_SCHEMA_EXTENSION")
cand(candidate_id="PERI5-12", disease_id="DX:Pericarditis", finding_or_test="ACS as main differential", evidence_category="DIFFERENTIAL", direction_candidate="ASSOCIATION_ONLY",
     source_id="ESC2025_MYOPERI", guideline_section="§4.5; §5.11", table_or_figure="",
     source_locator="§5.11 'ACS is the main differential diagnosis for IMPS'; 'ACS should be ruled out according to current guidelines'; §4.5 differentiate from 'ACS, congestive HF, pneumonia with pleuritis, pulmonary embolism'",
     source_fact="ACS 가 주요 감별진단, PE 도 감별 대상", interpretation="감별 관계(DIFFERENTIAL_OF). 한 질환 SUPPORT 를 다른 질환 WEAKEN 으로 바꾸는 근거 아님", priority="PRIORITY_1",
     integration_status="READY_FOR_STRUCTURAL_INTEGRATION")
cand(candidate_id="PERI5-13", disease_id="DX:Pericarditis", finding_or_test="EXP-01b RULE:PERI-CRIT-2of4", evidence_category="DIAGNOSTIC_CRITERION", direction_candidate="REVIEW_REQUIRED",
     source_id="EXP01B_GRAPH", guideline_section="-", table_or_figure="-", source_locator="RULE:PERI-CRIT-2of4 (DisMech + PMID:38804758)",
     source_fact="기존 그래프 규칙은 '4개 중 2개' 구조", interpretation="2025 ESC 기준(임상 양상 + CRP·CMR 포함 5개 추가 기준, 확정/가능 등급)과 다름 → 방향 판단에 사용 금지, 2025 기준으로 대체 검토",
     priority="PRIORITY_2", integration_status="NEEDS_CLINICAL_REVIEW", source_verified="INTERNAL_NOT_GUIDELINE")
cand(candidate_id="PERI5-14", disease_id="DX:Pericarditis", finding_or_test="high-risk features", evidence_category="RISK_STRATIFICATION", direction_candidate="RISK_STRATIFICATION_ONLY",
     source_id="ESC2025_MYOPERI", guideline_section="Figure 7; Table 7", table_or_figure="Table 7 (이미지, 미확인)", source_locator="Figure 7 footnote b 'a high-risk patient must be admitted to hospital'",
     source_fact="고위험 환자 입원 권고, 고위험 인자 목록(Table 7)은 이미지라 미확인", interpretation="진단 방향 아님", priority="PRIORITY_3", integration_status="UNSUPPORTED_BY_CURRENT_ENGINE")

# ================= 교차 매트릭스 =================
M = []


def row(finding, disease, rel, direction, context, cond, meaning, specific, also, src, loc, status):
    M.append({"finding": finding, "disease": disease, "relation_type": rel, "direction_candidate": direction, "applicable_context": context, "required_conditions": cond,
              "meaning_in_disease": meaning, "disease_specific": specific, "also_seen_in": also, "source_id": src, "source_locator": loc,
              "source_verified": SOURCES[src]["access_level"] if src in SOURCES else "NONE", "review_status": status})


U = "UNKNOWN"
for f, pe, acs, peri in [
    ("chest pain", (U, "ASSOCIATION_ONLY", "기존 그래프 연관만", "EXP01B_GRAPH", "SUGGESTS(DisMech/HSDN)"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "허혈 증상은 MI 기준 구성요소(Box 3) — 흉통 특성 판정 필요", "UDMI5_2026", "Box 3; §12(미독)"),
     ("CRITERION_COMPONENT", "REVIEW_REQUIRED", "'임상 양상'의 정확한 정의 미확인", "ESC2025_MYOPERI", "Table 4")),
    ("dyspnoea", (U, "ASSOCIATION_ONLY", "기존 그래프 연관만", "EXP01B_GRAPH", "SUGGESTS"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "§12 미독"),
     (U, "ASSOCIATION_ONLY", "기존 그래프 연관만", "EXP01B_GRAPH", "SUGGESTS")),
    ("cardiac troponin elevation", ("RISK_STRATIFICATION", "NON_DISCRIMINATING", "급성 심근손상의 비허혈성 원인 중 하나(PE)", "UDMI5_2026", "Table 2"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "급성 손상(상승·하강 + 성별 99th 초과)은 MI 필수 구성요소. 단독 확진 불가", "UDMI5_2026", "Box 1, §5, Box 6"),
     ("SUBTYPE_CLASSIFICATION", "NON_DISCRIMINATING", "진단 기준 아님. 20–30% 상승은 심근 침범(myopericarditis)", "ESC2025_MYOPERI", "§4.4.1, Table 3")),
    ("ST-segment elevation", ("ASSOCIATION", "NON_DISCRIMINATING", "PE 에서도 ST 상승 가능(UDMI §13 비특이 목록)", "UDMI5_2026", "§13"),
     ("DIAGNOSTIC_CRITERION", "SUPPORT", "새 J점 ST 상승(성별·연령 기준, 연속 2유도, LVH·LBBB 없음)은 작업 진단 STEMI. 최종 MI 는 급성 손상 필요. 국소+대측 하강이 전형", "UDMI5_2026", "§13 Table 5, Figure 2 b"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "광범위 ST 상승·PR 하강은 추가 기준 1개. 심낭염 ST 상승은 흔히 광범위·대측 변화 없음(UDMI §13)", "ESC2025_MYOPERI", "Table 4; UDMI5 §13")),
    ("CTPA report of PE (segmental or more proximal)", ("DIAGNOSTIC_FINDING_CONDITIONAL", "SUPPORT", "기존 PE-CTPA-POSITIVE(조건부)", "ESC2019_PE", "Figure 5 footnote d"),
     (U, "UNKNOWN", "ACS 근거 아님(지침이 다루지 않음). 자동 WEAKEN 금지", "UDMI5_2026", "-"), (U, "UNKNOWN", "자동 WEAKEN 금지", "ESC2025_MYOPERI", "-")),
    ("normal D-dimer", ("DIAGNOSTIC_FINDING_CONDITIONAL", "WEAKEN", "기존 PE-DDIMER-NORMAL(단계·임상확률·검사법·기준 필요)", "ESC2019_PE", "§4.4"),
     (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"), (U, "UNKNOWN", "확인 안 함", "ESC2025_MYOPERI", "-")),
    ("elevated D-dimer", ("DIAGNOSTIC_FINDING_CONDITIONAL", "NO_CLEAR_EFFECT", "확인 근거 아님", "ESC2019_PE", "§4.4"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"),
     (U, "UNKNOWN", "확인 안 함", "ESC2025_MYOPERI", "-")),
    ("normal perfusion scan", ("DIAGNOSTIC_FINDING_CONDITIONAL", "WEAKEN", "기존 PE-PERFUSION-NORMAL(의심 평가 단계)", "ESC2019_PE", "§4.6"),
     (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"), (U, "UNKNOWN", "확인 안 함", "ESC2025_MYOPERI", "-")),
    ("new or worsening pericardial effusion", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"),
     ("ASSOCIATION", "NON_DISCRIMINATING", "MI 합병증 평가 대상(심초음파 항목)", "UDMI5_2026", "§15.2.1"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "추가 기준 1개. 경미한 경우가 많음", "ESC2025_MYOPERI", "§5.5.2, Table 4")),
    ("pericardial friction rub", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "추가 기준 1개(≤33%)", "ESC2025_MYOPERI", "§3.3.2, Table 4")),
    ("CRP elevation", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "추가 기준 1개(79–90%), 관해 평가에도 사용", "ESC2025_MYOPERI", "§3.3.2, §6.2.2.1")),
    ("CMR pericardial oedema / LGE", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"),
     ("CRITERION_COMPONENT", "CRITERION_COMPONENT", "추가 기준 1개(2025 신규)", "ESC2025_MYOPERI", "§5.6, Table 4")),
    ("echocardiographic RV dysfunction", ("DIAGNOSTIC_FINDING_CONDITIONAL", "REVIEW_REQUIRED", "불안정 의심 고위험 PE 에서 확인 근거(Figure 4 d), 흐름도 미확인", "ESC2019_PE", "Figure 4 d"),
     (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"), (U, "UNKNOWN", "확인 안 함", "ESC2025_MYOPERI", "-")),
    ("new regional wall motion abnormality (ischaemic pattern)", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"),
     ("DIAGNOSTIC_CRITERION", "SUPPORT", "급성 손상 + 허혈 소견과 함께 원발성 MI 확진 영상 소견", "UDMI5_2026", "Box 3"),
     ("SUBTYPE_CLASSIFICATION", "REVIEW_REQUIRED", "새 좌심실 기능 장애는 perimyocarditis 구분 기준", "ESC2025_MYOPERI", "Table 3 b")),
    ("normal transthoracic echocardiogram", (U, "UNKNOWN", "확인 안 함", "ESC2019_PE", "-"), (U, "UNKNOWN", "확인 안 함", "UDMI5_2026", "-"),
     ("DIAGNOSTIC_FINDING_CONDITIONAL", "NON_DISCRIMINATING", "첫 발작 40–50% 정상 → WEAKEN 금지", "ESC2025_MYOPERI", "§5.5.2")),
    ("follow-up imaging after treatment", ("FOLLOWUP", "FOLLOWUP_RELATED", "정기 추적 영상 비권고, 과거 확진 반증 아님", "ESC2019_PE", "§12 key message 10"),
     ("DIAGNOSTIC_FINDING_CONDITIONAL", "REVIEW_REQUIRED", "1개월 내 재발 MI 판단 시 잔존 이상과 구분 필요", "UDMI5_2026", "§16.1"),
     ("FOLLOWUP", "FOLLOWUP_RELATED", "CRP·CMR 로 관해 평가", "ESC2025_MYOPERI", "§6.2.2.1")),
]:
    for dz, (rel, direction, meaning, src, loc) in (("PE", pe), ("ACS_MI", acs), ("ACUTE_PERICARDITIS", peri)):
        row(f, dz, rel, direction, "", "", meaning, "NO" if direction in ("NON_DISCRIMINATING", "ASSOCIATION_ONLY") else "NOT_ASSESSED",
            "PE·ACS·심낭염 동시 존재 가능성 배제 안 함", src, loc, "UNKNOWN" if direction == U else "INTERPRETATION_REVIEW_PENDING")

out = {"schema_version": "v5-0-candidates-1", "review_date": REVIEW_DATE, "engine_registration": "NONE (모든 후보 NOT_IMPLEMENTED·NOT_APPROVED)",
       "field_definitions": {"candidate_id": "고유 ID", "disease_id": "기존 그래프 노드(DX:)가 있으면 그대로, 없으면 V5:DX: 임시 ID", "direction_candidate": "SUPPORT/WEAKEN 은 원문이 뒷받침할 때만. 그 외 NON_DISCRIMINATING, ASSOCIATION_ONLY, RISK_STRATIFICATION_ONLY, PROGNOSIS_ONLY, TREATMENT_RELATED, FOLLOWUP_RELATED, INSUFFICIENT_SOURCE, REVIEW_REQUIRED, CRITERION_COMPONENT(확장: 기준 구성요소, 단독 방향 금지)",
                             "required_conditions/alternative_conditions/exclusion_conditions": "v4 logic 과 같은 ATOM/AND/OR. AT_LEAST_K·EXACTLY_K 는 v4 미지원(스키마 확장 필요)", "source_verified": "SOURCE_VERIFIED_FULL_TEXT / SOURCE_VERIFIED_BODY_EXCERPT / ABSTRACT_ONLY_NOT_VERIFIED / INTERNAL_NOT_GUIDELINE",
                             "source_fact": "원문에서 확인한 사실", "interpretation": "규칙화 해석(검토 대상)", "integration_status": "v4 구조 연결 가능성(임상 승인 아님)", "priority": "PRIORITY_1~3(엔진 등록 의미 아님)"},
       "sources": SOURCES, "candidates": C}
(H / "knowledge/v5_0_evidence_candidates.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
with open(H / "knowledge/v5_0_cross_disease_matrix.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(M[0]))
    w.writeheader()
    w.writerows(M)
print(len(C), "candidates;", len(M), "matrix rows")
