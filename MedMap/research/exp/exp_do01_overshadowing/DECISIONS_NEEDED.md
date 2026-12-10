# EXP-DO-01A 설계 결정 기록

## 2차 gate(2026-11-23 23:36) 후속 — 프로브는 옵션 (a) 채택: ALWAYS HOLD 구조 칸, RULE_OUT_DIRECTION 은 모든 기준선 구조적 0, 짝 비교는 T1 A×C2 교차표

## 사용자 결정(2026-11-23) — 반영 완료
| # | 결정 | 반영 위치 |
|---|---|---|
| D1 | 주 분석 = ED 도착 후 24h 이내 첫 CTPA. 24h 밖은 제외하고 흐름표에 건수. ED 체류/퇴실 후 위치는 교락 기록 | `run_dev_pilot.classify_visit`, `CTPA_WINDOW`, PROTOCOL §2 |
| D2 | 첫 CTPA 로 라벨. 첫 음성 → 같은 창 안 이후 양성은 `DISCORDANT_FIRST_NEG_LATER_POS`(합산 금지) | `classify_visit`, `choose_visits` |
| D3 | 주 = 최악값(HR·RR 최대, SpO2·SBP 최소), 민감도 = 마지막 값. 과장 가능성은 한계로 기록 | `asof_adapter.VITAL_WORST`·`vital_rule`, `VARIANTS` |
| D4 | HPO 원문 확인: def 에 수치 없음, comment 에 성인 >20 → 주 = RR > 20. RR ≥ 30 은 C2·A 민감도 | `CUTOFFS["RR"]`·`CUTOFF_SOURCE`, `C2_RR_CUTOFF`, `SENS_TACHYPNEA_CUTOFF` |
| D5 | `B_hybrid_DDIMER_LIMITED_PROBE`. 검사 전 확률·의사 판단 생성 금지. 구조적 SIGNAL 불가를 실제 실패와 구분 | `do01_baselines.B_PROBE_ID`·`probe_decision`·`structural_note` |
| D6 | WEAKEN → `RULE_OUT_DIRECTION` 별도 범주, 분모 = 군 전체 | `DECISIONS`, `DENOMINATOR_NOTE` |
| D7 | 코드로 재확인한 구조 칸만 사전 등록, 관측과 분리 보고 | `STRUCTURAL_CELLS`, `structural_violations`, `decisions_structural` |
| D8 | 교락·선택 항목 사전 고정, 공개에 식별정보 없음 | `confounder_tables`, `CONF_CATEGORICAL`/`CONF_CONTINUOUS` |
| D9 | 보고 문구 제한(위양성률·특이도·PPV 금지, 검증 편향, 유병률 아님, 하위군 합산 금지, 소수 결과 비공개) | PROTOCOL §13, manifest expected_claim |
| D10 | acute + subsegmental 양성, 하위 수 별도, 아분절 단독 제외는 민감도 | `label_subtype`, `sens_exclude_subsegmental` |

아래는 결정 전에 정리한 선택지·권고 원문이다(기록 보존).

# (원문) EXP-DO-01A — gate NEEDS_FIX(2026-11-23 19:16) 중 설계 선택이 필요한 항목

- 코드에는 아직 반영하지 않았다. 사용자(또는 ChatGPT 검토)가 고른 뒤 manifest·PROTOCOL·코드를 함께 고치고 `/rg-gate` 를 다시 받는다.
- 각 항목의 권고안은 실데이터 결과를 보기 전에 정한 것이다.

