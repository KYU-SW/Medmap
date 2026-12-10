# BASE-19 결과 보고서 (자동 생성 — 숫자는 outputs/*.json 에서만)

## S0 기존 후보 도달 집계 재계산(같은 정의, 코드 저장)

| 집합 | 재계산 | BASE-18 보고 |
|---|---|---|
| MISS | 409 | 411 |
| REPR | 361 | 111 |
| ANY | 208 | 74 |
| TOP20_exD | 48 | 20 |

포함 관계: {'ANY_subset_REPR': True, 'TOP20_all_subset_ANY': True, 'TOP20_exD_subset_ANY': True, 'REPR_subset_MISS': True, 'ANY_minus_REPR': 0, 'TOP20_all_minus_ANY': 0}
성분 단위 첫 실패 단계: {'truth_components_total': 1119, 'truth_component_without_cui(dropped_in_g1)': 133, 'missing_comp_not_in_DisMech': 287, 'missing_comp_in_top20': 50, 'missing_comp_candidate_but_rank_gt20': 216, 'missing_comp_in_DisMech_but_not_candidate': 307}

## S1 통합 지식 저장소

- 개념 1,646,769 (종류별 {'anatomy': 132962, 'disease': 395458, 'drug': 512347, 'exposure': 881, 'finding': 483792, 'test': 121329}) · 비-UMLS 개념 55,882 · 용어 4,965,323
- 관계(종류|출처): {'DIFFERENTIAL|DISMECH': 3675, 'DRUG_CONTRA|OPTIMUSKG': 11379, 'DRUG_INDICATION|OPTIMUSKG': 58174, 'DRUG_OFFLABEL|OPTIMUSKG': 827, 'DX_TEST|DISMECH': 5192, 'EXPOSURE|OPTIMUSKG': 2391, 'LIT_COOCCUR|HSDN': 147961, 'LIT_COOCCUR|MEDLINE_DOSYM': 9292, 'PHENOTYPE|DISMECH': 36566, 'PHENOTYPE|HPO': 268906, 'PHENOTYPE|OPTIMUSKG': 157144, 'RISK_ENV|DISMECH': 1223}
- 교차 연결: {'EXACT|HPO': 17731, 'EXACT|HPOA': 11859, 'EXACT|OPTIMUSKG': 8829, 'NAME_SAME|DISMECH': 553, 'UNCERTAIN|DISMECH': 777, 'UNCERTAIN|HPOA': 923, 'UNCERTAIN|OPTIMUSKG': 116}
- DisMech 연결: {'via_mondo_okg': 1996, 'via_name_unique': 553, 'own_id': 161, 'own_id_multi_name': 342}

- 이름 연결(불확실): {'finding:NO_UMLS_NAME': 1670, 'finding:NAME_SAME': 521, 'finding:UNCERTAIN': 567, 'disease:NAME_SAME': 6979, 'disease:UNCERTAIN': 1276, 'disease:NO_UMLS_NAME': 21199, 'drug:NAME_SAME': 11040, 'drug:NO_UMLS_NAME': 4624, 'drug:UNCERTAIN': 277, 'exposure:NO_UMLS_NAME': 881, 'test:NO_UMLS_NAME': 3953, 'test:UNCERTAIN': 11, 'test:NAME_SAME': 181} · 그룹: {'groups_ok': 17243}

- 검사 항목 공통 개념: 2014 (연결 {'MIMIC4:own_id': 363, 'MIMIC4:umls_exact_multi': 184, 'MIMIC4:umls_exact_unique': 731, 'MIMIC4:own_id|fluid_split': 372, 'EICU:own_id': 54, 'EICU:umls_exact_unique': 80, 'EICU:umls_exact_multi': 16, 'EICU:own_id|fluid_split': 8, 'MCMED:umls_exact_unique': 371, 'MCMED:own_id|fluid_split': 62, 'MCMED:own_id': 438, 'MCMED:umls_exact_multi': 54})

## S2-A 추출: MIMIC-IV-Ext-PE 문서 단위(의사 2인 판정, EXTPE_DEV, 독립 아님 — 구역 규칙은 DEV 결과 확인 후 수정)

