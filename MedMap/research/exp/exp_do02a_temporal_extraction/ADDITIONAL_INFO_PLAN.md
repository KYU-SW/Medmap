# 기존 입력 대비 추가 정보 가용성 분석 계획 (산출물 10) — 상태: 계획만(실행 BLOCKED)

## 비교 기준
| 축 | 기존 입력: 01A `asof_adapter.CONCEPTS` | 02A 추출로 더해질 수 있는 것 |
|---|---|---|
| 주호소 | CC_DYSPNEA·CC_CHEST_PAIN·CC_HEMOPTYSIS·CC_SYNCOPE·CC_COUGH·CC_LEG_PAIN_OR_SWELLING(존재만, 부정 없음, 좌우 없음) | 명시적 부정(ABSENT vs NO_RECORD), 좌우, 흉막성 수식, 토혈/객혈 구분 |
| 과거력 | HX_* (이전 진단 코드, 이용 가능 = 이전 퇴원 시각) | 이전 문서의 악성종양 **상태**(활성/관해), 과거 VTE 서술, 최근 수술·부동 |
| 검사 전 확률 | 없음 | 문서에 적힌 Wells/Geneva(있다면) |
| 영상 의뢰 사유 | 없음 | T 이전 판독문 INDICATION 증상(REFERENCE_ONLY — 판정 입력 아님) |

## 고정 조건
- 같은 사례, 같은 판단 시점(01A T0/T1 정의), 같은 시간 정책.
- 바뀌는 변수는 하나뿐이다: '입력 원천'(기존 구조화 + CC 정규식 vs + 02A 추출).
- M3/M4 규칙은 바꾸지 않고 실행하지도 않는다. 이 분석은 **입력 정보량 기술**이다.

## 지표 (사례 = 환자 단위, 기술 통계)
1. 개념별로 'AVAILABLE_AS_OF + permitted_use ∈ {UNVALIDATED, ACTIVE}' 근거가 있는 사례 비율. 기존 vs 추가.
2. 기존 입력이 NO_RECORD 인데 02A 가 ABSENT(명시 부정)를 준 사례 수.
   - 이것은 '음성 정보 추가'다. 정확도가 검증되기 전까지 판정에 쓰지 않는다.
3. 시간 상태 분포: AVAILABLE / NOT_AVAILABLE / RETROSPECTIVE / TIME_UNCERTAIN.
   - 원천은 있지만 시점상 쓸 수 없는 정보의 비율을 본다.
4. 01A/01B DEV 사례는 '노출된 데이터'로 표시해 따로 보고한다.

## 해석 제한
- 입력 확장 ≠ 성능 개선. 추출 정확도(사람 검증)가 없으면 2번 지표는 '후보'다.
- RETROSPECTIVE_ONLY 정보는 '사후에만 존재'의 증거일 뿐이다. 판단 시점 입력이 아니다.
- PE 라벨군별 비교(PE_POS vs NEG)는 소표본(DEV 양성 16명 [집계])이라 칸 가림 규칙을 따른다. 구별력 주장을 하지 않는다.
