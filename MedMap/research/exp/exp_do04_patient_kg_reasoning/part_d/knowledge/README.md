# part_d/knowledge — 소형 지식 모듈 (EXP-DO-04 담당 D)

- **알고리즘 검증용(논증·제약조건 추론·활성 규칙 선택). 임상 사용 불가. 전문가 검증 전(NOT_EXPERT_VALIDATED).**
- COPD+PE 진단 연구와 목적이 다르다. 이 모듈의 충돌 해결 결과는 COPD+PE 진단 개선을 뜻하지 않는다.
- 형식: `../../INTERFACES.md` §3. 판정 어휘는 §4.
- 근거 조사: `../docs/GUIDELINE_CONFLICT_SURVEY.md`(권고 단위 표 DK1–DK26).

## 파일

| 파일 | module_id | version | 규칙 | 제약 | 상태 |
|---|---|---|---|---|---|
| `t2d_ckd_pharmacotherapy.yaml` | t2d_ckd_pharmacotherapy | 0.1.0 | 26(STRICT 3, DEFEASIBLE 23; 진단 hyp: 2, 행동 do: 24; ACTIVE 25, DEPRECATED 1) | 5(FORBIDDEN_IF 4, MUTEX 1) | 근거 ORIGINAL 중심. 실제 의료 모듈로 주장하지 않음 |

YAML 파싱·필드·참조 검사(규칙 id 중복 없음, source id 가 source_guidelines 에 있음, depends_on·priority_over 대상 존재)는 2026-11-25 `~/ai_env/bin/python -I` 인라인 검사로 통과(결과 파일 없음).

## 시험할 수 있는 추론 상황(설계 의도)

| 상황 | 관련 규칙 | 기대 의미(논증 체계 안의 상태 — 임상 판단 아님) |
|---|---|---|
| eGFR 30–44, metformin 미복용, T2D+CKD | R03(시작) vs R04·R05(시작 안 함) | 상호 rebut, 우선순위 없음 → grounded 에서 `do:initiate_metformin` UNDECIDED → UNRESOLVED_REVIEW. **실제 원문 충돌(분류 가)** |
| eGFR <30 | R01 INACTIVE(조건 미충족), R02 undercut(exception), R06·R07 STRICT, C01 | 적용 조건이 다름(분류 나) + 강제 제약. `do:metformin` 은 INFEASIBLE. R02 는 DEPRECATED 라 기본 실행에서 제외, 시험 시에만 활성 |
| eGFR ≥30 | R01 ACTIVE, R06 비활성 | 충돌 없음 |
| SGLT2i 복용 중 eGFR <20 | R20 INACTIVE(시작 조건), R21 ACTIVE | 시작·계속 조건 분리(분류 다) |
| 신장이식 | R20 undercut | 원문 명시 예외 |
| ACEi + ARB 동시 | C02 | 조합 INFEASIBLE |
| 불응성 고혈압 + T2D 미세알부민뇨 | R41(`do:steroidal_mra`), C03(`do:eplerenone_for_hypertension` 금지) | 계열 권고 vs 약제 금기. 계열→약제 매핑 규칙이 **없으므로** 시스템은 자동 충돌을 만들지 않음 → 전문의 판단(분류 마) 표시 대상 |
| 조영제 예정 + metformin | R11–R15 | 조건부 일시 중단(분류 다) |

## 규칙별 출처 대조표

