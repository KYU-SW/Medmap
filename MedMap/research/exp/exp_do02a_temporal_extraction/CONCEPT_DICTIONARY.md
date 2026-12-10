# EXP-DO-02A 임상 개념 사전 (PHASE A3, 산출물 3)

- 원본은 `concepts.py`(CONCEPT_DICT_VERSION `do02a-concepts-0.1.0`).
- HPO ID 는 로컬 `~/medmap/data/hpo/hp.obo`(data-version `hp/releases/2026-09-01`)에서 id·name 을 직접 확인했다.
- `tests/test_policy_concepts_adapter.py::test_hpo_ids_exist_with_names` 가 매번 이 둘을 대조한다.

## 매핑 상태 정의 (SKOS 방향: 원 표현 → 온톨로지 개념)
- EXACT_MATCH: 같은 의미. HPO 이름·EXACT 동의어, 또는 연구자 어휘(검증 전).
- BROAD_MATCH: 온톨로지 개념이 더 넓다. 예: malignancy → Neoplasm(양성 포함).
- RELATED_MATCH: 관련 개념일 뿐이다. 판정에 연결하지 않는다.
- UNMAPPED: 확인된 표준 ID 가 없다. 삭제하지 않고 `UNMAPPED:<key>` 로 남긴다.

## 개념
| 묶음 | key | 표준 ID(이름) | 기본 매핑 | 대표 표현(출처) | 주의 |
|---|---|---|---|---|---|
| A | CHEST_PAIN | HP:0100749 Chest pain | EXACT | chest pain(HPO 이름), cp(01A CC 약어), chest discomfort(RELATED) | 흉막성으로 승격 금지(01B 항목 8) |
| A | PLEURITIC_CHEST_PAIN | HP:0033771 Pleuritic chest pain | EXACT | 'pleuritic' 명시만 | is_a HP:0100749 |
| A | (속성) 호흡·깊은 흡기 시 악화 | — | — | worse with deep inspiration / hurts to breathe | CHEST_PAIN 속성 + HP:0033771 후보(RELATED, 전문가 검토) |
| A | CHEST_TIGHTNESS | HP:0031352 Chest tightness | EXACT | chest tightness | 흉통과 별개 |
| B | DYSPNEA | HP:0002094 Dyspnea | EXACT | dyspnea/dyspnoea, shortness of breath 등(HPO EXACT 동의어), SOB·DIB(01A), breathless(연구자) | 급성 = PE 판단 금지 |
| B | EXERTIONAL_DYSPNEA | HP:0002875 | EXACT | dyspnea on exertion, DOE | 안정 시는 속성 REST |
| B | (속성) 급성 / 점진 / 진행, 기존 대비 악화, 안정·운동 | HP:0011009 Acute, HP:0003676 Progressive(수식어) | — | sudden onset, worse than baseline, at rest | 수식어 코드 |
| C | HEMOPTYSIS | HP:0002105 | EXACT | hemoptysis/haemoptysis, coughing up blood(HPO EXACT); blood-streaked/tinged sputum → RELATED | HPO 가 RELATED 로 둔 표현은 동의어로 승격하지 않음 |
| C | HEMATEMESIS | HP:0002248 | EXACT | vomiting blood | 객혈 아님 |
| C | EPISTAXIS | HP:0000421 | EXACT | nosebleed | 객혈 아님 |
| C | BLOOD_FROM_MOUTH_AMBIGUOUS | UNMAPPED | — | spitting blood | 출처 불명 — 판정 금지 |
| D | LOWER_LIMB_PAIN | HP:0012514 | EXACT | leg/calf pain | 좌우 속성 |
| D | LOWER_LIMB_EDEMA | HP:0010741 Pedal edema | EXACT | leg edema, lower leg swelling(HPO EXACT 동의어), LLE/RLE/BLE | 좌우: LEFT/RIGHT/BILATERAL/UNSPECIFIED, 일측 = HP:0012833 |
| D | PERIPHERAL_EDEMA | HP:0012398 | EXACT / 단독 'edema' 는 BROAD | peripheral edema, edema | 하지·일측으로 변환 금지, pulmonary edema 제외 |
| D | DVT_EXAM_SIGN | UNMAPPED | — | calf tenderness, Homan's sign | HP:0002625 는 확진 개념이라 쓰지 않음 |
| E | WELLS_SCORE / GENEVA_SCORE / PRETEST_PROBABILITY | UNMAPPED | — | 적힌 점수·범주만 | 점수 생성 금지. 연구 계산은 `pretest_research.py`(Geneva 범위만, Wells 는 계산 불가) |
| F | MALIGNANCY | HP:0002664 Neoplasm | BROAD | cancer, carcinoma, adenocarcinoma, lymphoma … | 상태: METASTATIC·RECURRENT·ON_TREATMENT·REMISSION·TREATMENT_COMPLETED·ACTIVE·HISTORY·UNKNOWN. 코드만으로 활성 판단 금지 |
| G | DVT | HP:0002625 | EXACT | DVT, deep vein thrombosis | 과거력은 HISTORICAL |
| G | PULMONARY_EMBOLISM | HP:0002204 | EXACT | pulmonary embolism, PE('PE:' 머리말 제외) | **결과 개념** — 현재 언급은 항상 PROHIBITED |
| G | VTE / RECENT_SURGERY / RECENT_FRACTURE / IMMOBILIZATION / ANTICOAGULATION | UNMAPPED | — | recent surgery, bedbound, apixaban … | 확진 후 항응고제는 시간 정책으로 차단 |
| X | COPD | HP:0006510 Chronic pulmonary obstruction | RELATED | COPD(HPO EXACT 동의어), emphysema | 표현형 ≠ 질병 → RELATED. '과거력' 단서여도 보유(현재)로 읽음 |
| X | COPD_EXACERBATION | UNMAPPED | — | COPD exacerbation | 보유와 분리, 의사 기록 진단 |

## 정의·적용 조건 출처
- 흉막성·일측 하지·객혈·Wells/Geneva 의 정의와 적용 조건은 01B `knowledge/KNOWLEDGE_AUDIT.md` 항목 7~11 을 그대로 쓴다.
  - 근거 수준: [원문]/[초록]/[기억] 구분.
- 이 사전은 '표현 → 개념'만 정한다. 질병과의 관계(PE 지지 등)는 만들지 않는다(M3 규칙 추가 금지).
