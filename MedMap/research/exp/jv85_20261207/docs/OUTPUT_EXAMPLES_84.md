# 84회차 실제 출력 사례(합성 구조화 입력 — 실제 환자 아님, 자체 개발 시험 사례)

## 판단이 타당하고 추가 검사가 필요하지 않은 경우 — T2D 확정·A1C+FPG 기록 일치 — 추가 질문·검사 불필요

```json
{
 "title": "판단이 타당하고 추가 검사가 필요하지 않은 경우",
 "case": "T2D 확정·A1C+FPG 기록 일치 — 추가 질문·검사 불필요",
 "before": {
  "현재 의료진 판단": "type 2 diabetes mellitus · CONFIRMED",
  "인용 근거 확인": [
   "HbA1c: MATCH — 인용 7.0 % ↔ 기록 7.0 %",
   "fasting glucose: MATCH — 인용 130 mg/dL ↔ 기록 130 mg/dL"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "확정 단계 — 출처 진단 기준 충족"
   ],
   "근거 가치": [
    "HbA1c: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']",
    "fasting glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
   ],
   "부족·문제": []
  },
  "혼동 가능한 질환": [
   {
    "질환": "MM:CKD",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   }
  ],
  "검증 문제": [],
  "해결 가능성(문제별)": {},
  "다음 확인(질문·기록·의료진 평가)": [],
  "추가 검사": [],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [],
  "판단할 수 없는 부분": []
 }
}
```

## 판단 근거가 부족하고 대안 질환 검토가 필요한 경우 — PE 의심·흉통 — MI 감별: 트로포닌 양성은 두 질환 모두 가능(구별 근거로 과대평가 금지)

```json
{
 "title": "판단 근거가 부족하고 대안 질환 검토가 필요한 경우",
 "case": "PE 의심·흉통 — MI 감별: 트로포닌 양성은 두 질환 모두 가능(구별 근거로 과대평가 금지)",
 "before": {
  "현재 의료진 판단": "pulmonary embolism · SUSPECTED",
  "인용 근거 확인": [
   "chest pain: MATCH — 기록 S000 PRESENT"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "의심 단계 — 지침이 명시한 의심 계기(비특이 소견): chest pain — 의심은 합리적이나 확정 근거 아님",
    "D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)"
   ],
   "근거 가치": [
    "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']"
   ],
   "부족·문제": [
    "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'pe_prob_intermediate_or_high', 'vq_high_probability']",
    "D3 현재 소견의 질환 특이성이 부족함: ['chest pain']"
   ]
  },
  "혼동 가능한 질환": [
   {
    "질환": "급성 심근경색",
    "역할": "A_ALTERNATIVE",
    "공유": [
     "Chest Pain"
    ],
    "차별": []
   },
   {
    "질환": "Cardiac Tamponade",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   },
   {
    "질환": "MM:AORTIC_DISSECTION",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   }
  ],
  "검증 문제": [
   "NEXT_STAGE: 의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)",
   "DISC:MM:MYOCARDIAL_INFARCTION: 혼동 가능: 급성 심근경색 공유 ['Chest Pain']"
  ],
  "해결 가능성(문제별)": {
   "NEXT_STAGE": "C",
   "DISC:MM:MYOCARDIAL_INFARCTION": "C"
  },
  "다음 확인(질문·기록·의료진 평가)": [
   {
    "항목": "CODE:OBS:PE_CLINICAL_PROBABILITY",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "LOW": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "INTERMEDIATE": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": [
       "기준 조건 충족: ['pe_prob_intermediate_or_high']"
      ]
     },
     "HIGH": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": [
       "기준 조건 충족: ['pe_prob_intermediate_or_high']"
      ]
     },
     "UNLIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "LIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": []
   },
   {
    "항목": "CODE:MM:ISCHAEMIC_SYMPTOMS",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "NEXT_STAGE"
    ]
   }
  ],
  "추가 검사": [
   {
    "검사": [
     "CTPA(분절 이상 결손 여부)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "적용 조건": [
     {},
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "12유도 ECG(새 허혈성 변화·병적 Q파)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "연속 cTn 측정(상승·하강 판정)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "고감도 cTn(검사법·검사실 상한 포함)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   }
  ],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [
   "CODE:OBS:VQ_SCAN_RESULT"
  ],
  "판단할 수 없는 부분": []
 }
}
```

