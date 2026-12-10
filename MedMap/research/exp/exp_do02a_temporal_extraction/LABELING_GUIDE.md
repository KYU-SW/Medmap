# EXP-DO-02A 라벨링 지침·판정 규칙·검증 프로토콜 (PHASE A7, 산출물 6·7)

지침 판본: `do02a-labeling-guide-0.1.0`(annotation/tasks.py GUIDELINE_VERSION).

**상태: BLOCKED** — 다음 세 가지가 없어 실제 사람 검증은 시작할 수 없다.
- 의료 전문가 검증자
- 검증자의 데이터 이용 권한(DUA) 확인
- 실데이터 승인

준비된 것: 지침, 도구, 합성 예제, 저장 구조, 조정·평가 코드.

## 1. 검증자 블라인드
- 검증자는 다음을 보지 않는다.
  - PE 라벨(Ext-PE)
  - M3·M4·다른 모델 결과
  - 추출기 결과(무엇을 찾았는지, 어디서 찾았는지)
- 과제는 `annotation/tasks.build_task` 로만 만든다. 이 함수는 추출 결과를 인자로 받지 않는다.
- 금지 키는 재귀 검사로 막는다(`check_blind`).
- 판정할 개념은 추출기와 무관하게 **항상 전체 목록**이다. 추출기가 놓친 언급도 평가할 수 있다.
- 원 문서 ID 는 가명 doc_ref 로 바꾼다. 대응표(키 파일)는 봉인 폴더에만 둔다.
- 'AI 결과 확인' 버튼은 만들지 않는다. AI 결과를 보고 '맞음'을 누른 것은 독립 정답이 아니다.

## 2. 라벨 (개념 × 문서마다 1개)
| 라벨 | 뜻 | 예(합성) |
|---|---|---|
| PRESENT | 환자에게 현재(이번 방문 관련) 있음 | "Coughing up blood since this morning." |
| ABSENT | 문서에 '없음'이 명시됨 | "Denies hemoptysis." |
| UNCERTAIN | 가능성·의심·감별 대상 | "Possible hemoptysis." / "r/o PE" |
| NOT_MENTIONED | 언급 없음 — ABSENT 와 다르다. 교육·조건부 문구만 있는 경우도 여기 | (언급 없음) / "Return if you cough up blood." |
| HISTORICAL | 과거에 있었음(현재 아님) | "History of hemoptysis in 2010." |
| NOT_PATIENT | 가족·타인 | "Her mother had hemoptysis." |
| TIME_UNCERTAIN | 언급은 있으나 판단 시점 이전 기록인지 알 수 없어 시점 기준 판정 불가 | 연도만 있는 노트 |
| NOT_EVALUABLE | 문서가 잘림·판독 불가·값 없음 | "Pretest probability unclear." |

## 3. 표현 존재 vs 임상 의미
- `expression_present`: 그 표현이 글자로 쓰여 있는가(예/아니오).
- `label`: 임상 의미.
- 두 판단을 섞지 않는다. 예: "chest discomfort" → 표현 있음. 흉통 PRESENT 인지는 지침 4 에 따라 판단하고, 근거를 note 에 남긴다.

## 4. 판정 규칙
1. 일반 흉통을 흉막성으로 올리지 않는다.
   - 흉막성 PRESENT 는 'pleuritic' 또는 호흡·흡기와 통증의 관계가 명시된 경우뿐이다.
   - 후자는 note 에 'breathing-related' 를 적는다. 전문가 판단 항목이다.
2. 객혈은 기도에서 나온 피일 때만 해당한다. 토혈·비출혈·'피를 뱉음'(출처 불명)은 객혈이 아니다.
3. 하지 부종의 좌우는 문서에 쓰인 대로만 적는다. 없으면 UNSPECIFIED. 양쪽 언급은 BILATERAL.
4. 악성종양
   - 활성(치료 중·전이·재발·활성 명시) → PRESENT.
   - 관해·치료 완료·과거력 → HISTORICAL.
   - 상태 불명 → PRESENT + note 'activity unknown'.
