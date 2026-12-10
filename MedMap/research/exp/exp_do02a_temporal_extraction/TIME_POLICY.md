# EXP-DO-02A 문서별 시간 가용성 정책 (PHASE A2, 산출물 2)

코드: `time_policy.py`(POLICY_VERSION `do02a-time-policy-0.1.0`). 이 문서와 코드가 다르면 코드가 기준이고, 문서를 고친다.

## 판단 시점 (01A·01B 정의 재사용, 변경 없음)
- **T1** = 첫 CTPA 판독문 charttime(검사 시행) − 1초. 01A `run_dev_pilot.py`: `T1_GAP`, 도착 후 24시간 안의 첫 CTPA.
- **T0** = min(ED 도착 + 60분, T1). 01A `T0_OFFSET`.
- 참조 결과 이용 가능 시각 이후는 입력 시점으로 만들지 않는다. 01A `asof_adapter.build_asof`: POST_REFERENCE_TIME 거부.

## 시각 구분
| 시각 | 계약 필드 | 의미 |
|---|---|---|
| 증상 발생 | 속성 `onset_time_text`·`onset_pattern` | 본문 서술(날짜로 바꾸지 않음) |
| 관측 / 시행 | `observed_at` | 검사 시행(판독문 charttime), 관측 |
| 문서 작성(차트) | `documented_at` | charttime. **이용 가능 시각 아님** |
| 저장·서명 | (DocumentMeta.stored_at) | storetime |
| 결과 게시 | (DocumentMeta.result_at) | MC-MED Result_time |
| 임상의 이용 가능 | `available_at` | 아래 문서 유형별 근거로 정함. 모르면 None |

## 문서 유형별 이용 가능 시각
| source_type | 이용 가능 시각 | 근거 | 없을 때 |
|---|---|---|---|
| ED_TRIAGE_CC (MIMIC) | 도착 시각(ASSUMED_AT_ARRIVAL, 기록됨) | ED README "immediately triaged", 시각 열 없음 | strict=True → TIME_UNCERTAIN |
| MCMED_TRIAGE_CC | Arrival_time(ASSUMED) | "Chief complaint(s) at triage" | 같음 |
| RADIOLOGY_REPORT / ADDENDUM | storetime | MIMIC 공식 storetime 정의 | TIME_UNCERTAIN(CHARTTIME_ONLY) |
| MCMED_RAD_IMPRESSION | Result_time | MC-MED 공식 정의 | TIME_UNCERTAIN |
| DISCHARGE_SUMMARY | storetime | 공식 정의. 같은 방문이면 판단 시점 이후 | TIME_UNCERTAIN |
| ED_DIAGNOSIS_CODE | 같은 방문에서는 없음 | README: 퇴원 후 코더 | NOT_AVAILABLE_AS_OF |
| ER_REASON_NOTE | 없음(연도만) | 헤더 *_Year | TIME_UNCERTAIN |

## 판정 규칙 (순서대로)
- **R0** 참조 기준(INDEX_CTPA·REFERENCE_LABEL) → NOT_AVAILABLE_AS_OF + PROHIBITED.
  - 의뢰 사유가 적혀 있어도, 저장 시각이 T 이전으로 잘못 들어와도 같다.
- **R7** 같은 방문의 ED 진단 코드 → NOT_AVAILABLE_AS_OF + PROHIBITED.
- **R4** 시각 역전(storetime < charttime, 관측 > 이용 가능) → TIME_UNCERTAIN(TIME_ORDER_INCONSISTENT).
- **R2** 이용 가능 시각 없음 → TIME_UNCERTAIN. 양성·음성으로 바꾸지 않는다.
- **R3** 이용 가능 > T
  - 사후 문서(퇴원 요약)의 회고 섹션(HPI·주호소·과거력·입원 시 신체검사 등) → RETROSPECTIVE_ONLY.
  - 그 밖 → NOT_AVAILABLE_AS_OF. 관측 ≤ T < 저장이면 사유 `OBSERVED_BEFORE_T_STORED_AFTER_T`를 붙인다.
- **R3b** 같은 방문 퇴원 요약이 T 이전에 저장된 것으로 나오면 데이터 오류로 보고 TIME_UNCERTAIN.
- **R6** 판독문 INDICATION 섹션 → 사용 상한 REFERENCE_ONLY.
  - 의뢰 의사의 의심 기록이지 환자 관측이 아니다.
- 그 외 → AVAILABLE_AS_OF.

## 개념 단위 누수 차단 (`extractor._permitted`)
- 결과 개념(현재 PE, HP:0002204)은 어떤 문서·시점에서든 PROHIBITED.
  - 과거 PE(HISTORICAL)만 위험요인으로 허용한다.
- UNMAPPED·RELATED_MATCH → 최대 REFERENCE_ONLY(판정 연결 금지).
- 비환자·조건부/교육 문구 → 최대 REFERENCE_ONLY.
- 사람 검증 전 모든 추출 근거 → 최대 UNVALIDATED(ACTIVE_FOR_REASONING 이 되지 않음).

## 사양의 누수 검사 항목 대응
| 누수 | 처리 | 테스트 |
|---|---|---|
| CTPA 판독 결과 | R0 + 결과 개념 금지 | test_22 |
| 판독문 의뢰 사유 | R0(색인 CTPA) / R6(이전 판독문) | test_23 |
| 입원 후 증상 기록 | R3 | test_18, test_21 |
| 퇴원 진단 / 최종 진단 | R3(퇴원 요약) + R7(ED 진단 코드) | test_case3, test_ed_diagnosis_code |
| 확정 질병명 | 결과 개념 금지 | test_22 |
| 확진 후 항응고제 | 문서 시각 R3. 구조화 투약 시각은 01A 어댑터 몫 | test_case3 |
| 최종 진단을 알고 쓴 요약 | RETROSPECTIVE_ONLY | test_21 |

## 한계 (확인 필요)
- triage 주호소의 실제 입력 시각은 공개 자료에 없다. 도착 시각 가정은 01A 와 같은 가정이고, strict 민감도 분석으로 보완한다.
- MIMIC 시각은 가명 이동 시각이다. 시간대 의미가 없어 비교를 위해 UTC 를 붙인다(01A 와 동일).
- 추가 판독(AR)이 원 판독 내용을 바꾸는 경우는 문서 단위로만 처리한다. 판독 간 정정 계보 연결은 미구현이다.
