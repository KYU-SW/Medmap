# v5-2B-0 전문의 검토 질문

- 모든 항목 **CLINICIAN_REVIEW_PENDING**(답변 없음). 답변을 대신 만들지 않는다.
- 기존 CRQ 는 `hybrid_reassessment_v5_0/docs/V5_0_CLINICAL_REVIEW_QUEUE.md` 원문을 확인해 연결했다. 신규 질문은 CRQ-P·CRQ-M·CRQ-C 로 표기.
- "현재 판단"은 v4 실측(`knowledge/v5_2b_p0_pe_code_behavior.json`) 또는 v5-1 구현. "후보 판단"은 `knowledge/v5_2b_p0_relation_review.json`.

## 우선순위

| 순위 | 질문 | 이유 |
|---|---|---|
| 1 | CRQ-P01(=CRQ-01·17 혈역학 미기록) | 현재 코드가 방향을 '성급히' 내는 유일한 확인된 경로(실측 S1) |
| 2 | CRQ-P02(검사 전 확률 충돌) | 과잉 보류(H)·원문 공백(F) — 기록에서 흔한 상황 |
| 3 | CRQ-04(근위부 DVT) | 의미 충돌(치료 → 진단) + 게이트 없음 |
| 4 | CRQ-07·08(MI 배제 조건) | ACS·MI 의 유일한 WEAKEN 후보 |
| 5 | CRQ-06(허혈 증상 판정) | MI likely 후보의 증상 경로 |
| 6 | CRQ-10·11·15(심낭염) | 분류 계산 정확성(방향 아님) |
| 7 | CRQ-09(속발성 MI) | 다질환 공존 시 가설 제기 |
| 8 | CRQ-02·PE5-04(입원·임신 D-dimer), CRQ-P03(2단계 분류), CRQ-P04(YEARS) | 적용 범위 확장 |

## PE

### CRQ-P01 (CRQ-01·CRQ-17 구체화) 혈역학 상태 미기록
- **상황:** 응급실 PE 의심, 노트에 "Clinical probability was assessed as low using the Wells score." 혈압·승압제·의식·젖산 기록 없음. CTPA 음성.
- **현재(v4 실측 S1):** PE-CTPA-NEGATIVE WEAKEN, D-dimer 정상 WEAKEN.
- **후보:** UNDETERMINED(안정성 미확인으로 보류) 또는 경고 부착.
- **지침:** ESC 2019 Figure 5 제목(혈역학 불안정 없는 환자), Table 4(심정지 / 폐쇄성 쇼크 = 저혈압·승압제 AND 저관류 / 지속 저혈압 >15분).
- **해석 차이:** 원문은 경로 대상만 정하고 미기록 처리를 말하지 않음.
- **선택지:** (a) 보류 (b) 활력징후가 Table 4 항목 '없음'을 보일 때만 적용 (c) 적용 + 경고 (d) 응급실 의심 평가 맥락이면 안정으로 간주.
- **필요 이유:** 실제 기록에서 안정성 명시가 드물어 선택에 따라 판단 가능 비율이 크게 달라짐.

### CRQ-P02 검사 전 확률 기록 충돌
- **상황 1(H):** 08시 "low (revised Geneva)", 08시 다른 의사 "intermediate (Wells)". 10시 CTPA 음성.
- **상황 2(E):** 같은 시각 "low" 와 "high" 기록. CTPA 음성.
- **상황 3(F):** 08시 "low", 09시 증상 악화 후 "high" 재평가, 10시 CTPA 음성.
- **현재:** 세 상황 모두 INSUFFICIENT_EVIDENCE(DIRECTIONAL_PATH_CONFLICT).
- **후보:** 상황 1 = WEAKEN 가능(낮음·중간 모두 배제 경로), 상황 2 = 보류, 상황 3 = 미정.
- **지침:** ESC 2019 §4.2(경험적 판단·예측 규칙 병용), §4.5(임상 판단과 CTPA 불일치 시 추가 검사), Figure 5 각주 e. 재평가 문구는 찾지 못함.
- **선택지:** 상황 3에서 (a) 검사 직전 최신 평가 사용 (b) 가장 높은 평가 사용 (c) 보류 (d) 평가 도구 우선순위 규칙.
- **필요 이유:** v4 는 시각·도구를 무시하고 합침. 상황 1 처럼 결론이 같아도 보류됨.