## 질문으로 질환 간 구별 근거가 확보되는 경우 — 심부전 의심·호흡곤란+악화 — COPD 악화(지침 감별) 구별 질문(COPD 병력)

```json
{
 "title": "질문으로 질환 간 구별 근거가 확보되는 경우",
 "case": "심부전 의심·호흡곤란+악화 — COPD 악화(지침 감별) 구별 질문(COPD 병력)",
 "before": {
  "현재 의료진 판단": "heart failure · SUSPECTED",
  "인용 근거 확인": [
   "dyspnea: MATCH — 기록 S000 PRESENT"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "의심 단계 — 지침이 명시한 의심 계기(비특이 소견): dyspnea — 의심은 합리적이나 확정 근거 아님",
    "D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)"
   ],
   "근거 가치": [
    "dyspnea: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.889 [1.844, 1.935], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
    "dyspnea worsening: UNKNOWN_RELATION"
   ],
   "부족·문제": [
    "D4 진단 기준의 중요한 조건이 미확인임: ['MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED', 'MM:HEART_FAILURE_SIGNS', 'MM:HF_SYMPTOMS_SIGNS_DOCUMENTED', 'MM:OBJECTIVE_CONGESTION', 'bnp_above_lab_ref', 'lvef_lt_50', 'ntprobnp_above_lab_ref']",
    "D10 현재 의료 지식으로는 관련성을 판단할 수 없음: ['dyspnea', 'dyspnea worsening']",
    "D3 현재 소견의 질환 특이성이 부족함: ['dyspnea']"
   ]
  },
  "혼동 가능한 질환": [
   {
    "질환": "급성 폐색전증",
    "역할": "A_ALTERNATIVE",
    "공유": [
     "Dyspnea"
    ],
    "차별": []
   },
   {
    "질환": "COPD 급성 악화",
    "역할": "B_COMORBIDITY_REVIEW",
    "공유": [
     "Dyspnea"
    ],
    "차별": [
     "기준 조건 MM:DYSPNEA_WORSENING"
    ]
   }
  ],
  "검증 문제": [
   "NEXT_STAGE: 의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)",
   "DISC:MM:PE: 혼동 가능: 급성 폐색전증 공유 ['Dyspnea']",
   "COMORB:MM:COPD_EXACERBATION: 동반 검토: COPD 급성 악화 특이 근거 ['기준 조건 MM:DYSPNEA_WORSENING']"
  ],
  "해결 가능성(문제별)": {
   "NEXT_STAGE": "C",
   "DISC:MM:PE": "C",
   "COMORB:MM:COPD_EXACERBATION": "A"
  },
  "다음 확인(질문·기록·의료진 평가)": [
   {
    "항목": "CODE:MM:HEART_FAILURE_SIGNS",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:PE",
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 2,
      "why": [
       "기준 조건 충족: ['MM:HEART_FAILURE_SIGNS']"
      ]
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:COPD_EXACERBATION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     },
     {
      "alt": "MM:PE",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "COMORB:MM:COPD_EXACERBATION"
    ]
   },
   {
    "항목": "CODE:MM:HF_SYMPTOMS_SIGNS_DOCUMENTED",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:PE",
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 2,
      "why": [
       "기준 조건 충족: ['MM:HF_SYMPTOMS_SIGNS_DOCUMENTED']"
      ]
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:COPD_EXACERBATION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     },
     {
      "alt": "MM:PE",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "COMORB:MM:COPD_EXACERBATION"
    ]
   },
   {
    "항목": "CODE:MM:COUGH_SPUTUM_INCREASE",
    "방법": "Q1",
    "해결하려는 문제": [
     "COMORB:MM:COPD_EXACERBATION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:COPD_EXACERBATION",
      "labels": [
       "COEXISTENCE_REVIEW",
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     },
     {
      "alt": "MM:PE",
      "labels": [
       "UNKNOWN_EFFECT"
      ],
      "discrimination": "NONE",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "DISC:MM:PE",
     "NEXT_STAGE"
    ]
   },
   {
    "항목": "CODE:MM:HX_COPD_DIAGNOSED",
    "방법": "Q2",
    "해결하려는 문제": [
     "COMORB:MM:COPD_EXACERBATION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:COPD_EXACERBATION",
      "labels": [
       "COEXISTENCE_REVIEW",
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     },
     {
      "alt": "MM:PE",
      "labels": [
       "UNKNOWN_EFFECT"
      ],
      "discrimination": "NONE",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "DISC:MM:PE",
     "NEXT_STAGE"
    ]
   },
   {
    "항목": "CODE:OBS:PE_CLINICAL_PROBABILITY",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:PE"
    ],
    "응답별(현재 판단)": {
     "LOW": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "INTERMEDIATE": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "HIGH": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "UNLIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     },
     "LIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 3,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:COPD_EXACERBATION",
      "labels": [
       "UNKNOWN_EFFECT"
      ],
      "discrimination": "NONE",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     },
     {
      "alt": "MM:PE",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
```

