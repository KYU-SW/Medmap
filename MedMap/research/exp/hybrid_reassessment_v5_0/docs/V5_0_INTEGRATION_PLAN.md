# v4 연결 가능성과 v5-1 구현 계획(v5-0)

여기서 "READY"는 코드 구조상 연결할 수 있다는 뜻이다. 임상 사용 승인을 뜻하지 않는다. 후보별 상태는 `knowledge/v5_0_evidence_candidates.json`의 `integration_status`에 있다.

| 상태 | 건수 | 대표 후보 |
|---|---|---|
| READY_FOR_STRUCTURAL_INTEGRATION | 6 | PE5-07, PE5-08, ACS5-02, ACS5-11, PERI5-09, PERI5-12 — 모두 방향 금지 가드이거나 비방향 |
| NEEDS_SCHEMA_EXTENSION | 9 | 심낭염 등급(k-of-n), MI 등급(likely/confirmed), 하위형·경과, 재발 MI |
| NEEDS_CONTEXT_EXTRACTION | 8 | 트로포닌 연속값·성별 기준, ECG 측정값, 혈역학 상태, 입원 여부 |
| NEEDS_CONCEPT_LINKING | 6 | 심낭염 추가 기준 5개, 영상 관상동맥 병변 |
| NEEDS_CLINICAL_REVIEW | 5 | 구버전 심낭염 규칙, "0개 기준" WEAKEN, 재발 PE, ACC/AHA 2025 |
| UNSUPPORTED_BY_CURRENT_ENGINE | 3 | 시술 관련 MI, PE Clinical Categories, 심낭염 고위험 인자 |

## 1. 현재 v4로 바로 표현 가능한 것
- 비방향 가드(트로포닌 단독 ≠ MI, rule-in ≠ MI, 정상 TTE ≠ 심낭염 WEAKEN, PE의 트로포닌 = 비특이)
  - 관계 종류 `EVALUATES_HYPOTHESIS`·`ASSOCIATED_WITH`와 결과 NO_CLEAR_EFFECT·INSUFFICIENT_EVIDENCE로 표현할 수 있다.
- ATOM/AND/OR만 쓰는 조건: 원발성 MI likely(ACS5-03), STEMI 작업 진단(ACS5-12), 불안정 협심증(ACS5-08)
  - 조건 구조는 표현할 수 있지만, 입력값을 추출할 수 없다.

## 2. 새 스키마가 필요한 것
1. **질환 노드:** EXP-01b에 ACS·MI 노드가 없다. v5 덧층에 `V5:DX:*`(급성 손상, 만성 손상, MI, 원발성·속발성·시술 MI, 불안정 협심증, NSTEMI, 작업 진단 STEMI, MINOCA 작업 진단)가 필요하다. 임상 표현 축과 병태생리 축은 **별도 속성**으로 둔다.
2. **k-of-n 연산자(AT_LEAST_K, EXACTLY_K):** 4값 의미가 필요하다.
   - 확정: TRUE ≥2
   - 가능: TRUE =1이고 나머지가 모두 FALSE
   - TRUE =1이고 UNKNOWN이 있으면 "가능 이상(확정 미결)"
   - OR-of-AND로 전개하면 v4에서도 계산할 수 있지만, 미결 등급 표현은 확장이 필요하다.
3. **진단 등급 출력:** 현재 SUPPORT는 단일 값이다. "likely"·"possible"·"definite"·"confirmed"를 구분할 수 있어야 한다.
4. **연속 검사값 시계열:** 트로포닌의 값·단위·검사법·성별 기준·채혈 시각 사이의 변화가 필요하다. v1 `EvidenceItem` 1건 = 문장 1개 구조로는 부족하다.
5. **경과·에피소드 규칙:** 심낭염의 급성·아급성·만성·재발 정의(PERI5-11), 재발 MI의 1개월 범위(ACS5-13)
6. **임상 상황 속성:** 입원 여부, 임신, 혈역학 상태(안정성 미확인 정책 포함), 심장 시술 30일 이내

## 3. 개념 연결 부족(v3 사전 기준)
- **v3 사전에 없음:** 트로포닌(검사명·단위), ECG 측정 표현(J점 mm, 유도), PR 하강, 마찰음, CMR LGE·부종, 관상동맥 조영 소견, 벽운동 이상
- **HPO 노드가 있어도 연결 규칙이 없음:** 그래프에는 HP:0012251 ST 상승, HP:0031594 PR 하강, HP:0034788 마찰음, HP:0011227 CRP 상승, HP:0001698 심낭삼출이 있다. 그러나 "새로운·악화된", "광범위" 같은 수식어를 구분할 규칙이 없다.

## 4. 의료 문장 추출 기능에서 부족한 것
- 수치 + 기준값 비교(성별 99백분위), 연속 측정 간 변화량
- ECG 측정값과 분포(국소 + 대측 하강 vs 광범위)
- 증상의 허혈 특성(UDMI §12 미독), 심낭염 "임상 양상" 정의 미확인
- 활력징후 기반 혈역학 불안정(Table 4 항목) 판정
- "rule-in/rule-out" 같은 알고리즘 결과 문구와 실제 수치의 구분