### CRQ-P03 2단계 분류("PE unlikely/likely")
- **상황:** "PE was considered unlikely according to the Wells score." + D-dimer(중등도 민감) 정상 / CTPA 음성.
- **현재:** INSUFFICIENT(UNKNOWN) — 2단계 표현을 매핑하지 않음.
- **지침:** Figure 5 각주 b(중등도 민감 D-dimer 는 낮은 확률 **또는 PE-unlikely**), §4.2 2단계 분류.
- **질문:** PE-unlikely 를 D-dimer 경로에서 LOW 와 같이 볼 수 있는가? CTPA 음성 경로에서 LOW/INTERMEDIATE 로 볼 수 있는가?

### CRQ-P04 YEARS
- **상황:** YEARS 항목 0개, D-dimer 800 µg/L, 3단계 확률 기록 없음.
- **현재:** v4 는 YEARS 절단값에도 3단계 확률을 요구 → 보류.
- **지침:** Figure 5 각주 c(항목 0 + <1000, 항목 ≥1 + <500 µg/L 이면 배제).
- **질문:** YEARS 경로는 3단계 확률 없이 적용해야 하는가? YEARS 항목을 기록에서 판정해도 되는가?

### CRQ-04 (구체화) 근위부 DVT
- **상황 1:** PE 의심, 하지 초음파에서 대퇴정맥 DVT. **상황 2:** 3개월 항응고 후 추적 초음파 기록에 근위부 DVT 언급.
- **현재:** 두 상황 모두 PE-PROXIMAL-DVT SUPPORT 가능(suspected 만 확인).
- **후보:** 상황 1 = 'VTE 치료 근거 충족'(비방향), PE 방향 없음. 상황 2 = 적용 안 함.
- **지침:** ESC 2019 §4.10(추가 검사 없이 항응고 충분, PE 의 30–50% 에서 DVT), §7.1.1.
- **선택지:** (a) 비방향 상태로 분리 (b) 약한 SUPPORT 유지 + 단계 게이트 (c) 현행.

### CRQ-02 / PE5-04 입원·임신 D-dimer
- **상황:** 입원 5일째 PE 의심, D-dimer(ELISA) 정상, 확률 낮음. / 임신 3분기, D-dimer 정상.
- **현재:** 둘 다 WEAKEN 가능(입원·임신 조건 미반영).
- **지침:** Figure 5 각주 b(입원 limited use), §9.2.1(임신 D-dimer 상승, 임신 YEARS).
- **선택지:** 적용 제외 / 주의 표시 / 별도 경로.

### CRQ-P05 V/Q high-probability
- **상황:** CTPA 금기, V/Q 'high probability'.
- **현재:** 관계 없음.
- **지침:** §4.6 'considered diagnostic of PE in most patients'. Table 6 확률 조합 미확인.
- **질문:** 임상 확률과 무관하게 SUPPORT 로 쓸 수 있는가, 'most patients' 예외 조건은?

## ACS·MI

### CRQ-06 (구체화) 허혈 증상 판정
- **상황:** 트로포닌 상승·하강(성별 99백분위 초과), 노트에 "chest pain" 만(성격·발생 양상 미기술). ECG 새 변화 없음.
- **현재:** v5-1 급성 손상 연구 분류만, MI 판단 없음.
- **후보:** MI2B-02 의 증상 경로 보류, ECG·Q파 경로만 구조화.
- **지침:** UDMI5 Box 3, §12(흉통은 민감·비특이, 전형/비전형 구분 비권장, 급성 = 갑작스러운 발생·변화).
- **질문:** 기록에서 '허혈과 일치하는 증상'으로 판정하려면 어떤 요소(급성 발생·양상·동반 증상·의사의 '허혈성' 명시)가 필요한가?