## 질문 후 검사 필요성이 사라지는 경우 — T2D 의심·무작위 혈당 250 — 고혈당 증상 응답에 따라 확인 검사 불필요

```json
{
 "title": "질문 후 검사 필요성이 사라지는 경우",
 "case": "T2D 의심·무작위 혈당 250 — 고혈당 증상 응답에 따라 확인 검사 불필요",
 "before": {
  "현재 의료진 판단": "type 2 diabetes mellitus · SUSPECTED",
  "인용 근거 확인": [
   "glucose: MATCH — 인용 250 mg/dL ↔ 기록 250 mg/dL"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "의심 단계 — 진단 기준 조건 일부(또는 전부) 충족: random_pg_ge_200"
   ],
   "근거 가치": [
    "glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
   ],
   "부족·문제": [
    "D4 진단 기준의 중요한 조건이 미확인임: ['MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS', 'MM:HYPERGLYCEMIC_CRISIS', 'fpg_ge_126', 'hba1c_ge_6_5', 'ogtt2h_ge_200']"
   ]
  },
  "혼동 가능한 질환": [
   {
    "질환": "MM:CKD",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   }
  ],
  "검증 문제": [
   "NEXT_STAGE: 의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)"
  ],
  "해결 가능성(문제별)": {
   "NEXT_STAGE": "B"
  },
  "다음 확인(질문·기록·의료진 평가)": [
   {
    "항목": "CODE:MM:HYPERGLYCEMIC_CRISIS",
    "방법": "Q7",
    "해결하려는 문제": [
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": true,
      "criteria_after": "MET",
      "min_remaining_after": 0,
      "why": [
       "진단 기준 충족으로 바뀜"
      ]
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [],
    "이것만으로 해결 못 하는 문제": []
   },
   {
    "항목": "CODE:MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS",
    "방법": "Q1",
    "해결하려는 문제": [
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": true,
      "criteria_after": "MET",
      "min_remaining_after": 0,
      "why": [
       "진단 기준 충족으로 바뀜",
       "지침 의심 계기(비특이)"
      ]
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [],
    "이것만으로 해결 못 하는 문제": []
   }
  ],
  "추가 검사": [
   {
    "검사": [
     "확인 검사(다른 검사 또는 같은 검사 다른 시점)",
     "A1C·공복 혈당·OGTT 중 하나 이상 검사"
    ],
    "상태": "CONDITIONAL",
    "이유": "질문 응답에 따라 필요성 달라짐 — 질문으로 닫히는 경로가 있음",
    "해결하려는 문제": [
     "NEXT_STAGE"
    ],
    "적용 조건": [
     {},
     {}
    ],
    "구별": [],
    "한계": [],
    "최종 결정": "의료진"
   }
  ],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [],
  "판단할 수 없는 부분": []
 },
 "actual_answer": [
  "hyperglycemia symptoms"
 ],
 "after": {
  "변경된 환자 정보": [
   "hyperglycemia symptoms"
  ],
  "달라진 판단": {
   "before": [
    "SUPPORTED"
   ],
   "after": [
    "SUPPORTED"
   ]
  },
  "기준 상태": {
   "before": "UNDETERMINED",
   "after": "MET"
  },
  "달라진 조건": {
   "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS": {
    "before": "U",
    "after": "T"
   }
  },
  "다음 확인·검사": [],
  "검사 상태": [],
  "남은 검증 문제": []
 }
}
```

