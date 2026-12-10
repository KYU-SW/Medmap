# 검사·활력 정보 손실 감사(코드 수준) — EXP-DO-04 PART A §4

판정 기준: 코드만 읽음(실데이터 미열람). 예 / 부분 / 아니오 / 확인 필요. 6단계: (1) 원천 추출 (2) 계약 v2 (3) 표준 개념 (4) 02B 환자 그래프 (5) 03A 판단 엔진 전달 (6) 실제 판정 규칙 사용.
5단계 성공이 6단계 성공이 아니다. 근거 위치는 `exp/` 기준.

| 항목 | (1) 원천 | (2) 계약 v2 | (3) 표준 개념 | (4) 환자 그래프 | (5) 엔진 전달 | (6) 판정 규칙 사용 | 손실 원인 유형 |
|---|---|---|---|---|---|---|---|
| BNP | 예(01A CONCEPTS LAB) | 예: 수치·단위·범주 | 부분: MM:BNP·BNP_RESULT_ELEVATED 만, 정상 범주 개념 없음 | 부분: 정상 → '상승 ABSENT'(structural.py:92, 167~171) | 부분: 상승 PRESENT/ABSENT 만 | **아니오**: R031 이 REFERENCE_ONLY(relations.yaml:262) | 범주화 축소 + 규칙 참조 전용 |
| 트로포닌 | 예(01A LAB, 기준치 없음 asof_adapter.py:62,90) | 예: UNMAPPED 로 수치 보존(structural.py:93,187~203) | 아니오(02B 개념 없음) | 아니오(UNMAPPED 는 KG 밖) | 아니오 | 아니오(관계 없음) | 개념 부재 |
| SBP | 예(01A VITAL_WORST·PLAUSIBLE, asof_adapter.py:102,106) | 예: UNMAPPED 보존 | 아니오 | 아니오 | 아니오 | 아니오(관계 없음) | 개념 부재 |
| DBP | **아니오**(01A 개념 목록에 없음 — 원천 데이터 열 존재는 확인 필요) | 아니오 | 아니오 | 아니오 | 아니오 | 아니오 | 원천 추출 부재 |
| 체온 | 예(TEMP, 연구자 관습 기준 [기억] asof_adapter.py:86,96) | 예: UNMAPPED 보존 | 아니오(HPO HP:0001945 후보만 01A 에 기록) | 아니오 | 아니오 | 아니오(관계 없음) | 개념 부재 |
| 심박수 | 예 | 예: 수치·단위·기준 문자열·방법(structural.py:86, 141~156) | 예(MM:HR) | 부분: 범주(PRESENT/ABSENT)만, 수치는 provenance['r1'] | 부분: 범주만 | 부분: R012(설명 범위)·R023(공유 비특이)만 — 상태 판정 역할 없음, '정도' 사용은 R062 금지 | 범주화 축소(규칙이 수치를 안 씀) |
| 호흡수 | 예 | 예 | 예(MM:RR) | 부분 | 부분 | 부분: R011·R022, R030(RR≥30)은 REFERENCE_ONLY(relations.yaml:249) | 규칙 참조 전용 |
| SpO2 | 예(기준 <90% 는 연구자 관습 [기억]) | 예 | 예(MM:SPO2) | 부분 | 부분 | 부분: R013·R024(설명·비특이), R004 REFERENCE_ONLY | 범주화 축소 |
| 심전도(AF) | 예(ECG_AF) | 예: UNMAPPED | 아니오(HX_AF 는 과거력 개념 — ECG 소견과 다름) | 아니오 | 아니오 | 아니오 | 개념 부재 |
| 결과 대기 | 예(RESULT_PENDING) | 예(TestStatus.RESULT_PENDING, contract_r1.py:59) | 해당 없음 | 예: MeasurementInput.status=PENDING(DDIMER·BNP 만) | 예: UNKNOWN 사유 TEST_RESULT_PENDING(engine.py:79) | 예: '미확인 ≠ 음성' 사유로만(방향 없음) | UNMAPPED 검사는 KG 밖이라 손실 |
| 검사 미시행 | 부분: 원천 행이 없으면 기록 없음과 구분 불가(structural.py:121~122) | 예(NOT_PERFORMED) | 해당 없음 | 예(DDIMER·BNP) | 예: TEST_NOT_PERFORMED(engine.py:77) | 예(사유로만) | 원천 한계 |
| 실제 수치 | 예 | 예(보존 100%, R1 보고) | 해당 없음 | 부분: 검사 측정 노드 value, 활력은 provenance 만 | 아니오(엔진은 수치 미사용) | 아니오(출처 있는 수치 임계 규칙 없음) | 규칙 부재 |
| 단위 | 예 | 예(numeric→unit 필수, contract_r1.py:192) | 부분: UCUM 문자열 표준화 안 됨 | 부분(unit_concept_id) | 아니오 | 아니오 | 규칙 부재 |
| 검사 방법 | 부분(범주 출처 표시만) | 예(measurement_method = 기준 출처 라벨) | 아니오(LOINC 방법 코드 없음) | 부분(method) | 아니오 | 아니오 | 원천·규칙 부재 |
| 기준 범위 | 부분(연구자 기준·검사실 범주 플래그) | 예(reference_range 문자열) | 아니오 | 부분(reference_range_id) | 아니오 | 아니오 | 규칙 부재 |

## 결론
- 손실 지점은 대부분 **(3) 02B 개념 부재**와 **(4) 범주화**였다. 하지만 **(6)에서 그 정보를 쓰는 출처 있는 판정 규칙 자체가 없다**(BNP R031·RR≥30 R030 은 REFERENCE_ONLY, 트로포닌·SBP·체온·ECG 는 관계 없음). 따라서 03A-R1 판단 결과에 생긴 영향은 현재 지식으로는 0이다. 개념을 보강해도 판단은 바뀌지 않는다.
- EXP-DO-04 조치: `part_a/lab_result_v3.py`(검사 개념·수치·UCUM 단위·방법·기준 범위·관측/가용 시각·출처, 6가지 결과 상태)와 md04 `Event`(value·unit·method·ref 필드, PENDING/NOT_PERFORMED/NOT_RECORDED/UNINTERPRETABLE/UNCERTAIN 구분)로 **보존은 해결**(합성 테스트 C04·C05, part_a tests). **활용은 미해결**: 출처 있는 임계값·해석 규칙이 확보되기 전에는 판단에 연결하지 않는다(임의 기준 생성 금지).
- LOINC: 전체 표는 Regenstrief 라이선스 동의가 필요해 내려받지 않았다. UMLS SAB=LNC 로 ID 후보 확인 작업은 미완(확인 필요).