### CRQ-07·08 (구체화) MI 배제 조건
- **상황 1:** 증상 1시간 후 hs-cTnT 단일 8 ng/L(검출 한계 이상, 99백분위 미만). **상황 2:** 0h·1h 모두 99백분위 미만, 검사법 기록 없음. **상황 3:** 단일 측정 검출 한계 미만, 증상 6시간 경과.
- **현재:** MI 판단 없음.
- **후보:** 상황 1 = WEAKEN 금지(조기·연속 필요), 상황 2 = UNKNOWN(검사법별 임계값), 상황 3 = 후보(단, §14.1.5 의 '위험 분류 임계값' 지위 충돌).
- **지침:** UDMI5 §14.1.3('safely exclude ... with a single measurement in many patients'), §14.1.5('thresholds ... for risk stratification, rather than to ... confirm a final diagnosis'), Box 6.
- **질문:** 'MI 진단 기준 미충족'(WEAKEN)으로 쓸 최소 조건은? 단일 측정 배제를 진단 배제로 볼 수 있는가?

### CRQ-09 (구체화) PE 환자의 트로포닌 상승
- **상황:** CTPA 로 PE 확진, 트로포닌 상승·하강, 흉통 없음, ECG 우측 부하 소견.
- **현재:** MI 가설 자동 생성 없음, 트로포닌은 PE 방향 근거 아님(PE5-08).
- **후보:** 속발성 MI '고려'(가설 제기)는 허혈 특징 ≥1 일 때만, 확진은 영상.
- **지침:** UDMI5 Box 4, §7.2.2('cannot be reliably established using symptoms or signs ... and cardiac troponin levels alone').
- **질문:** ECG 우측 부하·전반적 ST 변화를 '허혈성 ECG 변화'로 볼 수 있는가? 의사가 가설을 세우지 않았을 때 MedMap 이 속발성 MI 검토를 제안해도 되는가?

## 심낭염

### CRQ-10 (부분 해소) 임상 양상
- **상황:** "Chest pain." 만 기록(흉막성·체위성 미기술) + CRP 상승 1개.
- **현재:** v5-1 은 흉통 일반을 임상 양상으로 인정 → Possible.
- **지침:** ESC 2025 §4.4.1('usually ... pleuritic and/or positional chest pain (>80%)'), Table 4 각주 b(드물게 무증상).
- **질문:** 비특이 흉통도 임상 양상인가? 발병 ≤4주 조건을 확인해야 하는가?

### CRQ-11 (구체화) 추가 기준 0개
- **상황:** 흉막성 흉통, 마찰음 없음, ECG 정상, CRP 정상, TTE 삼출 없음, CMR 미시행.
- **현재:** v5-1 은 CMR 미확인 → UNKNOWN(등급 미확정).
- **지침:** Table 4('Only clinical presentation without additional criteria'), §4.4.3(CMR 은 불분명한 경우), §5.5.2(첫 발작 TTE 정상 40–50%).
- **질문:** CMR 미시행이어도 'Unlikely/rejected' 로 분류하는가? 이 등급을 심낭염 가능성 '약화'로 보고해도 되는가?

### CRQ-15 영상 기준 계수
- **상황:** 흉통 + 새 삼출 + CMR 심낭 LGE, 나머지 음성.
- **현재:** v5-1 은 두 방식을 함께 출력(2개 → Definite, 1개 → Possible).
- **지침:** Table 4 Imaging 행에 두 항목, '>1 additional criterion' — 계수 규칙 문구 없음.
- **질문:** 2개인가 1개인가?
