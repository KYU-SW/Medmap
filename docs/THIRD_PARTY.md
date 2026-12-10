# 제3자 자료·지식의 라이선스와 사용 범위

이 저장소의 **코드**는 [MIT](../LICENSE)입니다. 아래 자료·지식은 각자의 조건을 따르며, 조건상 넣을 수 없는 것은 넣지 않았습니다.

| 자료 | 저장소에 들어 있는 것 | 라이선스·조건 | 위치 |
|---|---|---|---|
| DDXPlus (Fansi Tchango et al., NeurIPS 2022 D&B) | 질문 사전 원본, 질환 정의에서 만든 역할 관계(나타날 수 있음·위험 요인), 학습 모델 | CC BY 4.0(출처 표기) | `MedMap/code/data/ddxplus/`, `MedMap/research/exp/jv89_20261210/outputs/relations89.json` |
| Human Phenotype Ontology(HPO) | 증상 개념에 붙인 HP 코드·용어 이름(변형 없음) | HPO 라이선스(출처 표기, 온톨로지 자체 변형 배포 금지) — hpo.jax.org | `MedMap/code/medmap-web/src/generated/symptom_vocab89.json` |
| HL7 FHIR R4 JSON 스키마 | 시험용 공식 스키마(압축 원본) | HL7 FHIR 규격 — CC0(공개 도메인) | `MedMap/code/integration/tests/fixtures/fhir_r4_schema.json.zip` |
| 진료 지침(ESC 2019 PE · ESC 2021 HF · UDMI4 · ATS/IDSA CAP 2019 · GOLD 2026 · ADA 2026 · AHA/ACC 2021 흉통 등) | 출처 id·위치·짧은 인용문만(원문 없음) | 저작권 — 인용 범위 | `demo/medmap_demo/knowledge/` |
| ICD-10(WHO) | FHIR 내보내기의 질환 코드 7개(이름 표) | WHO 분류 — 코드 사용 | `MedMap/code/integration/medmap_integration/fhir_export.py` |
| MIMIC-IV(응급실·병원), MIMIC-IV-Ext-PE, ER-REASON | 없음(집계 수치·스크립트·사전 고정 문서만) | PhysioNet 자격 약정 — 환자 단위 자료 재배포 금지 | — |
| UMLS·SNOMED CT | 없음(개념 번호도 제거) | UMLS 라이선스 — 파생물 재배포 금지 | — |
| Whisper · faster-whisper · CTranslate2 · Silero VAD | 코드 호출만(가중치 없음) | MIT | `MedMap/code/medmap/` |

공개하지 않은 자료 때문에 실제 환자 평가 결과는 이 저장소만으로 다시 계산할 수 없습니다(README '공개 범위'). 데모·시험은 모두 이 저장소만으로 실행됩니다.