## 5. v5-1 권장 구현 순서
1. 별도 버전 카탈로그 `v5_1` 생성(기존 P2 카탈로그는 무수정). 먼저 **PRIORITY_1 가드 6건**만 등록한다. 다질환에서 잘못된 SUPPORT를 막는 역할이다.
2. ACS·MI 질환 노드와 두 분류 축 스키마 추가. 같은 환자 증거를 여러 가설에 적용하는 경로를 만든다(동시 진단 보존).
3. 4값 k-of-n 연산자와 진단 등급 출력. 엔진 테스트는 의학 의미가 없는 합성 조건으로 한다.
4. 트로포닌 연속값 추출(값·단위·시각·검사법). 기준값은 기록에 있을 때만 쓰고 만들지 않는다.
5. 심낭염 Table 4 등급 규칙(PERI5-01/02). 전문의가 "임상 양상" 정의를 확인한 뒤 진행한다.
6. 원발성 MI likely·confirmed, STEMI 작업 진단. ECG 측정값 추출 이후에 한다.
7. 같은 지식 조건의 평면 규칙표 기준선 비교(v4 방식 유지)

## 6. v5-1 착수 전 필요한 사용자 승인
- 별도 v5_1 카탈로그 생성과 각 후보의 엔진 등록(후보별 승인)
- 혈역학 불안정 정책 A/B/C 중 선택(기존 v4 동작 변경 여부)
- ACC/AHA 2025 ACS·AHA 2026 PE 원문을 사용자가 직접 확보할지(기관 구독 PDF 등). 확보 전에는 두 지침 기반 후보를 만들지 않는다.
- 전문의 검토 큐(`V5_0_CLINICAL_REVIEW_QUEUE.md`) 처리 방식

## 7. v5-0B: 심낭염 K개 기준 스키마 설계(구현 안 함)
- **기준 5개:** 마찰음, PR 하강·광범위 ST 상승, CRP 상승, 새로운·악화된 심낭삼출, CMR 심낭 부종·LGE(Table 4 심낭염 열)
  - Imaging 행의 두 항목(삼출, CMR)을 별개 기준 2개로 세는지는 표 구조상 해석이다 → CRQ-15
- **기준별 상태:** TRUE / FALSE / UNKNOWN / CONFLICT. 근거마다 evidence_id, 원본 기록, 시각, 출처를 보존한다.
  - FALSE는 해당 검사·진찰을 **시행했고 음성**이라는 기록이 있을 때만이다. 기록에 없으면 UNKNOWN이다.
  - 같은 기준의 근거가 여러 개면 기준 1개로 센다(중복 제거). 서로 반대면 CONFLICT다.
- **전제:** `clinical_presentation`(각주 b)이 TRUE가 아니면 등급을 내지 않는다(UNKNOWN → GRADE_UNDETERMINED).
- **계산:** t = TRUE 수, u = UNKNOWN 수, c = CONFLICT 수

| 조건 | 결과 등급 |
|---|---|
| t ≥ 2 | DEFINITE(CONFLICT 기준은 세지 않음) |
| t = 1, u = 0, c = 0 | POSSIBLE |
| t = 1, u + c ≥ 1 | POSSIBLE_OR_DEFINITE_UNRESOLVED |
| t = 0, u = 0, c = 0 | UNLIKELY_REJECTED(지침 등급일 뿐, MedMap WEAKEN 아님) |
| t = 0, u + c ≥ 1 | GRADE_UNDETERMINED(**0개로 세지 않음**) |

- **연산자:** v5-1에서 `AT_LEAST_K`·`EXACTLY_K`를 4값으로 정의한다. OR-of-AND로 전개해도 위 표의 미결 등급은 표현할 수 없으므로 전용 연산이 필요하다.
- **출력:** `guideline_grade`(지침 등급)와 MedMap 방향은 별도 필드로 둔다. 등급을 SUPPORT로 옮길지는 전문의 결정 사항이다(CRQ-10·11).

## 8. v5-0B: 구현 준비 상태
- **GROUP A 6건은 구조상 바로 표현할 수 있다.** 그러나 모두 비방향 가드라서, **다질환 방향 추론에 쓸 수 있는 신규 관계는 0건이다.**
- **v5-1에서 가능한 범위:** ① ACS·MI·심낭염 노드와 가드 6건, ② K개 연산자와 등급 출력, ③ 트로포닌 연속값·ECG 측정값 추출.
- **v5-1에서 하지 말 것:** 다질환 SUPPORT·WEAKEN 추론은 B 그룹 후보의 전문의 검토 전까지 하지 않는다.
- **추가 승인 사항:** 미국 지침 원문 PDF를 사용자가 직접 확보할지, 정정 공지 내용 확인, CRQ-15~17 처리
