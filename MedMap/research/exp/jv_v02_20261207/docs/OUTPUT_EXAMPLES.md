# JV v0.2 실제 출력 사례(합성 구조화 입력 — 실제 환자 아님, 자체 개발 시험 사례)

## 타당한 의심 판단과 그 이유 — v02 PE 의심·호흡곤란+흉통(지침 의심 계기), 검사 없음 — 합리적 의심

```json
{
 "판단": {
  "disease_text": "pulmonary embolism",
  "disease_cid": "CUI_REDACTED",
  "stage": "SUSPECTED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "PARTIAL"
  ],
  "V1": [
   "SUPPORTED"
  ],
  "V2": [
   "RELATED_UNCLEAR"
  ],
  "V3": [
   "RELATED_UNCLEAR"
  ],
  "V4": [
   "SUPPORTED"
  ],
  "V5": [
   "SUPPORTED"
  ],
  "V6": [
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "SUPPORTED"
 ],
 "판정 이유(계산 추적)": [
  "의심 단계 — 지침이 명시한 의심 계기(비특이 소견): chest pain, dyspnea — 의심은 합리적이나 확정 근거 아님",
  "D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)"
 ],
 "인용 사실": [
  "chest pain: MATCH — 기록 S000 PRESENT"
 ],
 "근거 가치": [
  "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
  "dyspnea: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.462 [1.312, 1.629], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'pe_prob_intermediate_or_high', 'vq_high_probability']",
  "D3 현재 소견의 질환 특이성이 부족함: ['chest pain', 'dyspnea']"
 ],
 "충족 경로(미확인 조건)": [
  {
   "vq_high_probability": "T"
  },
  {
   "ctpa_segmental_or_proximal_defect": "T",
   "pe_prob_intermediate_or_high": "T"
  }
 ],
 "대안·동반": [
  "급성 심근경색 (A_ALTERNATIVE) 공유 ['Chest Pain'] · 후보 특이 []",
  "Cardiac Tamponade (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []",
  "MM:AORTIC_DISSECTION (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 407,
 "질문": [
  "[현재 판단 검증] 고위험 의심(혈역학 불안정) — 응급 영상 경로: 기준 정의의 안전·중증도 조건",
  "[pulmonary embolism vs 급성 심근경색] cTn 99 백분위 상한 초과 1회 이상(검사실 기준): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] cTn 상승·하강(유의 변화 — 검사실·의사 판정): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] MM:ISCHAEMIC_SYMPTOMS: 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐"
 ],
 "검사": [
  "[현재] 임상 확률 평가(의사 판단 또는 검증된 예측 규칙): ['pe_prob_intermediate_or_high', 'pe_prob_not_high'] · 적용 충족",
  "[현재] D-dimer(임상 확률 낮음·중간일 때): ['ddimer_negative_reported'] · 적용 적용 조건 미확인 — 판단 보류",
  "[현재] CTPA(분절 이상 결손 여부): ['ctpa_segmental_or_proximal_defect', 'ctpa_normal'] · 적용 충족",
  "[현재] 단독 아분절 결손 — 추가 영상 고려: [] · 적용 적용 조건 미확인 — 판단 보류",
  "[구별 급성 심근경색] 연속 cTn 측정(상승·하강 판정): 적용 조건 없음",
  "[구별 급성 심근경색] 12유도 ECG(새 허혈성 변화·병적 Q파): 적용 조건 없음",
  "[구별 급성 심근경색] 고감도 cTn(검사법·검사실 상한 포함): 적용 조건 없음"
 ],
 "논증(설명 알고리즘)": [
  "A1 IN 규칙 G_TRIG_E001 전제 ['obs:E001'] 공격 []",
  "A2 IN 규칙 G_TRIG_E001 전제 ['obs:E001(인용)'] 공격 []",
  "A3 IN 규칙 G_TRIG_E002 전제 ['obs:E002'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 확정 근거가 부족한 판단과 그 이유 — v03 PE 확정·흉통+호흡곤란만 — 확정 근거 부족

```json
{
 "판단": {
  "disease_text": "pulmonary embolism",
  "disease_cid": "CUI_REDACTED",
  "stage": "CONFIRMED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "PARTIAL"
 ],
 "알고리즘별 상태": {
  "V0": [
   "PARTIAL"
  ],
  "V1": [
   "PARTIAL"
  ],
  "V2": [
   "HOLD"
  ],
  "V3": [
   "PARTIAL"
  ],
  "V4": [
   "PARTIAL"
  ],
  "V5": [
   "PARTIAL"
  ],
  "V6": [
   "PARTIAL"
  ]
 },
 "인용 근거만의 상태": [
  "PARTIAL"
 ],
 "판정 이유(계산 추적)": [
  "확정 단계인데 기준 미충족 — 관련 근거는 있으나 확정에 부족"
 ],
 "인용 사실": [
  "chest pain: MATCH — 기록 S000 PRESENT"
 ],
 "근거 가치": [
  "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
  "dyspnea: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.462 [1.312, 1.629], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'pe_prob_intermediate_or_high', 'vq_high_probability']",
  "D5 확정 또는 배제 단계의 요구 조건이 부족함: 확정 단계",
  "D6 독립적인 객관적 근거가 부족함: None"
 ],
 "충족 경로(미확인 조건)": [
  {
   "vq_high_probability": "T"
  },
  {
   "ctpa_segmental_or_proximal_defect": "T",
   "pe_prob_intermediate_or_high": "T"
  }
 ],
 "대안·동반": [
  "급성 심근경색 (A_ALTERNATIVE) 공유 ['Chest Pain'] · 후보 특이 []",
  "Cardiac Tamponade (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []",
  "MM:AORTIC_DISSECTION (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 407,
 "질문": [
  "[현재 판단 검증] 고위험 의심(혈역학 불안정) — 응급 영상 경로: 기준 정의의 안전·중증도 조건",
  "[pulmonary embolism vs 급성 심근경색] cTn 99 백분위 상한 초과 1회 이상(검사실 기준): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] cTn 상승·하강(유의 변화 — 검사실·의사 판정): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] MM:ISCHAEMIC_SYMPTOMS: 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐"
 ],
 "검사": [
  "[현재] 임상 확률 평가(의사 판단 또는 검증된 예측 규칙): ['pe_prob_intermediate_or_high', 'pe_prob_not_high'] · 적용 충족",
  "[현재] D-dimer(임상 확률 낮음·중간일 때): ['ddimer_negative_reported'] · 적용 적용 조건 미확인 — 판단 보류",
  "[현재] CTPA(분절 이상 결손 여부): ['ctpa_segmental_or_proximal_defect', 'ctpa_normal'] · 적용 충족",
  "[현재] 단독 아분절 결손 — 추가 영상 고려: [] · 적용 적용 조건 미확인 — 판단 보류",
  "[구별 급성 심근경색] 연속 cTn 측정(상승·하강 판정): 적용 조건 없음",
  "[구별 급성 심근경색] 12유도 ECG(새 허혈성 변화·병적 Q파): 적용 조건 없음",
  "[구별 급성 심근경색] 고감도 cTn(검사법·검사실 상한 포함): 적용 조건 없음"
 ],
 "논증(설명 알고리즘)": [],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 의료진 인용 사실이 잘못됐지만 질환 가설은 유지할 수 있는 사례 — T2D 확정·A1C 일치 + FPG 140 인용(기록 130)

```json
{
 "판단": {
  "disease_text": "type 2 diabetes mellitus",
  "disease_cid": "CUI_REDACTED",
  "stage": "CONFIRMED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "CITED_CONFLICT",
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "CITED_CONFLICT",
   "SUPPORTED"
  ],
  "V1": [
   "CITED_CONFLICT",
   "SUPPORTED"
  ],
  "V2": [
   "CITED_CONFLICT",
   "HOLD"
  ],
  "V3": [
   "CITED_CONFLICT",
   "NO_SUPPORT"
  ],
  "V4": [
   "CITED_CONFLICT",
   "SUPPORTED"
  ],
  "V5": [
   "CITED_CONFLICT",
   "SUPPORTED"
  ],
  "V6": [
   "CITED_CONFLICT",
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "PARTIAL"
 ],
 "판정 이유(계산 추적)": [
  "확정 단계 — 출처 진단 기준 충족"
 ],
 "인용 사실": [
  "HbA1c: MATCH — 인용 7.0 % ↔ 기록 7.0 %",
  "fasting glucose: MISMATCH — 인용 140 mg/dL ↔ 기록 130 mg/dL"
 ],
 "근거 가치": [
  "HbA1c: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']",
  "fasting glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
 ],
 "부족·문제 이유": [
  "D2 인용한 사실이 실제 기록과 상충함: fasting glucose",
  "D12 인용 근거만으로는 판단 단계가 뒷받침되지 않음(다른 기록 근거로는 뒷받침될 수 있음): ['PARTIAL']"
 ],
 "충족 경로(미확인 조건)": null,
 "대안·동반": [
  "MM:CKD (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 1,
 "질문": [],
 "검사": [],
 "논증(설명 알고리즘)": [
  "A5 IN 규칙 G_CRIT 전제 ['criteria_met'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 다른 질환과 혼동할 수 있는 사례 — PE 의심·흉통+호흡곤란만

```json
{
 "판단": {
  "disease_text": "pulmonary embolism",
  "disease_cid": "CUI_REDACTED",
  "stage": "SUSPECTED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "PARTIAL"
  ],
  "V1": [
   "SUPPORTED"
  ],
  "V2": [
   "RELATED_UNCLEAR"
  ],
  "V3": [
   "RELATED_UNCLEAR"
  ],
  "V4": [
   "SUPPORTED"
  ],
  "V5": [
   "SUPPORTED"
  ],
  "V6": [
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "SUPPORTED"
 ],
 "판정 이유(계산 추적)": [
  "의심 단계 — 지침이 명시한 의심 계기(비특이 소견): chest pain — 의심은 합리적이나 확정 근거 아님",
  "D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)"
 ],
 "인용 사실": [
  "chest pain: MATCH — 기록 S000 PRESENT"
 ],
 "근거 가치": [
  "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
  "dyspnea: INDIRECT (실제 기록 LR+ 1.462 [1.312, 1.629], MINIMAL)"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'pe_prob_intermediate_or_high', 'vq_high_probability']",
  "D3 현재 소견의 질환 특이성이 부족함: ['chest pain', 'dyspnea']"
 ],
 "충족 경로(미확인 조건)": [
  {
   "vq_high_probability": "T"
  },
  {
   "ctpa_segmental_or_proximal_defect": "T",
   "pe_prob_intermediate_or_high": "T"
  }
 ],
 "대안·동반": [
  "급성 심근경색 (A_ALTERNATIVE) 공유 ['Chest Pain'] · 후보 특이 []",
  "Cardiac Tamponade (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []",
  "MM:AORTIC_DISSECTION (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 406,
 "질문": [
  "[현재 판단 검증] 고위험 의심(혈역학 불안정) — 응급 영상 경로: 기준 정의의 안전·중증도 조건",
  "[pulmonary embolism vs 급성 심근경색] cTn 99 백분위 상한 초과 1회 이상(검사실 기준): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] cTn 상승·하강(유의 변화 — 검사실·의사 판정): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] MM:ISCHAEMIC_SYMPTOMS: 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐"
 ],
 "검사": [
  "[현재] 임상 확률 평가(의사 판단 또는 검증된 예측 규칙): ['pe_prob_intermediate_or_high', 'pe_prob_not_high'] · 적용 충족",
  "[현재] D-dimer(임상 확률 낮음·중간일 때): ['ddimer_negative_reported'] · 적용 적용 조건 미확인 — 판단 보류",
  "[현재] CTPA(분절 이상 결손 여부): ['ctpa_segmental_or_proximal_defect', 'ctpa_normal'] · 적용 충족",
  "[현재] 단독 아분절 결손 — 추가 영상 고려: [] · 적용 적용 조건 미확인 — 판단 보류",
  "[구별 급성 심근경색] 연속 cTn 측정(상승·하강 판정): 적용 조건 없음",
  "[구별 급성 심근경색] 12유도 ECG(새 허혈성 변화·병적 Q파): 적용 조건 없음",
  "[구별 급성 심근경색] 고감도 cTn(검사법·검사실 상한 포함): 적용 조건 없음"
 ],
 "논증(설명 알고리즘)": [
  "A1 IN 규칙 G_TRIG_E001 전제 ['obs:E001'] 공격 []",
  "A2 IN 규칙 G_TRIG_E001 전제 ['obs:E001(인용)'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 질문으로 추가 구별 가능한 사례 — T2D 의심·무작위 혈당 250, 증상 미확인

```json
{
 "판단": {
  "disease_text": "type 2 diabetes mellitus",
  "disease_cid": "CUI_REDACTED",
  "stage": "SUSPECTED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "SUPPORTED"
  ],
  "V1": [
   "SUPPORTED"
  ],
  "V2": [
   "RELATED_UNCLEAR"
  ],
  "V3": [
   "NO_SUPPORT"
  ],
  "V4": [
   "SUPPORTED"
  ],
  "V5": [
   "SUPPORTED"
  ],
  "V6": [
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "SUPPORTED"
 ],
 "판정 이유(계산 추적)": [
  "의심 단계 — 진단 기준 조건 일부(또는 전부) 충족: random_pg_ge_200"
 ],
 "인용 사실": [
  "glucose: MATCH — 인용 250 mg/dL ↔ 기록 250 mg/dL"
 ],
 "근거 가치": [
  "glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS', 'MM:HYPERGLYCEMIC_CRISIS', 'fpg_ge_126', 'hba1c_ge_6_5', 'ogtt2h_ge_200']"
 ],
 "충족 경로(미확인 조건)": [
  {
   "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS": "T"
  },
  {
   "MM:HYPERGLYCEMIC_CRISIS": "T"
  },
  {
   "fpg_ge_126": "T",
   "hba1c_ge_6_5": "T"
  },
  {
   "hba1c_ge_6_5": "T",
   "ogtt2h_ge_200": "T"
  },
  {
   "fpg_ge_126": "T",
   "ogtt2h_ge_200": "T"
  }
 ],
 "대안·동반": [
  "MM:CKD (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 1,
 "질문": [
  "[현재 판단 검증] MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS: 응답 T일 때 진단 기준 판정 결정(다른 응답이면 추가 확인 남음: {'T': 0, 'F': 1})",
  "[현재 판단 검증] MM:HYPERGLYCEMIC_CRISIS: 응답 T일 때 진단 기준 판정 결정(다른 응답이면 추가 확인 남음: {'T': 0, 'F': 1})"
 ],
 "검사": [
  "[현재] 확인 검사(다른 검사 또는 같은 검사 다른 시점): ['dm_two_abnormal_results'] · 적용 충족",
  "[현재] A1C·공복 혈당·OGTT 중 하나 이상 검사: ['hba1c_ge_6_5', 'fpg_ge_126', 'ogtt2h_ge_200'] · 적용 충족"
 ],
 "논증(설명 알고리즘)": [
  "A1 IN 규칙 G_LEAF_random_pg_ge_200_obs:E001 전제 ['obs:E001'] 공격 []",
  "A2 IN 규칙 G_LEAF_random_pg_ge_200_obs:E001 전제 ['obs:E001(인용)'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 질문으로 충분하지 않아 검사가 필요한 사례 — PE 의심·임상확률 높음 — CTPA 필요

```json
{
 "판단": {
  "disease_text": "pulmonary embolism",
  "disease_cid": "CUI_REDACTED",
  "stage": "SUSPECTED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "SUPPORTED"
  ],
  "V1": [
   "SUPPORTED"
  ],
  "V2": [
   "RELATED_UNCLEAR"
  ],
  "V3": [
   "RELATED_UNCLEAR"
  ],
  "V4": [
   "SUPPORTED"
  ],
  "V5": [
   "SUPPORTED"
  ],
  "V6": [
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "SUPPORTED"
 ],
 "판정 이유(계산 추적)": [
  "의심 단계 — 진단 기준 조건 일부(또는 전부) 충족: pe_prob_high, pe_prob_intermediate_or_high"
 ],
 "인용 사실": [
  "chest pain: MATCH — 기록 S000 PRESENT"
 ],
 "근거 가치": [
  "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
  "dyspnea: INDIRECT (실제 기록 LR+ 1.462 [1.312, 1.629], MINIMAL)",
  "PE clinical probability: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC', 'EXCLUSION_RELEVANT']"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'vq_high_probability']"
 ],
 "충족 경로(미확인 조건)": [
  {
   "ctpa_segmental_or_proximal_defect": "T"
  },
  {
   "vq_high_probability": "T"
  }
 ],
 "대안·동반": [
  "급성 심근경색 (A_ALTERNATIVE) 공유 ['Chest Pain'] · 후보 특이 []",
  "Cardiac Tamponade (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []",
  "MM:AORTIC_DISSECTION (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 406,
 "질문": [
  "[현재 판단 검증] 고위험 의심(혈역학 불안정) — 응급 영상 경로: 기준 정의의 안전·중증도 조건",
  "[pulmonary embolism vs 급성 심근경색] cTn 99 백분위 상한 초과 1회 이상(검사실 기준): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] cTn 상승·하강(유의 변화 — 검사실·의사 판정): 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐",
  "[pulmonary embolism vs 급성 심근경색] MM:ISCHAEMIC_SYMPTOMS: 급성 심근경색 기준 조건 확인 — 응답에 따라 급성 심근경색 기준 상태가 달라짐"
 ],
 "검사": [
  "[현재] CTPA(분절 이상 결손 여부): ['ctpa_segmental_or_proximal_defect', 'ctpa_normal'] · 적용 충족",
  "[현재] 단독 아분절 결손 — 추가 영상 고려: [] · 적용 적용 조건 미확인 — 판단 보류",
  "[구별 급성 심근경색] 연속 cTn 측정(상승·하강 판정): 적용 조건 없음",
  "[구별 급성 심근경색] 12유도 ECG(새 허혈성 변화·병적 Q파): 적용 조건 없음",
  "[구별 급성 심근경색] 고감도 cTn(검사법·검사실 상한 포함): 적용 조건 없음"
 ],
 "논증(설명 알고리즘)": [
  "A1 IN 규칙 G_TRIG_E001 전제 ['obs:E001'] 공격 []",
  "A2 IN 규칙 G_TRIG_E001 전제 ['obs:E001(인용)'] 공격 []",
  "A4 IN 규칙 G_LEAF_pe_prob_intermediate_or_high_obs:E003 전제 ['obs:E003'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 추가 질문과 검사가 불필요한 사례 — T2D 확정·A1C+FPG 인용 일치

```json
{
 "판단": {
  "disease_text": "type 2 diabetes mellitus",
  "disease_cid": "CUI_REDACTED",
  "stage": "CONFIRMED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "SUPPORTED"
 ],
 "알고리즘별 상태": {
  "V0": [
   "SUPPORTED"
  ],
  "V1": [
   "SUPPORTED"
  ],
  "V2": [
   "HOLD"
  ],
  "V3": [
   "NO_SUPPORT"
  ],
  "V4": [
   "SUPPORTED"
  ],
  "V5": [
   "SUPPORTED"
  ],
  "V6": [
   "SUPPORTED"
  ]
 },
 "인용 근거만의 상태": [
  "SUPPORTED"
 ],
 "판정 이유(계산 추적)": [
  "확정 단계 — 출처 진단 기준 충족"
 ],
 "인용 사실": [
  "HbA1c: MATCH — 인용 7.0 % ↔ 기록 7.0 %",
  "fasting glucose: MATCH — 인용 130 mg/dL ↔ 기록 130 mg/dL"
 ],
 "근거 가치": [
  "HbA1c: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']",
  "fasting glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
 ],
 "부족·문제 이유": [],
 "충족 경로(미확인 조건)": null,
 "대안·동반": [
  "MM:CKD (D_KNOWLEDGE_LIMITED) 공유 [] · 후보 특이 []"
 ],
 "공통 소견만 후보 수": 1,
 "질문": [],
 "검사": [],
 "논증(설명 알고리즘)": [
  "A5 IN 규칙 G_CRIT 전제 ['criteria_met'] 공격 []"
 ],
 "판단 불가 부분": [],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

## 일반 관계만 있는 비특이 소견(피로) — 의심 충분성 불명 — v20 COPD 의심·피로만

```json
{
 "판단": {
  "disease_text": "copd",
  "disease_cid": "CUI_REDACTED",
  "stage": "SUSPECTED",
  "at": "2026-01-01T10:00:00+00:00",
  "reasons_status": "GIVEN"
 },
 "상태": [
  "RELATED_UNCLEAR"
 ],
 "알고리즘별 상태": {
  "V0": [
   "SUPPORTED"
  ],
  "V1": [
   "RELATED_UNCLEAR"
  ],
  "V2": [
   "RELATED_UNCLEAR"
  ],
  "V3": [
   "SUPPORTED"
  ],
  "V4": [
   "RELATED_UNCLEAR"
  ],
  "V5": [
   "RELATED_UNCLEAR"
  ],
  "V6": [
   "RELATED_UNCLEAR"
  ]
 },
 "인용 근거만의 상태": [
  "RELATED_UNCLEAR"
 ],
 "판정 이유(계산 추적)": [
  "일반 지식 관계만 있음(지침 의심 계기·기준 조건 아님) — 관련성은 있으나 의심 충분성 판단 불명"
 ],
 "인용 사실": [
  "fatigue: MATCH — 기록 S000 PRESENT"
 ],
 "근거 가치": [
  "fatigue: GENERAL_SUPPORT (실제 기록 LR+ 1.013 [0.987, 1.04], NONE_OR_BELOW_1)"
 ],
 "부족·문제 이유": [
  "D4 진단 기준의 중요한 조건이 미확인임: ['MM:CC_DYSPNEA', 'MM:CHRONIC_COUGH_OR_SPUTUM', 'MM:HX_RECURRENT_LRTI', 'MM:HX_RISK_EXPOSURE', 'spiro_postbd_fev1_fvc_lt_0_7']",
  "D6 독립적인 객관적 근거가 부족함: None",
  "D3 현재 소견의 질환 특이성이 부족함: ['fatigue']"
 ],
 "충족 경로(미확인 조건)": [
  {
   "spiro_postbd_fev1_fvc_lt_0_7": "T",
   "MM:CC_DYSPNEA": "T"
  },
  {
   "MM:CHRONIC_COUGH_OR_SPUTUM": "T",
   "spiro_postbd_fev1_fvc_lt_0_7": "T"
  },
  {
   "spiro_postbd_fev1_fvc_lt_0_7": "T",
   "MM:HX_RECURRENT_LRTI": "T"
  },
  {
   "spiro_postbd_fev1_fvc_lt_0_7": "T",
   "MM:HX_RISK_EXPOSURE": "T"
  }
 ],
 "대안·동반": [],
 "공통 소견만 후보 수": 401,
 "질문": [
  "[현재 판단 검증] MM:CC_DYSPNEA: 남은 최소 확인 수 변화 1→{'T': 1, 'F': 1}",
  "[현재 판단 검증] MM:CHRONIC_COUGH_OR_SPUTUM: 남은 최소 확인 수 변화 1→{'T': 1, 'F': 1}",
  "[현재 판단 검증] MM:HX_RECURRENT_LRTI: 남은 최소 확인 수 변화 1→{'T': 1, 'F': 1}",
  "[현재 판단 검증] MM:HX_RISK_EXPOSURE: 남은 최소 확인 수 변화 1→{'T': 1, 'F': 1}"
 ],
 "검사": [
  "[현재] 기관지확장제 후 폐활량 검사(FEV1/FVC): ['spiro_postbd_fev1_fvc_lt_0_7'] · 적용 충족",
  "[현재] 임상 맥락 확인(호흡곤란·만성 기침/객담·반복 하기도 감염·위험 노출): ['copd_clinical_context'] · 적용 충족"
 ],
 "논증(설명 알고리즘)": [
  "A3 OUT 규칙 KS_E001 전제 ['obs:E001'] 공격 [('UNDERCUT', \"규칙 KS_E001 예외 조건 'nondisc:E001' 성립\")]",
  "A4 OUT 규칙 KS_E001 전제 ['obs:E001(인용)'] 공격 [('UNDERCUT', \"규칙 KS_E001 예외 조건 'nondisc:E001' 성립\")]"
 ],
 "판단 불가 부분": [
  "관련 근거는 있으나 판단 단계 충분성 판단이 어려움"
 ],
 "안전 우선": [],
 "한계": [
  "확률·민감도를 만들지 않음 — 우도비는 실제 기록 원 개수에서 계산한 것만(기록 조건부)",
  "임상 전문가 검증 아님"
 ]
}
```

