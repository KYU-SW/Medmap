# EXP-DO-04A-FIX + EXP-DO-04B 결과 보고서

입력: PHASE A `phase_a_20261125_1514_v2`(1차 `phase_a_20261125_1513` 보존), PHASE B `run_20261125_1539_v3`. 합성·공개 비환자 지식 전용, 실데이터 없음. 단일 에이전트, 별도 심사 없음 — 자체 검증이며 독립 검증 아님.
기준선 04B-B0 = 수정된 전체 그래프(md04 엔진 무수정 + 04A K1 지식 + labs_v2 + 행동 조합 보정), 고정: phase_a/BASELINE_FROZEN.json.

## 1. 18개 질문 답

| # | 질문 | 판정 | 요약 |
|---|---|---|---|
| 1 | 재현된 오류 | CONFIRMED | 검사 반례 26개 중 04A 에서 결함 재현 13개: A(1.0 mg/L FEU vs 500 ng/mL FEU), D(검사값 단위 누락), E(기준값 단위 누락), F(검사 방법 불일치), G(기준과 같은 값(연산자 없음)), G2(기준과 같은 값(음성 = '<')), H1(nan), H2(음수), H3(infinity), K(정상 범위만(배제 기준 아님)), E2(과거 검사만 단위 오류), E9(비정상 수치(NaN)), E10(bool 값). 그 밖: 행동 조합(04 C17 B4 둘 다 권고), lab_concept↔LOINC 충돌, 복합 근거 출처·시각 |
| 2 | 재현 안 된 오류 | CONFIRMED | B(0.2 mg/L FEU vs 500 ng/mL FEU), C(FEU 값 vs DDU 기준), I(결과 대기), J(판단 시점 이후 결과), L(완전한 배제 기준 입력(사전확률 미확인)), E1(eGFR 정상 반복 검사), E3(최신 검사만 단위 오류), E4(중간 정상 회복), E5(기간 부족(80일)), E6(경계(정확히 3달력월)), E7(같은 사건 중복 기록), E8(판단 시점 이후 검사), E11(근거 하나 정정(supersedes)) — 04A 가 원래 맞게 처리(예: 최신 측정 단위 오류·정상 회복·기간 부족). C23 은 실제 안전 문제로 재현되지 않음(§4) |
| 3 | D-dimer 단위·기준 | CONFIRMED(합성) | 측정·기준 단위 분리, UCUM 정의상 질량 농도만 환산(FEU↔DDU 환산 없음), 같은 값은 출처 연산자로만, 비정상 수치 해석 불가, 정상 범위≠배제 기준(R050 연결은 VTE_EXCLUSION_CUTOFF 만). 반례 26/26 통과. 04A LA05 의 PE 약화는 입력에 기준 단위·종류가 없어 수정 후 재현되지 않음 |
| 4 | eGFR 지속·근거 의존 | CONFIRMED(합성) | 과거 측정 전부 단위·값·시각 검사, 달력 3개월, 정정(supersedes)·철회 반영, 사용한 원 사건 전부와 가용 시점(부모 최댓값) 기록, dependents() 로 재계산 대상 추적. '관측된 지속성 ≠ 임상 확정' 표시 |
| 5 | 검사 활용 지표 | CONFIRMED | L5a(규칙 존재)~L5e(다른 근거로 유지) 분리, L5d 는 원 사건 제거 재실행. eGFR L5c 6사례·L5d 6사례, D-dimer L5c 0(04A 사례 입력에 기준 단위·종류 없음) |
| 6 | C23 경고 안전성 | 평가 정의 문제로 판명(SUPPORTED_EXPLORATORY) | 실행 전 고정한 3단위 기대(후보·결론·필수 근거)에서 B1·B3·B5·B6 모두 유지, 보류는 '보류 가능' 지정한 기록 충돌 근거뿐. 모두 보류 가짜 정책은 근거 단위 실패. 04 결론 단위 실패 기록은 그대로 유지(소급 성공 처리 없음). 1차 평가 코드는 단순 엔진 결론 유지를 항상 거짓으로 계산하는 오류 → 수정·재실행(1차 보존) |
| 7 | 행동 조합·권고 충돌 | CONFIRMED(합성) | 최대 실행 가능 조합으로 ALLOWED_IN_ALL / ALTERNATIVE(→검토) / FORBIDDEN 판정 — C17 B4 'do:a·do:b 둘 다 권고' → 둘 다 검토 요청. 04A 행동 분리 개선은 같은 해석·지식에서 재현(DC05: K0+labs_v2 는 일반 권고+시작 검토 동시, K1 은 시작=검토만) |
| 8 | 04A 혼입 요인 분리 | CONFIRMED | F1 검사 계층: 원 검사 없는 사례 변화 0. F2 지식: ECOPD·호흡곤란 악화 사례만 변화. F3 모듈 구성: 같은 규칙을 한 모듈에 합치면 독립 판단(I0) = 분리 모듈 통합(I1) 전 DM 사례 일치, T2D 모듈이 dx_ckd 를 직접 읽으면 차이는 DC03(진단 기록 없이 지속 eGFR)만. F5 행동 온톨로지: 변화 0(규칙 조건과 중복). F6 경고 표시: 판단·행동 동일 |
| 9 | 평가 전 부분 그래프 추출 | CONFIRMED | 04B-B3/B6s 선택은 인덱스와 기록 개념만 사용(선택 중 사실 조회 0 — tests). 04 E 전략은 전체 평가 후 추출 |
| 10 | 전체 그래프 의미 유지 | B3·B6s·INC CONFIRMED(합성) / B6(값 기준 동적 확장) REFUTED(확장 480 중 1, B4·B5 는 같은 선택 방식이나 그 seed 미측정) | 기존·신규 사례 91개 차이: B1 56, B2 47, B3 0, B4 0, B5 0, B6 0, B6s 0, INC 0. 무작위 그래프 200개 차이: B2 69, B3 0, B4 0, B6 0, B6s 0, INC 0. 확장 480개(seed 0~59): 04B-B3 0, 04B-B6 1, 04B-B6s 0, 04B-INC 0 |
| 11 | 검사 규칙·조건 평가 감소 | CONFIRMED(합성) | 사례 전체 사실 조회: B0 19570 → B3 11471, B6s 12568(캐시 후 실제 평가 1324). 평가 규칙 수 = 선택 규칙 수(§3 표). 발화 규칙 수는 B0 와 같음 — 줄인 것은 '발화하지 않는 규칙의 검사' |
| 12 | 처리시간·메모리 | 조건부(SUPPORTED_EXPLORATORY) | §3 표. 실제 지식(04A K1, 99규칙)은 둘 다 수 ms 수준. 무작위 대규모에서는 공유 원자·상반 결론 때문에 성분 하나가 거의 전부 → 선택해도 논증 대상이 대부분 남아 시간 차이가 작음 |
| 13 | 선택적 논증 필요? | 조건부 | 실제 지식 사례에서 논증 대상 규칙: B6s 339 / B3 전체 논증 855. 충돌 신호 없는 성분은 단순 결과와 논증 결과가 같음(SCC 순환 포함 보정 후 차이 0) |
| 14 | Rete 등 추가? | 불필요(구현 안 함) | 조건 캐시 적중이 조회의 대부분이지만 사실 조회 1회 비용이 작아 병목이 아님 — 시간 대부분은 논증 공격 계산(§3). Rete 는 조사·필요성 판단까지만 |
| 15 | 증분 계산량 | CONFIRMED(합성) | 증분=전체 67/67. 무작위 갱신 재계산 규칙 비율: 보유 대비 0.07, 선택 대비 0.25(04 성분 분할은 평균 0.978) |
| 16 | 유지보수성 | SUPPORTED_EXPLORATORY | 8개 변경 모두 엔진 코드 0줄, 인덱스 재구축은 ms 수준, 변경 후 증분=전체(§6). 사람 작업량은 측정 안 함 |
| 17 | 최종 채택 | — | 04B-B3 선택(역색인 + 정적 의존성 폐쇄: 전방 도달 + 필요한 원자의 생산자 역방향 폐쇄) + 단순 규칙 기본 + 충돌 신호(SCC 순환 포함) 성분만 논증(B6s) + 성분 캐시 증분. 값 기준 동적 확장(B4·B5·B6)은 채택 안 함(드문 누락) |
| 18 | 실데이터 전 해결할 것 | — | D-dimer·eGFR 원천의 기준 단위·기준 종류·검사법 필드 확보, 지연 상세(NOT_EVALUATED) 조회 경로의 실데이터 규모 시험, 공유 원자가 많을 때 논증 비용(성분 분할 한계), 의료 전문가 검증 |

