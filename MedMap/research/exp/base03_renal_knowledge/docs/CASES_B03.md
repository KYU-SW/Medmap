# BASE-03 합성 사례 A~J 실행 결과(자동 생성 — outputs/cases_b03_results.json)

합성 입력만. 자체 검증(독립 검증 아님). 의사 잠정 진단은 검토 대상 가설로만 들어가며 진단 근거로 쓰이지 않는다.

| 사례@시점 | 의사 가설(엔진 반영) | AKI 판정 | AKI 최소 단계 | 더 높을 수 있음(미확인) | CKD 판정 | G·A 범주 | 엔진 결정(aki_b03/ckd04a) |
|---|---|---|---|---|---|---|---|
| A@T+0h | A_w1 급성 신손상 SET(반영) | CRITERIA_MET | 1 | 4개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | SUPPORTED/UNKNOWN |
| B@T+0h | B_w1 급성 신손상 SET(반영) | CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) | None | 0개 기준 | CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) | - · - | UNKNOWN/UNKNOWN |
| C@T+0h | C_w1 급성 신손상 SET(반영) | INSUFFICIENT_DATA | None | 0개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | UNKNOWN/UNKNOWN |
| D@T+0h | D_w1 만성 신장병 SET(반영) | INSUFFICIENT_DATA | None | 0개 기준 | CHRONICITY_CRITERIA_MET | G3b · A2 | UNKNOWN/SUPPORTED |
| E@T+0h | E_w1 만성 신장병 SET(반영) | INSUFFICIENT_DATA | None | 0개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | UNKNOWN/UNKNOWN |
| F@T+0h | F_w1 만성 신장병 SET(반영) | CRITERIA_MET | 1 | 4개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | SUPPORTED/UNKNOWN |
| G@T+0h | G_w1 급성 신손상 SET(반영), G_w2 만성 신장병 SET(반영) | CRITERIA_MET | 1 | 4개 기준 | CHRONICITY_CRITERIA_MET | - · - | SUPPORTED/SUPPORTED |
| H@T+0h | H_w1 급성 신손상 SET(반영) | CRITERIA_MET | 3 | 0개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | SUPPORTED/UNKNOWN |
| I@T+0h | I_w1 급성 신손상 SET(반영) | CRITERIA_MET | 1 | 4개 기준 | INSUFFICIENT_DATA(최신 크레아티닌의 eGFR 없음 — 이전 eGFR 로 미충족 판정하지 않음) | - · - | SUPPORTED/UNKNOWN |
| I@T+3h | I_w1 급성 신손상 SET(반영) | CRITERIA_MET | 2 | 3개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | SUPPORTED/UNKNOWN |
| J@T+0h | J_w1 급성 신손상 SET(반영), J_w2 급성 신손상 WITHDRAW(미반영:ENTERED_AFTER_AS_OF) | CRITERIA_MET | 1 | 4개 기준 | ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) | - · - | SUPPORTED/UNKNOWN |
| J@T+2h | J_w1 급성 신손상 SET(미반영), J_w2 급성 신손상 WITHDRAW(미반영) | OBSERVED_CRITERIA_NOT_MET_OTHERS_UNKNOWN(배제 아님) | None | 0개 기준 | CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) | - · - | UNKNOWN/UNKNOWN |