| # | 결정 사항 | 선택지 | 권고 | 이유 |
|---|---|---|---|---|
| D1 | CTPA 시행 창 | (a) ED 체류 중(도착~ED 퇴실)만 (b) 도착 후 24h (c) 상한 없음 + ED/입원 층 분리 | **(b) 24h**. 창 밖은 제외하고 흐름표에 수만 보고. ED/입원 위치는 교락 표에 기록 | 입원 수일 뒤 CTPA(원내 발생 PE 가능)는 'ED 정보로 놓쳤는가' 질문과 다르다. (a)는 ED 퇴실 직후 입원 초기 CTPA 를 잃어 양성 16명이 더 준다 |
| D2 | index CTPA 라벨 규칙 | (a) 첫 CTPA 결과로 라벨 (b) 방문 내 어느 CTPA 든 양성이면 양성(현재) (c) 첫 음성 → 이후 양성은 제외(별도 범주) | **(a) + (c) 병행**: 라벨 = 첫 CTPA. 첫 음성 후 창 안 양성 사례는 제외하고 'DISCORDANT_LATER_POSITIVE' 수만 보고 | T1·참조 시각이 첫 CTPA 기준이라 라벨도 같아야 시점이 맞는다 |
| D3 | 활력징후 집계 규칙 + 민감도 | 주 규칙: (a) T 직전 마지막 값(현재) (b) 도착~T 최악값 (c) 도착 첫값 | **주 = (b) 최악값**(HR·RR 최대, SpO2 최소, SBP 최소). **민감도 1개 = (a) 마지막 값** | 산소 투여 뒤 정상화된 값이 음성으로 바뀌는 문제(검토 지적)를 줄인다. 최악값은 결과를 보기 전에 고정할 수 있는 단순 규칙이다 |
| D4 | 빈호흡 HPO 매핑 기준치 | (a) C2 와 같은 ≥30(현재) (b) HPO 정의 문구에 맞춘 값(원문 확인 필요, 통상 성인 >20 근처 [기억]) (c) 둘 다 계산(주 + 민감도) | **(c)**: C2 기준치(≥30)와 HPO 매핑 기준치를 분리한다. A 의 주 분석은 HPO 정의 원문을 확인한 뒤 그 값, 민감도는 ≥30 | 한 개념에 두 기준이 섞여 A 의 F1/F2 가 한쪽으로 치우친다. 원문 미확인 값을 주 분석에 쓰지 않는다 |
| D5 | B_PROBE 입력 | (a) 시점 T 혈역학 상태·검사 전 확률을 사전 고정 템플릿으로 추가 전달 (b) 'D-dimer 단독 제한 프로브'로 이름을 바꾸고 SIGNAL 칸은 구조적 불가로 사전 표기 | **(b)** | 검사 전 확률(Wells·Geneva) 문장은 데이터에 없다. 만들면 의사 판단을 지어내는 셈이 된다. 하이브리드 SUPPORT 경로는 CTPA 양성(SH-CTPA-POS)뿐이고 CTPA 는 입력 금지라, (a)로도 SIGNAL 이 불가능하다 |
| D6 | WEAKEN 분리 | (a) WEAKEN 을 HOLD 로 접기(현재) (b) 별도 판정 `RULE_OUT_DIRECTION` 추가 | **(b)** — 4번째 판정으로 집계하되 신호율 분모·CI 범주에 포함 | 'PE 가능성을 낮춤' 판단을 정보 부족 보류와 섞으면 B 의 행동이 가려진다 |
| D7 | 구조적 결정 칸 사전 등록 | 실데이터와 무관하게 정해지는 칸을 목록으로 고정하고 분리 보고 | **목록 채택**(아래) | 결과처럼 보이는 구조적 결론을 따로 표시한다 |
| D8 | 교락 표·방문 선택 보고 항목 | 사전 고정할 항목 | **아래 목록 채택**(군별 PE_POS / PE_NEG) | 의학 검토 [M-conf]·[M-select] |
| D9 | expected_claim 추가 문장 | 추가 금지·한정 문장 | **아래 3문장 추가** | 검증 편향·유병률 오독 방지 |
| D10 | acute / subsegmental | (a) 합쳐 PE_POS(현재) (b) 합치되 하위 수 분리 보고 (c) subsegmental 제외 | **(b)** | 아분절 단독은 위양성 가능성이 있다(기존 하이브리드 규칙도 HOLD 로 둔다). 다만 16명에서 제외하면 표본이 더 준다 |