상태 분리: 임상 성능 NOT_EVALUABLE · 구조적 의미 보존 CONFIRMED(합성) · 계산량 감소 CONFIRMED(조건 평가)·조건부(시간) · 유지보수성 SUPPORTED_EXPLORATORY · 신규성: 역색인·전방 도달·역방향 슬라이싱·성분 분할은 기존 알고리즘의 공학적 조합.

## 2. PHASE A 오류 수정 표

| id | 반례 입력 | 수정 전 결과 | 수정 후 결과 | 기대 | 통과 | 결함 재현 |
|---|---|---|---|---|---|---|
| A | 1.0 mg/L FEU vs 500 ng/mL FEU | TRUE/ | FALSE/RECORDED_ABSENT | FALSE | True | True |
| B | 0.2 mg/L FEU vs 500 ng/mL FEU | TRUE/ | TRUE/ | TRUE | True | False |
| C | FEU 값 vs DDU 기준 | UNKNOWN/UNINTERPRETABLE | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | False |
| D | 검사값 단위 누락 | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| E | 기준값 단위 누락 | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| F | 검사 방법 불일치 | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| G | 기준과 같은 값(연산자 없음) | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| G2 | 기준과 같은 값(음성 = '<') | TRUE/ | FALSE/RECORDED_ABSENT | FALSE | True | True |
| H1 | nan | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| H2 | 음수 | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| H3 | infinity | FALSE/RECORDED_ABSENT | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| I | 결과 대기 | UNKNOWN/PENDING | UNKNOWN/PENDING | UNKNOWN | True | False |
| J | 판단 시점 이후 결과 | UNKNOWN/NOT_IN_RECORD | UNKNOWN/NOT_IN_RECORD | UNKNOWN | True | False |
| K | 정상 범위만(배제 기준 아님) | TRUE/ | UNKNOWN/UNCERTAIN | UNKNOWN | True | True |
| L | 완전한 배제 기준 입력(사전확률 미확인) | TRUE/ | TRUE/ | TRUE | True | False |
| E1 | eGFR 정상 반복 검사 | FALSE/RECORDED_ABSENT | FALSE/RECORDED_ABSENT | FALSE | True | False |
| E2 | 과거 검사만 단위 오류 | TRUE/ | UNKNOWN/UNCERTAIN | UNKNOWN | True | True |
| E3 | 최신 검사만 단위 오류 | UNKNOWN/UNINTERPRETABLE | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | False |
| E4 | 중간 정상 회복 | UNKNOWN/UNCERTAIN | UNKNOWN/UNCERTAIN | UNKNOWN | True | False |
| E5 | 기간 부족(80일) | UNKNOWN/UNCERTAIN | UNKNOWN/UNCERTAIN | UNKNOWN | True | False |
| E6 | 경계(정확히 3달력월) | TRUE/ | TRUE/ | TRUE | True | False |
| E7 | 같은 사건 중복 기록 | TRUE/ | TRUE/ | TRUE | True | False |
| E8 | 판단 시점 이후 검사 | UNKNOWN/UNCERTAIN | UNKNOWN/UNCERTAIN | UNKNOWN | True | False |
| E9 | 비정상 수치(NaN) | FALSE/RECORDED_ABSENT | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| E10 | bool 값 | TRUE/ | UNKNOWN/UNINTERPRETABLE | UNKNOWN | True | True |
| E11 | 근거 하나 정정(supersedes) | UNKNOWN/UNCERTAIN | UNKNOWN/UNCERTAIN | UNKNOWN | True | False |

