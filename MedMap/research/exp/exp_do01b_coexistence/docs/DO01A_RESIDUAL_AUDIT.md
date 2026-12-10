# EXP-DO-01A PARTIALLY_VERIFIED 잔여 항목 검토 (2026-11-24, EXP-DO-01B PHASE 1)

- 근거: `.research-guardian/audits/EXP-DO-01A/verify/20261124_001512_PARTIALLY_VERIFIED.md`(독립 검증 2회차)
- 이 문서는 01A 결과를 바꾸지 않는다. 01A 파일·봉인 결과·lock 은 수정하지 않았다.
- 판정 기호
  - VERIFIED_BY_EXISTING_EVIDENCE: 기존 증거로 확인
  - CODE_EVIDENCED: 코드 경로로 확정
  - NOT_VERIFIABLE: 기존 증거로 복원 불가 — 새로 만들어내지 않음
  - PENDING: 다른 담당 결과 대기
  - DOC_MISMATCH: 문서와 코드 불일치
  - LIMITATION: 일반화 한계

| # | 항목 | 판정 | 근거 |
|---|---|---|---|
| 1 | 실행 시점 `run_dev_pilot.py` SHA | **NOT_VERIFIABLE** | 아래 참조 |
| 2 | 1단계(포그라운드) 단위 테스트 로그 | **NOT_VERIFIABLE** | 아래 참조 |
| 3 | `labevents_malformed_rows`·`refaudit:c_*` 키 부재 | **CODE_EVIDENCED**(= 0) | 아래 참조 |
| 4 | Geneva·C2 원문 대조 | **[초록] 수준 대조 완료**(원문 아님) — Geneva 일치, C2 일부 출처 초과 | 아래 참조 |
| 5 | 가림 문서·코드 불일치 | **DOC_MISMATCH**(수치 영향 없음) | 아래 참조 |
| 6 | 교차 가림 점검기의 일반화 한계 | **LIMITATION** | 아래 참조 |

### 1. 실행 시점 `run_dev_pilot.py` SHA — NOT_VERIFIABLE
- 실행 당시 SHA 는 기록되지 않았다. 파일은 git 미추적이다.
- 남아 있는 증거
  - `exp_do01_overshadowing/__pycache__/run_dev_pilot.cpython-312.pyc` 의 mtime 은 2026-11-23 23:48:17 로, lock(23:51:06) 이전이다.
  - 검증자가 이 pyc 의 함수별 바이트코드를 현재 소스와 비교했다. evaluate_case·real_cases·sealed_aggregate 는 동일하고, 변경된 것은 public_aggregate(사후 deviation)뿐이었다.
  - 봉인 사례 178건을 독립 재계산한 결과 불일치 0.
- 그러나 23:48~23:51 사이 소스 변경 여부는 pyc 로 판단할 수 없다. 실행 시점 SHA 는 **복원할 수 없다.**
- 오염 근거는 없다. 01B 부터는 `provenance.py` 로 실행 전·후 SHA 를 자동 기록한다(01A 에 소급 적용하지 않음).

### 2. 1단계 단위 테스트 로그 — NOT_VERIFIABLE
- RUN_PLAN 의 1단계 테스트는 포그라운드로 돌렸고 로그 파일로 남기지 않았다.
- `exp_do01_overshadowing/logs/` 에는 실행·RAM 감시·재생성 로그만 있다. 통과 여부를 사후 증명할 수 없다.

### 3. `labevents_malformed_rows`·`refaudit:c_*` 키 부재 — CODE_EVIDENCED(= 0)
- `run_dev_pilot.py:871` `flow["labevents_malformed_rows"] += 1` 은 행이 형식 불량일 때만 실행된다.
  - 불량 조건: 열 수 불일치(`None` 키/값) 또는 itemid 미등록
- `flow` 는 `collections.Counter` 이다. 한 번도 증가하지 않으면 키가 생기지 않는다. 따라서 키 부재 = 0 이다.
- 같은 로직이 `:801` `refaudit:c_index_neg_same_visit_pos_after_24h` 에도 적용된다.
- 독립 증거: 검증자가 파싱 행 수 605,298 = `zcat | awk` 줄 수 일치를 확인했다(병합·누락 없음).
- 한계: '명시적 0 기록'이 아니라 코드 경로에서 추론한 0 이다. 01B 는 감사 키를 0 으로 미리 초기화한다(설계 규칙, `DESIGN.md` §9).