## A@T+0h — 의사 AKI 의심, AKI 기준 충족(48시간 0.4 상승)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=ABSENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H, 원본 A_c1:raw,A_c2:raw)
- 기준 미충족(관측): SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.400)
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 1단계, 미확인으로 더 높을 수 있는 기준: 소변량 <0.5 mL/kg/h ≥12시간, 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: {"2150-03-10T06:00:00+00:00": {"baseline_event_ids": ["A_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## B@T+0h — 의사 AKI 의심, 관측 기준 미충족(크레아티닌 변화 작음·소변량 정상 기록 8시간)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=ABSENT; SCr 7일 안 기저치 대비 ≥1.5배=ABSENT; 소변량 <0.5 mL/kg/h 6시간=ABSENT
- 지지 근거: 없음
- 기준 미충족(관측): SCr 48시간 안 ≥0.3 mg/dL 상승(OBSERVED_PAIRS_RISE_LT_0_3); SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.200); 소변량 <0.5 mL/kg/h 6시간(COVERED_H=8.00;LONGEST_QUALIFYING_H=0.00)
- 미확인: 없음
- 중증도: 최소 None단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: 없음
- 추가 확인(AKI): 없음
- CKD: CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) — 적용 기준 eGFR <60 ≥3개월 지속=ABSENT; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 없음
- 안전성 권고: 없음
- 적용 규칙 출처: 
- 기저치 사용: {"2150-03-09T04:00:00+00:00": {"baseline_event_ids": ["B_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}, "2150-03-10T06:00:00+00:00": {"baseline_event_ids": ["B_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: 없음
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## C@T+0h — 의사 AKI 의심, 과거 크레아티닌·소변량 없음

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=UNCERTAIN; SCr 7일 안 기저치 대비 ≥1.5배=UNCERTAIN; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: 없음
- 기준 미충족(관측): 없음
- 미확인: SCr 48시간 안 ≥0.3 mg/dL 상승: SINGLE_SCR_NO_COMPARISON; SCr 7일 안 기저치 대비 ≥1.5배: SINGLE_SCR_NO_COMPARISON; 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 None단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: 없음
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## D@T+0h — 의사 CKD 의심, 만성성 확인(eGFR <60 120일 지속 + ACR 30–300 97일 지속)

- 의사 잠정 진단: 만성 신장병 → MM:CKD (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=UNCERTAIN; SCr 7일 안 기저치 대비 ≥1.5배=UNCERTAIN; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: 없음
- 기준 미충족(관측): 없음
- 미확인: SCr 48시간 안 ≥0.3 mg/dL 상승: NO_PAIR_WITHIN_48H; SCr 7일 안 기저치 대비 ≥1.5배: BASELINE_OLDER_THAN_7D:RATIO=1.031:PRESUMPTION_REQUIRED; 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 None단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): aki_b03:A31
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28)
- 추가 확인(AKI): 기저 크레아티닌(측정값) 확인, 소변량·체중 기록 확인
- CKD: CHRONICITY_CRITERIA_MET — 적용 기준 eGFR <60 ≥3개월 지속=PRESENT; ACR ≥30 mg/g ≥3개월 지속=PRESENT; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G ['G3b'] A ['A2']; 보류 없음; 미확인 ['판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD']; 추가 확인 없음
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A31=KDIGO-AKI-2012 Table 6 p.23(pdf 26) Susceptibilities: CKD; ckd04a:C13=KDIGO-CKD-2024 GFR categories pdf 11; 예외 pdf 61; ckd04a:C21=KDIGO-CKD-2024 Albuminuria categories pdf 11; ckd04a:K01=CON22 p.975 SCREENING AND DIAGNOSIS; ckd04a:K02=CON22 p.975; ckd04a:K05=CON22 p.975
- 기저치 사용: 없음
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## E@T+0h — 의사 CKD 의심, 일회성 eGFR 감소

- 의사 잠정 진단: 만성 신장병 → MM:CKD (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=UNCERTAIN; SCr 7일 안 기저치 대비 ≥1.5배=UNCERTAIN; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: 없음
- 기준 미충족(관측): 없음
- 미확인: SCr 48시간 안 ≥0.3 mg/dL 상승: SINGLE_SCR_NO_COMPARISON; SCr 7일 안 기저치 대비 ≥1.5배: SINGLE_SCR_NO_COMPARISON; 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 None단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: 없음
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## F@T+0h — 의사 CKD 의심, 단기간 크레아티닌 상승(0.9 → 1.5, 37시간)

- 의사 잠정 진단: 만성 신장병 → MM:CKD (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=PRESENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H, 원본 F_c1:raw,F_c2:raw); SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.667, 원본 F_c1:raw,F_c2:raw)
- 기준 미충족(관측): 없음
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 1단계, 미확인으로 더 높을 수 있는 기준: 소변량 <0.5 mL/kg/h ≥12시간, 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A02=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: {"2150-03-10T07:00:00+00:00": {"baseline_event_ids": ["F_c1:raw"], "baseline_mg_dl": [0.9, 0.9], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## G@T+0h — AKI 와 CKD 동시 존재(1.6 안정 200일 → 2.5 급상승)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True); 만성 신장병 → MM:CKD (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=PRESENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H, 원본 G_c3:raw,G_c4:raw); SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.562, 원본 G_c3:raw,G_c4:raw)
- 기준 미충족(관측): 없음
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 1단계, 미확인으로 더 높을 수 있는 기준: 소변량 <0.5 mL/kg/h ≥12시간, 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): aki_b03:A31
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: CHRONICITY_CRITERIA_MET — 적용 기준 eGFR <60 ≥3개월 지속=PRESENT; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 ['G 범주 보류: 크레아티닌 비정상 상태(PRESENT:AKI_SCR_CRITERION_MET) — KDIGO 2024 pdf 61']; 미확인 ['ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:ORDER_TEST:urine_albumin_creatinine_ratio']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A02=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); aki_b03:A31=KDIGO-AKI-2012 Table 6 p.23(pdf 26) Susceptibilities: CKD; ckd04a:C32=KDIGO-CKD-2024 PP 1.1.1.1 pdf 34; ckd04a:K01=CON22 p.975 SCREENING AND DIAGNOSIS; ckd04a:K05=CON22 p.975
- 기저치 사용: {"2150-03-10T07:00:00+00:00": {"baseline_event_ids": ["G_c3:raw"], "baseline_mg_dl": [1.6, 1.6], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## H@T+0h — 크레아티닌 1단계 vs 소변량 3단계(<0.3 mL/kg/h 26시간)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=ABSENT; 소변량 <0.5 mL/kg/h 6시간=PRESENT
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H, 원본 H_c1:raw,H_c2:raw); 소변량 <0.5 mL/kg/h 6시간(SPAN_H=26.00;WEIGHT_KG=70.0, 원본 H_uo0:raw,H_uo1:raw,H_uo2:raw,H_uo3:raw,H_uo4:raw,H_uo5:raw,H_uo6:raw,H_uo7:raw,H_uo8:raw,H_uo9:raw,H_uo10:raw,H_uo11:raw,H_uo12:raw,H_uo13:raw,H_uo14:raw,H_uo15:raw,H_uo16:raw,H_uo17:raw,H_uo18:raw,H_uo19:raw,H_uo20:raw,H_uo21:raw,H_uo22:raw,H_uo23:raw,H_uo24:raw,H_uo25:raw,H_wt:raw)
- 기준 미충족(관측): SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.400)
- 미확인: 없음
- 중증도: 최소 3단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A03=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A12=KDIGO-AKI-2012 Table 2 '<0.5 ml/kg/h for ≥12 hours'; aki_b03:A16=KDIGO-AKI-2012 Table 2 '<0.3 ml/kg/h for ≥24 hours'; aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: {"2150-03-10T08:00:00+00:00": {"baseline_event_ids": ["H_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: 없음
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## I@T+0h — 검사 단위·가용 시각 문제(μmol/L 환산, 단위 오류 값, T 이후 가용 결과)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=UNCERTAIN; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H;UNIT_UNUSABLE_VALUES_PRESENT, 원본 I_c1:raw,I_c2:raw)
- 기준 미충족(관측): 없음
- 미확인: SCr 7일 안 기저치 대비 ≥1.5배: RATIO_PESS=1.357;UNIT_UNUSABLE_VALUES_PRESENT; 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 1단계, 미확인으로 더 높을 수 있는 기준: 소변량 <0.5 mL/kg/h ≥12시간, 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: INSUFFICIENT_DATA(최신 크레아티닌의 eGFR 없음 — 이전 eGFR 로 미충족 판정하지 않음) — 적용 기준 eGFR <60 ≥3개월 지속=ABSENT; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음', '최신 크레아티닌의 eGFR 미계산(단위 μmol/L 등 — 기존 계산기 mg/dL 전용)']; 추가 확인 없음
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11)
- 기저치 사용: {"2150-03-09T14:00:00+00:00": {"baseline_event_ids": ["I_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['SCR_UNIT_UNUSABLE', 'I_c3:raw', 'UNIT:mmol/L'], ['UO_NOT_AVAILABLE'], ['NEWER_SCR_WITHOUT_EGFR', '2150-03-09T04:00:00+00:00', '2150-03-09T14:00:00+00:00']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## I@T+3h — 검사 단위·가용 시각 문제(μmol/L 환산, 단위 오류 값, T 이후 가용 결과)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T09:00:00+00:00, T 반영=True)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=PRESENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H;UNIT_UNUSABLE_VALUES_PRESENT, 원본 I_c2:raw,I_c4:raw); SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=2.000;UNIT_UNUSABLE_VALUES_PRESENT, 원본 I_c1:raw,I_c4:raw)
- 기준 미충족(관측): 없음
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 2단계, 미확인으로 더 높을 수 있는 기준: 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A02=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A11=KDIGO-AKI-2012 Table 2 '2.0–2.9 times baseline'; aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: {"2150-03-09T14:00:00+00:00": {"baseline_event_ids": ["I_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}, "2150-03-10T08:00:00+00:00": {"baseline_event_ids": ["I_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['SCR_UNIT_UNUSABLE', 'I_c3:raw', 'UNIT:mmol/L'], ['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [], "corrections": []} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## J@T+0h — 검사 결과 정정(T+1h 가용) + 의사 가설 철회(T+1.5h)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T08:00:00+00:00, T 반영=True); 급성 신손상 → MM:AKI (WITHDRAW, 입력 2150-03-10T11:30:00+00:00, T 반영=False)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=PRESENT; SCr 7일 안 기저치 대비 ≥1.5배=ABSENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: SCr 48시간 안 ≥0.3 mg/dL 상승(RISE_GE_0_3_WITHIN_48H, 원본 J_c1:raw,J_c2:raw)
- 기준 미충족(관측): SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.400)
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 1단계, 미확인으로 더 높을 수 있는 기준: 소변량 <0.5 mL/kg/h ≥12시간, 신대체요법 시작, 소변량 <0.3 mL/kg/h ≥24시간, 무뇨 ≥12시간
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: MM:CKD(공존 가능 — KDIGO 2012 p.30), AKD(기저치 없는 SCr 상승 — KDIGO 2012 p.28), 최근 AKI·AKD(KDIGO 2024 PP 1.1.3.2)
- 추가 확인(AKI): do:CONSIDER:aki_cause_evaluation, do:CONSIDER:kidney_perfusion_evaluation_volume_status_urinary_indices, do:CONSIDER:kidney_reassessment_3_months_after_aki, do:CONSIDER:kidney_ultrasound_for_obstruction, do:CONSIDER:urine_sediment_serologic_hematologic_testing, do:MONITOR:scr_and_urine_output_for_staging, 소변량·체중 기록 확인
- CKD: ABNORMAL_MARKER_CHRONICITY_UNPROVEN(단일·단기 이상 — CKD 확정 안 함) — 적용 기준 eGFR <60 ≥3개월 지속=UNKNOWN; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['eGFR <60 ≥3개월 지속: UNCERTAIN', 'ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 ['do:CONSIDER:recent_aki_or_akd', 'do:ORDER_TEST:repeat_egfr_acr_beyond_3_months']
- 안전성 권고: 없음
- 적용 규칙 출처: aki_b03:A01=KDIGO-AKI-2012 Rec 2.1.1 p.8(pdf 11); aki_b03:A04=KDIGO-AKI-2012 Rec 2.1.1; aki_b03:A10=KDIGO-AKI-2012 Table 2 p.8(pdf 11); aki_b03:A20=KDIGO-AKI-2012 Rec 2.1.3·2.3.1 p.8(pdf 11); aki_b03:A21=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Decreased kidney perfusion; aki_b03:A22=KDIGO-AKI-2012 Table 5 p.22(pdf 25) GN·vasculitis·interstitial nephritis·TMA; aki_b03:A23=KDIGO-AKI-2012 Table 5 p.22(pdf 25) Urinary tract obstruction — Kidney ultrasound; aki_b03:A24=KDIGO-AKI-2012 Rec 2.3.2 p.8(pdf 11); aki_b03:A25=KDIGO-AKI-2012 Rec 2.3.4 p.8(pdf 11); ckd04a:C30=KDIGO-CKD-2024 PP 1.1.3.2 pdf 34(S149); ckd04a:C31=KDIGO-CKD-2024 PP 1.1.3.1(vi)·1.1.1.2 pdf 34
- 기저치 사용: {"2150-03-10T06:00:00+00:00": {"baseline_event_ids": ["J_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [["J_c2", "J_c2corr"]], "corrections": [["J_c2", "J_c2corr", "CORRECTION_AFTER_AS_OF_IGNORED"]]} / 검사 사건 경로 {"dropped_merged_or_corrected": [], "derived_from_mimic_evidence": [], "without_evidence": []}

## J@T+2h — 검사 결과 정정(T+1h 가용) + 의사 가설 철회(T+1.5h)

- 의사 잠정 진단: 급성 신손상 → MM:AKI (SET, 입력 2150-03-10T08:00:00+00:00, T 반영=False); 급성 신손상 → MM:AKI (WITHDRAW, 입력 2150-03-10T11:30:00+00:00, T 반영=False)
- 적용 기준(AKI): SCr 48시간 안 ≥0.3 mg/dL 상승=ABSENT; SCr 7일 안 기저치 대비 ≥1.5배=ABSENT; 소변량 <0.5 mL/kg/h 6시간=UNKNOWN
- 지지 근거: 없음
- 기준 미충족(관측): SCr 48시간 안 ≥0.3 mg/dL 상승(OBSERVED_PAIRS_RISE_LT_0_3); SCr 7일 안 기저치 대비 ≥1.5배(RATIO_PESS=1.100)
- 미확인: 소변량 <0.5 mL/kg/h 6시간: NOT_IN_RECORD; 소변량 기록 없음(정상으로 가정하지 않음)
- 중증도: 최소 None단계, 미확인으로 더 높을 수 있는 기준: 없음
- 위험 맥락(진단 근거 아님): 없음
- 다른 검토 질환: 없음
- 추가 확인(AKI): 소변량·체중 기록 확인
- CKD: CRITERIA_NOT_MET_IN_OBSERVED_DATA(배제 아님) — 적용 기준 eGFR <60 ≥3개월 지속=ABSENT; ACR ≥30 mg/g ≥3개월 지속=UNKNOWN; 판단 시점 이전 CKD 진단 기록=UNKNOWN; G - A -; 보류 없음; 미확인 ['ACR ≥30 mg/g ≥3개월 지속: NOT_IN_RECORD', '판단 시점 이전 CKD 진단 기록: NOT_IN_RECORD', 'UACR 결과 없음']; 추가 확인 없음
- 안전성 권고: 없음
- 적용 규칙 출처: 
- 기저치 사용: {"2150-03-10T06:00:00+00:00": {"baseline_event_ids": ["J_c1:raw"], "baseline_mg_dl": [1.0, 1.0], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}}
- 해석 문제: [['UO_NOT_AVAILABLE']]
- 병합·정정: {"merged_duplicates": [], "same_event_divergent": [["J_c2", "J_c2corr"]], "corrections": [["J_c2", "J_c2corr", "PREVIOUS_DEPRECATED_NOT_DELETED"]]} / 검사 사건 경로 {"dropped_merged_or_corrected": ["J_c2"], "derived_from_mimic_evidence": [], "without_evidence": []}