| 문제 | 수정 전 동작 | 수정 방법 | 수정 후 | 회귀 | 남은 한계 |
|---|---|---|---|---|---|
| D-dimer 기준 비교 | value > ref_high(단위 무시) | 측정·기준 단위 분리, 정의상 환산만, 연산자·기준 종류 | 위 표 A~L | 04·04A 테스트 통과 | 검사법별 기준은 입력에 의존 |
| eGFR 지속 | 최신 단위만 검사, 최신 사건만 출처 | 전 측정 검사, 달력 3개월, 전 사건 출처, 정정 반영 | 위 표 E1~E11 | 통과 | 중간 기간 상태 미지·급성 변화 배제 안 함 |
| 파생 근거 출처 | 최신 사건 1개, 복합 조건은 판단 시점·이름만 | Derived 레코드(부모·원 사건·문서·규칙 버전·관측 범위·가용 시점) | 테스트 test_derived_provenance | 통과 | 문서 id 는 원 사건에 있을 때만 |
| 검사 활용 지표 | 규칙 파일 literal 존재 = 활용 | L5a~e(발화·제거 실험) | §1 Q5 | — | L5d 는 평가 대상 판단(상태·행동)만 |
| 행동 조합 | 단독 허용이면 둘 다 권고 | 최대 조합 기반 ALTERNATIVE → 검토 | C17/B4: {"do:a": "REC", "do:b": "REC"}→{"do:a": "REVIEW", "do:b": "REVIEW"} | 통과 | 우선순위 근거 없으면 항상 검토 |
| C23 평가 | 결론 단위 정의가 보류된 충돌 근거를 소실로 셈 | 3단위 사전 기대 | B1·B3·B5·B6 모두 A·B·C 유지 | 04 실패 기록 유지 | 합성 구조 평가(임상 판정 아님) |