문서 4497 · 정답 분포 {'NEGATIVE': 4169, 'ACUTE': 262, 'CHRONIC': 46, 'EQUIVOCAL': 20}

| 방법 | 민감도 | 특이도 | 정밀도 | F1 | kappa |
|---|---|---|---|---|---|
| B19 | 0.882 | 0.982 | 0.755 | 0.813 | 0.801 |
| B19_v1_all_sections | 0.939 | 0.558 | 0.118 | 0.209 | 0.117 |
| D1 | 0.901 | 0.932 | 0.453 | 0.603 | 0.569 |
| X02 | 0.924 | 0.981 | 0.756 | 0.832 | 0.820 |

## S2-B 개념 연결: 진단명 → ICD 코드(기관 코드 = 진단명↔코드 시험 정답)

| 자료 | 방법 | 정확(고유) | 3자리(고유) | 오연결(고유) | 연결 없음(고유) | 정확(행 가중) |
|---|---|---|---|---|---|---|
| ER_REASON | B19 | 0.254 | 0.104 | 0.063 | 0.580 | 0.404 |
| ER_REASON | D1 | 0.121 | 0.014 | 0.005 | 0.861 | 0.209 |
| EICU | B19 | 0.089 | 0.039 | 0.093 | 0.778 | 0.349 |
| EICU | D1 | 0.078 | 0.029 | 0.030 | 0.863 | 0.332 |
| MCMED_TRAIN | B19 | 0.175 | 0.120 | 0.082 | 0.623 | 0.388 |
| MCMED_TRAIN | D1 | 0.079 | 0.009 | 0.005 | 0.907 | 0.214 |

## S8-A DiagBench 공개 — 독립 MedMap 엔진(외부 모델 미사용)

변형: nf=수치 우선 · ef=근거 우선 · pc=사전 상한 · off=기록 빈도 끔. 변형 선택은 DEV, EVAL 은 같은 변형 보고.

### DEV

| 변형 | 상위1 | 상위3 | 상위10 | 상위20 | 상위50 | 순위 목록 전체 | 전체 후보(약한 포함) | 평균 순위 후보 | 복합 빠진 성분 상위20 | 검토 민감도 | 표시율 | 정밀도 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nf | 0.000 | 0.125 | 0.188 | 0.188 | 0.312 | 0.312 | 0.938 | 54.800 | 0.000 | 0.750 | 0.545 | 0.500 |
| ef | 0.062 | 0.188 | 0.188 | 0.188 | 0.188 | 0.188 | 0.938 | 54.800 | 0.000 | 0.750 | 0.636 | 0.429 |
| pc | 0.000 | 0.125 | 0.188 | 0.188 | 0.312 | 0.312 | 0.938 | 54.800 | 0.000 | 0.750 | 0.545 | 0.500 |
| off | 0.062 | 0.188 | 0.188 | 0.188 | 0.188 | 0.188 | 0.938 | 54.800 | 0.000 | 0.750 | 0.636 | 0.429 |

### EVAL

| 변형 | 상위1 | 상위3 | 상위10 | 상위20 | 상위50 | 순위 목록 전체 | 전체 후보(약한 포함) | 평균 순위 후보 | 복합 빠진 성분 상위20 | 검토 민감도 | 표시율 | 정밀도 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nf | 0.000 | 0.000 | 0.000 | 0.000 | 0.111 | 0.111 | 0.778 | 60.000 | 없음 | 0.000 | 0.444 | 0.000 |
| ef | 0.111 | 0.111 | 0.222 | 0.222 | 0.333 | 0.333 | 0.778 | 60.000 | 없음 | 0.000 | 0.444 | 0.000 |
| pc | 0.000 | 0.000 | 0.000 | 0.000 | 0.111 | 0.111 | 0.778 | 60.000 | 없음 | 0.000 | 0.444 | 0.000 |
| off | 0.111 | 0.111 | 0.111 | 0.222 | 0.222 | 0.222 | 0.778 | 60.000 | 없음 | 0.000 | 0.444 | 0.000 |