| 규칙/제약 | 종류 | 결론 | 출처 id | 위치 | 확인 | 조사표 id |
|---|---|---|---|---|---|---|
| DKM-D01 | DEFEASIBLE | hyp:ckd | CON22 | p. 975 | ORIGINAL | DK26 |
| DKM-D02 | DEFEASIBLE | hyp:ckd | CON22 | p. 975 | ORIGINAL | DK26 |
| DKM-R01 | DEFEASIBLE | do:metformin | KD22 | Rec 4.1.1, p. S26 | ORIGINAL | DK1 |
| DKM-R02 | DEFEASIBLE (DEPRECATED) | do:metformin | CON22 (ADA 2022 9.4a) | Table 1 p. 981; 예외 출처 FDA-MET §4, KD22 Fig 27 | ORIGINAL / ADA 2025 변경은 ORIGINAL-EXTRACT | DK2, DK3 |
| DKM-R03 | DEFEASIBLE | do:initiate_metformin | KD22 | Figure 27, p. S26 | ORIGINAL(그림 렌더링 확인) | DK5 |
| DKM-R04 | DEFEASIBLE | -do:initiate_metformin | FDA-MET | §2.3 | ORIGINAL | DK6 |
| DKM-R05 | DEFEASIBLE | -do:initiate_metformin | ADA25-S9 | 본문(번호 권고 아님) | ORIGINAL-EXTRACT | DK7 |
| DKM-R06 | STRICT | -do:metformin | FDA-MET | §4 | ORIGINAL | DK3 |
| DKM-R07 | STRICT | -do:initiate_metformin | KD22 | Figure 27, p. S26 | ORIGINAL | DK4 |
| DKM-R08 | STRICT | do:discontinue_metformin | FDA-MET | §2.3 | ORIGINAL | DK4 |
| DKM-R09 | DEFEASIBLE | do:discontinue_metformin | KD22 | 본문 p. S80 | ORIGINAL | DK4 |
| DKM-R10 | DEFEASIBLE | do:assess_benefit_risk_metformin | FDA-MET | §2.3 | ORIGINAL | DK8 |
| DKM-R11–R15 | DEFEASIBLE | do:hold_metformin_for_contrast | FDA-MET | §2.4 | ORIGINAL | DK10 |
| DKM-R20 | DEFEASIBLE | do:sglt2i | KD22 | Rec 1.3.1 + PP 1.3.7, p. S21 | ORIGINAL | DK12, DK14 |
| DKM-R21 | DEFEASIBLE | do:continue_sglt2i | KD22 | PP 1.3.6, p. S21 | ORIGINAL | DK13 |
| DKM-R22 | DEFEASIBLE | do:withhold_sglt2i | KD22 | PP 1.3.3, p. S21 | ORIGINAL | DK15 |
| DKM-R30 | DEFEASIBLE | do:acei_or_arb | KD22 | Rec 1.2.1 + PP 1.2.4, p. S20 | ORIGINAL | DK17, DK20 |
| DKM-R31 | DEFEASIBLE | do:continue_acei_or_arb | KD22 | PP 1.2.3·1.2.4·1.2.6, pp. S20–S21 | ORIGINAL | DK18–DK20 |
| DKM-R40 | DEFEASIBLE | do:nonsteroidal_mra | KD22 | Rec 1.4.1, p. S22 | ORIGINAL | DK22 |
| DKM-R41 | DEFEASIBLE | do:steroidal_mra | KD22 | PP 1.4.5, p. S22 | ORIGINAL | DK23 |
| DKM-R50 | DEFEASIBLE | do:glp1ra | KD22 | Rec 4.2.1, p. S26 | ORIGINAL | DK25 |
| DKM-R51 | DEFEASIBLE | do:glp1ra | KD22 | Rec 4.2.1, p. S26 | ORIGINAL | DK25 |
| DKM-C01 | FORBIDDEN_IF egfr_lt_30 | metformin 3 행동 | FDA-MET | §4, §2.3 | ORIGINAL | DK3 |
| DKM-C02 | MUTEX | do:acei, do:arb | KD22 | PP 1.2.7, p. S21 | ORIGINAL | DK21 |
| DKM-C03 | FORBIDDEN_IF t2d_with_microalbuminuria | do:eplerenone_for_hypertension | FDA-EPL | §4 | ORIGINAL | DK24 |
| DKM-C04 | FORBIDDEN_IF serum_k_gt_5_5_meq_l_at_initiation | do:eplerenone_for_hypertension | FDA-EPL | §4 | ORIGINAL | DK24 |
| DKM-C05 | FORBIDDEN_IF crcl_le_30_ml_min | do:eplerenone_for_hypertension | FDA-EPL | §4 | ORIGINAL | DK24 |

## 일부러 넣지 않은 것

- `priority_over`: 모든 규칙에서 비어 있음. '라벨이 지침보다 우선', '최신 판 우선', '구체 우선' 같은 진술을 원문에서 찾지 못했다.
- 용량(1000 mg/일, 반감 등)·감시 간격(3–6개월)·칼륨 '정상' 수치: 행동 선택 알고리즘 검증 범위 밖이거나 원문 권고에 수치가 없음.
- Rec 4.2.1 의 순차 조건을 REQUIRES 제약으로 만드는 것: 원문은 '권고 대상'을 말할 뿐 '그 밖에는 금지'라고 하지 않아 안전 제약이 아님 → 제외.
- SGLT2i 약제별 시작 eGFR 하한(합의문 Table 4 는 2022 라벨 반영이라 명시, 현행 라벨 미확인), 행동 literal 사이 함의 규칙(출처 없음), 계열→약제 매핑(출처 없음).

## 변경 이력

- 0.1.0 (2026-11-25): 최초 작성(담당 D).