C23 1차 평가(평가 코드 오류): B1: B_ok=False, B3: B_ok=False, B5: B_ok=True, B6: B_ok=True, SHAM_ALL_HOLD: B_ok=False → 2차: B1: A=True/B=True/C=True, B3: A=True/B=True/C=True, B5: A=True/B=True/C=True, B6: A=True/B=True/C=True, SHAM_ALL_HOLD: A=True/B=True/C=False

공정 비교: F1 변화 4사례(모두 원 검사 포함=True), F2 변화 ['CP02', 'CP03', 'CP04', 'CP07', 'CP07b', 'CP08', 'LA09'], F3 merged≠split(DM) [], readdx≠split(DM) ['DC03'], F5 변화 0, F6 판단·행동 차이 0. DC05 K0+labs_v2: {"do:initiate_metformin": "REVIEW", "do:metformin": "REC", "do:sglt2i": "REC"}

## 3. 알고리즘 비교

| set | 사례 | 보유규칙_평균 | B0_조건조회 | B3_선택_평균 | B3_조건조회 | B6s_선택_평균 | B6s_조건조회 | B6s_실제평가 | B6s_논증규칙 | B0_발화 | B6s_발화 | B1_E규칙_평균 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 03A | 17 | 99.0 | 6882 | 20.8 | 3128 | 20.8 | 3479 | 472 | 5 | 267 | 267 | 59.8 |
| 04 | 29 | 4.5 | 778 | 1.8 | 320 | 1.8 | 368 | 101 | 24 | 45 | 45 | 4.4 |
| 04A | 29 | 99.0 | 11747 | 14.7 | 7887 | 14.7 | 8556 | 705 | 296 | 183 | 183 | 58.7 |
| 04B | 16 | 2.2 | 163 | 1.6 | 136 | 1.6 | 165 | 46 | 14 | 20 | 20 | 1.9 |

