# 진단 검토 출력 계약 medmap-dx-review-b05-v1(연구 영역)

구현: `contract_b05.py`(to_contract · validate · to_doctor_view_extensions). 시연: `outputs/demo/*.json`.

| 절 | 키 | 내용 | 출처 |
|---|---|---|---|
| 1 | 1_working_diagnosis | 가설 id·문구·개념·주장 속성(병기·G)·역할('검토 대상 선택 — 근거 아님')·지식 상태 | WorkingDiagnosis + label_claims |
| 2 | 2_criteria_status | 존재(기준 충족 ≠ 확정, 미충족 ≠ 배제)·활성(AKI 7일 평가 창 / CKD 만성)·기준 정의·충족·관측 미충족·미확인·병기 | engine_b03.assess(04B-B0 결과) |
| 3 | 3_supporting | 지지 결론별 발화 규칙·경로 규칙·원본 사건·독립 원본 수 + A 소견 | evidence_deps_b05 |
| 4 | 4_weakening_or_refuting | 약화(C, 관측 미충족·만성성 미입증) / 반박(D, 주장 속성 모순만) | dx_review_b05.contrast·contradictions |
| 5 | 5_compatible_findings | B — 양립(비특이, 인과 아님) + 원문 인용 | review_knowledge_b05 compatible |
| 6 | 6_unexplained_findings | E — 현재 진단 등록 지식에 없고 다른 질환 등록 관계 있음 | 기존 모듈 expl·cue 규칙 |
| 7 | 7_not_evaluable_findings | F 지식 부족 · G 검사 해석 불가 · I 다른 정보 부족 | 계약 상태·지식 등록 여부 |
| 8 | 8_differential | 필요할 때만 후보 ≤3(이유·지지 소견·구별점·미확인·공존 가능·평가 범위·출처) + 이미 활성인 가설은 공존 검토 | review_knowledge differential |
| 9 | 9_further_information | 목적별(기준·감별·중증도·해석·원인·안전성), 이미 확보 정보 제외 목록 | info_needs |
| 10 | 10_safety | 안전성 규칙 결론(검토 권고만, 자동 조치 없음) — 진단 타당성과 별도 | renal_safety_b03·t2d04a |
| 11 | 11_provenance | 원본 사건 id(정확 일치)·규칙 출처·독립 원본 | evidence_deps |
| 12 | 12_change_from_previous | 이전 시점 대비 변화·구간 안 새 입력·원인 연결 | timeline_b05.diff |

추가 키: self_support_violations(비어 있어야 함 — validate 가 위반으로 표시), hypothesis_derived_states(가설 유래 상태 목록), inactive_hypotheses(T 이전 입력만).

제품 연결(읽기 전용 확인 `medmap/doctor_view.py` EXTENSION_REASONS): diagnosis_coverage ← 1–4, unexplained_findings ← 6–7, alternatives ← 8, timeline·turning_points ← 12. 판정: **구조 연결 가능 / 개념 공간 불일치로 조건부** — 제품 WD 는 DDXPlus 49질환이라 MM:AKI·MM:CKD 대응이 없으면 슬롯은 NOT_AVAILABLE(CONCEPT_SPACE_MISMATCH). 의사 화면 blind 게이트(WD 입력 전 LOCKED)와는 충돌 없음 — 검토는 WD 입력 후에만 생성.