5. Wells/Geneva 는 적힌 값만 적는다. 계산하지 않는다. 미기록은 NOT_MENTIONED.
6. 시간 라벨(time_label)은 문서 시각과 판단 시점만 보고 정한다.
   - 판독문: 서명 시각. 퇴원 요약: 같은 방문이면 사후 문서.
   - 사후 문서의 과거 서술은 RETROSPECTIVE_ONLY.
7. 같은 문서 안에서 모순되면 가장 강한 현재 진술을 따르고 note 에 모순을 적는다.
   - 문서끼리의 모순은 조정 단계에서도 각각 따로 둔다.

## 5. 표본 추출 프로토콜 (`sampling.py`)
- 환자 단위 분할(salt `DO02A-EXTRACTION-SPLIT-v1`)
  - DEV_RULES: 규칙 수정에만 쓴다.
  - EVAL_EXTRACTION: 규칙 동결 후 1회 평가한다.
- 01A/01B DEV 사례는 규칙 작성에 노출됐다. 독립 평가 데이터가 아니므로 `exclude_patients` 로 기본 제외한다.
- 제외: Ext-PE TEST, MC-MED VAL/TEST, 봉인 결과.
- REPRESENTATIVE(대표): 적격 문서 무작위, 환자당 1문서. 키워드와 무관하다.
- ENRICHMENT(보강): 키워드 적중 문서. 희귀 소견 문맥 평가용이며, **전체 성능으로 보고 금지**.
- 표본 크기: 개념별 유병률을 몰라 지금은 정하지 않는다.
  - Stage 1 집계 후, 목표 신뢰구간 폭으로 사전 등록한다(확인 필요).

## 6. 도구 사용과 저장 구조
- 과제 생성(로컬)
  - `tasks.build_task(doc, text, T, salt=..., validator_access=...)` → task JSON + 키 레코드.
  - 실데이터는 validator_access(검증자 ID·DUA 확인·사용자 확인 시각)가 없으면 거부한다.
- 라벨링: `python annotation/annotate_cli.py --task T.json --annotator A01 --out-dir ~/medmap_exp_do02a_sealed/annotations`
  - 대화형이고 외부 의존이 없다.
  - 실데이터 라벨은 봉인 폴더 밖에 저장하지 않는다.
- 저장: `<annotator>.jsonl` 추가 전용(revision 증가).
  - 필드: task_id, annotator_id, guideline_version, concept_key, label, expression_present, time_label, laterality, onset, span_quote(로컬 전용), note, revision, annotated_at.
- 단계 B(매핑 적절성): A 단계가 끝난 뒤, 검증자 자신이 표시한 표현에만 후보 표준 개념을 보여 준다(`build_mapping_review_task`).

## 7. 불일치 조정
- `annotation/adjudicate.compare(records, A, B)` → 일치·불일치 목록과 label 의 Cohen's kappa.
- `make_gold(..., adjudications, adjudicator)`
  - 조정자는 원 검증자가 아니어야 한다.
  - 불일치마다 근거(rationale)가 있어야 한다.
  - 결과는 gold_type=HUMAN_ADJUDICATED 로 저장된다.

## 8. 평가 (`evaluation.py`)
- 정답이 없거나 사람 정답이 아니면 정확도를 내지 않는다(EvaluationRefused). 합성 정답은 SYNTHETIC_ONLY 로 표시한다.
- 지표
  - 개념별 언급 탐지 P/R/F1
  - 부정·과거·불확실·비환자 P/R/F1
  - NOT_MENTIONED↔ABSENT 혼동
  - 좌우·시간 라벨 일치율
  - 매핑 적절성 비율
  - 검증자 간 kappa
- 대표·보강 층은 따로 보고한다. 공개용은 `public_view`(1~9 → '<10')로만 낸다.

## 9. BLOCKED 항목 (전문가·권한 필요)
- 실제 라벨링, 검증자 간 일치도, 실제 추출 정확도, 매핑 적절성 판정
- 흉막성 특징 판정(호흡 관련 흉통의 흉막성 여부)
- 검증자 자격·DUA 확인 절차(사용자 결정)
