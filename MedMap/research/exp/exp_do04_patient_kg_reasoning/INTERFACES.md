# EXP-DO-04 공통 인터페이스·쓰기 범위 (2026-11-25 확정)

## 쓰기 범위(담당별 — 다른 담당 폴더에 쓰지 않는다)
| 담당 | 쓰기 허용 | 내용 |
|---|---|---|
| A | `part_a/**` | ICD-9 COPD 매핑(MAP-0/1/2), 검사 정보 손실 감사, 검사 결과 구조(LabResult) 어댑터 |
| B·C·공통 | `md04/**`, `tests/**`, `cases/**`, `evaluation/**`, `docs/**`, `governance/**`, `outputs/**`, `logs/**` | 규칙 그래프·활성 추출·통합·논증·제약·증분·유지보수·비교 실험 |
| D | `part_d/**` | 질병 조합 지침 충돌 조사·소형 지식 모듈(YAML)·선행연구·데이터 확보·전문가 검증 설계 |

읽기 전용(수정 금지): `exp_do01*`, `exp_do02*`(contract.py 포함), `exp_do03a_multidisease`, `exp_do03a_r1`, 봉인 폴더, TRACK B·C worktree.
실데이터(MIMIC·MC-MED·Ext-PE 등 환자 자료) 읽기·실행 금지 — 이번 범위는 합성·공개 비환자 용어 자료뿐.

## 1. 검사 결과 구조 `LabResultV3` (A 가 `part_a/lab_result_v3.py` 에 구현, md04 가 import)
```
LabResultV3(
  patient_id: str, event_id: str,             # event_id = 원천 사건 식별자(같은 사건 중복 기록 판별용)
  test_concept: str,                          # MM:* 또는 'LOINC:<code>'
  loinc: str | None, value: float | str | None, unit_ucum: str | None, unit_raw: str | None,
  method: str | None, ref_low: float | None, ref_high: float | None, ref_source: str | None,
  result_status: one of RESULT_STATUS,
  interpretation: one of INTERPRETATION,
  observed_at: datetime | None, available_at: datetime | None, source_doc: str | None,
  provenance: dict)
RESULT_STATUS = (FINAL, PENDING, NOT_PERFORMED, NOT_RECORDED, CANCELLED, UNINTERPRETABLE)
INTERPRETATION = (NORMAL, ABNORMAL_HIGH, ABNORMAL_LOW, ABNORMAL, NOT_INTERPRETED, NO_REFERENCE)
```
규칙: 단위·방법이 다르면 `comparable(a, b)` 가 False. 기준 범위가 없으면 interpretation=NO_REFERENCE(정상으로 바꾸지 않음).
임계값·기준 범위는 출처가 있을 때만 채운다.

## 2. COPD 매핑 표 `part_a/knowledge/copd_icd9_mapping.json`
행마다: `system, code, official_title(ICD-9-CM 원문 — 미국 정부 공개 저작물), code_system_version, relation_to_copd`
(`EXACT` / `SUBTYPE_OF_COPD` / `CODE_INCLUDES_COPD_AS_INDEX_TERM` / `BROADER_THAN_COPD` / `RELATED_ONLY` / `UNVERIFIED`),
`copd_type, needs_extra_condition, evidence[] (source, version, id, how_checked)`, `map_variant_membership: {MAP-0, MAP-1, MAP-2}`.
md04 는 `part_a/copd_map.py` 의 `project(system, code, variant) -> (target|None, relation, evidence)` 만 쓴다.

## 3. 질병 모듈 형식(md04 일반 규칙 형식, D 의 새 모듈도 이 형식)
YAML:
```
module_id, version, disease_concept, source_guidelines: [{id, title, publisher, year, url, location, verification}],
scope, deprecated_rules: [],
rules:
  - id, kind: STRICT | DEFEASIBLE, premises: [literal], conditions: [literal], conclusion: literal,
    exceptions: [literal]            # 만족되면 이 규칙 적용 자체를 막는 조건(undercut). 출처 필수
    priority_over: [rule_id]         # 출처 있는 우선순위만(없으면 비움)
    status: ACTIVE | PROHIBITED | DEPRECATED, source: {id, location, quote_or_paraphrase}, depends_on: [rule_id]
constraints:                         # 강제 제약은 출처 있는 안전 조건만
  - id, type: MUTEX | REQUIRES | FORBIDDEN_IF, actions/condition, source
```
literal = 문자열 `"concept"` 또는 `"-concept"`(부정), 행동은 `"do:<action>"` / `"-do:<action>"`.
질병 진단 결론과 행동 권고 결론을 구분한다(진단 결론 `hyp:<disease>` 지지/약화, 행동 `do:`).

## 4. 판정 상태 어휘(공통)
- 규칙 활성: ACTIVE / INACTIVE / PENDING / CONFLICT / PROHIBITED / DEPRECATED
- 논증 주장: ACCEPTED / REJECTED / UNDECIDED / NOT_APPLICABLE / INSUFFICIENT_INFORMATION (논증 체계 안의 상태 — 진단 아님)
- 제약 조합: FEASIBLE / INFEASIBLE / UNDETERMINED
- 최종 결과 분류: CONFIRMED / SUPPORTED_EXPLORATORY / REFUTED / NOT_EVALUABLE / BLOCKED