## 질문 이후에도 객관적인 검사가 필요한 경우 — PE 의심·흉통 → 실제 응답 임상확률 중간 → MI 감별·확정 경로 불확실성 남음

```json
{
 "title": "질문 이후에도 객관적인 검사가 필요한 경우",
 "case": "PE 의심·흉통 → 실제 응답 임상확률 중간 → MI 감별·확정 경로 불확실성 남음",
 "before": {
  "현재 의료진 판단": "pulmonary embolism · SUSPECTED",
  "인용 근거 확인": [
   "chest pain: MATCH — 기록 S000 PRESENT"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "의심 단계 — 지침이 명시한 의심 계기(비특이 소견): chest pain — 의심은 합리적이나 확정 근거 아님",
    "D3: 지침 의심 계기만 있고 실제 기록에서 구별력이 확인된 근거 없음(의심 합리성 ≠ 확정 근거)"
   ],
   "근거 가치": [
    "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']"
   ],
   "부족·문제": [
    "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'pe_prob_intermediate_or_high', 'vq_high_probability']",
    "D3 현재 소견의 질환 특이성이 부족함: ['chest pain']"
   ]
  },
  "혼동 가능한 질환": [
   {
    "질환": "급성 심근경색",
    "역할": "A_ALTERNATIVE",
    "공유": [
     "Chest Pain"
    ],
    "차별": []
   },
   {
    "질환": "Cardiac Tamponade",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   },
   {
    "질환": "MM:AORTIC_DISSECTION",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   }
  ],
  "검증 문제": [
   "NEXT_STAGE: 의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)",
   "DISC:MM:MYOCARDIAL_INFARCTION: 혼동 가능: 급성 심근경색 공유 ['Chest Pain']"
  ],
  "해결 가능성(문제별)": {
   "NEXT_STAGE": "C",
   "DISC:MM:MYOCARDIAL_INFARCTION": "C"
  },
  "다음 확인(질문·기록·의료진 평가)": [
   {
    "항목": "CODE:OBS:PE_CLINICAL_PROBABILITY",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "응답별(현재 판단)": {
     "LOW": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "INTERMEDIATE": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": [
       "기준 조건 충족: ['pe_prob_intermediate_or_high']"
      ]
     },
     "HIGH": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": [
       "기준 조건 충족: ['pe_prob_intermediate_or_high']"
      ]
     },
     "UNLIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "LIKELY": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": []
   },
   {
    "항목": "CODE:MM:ISCHAEMIC_SYMPTOMS",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "NEXT_STAGE"
    ]
   }
  ],
  "추가 검사": [
   {
    "검사": [
     "CTPA(분절 이상 결손 여부)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "적용 조건": [
     {},
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_CURRENT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "12유도 ECG(새 허혈성 변화·병적 Q파)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "연속 cTn 측정(상승·하강 판정)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "고감도 cTn(검사법·검사실 상한 포함)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   }
  ],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [
   "CODE:OBS:VQ_SCAN_RESULT"
  ],
  "판단할 수 없는 부분": []
 }
}
```

## 기존 질환과 새로운 질환이 함께 검토되는 경우 — T2D 확정(기준 충족) + 페리틴 20 — 철결핍 동반 검토(대체 질환 아님)

