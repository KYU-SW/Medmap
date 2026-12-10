# v5-2B-0 PE 의미 감사 — 기존 v4 관계 8개 · 검사 전 확률 · 혈역학 · D-dimer · 근위부 DVT

- 작성 2026-11-08. 기준 카탈로그: `hybrid4.graphs.normalized_relations()`(P2 카탈로그 + v3 덧층, 무수정)에서 관계 ID·조건 트리·인용을 읽음.
- 원문: ESC 2019 PE(OUP 본문, WebFetch 요약 모델 경유 발췌 — 원문 대조 재확인 권장). 2026 AHA/ACC PE 는 이번에도 원문 접근 불가(직접 요청 403) → **미국 지침과의 비교는 미수행**.
- 현재 코드 동작: `tools/pe_pretest_probe.py` 실측(`knowledge/v5_2b_p0_pe_code_behavior.json`). 아래 "실측" 표기는 이 결과.
- 상태 표기: 원문 확인 ≠ 전문의 검증. 모든 항목 CLINICIAN_REVIEW_PENDING, CLINICAL_PERFORMANCE_NOT_EVALUATED.

## 1. 이번에 새로 확인한 원문(v5-0B 미확인분)

| 구역 | 확인 내용 | 영향 |
|---|---|---|
| Table 4 | 혈역학 불안정 = 심정지(CPR 필요) / 폐쇄성 쇼크(SBP<90 또는 승압제 **AND** 말단 장기 저관류) / 지속 저혈압(SBP<90 또는 ≥40 mmHg 하강 >15분, 새 부정맥 아님) | v5-0B PE5-01 의 조건 구조 OR 는 원문과 불일치 → **SEMANTIC_CONFLICT(PE2B-09)** |
| §4.2 | 임상 확률 = 경험적 임상 판단 또는 예측 규칙(revised Geneva, Wells), 2단계 분류 병용 | 도구가 달라도 같은 '임상 확률' 개념. v4 는 도구를 추출하지만 판단에 쓰지 않음 |
| §4.5 | 음성 CTPA + 높은 확률의 추가 조사 여부는 논쟁적. **임상 판단과 CTPA 결과가 불일치하면 추가 검사 고려** | 높은 확률 음성 CTPA 보류(v4 UNCERTAIN)는 원문과 부합 |
| Figure 5 각주 b·c·e | 중등도 민감 D-dimer 는 낮은 확률 또는 **PE-unlikely** 에서만 / 입원 환자 D-dimer 'limited use' / YEARS 배제 기준(항목 0 + <1000, 항목 ≥1 + <500 µg/L) / 높은 확률 음성 CTPA 는 추가 영상 고려 | 2단계 분류는 원문이 직접 사용 — v4 미매핑은 누락 |
| §4.6 | 정상 관류 스캔 → 항응고 보류 안전 / high-probability 는 대부분 환자에서 진단적 / 비진단적은 추가 검사 | PE-PERFUSION-NORMAL 근거 문구 직접 확인(v5-0B 는 이전 인용에 의존) |
| §4.10 | CUS 는 PE 환자의 30–50% 에서 DVT / 근위부 DVT 는 추가 검사 없이 항응고 치료 근거로 충분 | 치료 결정 문구 확인 — PE 진단 SUPPORT 문구 아님 |
| §7.1.1 | 불안정: 침상 TTE, RV 기능장애로 즉시 재관류, CT 로 최종 확인 | 불안정 경로는 Figure 5 관계와 분리 |
| §7.1.2.1 | D-dimer 는 **임상 확률 평가 후** 첫 단계 / 높은 확률에서는 측정하지 않음 / CTPA 는 분절 이상 혈전이면 진단적, 높은 확률의 1차 검사 | 확률 미기록 → 보류(v4)와 부합 |
| §9.2 | 임신 중 D-dimer 지속 상승, 3분기 약 1/4 은 배제 기준 초과 / 정상 관류·음성 CTPA 는 임신에서 동등하게 안전 | 임신 D-dimer 별도 경로(PE5-04) 근거 보강 |
| 핵심 메시지 4·10 | 단독 아분절 PE 는 위양성 고려 / 무증상 추적 영상 비권고 | v4 아분절 UNCERTAIN·추적 NA 정책과 부합 |
| **미확인(NOT_FOUND)** | Table 6 행(확률별 수용·배제 기준), 권고표(이미지), 연령 보정 절단값 문구, 항응고 중 의심, **임상 확률의 시간에 따른 재평가** | 아래 판단의 한계 |

## 2. 관계별 감사(8개)