### 4. Geneva·C2 원문 대조 — [초록] 수준 대조 완료(2026-11-24, `knowledge/KNOWLEDGE_AUDIT.md` 확인 수준 그대로)
- **Revised Geneva(01A C1)**: Le Gal 2006(S10, **[초록]**) 항목·점수와 범주가 01A `GENEVA_ITEMS`·`GENEVA_CATS` 와 **일치**한다.
  - 항목·점수: 나이 >65 1, 과거 DVT/PE 3, 1개월 내 수술·골절 2, 활성 악성 2, 일측 하지 통증 3, 객혈 2, HR 75-94 3 / ≥95 5, 심부정맥 촉진 통증 + 일측 부종 4
  - 범주: 0-3 / 4-10 / ≥11
  - 원 논문 본문은 확인하지 못했다(초록만).
  - 원 대상은 유럽 응급실 PE 임상 의심 환자다.
  - COPD 원인 불명 악화에서 저확률의 9.2% 가 PE 였다(S08, [초록]). 입원 AECOPD 에서 AUC 0.60(S22, [초록]).
  - 01A 의 "활성 악성 = 과거 진단 코드 대리", "일측 항목 상시 미확인" 한계는 그대로 유효하다.
- **C2(COPD-PE 예측인자, 01A)**: Mismetti 2025 IPD 메타분석(S05, **[초록]**) 기준
  - 다변량에 남은 예측인자는 **RR ≥ 30(OR 2.77)과 BNP(OR 1.02/100 ng/L)뿐**이다. 모형 AUC 0.64, 저자 결론은 '구별력 제한'이다.
  - **심방세동(단변량 OR 4.74)과 최근 부동(단변량 OR 1.79, 경계)은 다변량에 남지 않았다.**
  - 따라서 01A C2 연구자 규칙(4개 중 하나라도 양성 → SIGNAL)은 출처의 다변량 결과보다 넓다(AF·부동 포함). 01A 결과는 lock 이후라 바꾸지 않는다. 이 사실은 **01A C2 결과 해석의 한계**로 기록한다.
  - 01A 에서 C2 의 음성군 신호 다수가 AF 단독이었던 점(FAILURE_ANALYSIS)과 관련된다.
  - BNP 기준치는 출처에 없다(연속 OR). 01A 가 검사실 flag 만 쓴 것은 출처와 모순되지 않는다.

### 5. 가림 문서·코드 불일치 — DOC_MISMATCH(수치 영향 없음)
- 01A manifest `metric_unit` 에 3차 교차 가림 서술이 없다. deviation 사유 문구는 concept_states↔confounders 로 한정돼 있다.
- 실제 구현(`cross_suppress`)은 판정·태그 행도 가린다(강화 방향).
- 공개 v2 에서 A T0 PE_NEG, C2 T1 PE_NEG_EXAC 행이 사라졌는데, `RESULTS_DO01A_PILOT.md` 에는 반영돼 있다.
- `cross_suppression.masked_rows` 에 가린 행 이름이 노출된다(값은 없음).
- 01A 문서는 lock 이후라 직접 고치지 않는다. 동기화는 deviation 기록자(코디네이터)의 판단 사항으로 남긴다.

### 6. 교차 가림 점검기의 일반화 한계 — LIMITATION
- `find_cross_leaks` 는 '같은 행 안 칸들의 합집합' 두 개 사이의 포함 관계(X ⊇ Y)만 본다.
- X − Y1 − Y2 처럼 서로 다른 행 여러 개를 빼는 조합은 점검하지 않는다.
- 01A v2 는 검증자의 독립 MILP 전수 탐색으로 역산 집합이 0 임을 확인했다. 그러나 이 결론은 이 자료에 한정된다.
- 01B 공개 집계에서 재사용하려면 일반 점검(정수 계획 또는 원자 집합 rank 기반)이 필요하다. `DESIGN.md` §9 에 요구사항으로 기록했다.

## 01B 로 넘기는 조치
1. `provenance.py`: 코드·프로토콜·manifest SHA, 환경, 명령, 입력 파일 사전·사후 무결성, 로그 경로, 테스트 로그를 실행마다 JSON 으로 기록한다.
2. 감사 키는 0 으로 미리 초기화한다.
3. 공개 집계는 01A 의 3단계 가림 + 일반 역산 점검을 쓴다. 일반 점검이 없으면 공개하지 않는다.