```json
{
 "title": "기존 질환과 새로운 질환이 함께 검토되는 경우",
 "case": "T2D 확정(기준 충족) + 페리틴 20 — 철결핍 동반 검토(대체 질환 아님)",
 "before": {
  "현재 의료진 판단": "type 2 diabetes mellitus · CONFIRMED",
  "인용 근거 확인": [
   "HbA1c: MATCH — 인용 7.0 % ↔ 기록 7.0 %",
   "fasting glucose: MATCH — 인용 130 mg/dL ↔ 기록 130 mg/dL"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "확정 단계 — 출처 진단 기준 충족"
   ],
   "근거 가치": [
    "ferritin: UNKNOWN_RELATION",
    "HbA1c: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']",
    "fasting glucose: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC']"
   ],
   "부족·문제": []
  },
  "혼동 가능한 질환": [
   {
    "질환": "MM:CKD",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   },
   {
    "질환": "철결핍",
    "역할": "B_COMORBIDITY_REVIEW",
    "공유": [],
    "차별": [
     "기준 조건 ferritin_below_lab_ref",
     "기준 조건 ferritin_lt_70"
    ]
   }
  ],
  "검증 문제": [
   "COMORB:MM:IRON_DEFICIENCY: 동반 검토: 철결핍 특이 근거 ['기준 조건 ferritin_below_lab_ref', '기준 조건 ferritin_lt_70']"
  ],
  "해결 가능성(문제별)": {
   "COMORB:MM:IRON_DEFICIENCY": "E"
  },
  "다음 확인(질문·기록·의료진 평가)": [],
  "추가 검사": [],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [],
  "판단할 수 없는 부분": []
 }
}
```

## 실제 검사 결과 이후 판단이 변경되는 경우 — PE 의심·흉통+호흡곤란+임상확률 중간 — 의심 합리, 확정 부족(CTPA 검토)