| v4 관계 | v4 방향·조건 | 원문 의미 | 차이 | 판정(이번) |
|---|---|---|---|---|
| PE-CTPA-POSITIVE | SUPPORT: 의심 단계 + 분절 이상 + 확률 중간·높음. 낮음 → UNCERTAIN, 아분절 → UNCERTAIN, 불안정 명시만 차단 | §7.1.2.1 분절 이상 = 진단적, 높은 확률 1차 검사. 낮은 확률 행은 Table 6(미확인) | 혈역학 미기록 통과(경로 범위 밖일 수 있음) | CLINICAL_INTERPRETATION_PENDING |
| PE-CTPA-NEGATIVE | WEAKEN: 의심 단계 + 확률 낮음·중간. 높음 → UNCERTAIN | 낮음·중간 배제, 높음 추가 영상 고려(각주 e), 불일치 시 추가 검사(§4.5) | ① LOW↔INTERMEDIATE 충돌도 보류(과잉) ② 시간 다른 평가도 충돌 ③ 2단계 미매핑 ④ 혈역학 미기록 통과 | CLINICAL_INTERPRETATION_PENDING |
| PE-DDIMER-NORMAL | WEAKEN: 의심 단계 + 절단값 명시 + (LOW+모든 검사법) 또는 (INTERMEDIATE+고민감). 높음·현장/중등도+중간 NA | 확률 평가 후, 높음 측정 안 함, 중등도 민감은 낮음/PE-unlikely, 입원 limited use, YEARS 는 자체 항목 기준 | ① 입원·임신 미반영 ② YEARS 에도 3단계 확률 요구(원문 구조와 다름) ③ 충돌 과잉 보류 ④ 항응고 중 문구 없음 | CLINICAL_INTERPRETATION_PENDING |
| PE-DDIMER-ELEVATED | 방향 없음 | §4.4 확인에 무용(v4 인용) | 없음 | NOT_DIRECTIONAL_EVIDENCE |
| PE-PERFUSION-NORMAL | WEAKEN: 의심 단계만 | §4.6 정상 관류 → 항응고 보류 안전(관리 결과 문구) | ① 혈역학 게이트 없음(다른 Figure 5 관계와 비일관) ② 확률 조합 미확인 ③ 관리 결과 → 배제 변환은 해석 | CLINICAL_INTERPRETATION_PENDING |
| PE-PROXIMAL-DVT | SUPPORT: suspected=True 만 | §4.10 치료 근거로 충분(VTE 확인), PE 진단 확인 문구 아님 | ① 치료 결정 → 진단 SUPPORT ② 단계·에피소드·혈역학 게이트 없음(치료 후 추적 DVT 에도 SUPPORT 가능) | **SEMANTIC_CONFLICT** |
| PE-FILLING-DEFECT | UNCERTAIN | CTPA 충만 결손 정의 문구 미확인 | 없음(보수적) | SOURCE_INCOMPLETE |
| PE-HISTORY-VTE | 방향 없음 | §4.2 예측 규칙 항목 | 없음 | NOT_DIRECTIONAL_EVIDENCE |

## 3. 검사 전 확률 충돌(CASE A~H) — 실측 vs 원문

실측은 같은 문장 템플릿으로 v4 추론기를 직접 호출한 결과(CTPA 음성 / 양성 / D-dimer 정상(ELISA·연령 보정)).

| 사례 | v4 실측 | 원문 기준 | 평가 |
|---|---|---|---|
| A 낮음 | WEAKEN / UNCERTAIN / WEAKEN | 배제 / Table 6 미확인 / 배제 | 부합(양성은 판단 불가로 보류가 안전) |
| B 중간 | WEAKEN / SUPPORT / WEAKEN | 배제 / 수용 / 고민감이면 배제 | 부합 |
| C 높음 | UNCERTAIN / SUPPORT / NOT_APPLICABLE | 추가 영상 고려 / 수용 / 측정 안 함 | 부합 |
| D 미기록 | 모두 INSUFFICIENT(UNKNOWN) | 확률 평가가 경로의 출발점 | 부합(정보 없음 → 보류) |
| E 낮음·높음 동시 | 모두 INSUFFICIENT(CONFLICT) | 적용 경로가 갈림 | **보류 타당(연구자 해석)** |
| F 시간에 따라 변경 | 모두 INSUFFICIENT(CONFLICT) | 재평가 문구 없음 | **원문 근거 없음** — v4 는 시각을 무시하고 에피소드 전체 값을 합침(`aggregate_facts`). '검사 직전 최신 평가 사용'도, '충돌 보류'도 원문으로 정할 수 없음 → 전문의 |
| G 다른 에피소드 | WEAKEN / UNCERTAIN / WEAKEN | 에피소드 분리 | 부합(에피소드 경계 정책 정상 작동) |
| H 도구 다름(낮음 Geneva·중간 Wells) | 모두 INSUFFICIENT(CONFLICT) | CTPA 음성·고민감 D-dimer 는 낮음·중간을 같은 배제 경로로 처리 | **과잉 보류** — 충돌 값이 모두 같은 경로 안이면 방향이 같음. CTPA 양성은 경로가 갈려 보류 타당 |
| (추가) 2단계 'PE unlikely' | 모두 INSUFFICIENT(UNKNOWN) | 원문이 2단계 분류를 직접 사용(각주 b) | **누락** — 최소한 중등도 민감 D-dimer 경로는 원문 직접 |