## D7 구조적 결정 칸(권고 목록)
| 칸 | 이유(코드) |
|---|---|
| B_WD 모든 사례 HOLD, PE_POS 의 F1 CONFIRMED | `HypothesisSpec` 이 COPD 악화 개념을 거부 |
| B_PROBE SIGNAL = 0 | SUPPORT 경로는 SH-CTPA-POS 하나, CTPA 입력 금지 |
| C1 T0 전원 HOLD | 원래 적용 조건 밖(사전 정의) |
| C1 이 NO_SIGNAL 이 되려면 D-dimer 정상 + 미확인 항목 최대점에서도 HIGH 불가여야 함 | 비구조화 항목 2개(3+4점) 상시 미확인 |
| C2 NO_SIGNAL = 0 | 부동 상시 NO_RECORD, AF 음성 확인 불가 |
| F2 NOT_IN_RULE_DEFINITION | 규칙 범위 밖 개념 — 설계 한계로 보고(실패 집계와 분리) |
| REF 전원 SIGNAL | 정의 |

## D8 교락·선택 보고 항목(군별, 봉인 정확값 + 공개 2차 가림)
- 도착→T1 시간 분포(중앙값·IQR)
- CTPA 위치(ED 체류 중 / 입원 후)
- T0 = T1 인 사례 수
- T1 시점 D-dimer·BNP 측정 사례 수
- 입원 여부
- 이전 VTE 코드(30·90일 이내 / 그 이전)
- 성별, 연령대
- 방문 선택
  - 음성·양성 방문을 모두 가진 환자 수
  - 선택 방문 이전 방문 수 분포
  - 양성 방문 이전에 음성 CTPA 방문이 있었던 환자 수
- 이전 진단 코드 이용 가능 시각(퇴원)과 이번 도착 간격이 짧은(예: <7일) 사례 수 — 퇴원 시각 가정이 낙관적이라는 점의 근거
- `n_reference_rows_blocked` 는 실데이터 로더가 참조 행을 어댑터에 넘기지 않으므로 항상 0 이다 → 감사 의미가 없다고 명시

## D9 expected_claim 추가 문장(권고)
1. "PE_NEG 의 SIGNAL 비율(F5)은 CTPA 가 의뢰된 집단 안의 비율이며, 위양성률·특이도·PPV 로 읽거나 계산하지 않는다."
2. "모든 대상자는 CTPA 를 받았다(검증 편향). 이 집단의 양성 비율(약 16/232 ≈ 7%, 정의 차이로 변동)은 COPD 응급실 방문 전체의 PE 유병률이 아니다."
3. "PE_NEG_EXAC 는 PE_NEG 의 하위군이며 합산하지 않는다. 한 자리 칸으로 결론을 내리지 않는다."

## (원문, 현재는 해소) 이번에 고치지 않은 manifest 필드 — 후속 지시로 manifest 직접 수정 완료
- `seed`: '결정론적, 무작위 요소 없음'으로 바꿔야 한다(통계 검토 권고). 현재 값은 null.
- `run_command`: `timeout 3600` 이 빠져 있다(RUN_PLAN.md 에는 반영).
- `confidence_interval` / `secondary_metrics`: 분모(군 전체, HOLD 포함)·범주별(당시 3범주, 현재 4범주)·n<10 미산출 규칙을 명시해야 한다(코드 `run_dev_pilot.sealed_aggregate` 에는 반영).
- `secondary_hypothesis`: T0×T1 전이표·B_WD↔B_PROBE 불일치(기술용, 검정 없음)를 추가해야 한다(코드 반영됨).
- 위 항목과 D1~D10 결정은 함께 manifest 에 반영한 뒤 `/rg-gate` 를 다시 받아야 한다.