```json
{
 "title": "실제 검사 결과 이후 판단이 변경되는 경우",
 "case": "PE 의심·흉통+호흡곤란+임상확률 중간 — 의심 합리, 확정 부족(CTPA 검토)",
 "before": {
  "현재 의료진 판단": "pulmonary embolism · SUSPECTED",
  "인용 근거 확인": [
   "chest pain: MATCH — 기록 S000 PRESENT"
  ],
  "판단 검토": [
   "SUPPORTED"
  ],
  "판단 이유": {
   "계산 추적": [
    "의심 단계 — 진단 기준 조건 일부(또는 전부) 충족: pe_prob_intermediate_or_high, pe_prob_not_high"
   ],
   "근거 가치": [
    "chest pain: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.278 [1.039, 1.571], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
    "dyspnea: NONSPECIFIC_TRIGGER (실제 기록 LR+ 1.462 [1.312, 1.629], MINIMAL) · 지침 역할 ['NONSPECIFIC_TRIGGER']",
    "PE clinical probability: DIRECT_DIAGNOSTIC · 지침 역할 ['DIRECT_DIAGNOSTIC', 'EXCLUSION_RELEVANT']"
   ],
   "부족·문제": [
    "D4 진단 기준의 중요한 조건이 미확인임: ['ctpa_segmental_or_proximal_defect', 'vq_high_probability']"
   ]
  },
  "혼동 가능한 질환": [
   {
    "질환": "급성 심근경색",
    "역할": "A_ALTERNATIVE",
    "공유": [
     "Chest Pain"
    ],
    "차별": []
   },
   {
    "질환": "Cardiac Tamponade",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   },
   {
    "질환": "MM:AORTIC_DISSECTION",
    "역할": "D_KNOWLEDGE_LIMITED",
    "공유": [],
    "차별": []
   }
  ],
  "검증 문제": [
   "NEXT_STAGE: 의심은 뒷받침됨 — 확정 경로 미완(현재 단계에 필수 아님)",
   "DISC:MM:MYOCARDIAL_INFARCTION: 혼동 가능: 급성 심근경색 공유 ['Chest Pain']"
  ],
  "해결 가능성(문제별)": {
   "NEXT_STAGE": "C",
   "DISC:MM:MYOCARDIAL_INFARCTION": "C"
  },
  "다음 확인(질문·기록·의료진 평가)": [
   {
    "항목": "CODE:MM:ISCHAEMIC_SYMPTOMS",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "NEXT_STAGE"
    ]
   }
  ],
  "추가 검사": [
   {
    "검사": [
     "CTPA(분절 이상 결손 여부)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "적용 조건": [
     {},
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_CURRENT",
       "REFUTES_CURRENT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "12유도 ECG(새 허혈성 변화·병적 Q파)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     },
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "연속 cTn 측정(상승·하강 판정)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "고감도 cTn(검사법·검사실 상한 포함)"
    ],
    "상태": "CURRENT_REVIEW",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "적용 조건": [
     {}
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT",
       "POSITIVE_IN_BOTH",
       "REFUTES_ALT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [
     "양성은 MM:MYOCARDIAL_INFARCTION 와 현재 질환 모두에서 가능(출처) — 양성만으로 구별 안 됨"
    ],
    "최종 결정": "의료진"
   },
   {
    "검사": [
     "D-dimer(임상 확률 낮음·중간일 때)"
    ],
    "상태": "APPLICABILITY_UNKNOWN",
    "이유": "질문 응답과 무관하게 객관적 검사가 필요한 경로뿐 · 적용 조건 미확인",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION",
     "NEXT_STAGE"
    ],
    "적용 조건": [
     {
      "pe_prob_not_high": "U"
     }
    ],
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "NONSPECIFIC_ONE_SIDE",
       "REFUTES_CURRENT"
      ],
      "discrimination": "STRONG"
     }
    ],
    "한계": [],
    "최종 결정": "의료진"
   }
  ],
  "제안하지 않은 검사 조건(지침 검사 항목 없음)": [
   "CODE:OBS:VQ_SCAN_RESULT"
  ],
  "판단할 수 없는 부분": []
 },
 "actual_answer": [
  "CTPA"
 ],
 "after": {
  "변경된 환자 정보": [
   "CTPA"
  ],
  "달라진 판단": {
   "before": [
    "SUPPORTED"
   ],
   "after": [
    "CONTRARY_EVIDENCE",
    "SUPPORTED"
   ]
  },
  "기준 상태": {
   "before": "UNDETERMINED",
   "after": "UNDETERMINED"
  },
  "달라진 조건": {
   "ctpa_segmental_or_proximal_defect": {
    "before": "U",
    "after": "F"
   },
   "ctpa_normal": {
    "before": "U",
    "after": "T"
   }
  },
  "다음 확인·검사": [
   {
    "항목": "CODE:MM:ISCHAEMIC_SYMPTOMS",
    "방법": "Q7",
    "해결하려는 문제": [
     "DISC:MM:MYOCARDIAL_INFARCTION"
    ],
    "응답별(현재 판단)": {
     "PRESENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     },
     "ABSENT": {
      "closes_current": false,
      "criteria_after": "UNDETERMINED",
      "min_remaining_after": 1,
      "why": []
     }
    },
    "구별": [
     {
      "alt": "MM:MYOCARDIAL_INFARCTION",
      "labels": [
       "FAVORS_ALT"
      ],
      "discrimination": "STRONG",
      "stat": {
       "status": "NO_STATISTICS",
       "why": "검사·영상·기록 코드는 시행 선택 편향 때문에 통계를 쓰지 않음"
      }
     }
    ],
    "이것만으로 해결 못 하는 문제": [
     "CONFLICT",
     "NEXT_STAGE"
    ]
   }
  ],
  "검사 상태": [
   [
    [
     "12유도 ECG(새 허혈성 변화·병적 Q파)"
    ],
    "CURRENT_REVIEW"
   ],
   [
    [
     "연속 cTn 측정(상승·하강 판정)"
    ],
    "CURRENT_REVIEW"
   ],
   [
    [
     "고감도 cTn(검사법·검사실 상한 포함)"
    ],
    "CURRENT_REVIEW"
   ]
  ],
  "남은 검증 문제": [
   "NEXT_STAGE",
   "CONFLICT",
   "DISC:MM:MYOCARDIAL_INFARCTION"
  ]
 }
}
```