**정보 없음 vs 충돌의 차이(코드):** NOT_FOUND → DIRECTIONAL_PATH_UNKNOWN, 서로 다른 값 → DIRECTIONAL_PATH_CONFLICT. 둘 다 방향을 만들지 않는다는 점은 같고, 차이는 부족 정보 분류(누락 vs 충돌)뿐이다.

**지나친 보류(over-hold):** H(경로 내 충돌), 2단계 미매핑, YEARS 의 범주 요구.
**성급한 결정(premature):** 혈역학 미기록 통과(S1: CTPA 음성 WEAKEN, D-dimer WEAKEN 그대로), 근위부 DVT 의 게이트 부재.

**제안(적용 안 함):** 충돌 판정을 '값 집합'이 아니라 '관계별 적용 결과 집합'으로 — 충돌 값들을 각각 넣어 같은 방향이 나오면 그 방향, 갈리면 보류. 이 변경은 의학 해석(동일 경로 처리)에 기대므로 전문의 확인 후에만(CRQ-P02).

## 4. 혈역학 안정성 정책(A·B·C)

| 정책 | 원문 부합 | 문제 | 이번 판정 |
|---|---|---|---|
| A 현행(명시 불안정만 차단) | **충돌**: Figure 5 는 'without haemodynamic instability' 대상인데 미기록을 안정처럼 처리 | 실측 S1 — 미기록 + 낮은 확률에서 CTPA 음성 WEAKEN, D-dimer WEAKEN 출력 | 원문과 충돌 |
| B 안정성 문서화 필수 | 부합(경로 범위 조건) | 실제 기록에 안정성 문구가 드물어 대부분 보류. Table 4 항목(혈압·승압제·저관류·심정지) 추출 필요 | 원문과 부합, 임상 적용성은 전문가 판단 |
| C 경로별 | 부합(Figure 4·5 경로 분리 구조) | 근위부 DVT(§7.1.1 불안정 경로에서도 침상 CUS 언급)·과거력은 대상 밖. PE-PERFUSION-NORMAL 에 현재 게이트가 없어 C 적용 시 추가 필요 | 원문과 부합, **미기록 처리(보류/경고)는 확인 불충분** |

- 시간에 따른 상태 변화: 원문 문구 없음(확인 불충분). v5-2A.2 사건·환자 이력 구조로 '판단 시점의 상태'를 쓸 수는 있으나 어떤 시점의 안정성이 요구되는지는 전문의 판단.
- 변경 대상(제안): PE-CTPA-POSITIVE·PE-CTPA-NEGATIVE·PE-DDIMER-NORMAL 의 `haemodynamic_instability` 게이트 `unknown_policy` BLOCK_ONLY_IF_TRUE → HOLD(B·C 공통), PE-PERFUSION-NORMAL 에 같은 게이트 추가(C), 새 사실 키 Table 4 세 항목. **v4 는 수정하지 않음** — v5-2B-Research 별도 카탈로그로만.

## 5. D-dimer 적용 조건(경로별)

| 경로 | 필요 조건(원문) | 확인 수준 |
|---|---|---|
| 3단계 확률 + 고민감(ELISA 계열) | 낮음·중간, 절단값 | SOURCE_PARTIAL |
| 3단계/2단계 + 중등도 민감·현장 | 낮음 또는 PE-unlikely | SOURCE_PARTIAL |
| YEARS | YEARS 항목 수 + 1000/500 µg/L — **3단계 범주 불필요** | SOURCE_PARTIAL |
| 연령 보정 | v4 인용 §4.4 '연령·확률 보정 절단값 대안 가능' | v4 인용(이번 미재확인) |
| 높은 확률 | 측정하지 않음 → NOT_APPLICABLE | SOURCE_PARTIAL |
| 입원 | limited use — 제외/주의 결정 불가 | CRQ-02 |
| 임신 | 상승·임신 YEARS 연구 — 별도 경로 | CRQ(PE5-04) |
| 항응고 치료 중 | 문구 없음 | NOT_FOUND |

모든 항목이 모든 경로에서 필수인 것이 아니다: YEARS 경로는 3단계 확률을 요구하지 않고, 고민감 검사 경로는 검사법 확인이 필요하다.

## 6. 근위부 DVT

- 세 가지를 구분: (1) DVT 진단(초음파 소견) (2) VTE 치료 결정(원문 §4.10: 추가 검사 없이 항응고 충분) (3) PE 진단(원문 문구 없음, DVT 는 PE 의 30–50% 에서만).
- v4 SUPPORT 는 (2)를 (3)으로 옮긴 것 → **SEMANTIC_CONFLICT**. 대안: 'VTE_TREATMENT_SUFFICIENT'(비방향 상태) + PE 방향 없음. 근위부·원위부 추출 필요. 치료 후 추적 기록 차단 게이트도 필요.