- 04B-B1(04 E 전략) 차이 필드: {'claims': 47, 'established': 4, 'alerts': 9} — 04 E 는 제외 기록·지연 상세가 없어 결론 상태(NA/미확인)·경고가 다름(비교군).
- 04B-B2(씨앗만) 차이 필드: {'unsound_not_evaluated': 47, 'disposition': 4, 'status': 4, 'actions': 28, 'combination': 28, 'claims': 7, 'established': 5, 'held': 3, 'alerts': 5} — 연쇄·역방향 폐쇄 없이 선택하면 판단·행동이 바뀜(누락 위험 확인).
- 안전 복귀: 사례 {'B2': 0, 'B3': 0, 'B4': 0, 'B5': 0, 'B6': 0, 'B6s': 0}, 무작위 {'B2': 0, 'B3': 0, 'B4': 0, 'B6': 0, 'B6s': 0}.
- 무작위 그래프 차이 상세: B2: [[0, 4, '["unsound_not_evaluated"]'], [0, 7, '["unsound_not_evaluated"]'], [0, 14, '["unsound_not_evaluated"]'], [0, 15, '["unsound_not_evaluated"]'], [0, 18, '["actions", "alerts", "claims", "combination"]'], [0, 19, '["alerts", "claims", "established", "held", "unsound_not_evaluated"]'], [0, 24, '["unsound_not_evaluated"]'], [1, 2, '["unsound_not_evaluated"]'], [1, 5, '["unsound_not_evaluated"]'], [1, 10, '["unsound_not_evaluated"]'], [1, 16, '["alerts", "claims", "disposition", "status", "unsound_not_evaluated"]'], [1, 18, '["unsound_not_evaluated"]'], [1, 23, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [2, 5, '["alerts"]'], [2, 9, '["unsound_not_evaluated"]'], [2, 17, '["unsound_not_evaluated"]'], [3, 1, '["claims"]'], [3, 2, '["unsound_not_evaluated"]'], [3, 6, '["alerts", "claims", "established", "held", "unsound_not_evaluated"]'], [3, 7, '["actions", "alerts", "combination", "unsound_not_evaluated"]'], [3, 8, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [3, 10, '["unsound_not_evaluated"]'], [3, 11, '["actions", "alerts", "claims", "combination", "disposition", "status", "unsound_not_evaluated"]'], [3, 12, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [3, 14, '["unsound_not_evaluated"]'], [3, 16, '["unsound_not_evaluated"]'], [3, 17, '["alerts", "claims", "established", "held", "unsound_not_evaluated"]'], [3, 20, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [3, 23, '["claims"]'], [4, 4, '["unsound_not_evaluated"]'], [4, 8, '["unsound_not_evaluated"]'], [4, 9, '["unsound_not_evaluated"]'], [4, 11, '["actions", "alerts", "combination", "disposition", "status", "unsound_not_evaluated"]'], [4, 12, '["unsound_not_evaluated"]'], [4, 13, '["actions", "alerts", "combination", "unsound_not_evaluated"]'], [4, 16, '["actions", "alerts", "claims", "combination", "disposition", "status", "unsound_not_evaluated"]'], [4, 18, '["unsound_not_evaluated"]'], [4, 19, '["unsound_not_evaluated"]'], [4, 24, '["actions", "alerts", "combination", "unsound_not_evaluated"]'], [5, 0, '["unsound_not_evaluated"]'], [5, 1, '["unsound_not_evaluated"]'], [5, 4, '["unsound_not_evaluated"]'], [5, 5, '["unsound_not_evaluated"]'], [5, 6, '["actions", "alerts", "claims", "established", "held", "unsound_not_evaluated"]'], [5, 10, '["claims", "unsound_not_evaluated"]'], [5, 11, '["unsound_not_evaluated"]'], [5, 13, '["unsound_not_evaluated"]'], [5, 14, '["unsound_not_evaluated"]'], [5, 15, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [5, 16, '["unsound_not_evaluated"]'], [5, 17, '["unsound_not_evaluated"]'], [5, 21, '["unsound_not_evaluated"]'], [5, 22, '["unsound_not_evaluated"]'], [6, 7, '["unsound_not_evaluated"]'], [6, 8, '["unsound_not_evaluated"]'], [6, 9, '["held", "unsound_not_evaluated"]'], [6, 11, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [6, 13, '["unsound_not_evaluated"]'], [6, 14, '["unsound_not_evaluated"]'], [6, 16, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [6, 21, '["unsound_not_evaluated"]'], [6, 23, '["unsound_not_evaluated"]'], [6, 24, '["alerts", "disposition", "status", "unsound_not_evaluated"]'], [7, 1, '["alerts", "claims", "established", "held", "unsound_not_evaluated"]'], [7, 2, '["claims"]'], [7, 3, '["claims"]'], [7, 4, '["unsound_not_evaluated"]'], [7, 5, '["unsound_not_evaluated"]'], [7, 10, '["unsound_not_evaluated"]']]

성능(COLD = 인덱스 구축 포함, WARM = 인덱스 재사용; 중앙값 초; 메모리는 별도 1회 tracemalloc):

| modules | rules_per_module | evidence | method | reps | cold_median | warm_median | peak_kib | total_rules | selected | fact_calls | fired | arg_rules |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 10 | 10.0 | 04B-B0 | 5.0 | 0.000868 | 0.000523 | 64.6 | 22.0 | 22.0 | 147.0 | 2.0 | 22.0 |
| 2 | 10 | 10.0 | 04B-B3 | 5.0 | 0.000529 | 0.00016 | 38.2 | 22.0 | 2.0 | 15.0 | 2.0 | 2.0 |
| 2 | 10 | 10.0 | 04B-B6 | 5.0 | 0.000417 | 0.000115 | 31.1 | 22.0 | 2.0 | 15.0 | 2.0 | 0.0 |
| 2 | 10 | 10.0 | 04B-B6s | 5.0 | 0.000481 | 0.000125 | 30.9 | 22.0 | 2.0 | 15.0 | 2.0 | 0.0 |
| 2 | 10 | 10.0 | 04B-B1(E) | 5.0 | 0.001586 | 0.001561 | 93.5 | 20.0 | 18.0 | nan | nan | nan |
| 8 | 40 | 106.0 | 04B-B0 | 5.0 | 0.013238 | 0.00933 | 670.7 | 322.0 | 322.0 | 2228.0 | 23.0 | 322.0 |
| 8 | 40 | 106.0 | 04B-B3 | 5.0 | 0.012092 | 0.007543 | 477.8 | 322.0 | 119.0 | 2216.0 | 23.0 | 119.0 |
| 8 | 40 | 106.0 | 04B-B6 | 5.0 | 0.011074 | 0.006886 | 505.0 | 322.0 | 119.0 | 2603.0 | 23.0 | 109.0 |
| 8 | 40 | 106.0 | 04B-B6s | 5.0 | 0.0105 | 0.006302 | 509.0 | 322.0 | 119.0 | 2446.0 | 23.0 | 109.0 |
| 8 | 40 | 106.0 | 04B-B1(E) | 5.0 | 0.094836 | 0.095711 | 1354.5 | 320.0 | 294.0 | nan | nan | nan |
| 16 | 40 | 210.0 | 04B-B0 | 5.0 | 0.039466 | 0.030625 | 1349.2 | 642.0 | 642.0 | 4294.0 | 64.0 | 642.0 |
| 16 | 40 | 210.0 | 04B-B3 | 5.0 | 0.032667 | 0.024398 | 1037.6 | 642.0 | 298.0 | 3724.0 | 64.0 | 298.0 |
| 16 | 40 | 210.0 | 04B-B6 | 5.0 | 0.033688 | 0.024305 | 1125.9 | 642.0 | 297.0 | 6218.0 | 64.0 | 289.0 |
| 16 | 40 | 210.0 | 04B-B6s | 5.0 | 0.029657 | 0.021423 | 1118.1 | 642.0 | 298.0 | 4313.0 | 64.0 | 290.0 |
| 16 | 40 | 210.0 | 04B-B1(E) | 5.0 | 0.399318 | 0.403954 | 2810.6 | 640.0 | 608.0 | nan | nan | nan |
| 32 | 100 | 1058.0 | 04B-B0 | 5.0 | 4.109737 | 4.044517 | 10368.7 | 3202.0 | 3202.0 | 20649.0 | 544.0 | 3202.0 |
| 32 | 100 | 1058.0 | 04B-B3 | 5.0 | 3.912569 | 3.863371 | 9614.9 | 3202.0 | 2142.0 | 13566.0 | 544.0 | 2142.0 |
| 32 | 100 | 1058.0 | 04B-B6 | 5.0 | 3.871411 | 3.83547 | 9727.1 | 3202.0 | 2032.0 | 38366.0 | 544.0 | 2031.0 |
| 32 | 100 | 1058.0 | 04B-B6s | 5.0 | 3.891496 | 3.813849 | 10299.5 | 3202.0 | 2142.0 | 17455.0 | 544.0 | 2141.0 |
| 32 | 100 | 1058.0 | 04B-B1(E) | nan | nan | nan | nan | nan | nan | nan | nan | nan |
| 64 | 100 | 2114.0 | 04B-B0 | 5.0 | 59.681352 | 59.823498 | 33382.8 | 6402.0 | 6402.0 | 40932.0 | 1465.0 | 6402.0 |
| 64 | 100 | 2114.0 | 04B-B3 | 5.0 | 58.285711 | 58.091814 | 31434.6 | 6402.0 | 4547.0 | 28284.0 | 1465.0 | 4547.0 |
| 64 | 100 | 2114.0 | 04B-B6 | 5.0 | 58.304833 | 57.652288 | 32325.0 | 6402.0 | 4342.0 | 80330.0 | 1465.0 | 4339.0 |
| 64 | 100 | 2114.0 | 04B-B6s | 5.0 | 58.427295 | 58.386411 | 32673.8 | 6402.0 | 4547.0 | 36704.0 | 1465.0 | 4544.0 |
| 64 | 100 | 2114.0 | 04B-B1(E) | nan | nan | nan | nan | nan | nan | nan | nan | nan |
| 16 | 500 | 2658.0 | 04B-B0 | 5.0 | 10.897999 | 10.674811 | 25421.8 | 8002.0 | 8002.0 | 51470.0 | 1328.0 | 8002.0 |
| 16 | 500 | 2658.0 | 04B-B3 | 5.0 | 9.93318 | 9.868291 | 23298.6 | 8002.0 | 5227.0 | 33146.0 | 1328.0 | 5227.0 |
| 16 | 500 | 2658.0 | 04B-B6 | 5.0 | 10.016744 | 9.816067 | 25168.2 | 8002.0 | 5227.0 | 74646.0 | 1328.0 | 5227.0 |
| 16 | 500 | 2658.0 | 04B-B6s | 5.0 | 9.962474 | 9.761533 | 24896.8 | 8002.0 | 5227.0 | 42214.0 | 1328.0 | 5227.0 |
| 16 | 500 | 2658.0 | 04B-B1(E) | nan | nan | nan | nan | nan | nan | nan | nan | nan |

인덱스 구축:

| modules | rules_per_module | build_seconds |
|---|---|---|
| 2 | 10 | 0.000342 |
| 8 | 40 | 0.004272 |
| 16 | 40 | 0.008842 |
| 32 | 100 | 0.05685 |
| 64 | 100 | 0.090264 |
| 16 | 500 | 0.108407 |

## 4. 변환 불변·증분·돌연변이

| transform | B6_eq_own_B0 | status_eq_original | actions_eq_original | B0_status_eq_original |
|---|---|---|---|---|
| duplicate_event | 1.0 | 1.0 | 1.0 | 1.0 |
| irrelevant_module | 1.0 | 1.0 | 1.0 | 1.0 |
| relayout_depth | 1.0 | 1.0 | 1.0 | 1.0 |
| shuffle_rules_modules | 1.0 | 1.0 | 1.0 | 1.0 |

증분: 결과 = 전체 67/67.

| scenario | equal_B0 | recomputed_rules | reused_rules | selected | total |
|---|---|---|---|---|---|
| INC-ADD | True | 1 | 4 | 5 | 5 |
| INC-RETRACT-ONE | True | 2 | 2 | 4 | 5 |
| INC-RETRACT-ALL | True | 2 | 2 | 4 | 5 |
| INC-EXCEPTION | True | 1 | 3 | 4 | 5 |
| INC-DIAGNOSIS | True | 0 | 4 | 4 | 5 |
| INC-ASOF | True | 5 | 0 | 5 | 5 |
| INC-KNOWLEDGE-CHANGE | True | 4 | 0 | 4 | 5 |

돌연변이(자체 시험 민감도 — 독립 안전성 검증 아님): 시험한 10개 중 검출 11개.

| mutation | detected | n_failing |
|---|---|---|
| NONE(기준) | nan | nan |
| D-dimer 기준 단위 환산 제거 | True | 1.0 |
| eGFR 지속 기간(달력 3개월) 검사 제거 | True | 5.0 |
| eGFR 과거 측정 값 검사 제거 | True | 5.0 |
| 원 사건 의존 관계 제거 | True | 1.0 |
| 반박(부정 결론) 규칙 추출 제거 | True | 12.0 |
| 역방향 생산자 폐쇄(예외·실패-부정 의존) 제거 | True | 1.0 |
| 교차 모듈 의존 제거(같은 모듈 결론만 따라감) | True | 7.0 |
| 지식 버전 인덱스 무효화 제거 | True | 1.0 |
| 캐시 키에서 환자 구분 제거 | True | 1.0 |
| 행동 양립 불가(조합) 검사 제거 | True | 1.0 |
| 미확인을 음성으로 변경 | True | 64.0 |
| 중요 경고 보존 검사 제거 | NOT_TESTED | nan |
| 순환 추론 차단 제거 | NOT_TESTED | nan |

## 5. 유지보수 변경

| change | engine_code_changes | index_rebuild_s | equal_B0 | recomputed_rules | reused_rules | selected | total | note |
|---|---|---|---|---|---|---|---|---|
| A_ADD_MODULE | 0.0 | 0.000108 | True | 5.0 | 0.0 | 5.0 | 5.0 | nan |
| B_ADD_RULE | 0.0 | 0.000113 | True | 5.0 | 0.0 | 5.0 | 5.0 | nan |
| C_CHANGE_CONDITION | 0.0 | 0.000101 | True | 3.0 | 0.0 | 3.0 | 4.0 | nan |
| D_LAB_RULE_CHANGE | nan | nan | nan | nan | nan | nan | nan | labs_v2 해석 규칙 변경 = 파생 사건 재생성(검사 계층) — 엔진 인덱스 영향 없음, 해당 literal 성분만 재계산 |
| E_PROHIBIT_RULE | 0.0 | 8.8e-05 | True | 4.0 | 0.0 | 4.0 | 4.0 | nan |
| F_GUIDELINE_VERSION | 0.0 | 0.000129 | True | 4.0 | 0.0 | 4.0 | 4.0 | nan |
| G_SHARED_CONCEPT | 0.0 | 0.000127 | True | 1.0 | 0.0 | 1.0 | 4.0 | nan |
| H_CROSS_DEPENDENCY | 0.0 | 9.9e-05 | True | 5.0 | 0.0 | 5.0 | 5.0 | nan |

## 6. 사후 수정 이력(결과를 본 뒤 바꾼 것)

- PHASE A: C23 3단위 평가 함수가 단순 엔진의 결론 유지를 항상 거짓으로 계산 → 수정·재실행(1차 phase_a 결과 보존). 사례 L(완전한 배제 기준 입력)은 1차 실행 후 추가.
- PHASE B 엔진: (1) 선택 밖 같은 결론 규칙 지연 판정 추가(미확인↔적용 불가 차이) (2) 필요한 파생 원자 생산자 역방향 폐쇄(실패-부정 차이) (3) 지연 판정 중 미계산 파생 원자는 생산자 폐쇄만 추가 계산(LazyVal) (4) 선택적 논증 충돌 신호에 SCC 순환 추가 (5) 증분 경로 안전 복귀 래퍼 (6) B6s 추가(값 기준 동적 확장 B4·B6 의 무작위 1건 누락 뒤). 의미 비교 정의: 보류 목록에서 예외의 가상 undercut 규칙 제외(출력 의미 아님).
- 실행 기록: run_20261125_1523(증분 래퍼 없음으로 중단), run_20261125_1524(수정 전 코드, 성능 단계에서 중단 — S1~S5 보존), run_20261125_1537_v2(보류 비교 정의 변경 전, 성능 시간에 메모리 추적 혼입 — 중단·부분 보존), 최종 run 은 위 입력.

## 7. 남은 한계

- 모든 사례·그래프는 구현자 작성 합성. 독립 반례·전문가 검증 없음.
- NOT_EVALUATED 결론의 상세(적용 불가/미확인) 구분은 지연 조회가 필요할 때만 계산 — 보고서의 건전성 검사는 '성립·보류·거부가 아님'까지.
- 공유 원자가 많은 대규모 그래프에서는 성분 분할이 거의 안 돼 선택적 논증 이득이 작다.
- 실데이터(EXP-DO-04-R1) 미실행.
