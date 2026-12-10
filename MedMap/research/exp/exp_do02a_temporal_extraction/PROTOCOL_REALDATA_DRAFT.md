# EXP-DO-02A 실데이터 분석 프로토콜 초안 (PHASE A8) — 상태: BLOCKED(승인 대기)

- 이 문서는 RG 사전 등록용 초안이다.
- RG manifest 는 `rg.py new-exp --id EXP-DO-02A` 로 **생성만** 했다(review_status: DRAFT, 필드 비어 있음).
  - 아래 §7 값을 코디네이터가 manifest 에 옮기고 `/rg-gate` 를 실행한다. gate 는 이 담당이 실행하지 않는다.
- 실행 조건(셋 모두 필요): `run_realdata.py` 가 코드로 검사한다.
  1. 명시 플래그
  2. RG RUN + protocol lock
  3. 실제 사용자 승인 증적
     - `approvals/USER_APPROVAL_EXP-DO-02A.json`: approved_by=user, user_confirmed_at, scope·protocol SHA, 토큰 해시
     - 환경변수 토큰
  - 01A/01B 승인은 자동 적용하지 않는다.
- 이 파일이 바뀌면 승인 SHA 가 달라져 실행기가 거부한다. 승인 후 수정하려면 새로 승인을 받아야 한다.

## 1. 질문 (사양 PART A ①~④)
1. 필요한 임상 정보(개념 A~G)가 보유 데이터의 어떤 문서에 실제로 존재하는가
2. 판단 시점(T0/T1) 이전에 이용 가능했음을 입증할 수 있는가
3. 정확히 추출·표준 개념으로 변환할 수 있는가(사람 정답 대비)
4. 기존 입력(01A asof 개념: 주호소 핵심어·활력징후·검사·과거 진단 코드)보다 판단 시점 기준으로 구별 근거를 실질적으로 더 주는가

- M3 성능용 새 규칙을 추가하지 않는다. M3/M4 실행은 이 프로토콜 범위 밖이다.

## 2. 단계와 범위
| 단계 | 내용 | 입력 | 출력(봉인 `~/medmap_exp_do02a_sealed/`) | 공개 출력 | 상태 |
|---|---|---|---|---|---|
| Stage 1 문서 구조 집계 | 퇴원 요약·판독문의 **섹션 머리말 이름** 존재율, 문서 유형별 건수, storetime 결측·역전률, 이전 방문 문서 존재율. 본문 내용 판정 없음 | MIMIC Note discharge·radiology(머리말 정규식만), ED triage(주호소 길이 분포) — **EVAL 분할 제외, DEV_RULES 분할만** | 문서별 머리말 목록 | 비율·건수만, 1~9 → '<10' | BLOCKED |
| Stage 2 시점 기준 추출 | `extractor.extract_document`(규칙 동결판 SHA 기록) | Stage 1 후 표본 추출(`sampling.py`)로 정한 scope 파일의 문서만 | evidence.jsonl, run_manifest.json, errors.json | 개념별 AVAILABLE_AS_OF 비율 등 집계 | BLOCKED |
| Stage 3 사람 검증 | LABELING_GUIDE 대로 2인 독립 + 조정 | Stage 2 와 같은 문서(추출 결과는 숨김) | annotations/*.jsonl, gold | 없음(평가 후 집계만) | BLOCKED(전문가·DUA) |
| Stage 4 평가 | `evaluation.evaluate`(REPRESENTATIVE 와 ENRICHMENT 분리) | gold + evidence | report.json | public_view | BLOCKED |
| Stage 5 추가 정보 분석 | ADDITIONAL_INFO_PLAN.md | Stage 2 산출 + 01A 입력 정의(코드만) | 사례별 비교 | 집계 | BLOCKED |

## 3. 데이터 보호
- 금지: Ext-PE TEST, MC-MED VAL/TEST, 기존 봉인 결과.
  - 실행기가 scope 에서 분할 불일치·Ext-PE TEST 를 다시 확인해 거부한다.
- 색인 CTPA 판독문은 추출 입력이 아니다. reference_role=INDEX_CTPA 로 표시하면 정책이 차단한다.
- 노트 원문·span 은 봉인 폴더(권한 700)에만 둔다.
  - 세션·웹·외부 LLM API·공개 저장소로 보내지 않는다.
  - 환자 식별자를 출력하지 않는다.
- 검증자에게 문서를 보여 주기 전에 DUA·권한 확인 기록(validator_access)이 필요하다.

## 4. 명령 (승인 후에만)
```
# 사전 30초 실측(자원 확인) — 승인 범위에 포함될 때만
# Stage 2 (예: 판독문)
nohup python run_realdata.py --i-confirm-real-data-access --scope <scope.json> \
  --out-dir ~/medmap_exp_do02a_sealed/stage2_radiology > logs/run_$(date +%Y%m%d_%H%M).log 2>&1 &
# RAM 감시: ~/scripts/ram_guard.sh <PID> 90 60 logs/ram_guard_<ts>.log
```

## 5. 자원 추정
- 실행기는 gzip CSV 를 한 줄씩 읽고 scope 의 note_id 만 처리한다(전체 적재 없음). 메모리는 표본 크기에 비례한다.
- 시간은 discharge.csv.gz 1.14 GB 한 번 순회에 좌우된다. 실측 전이라 **확인 필요**(30초 실측 후 ETA 계산).
- GPU 는 쓰지 않는다. 디스크는 evidence.jsonl 이 문서당 수 KB 수준이다(추정).

## 6. 성공·실패 기준(초안, 결과를 보기 전에 고정)
- Q1·Q2: 개념별로 'AVAILABLE_AS_OF 근거가 있는 사례 비율'을 보고한다(기술 통계, 검정 없음).
  - 0 이면 '원천 부재'로 결론낸다.
- Q3: 사람 정답이 없으면 NOT_EVALUABLE. 있으면 개념별 P/R/F1 과 95% CI(환자 단위 부트스트랩)를 보고한다.
  - 성공 기준 수치는 Stage 1 이후 사전 등록한다(지금 임의 임계값을 두지 않는다).
- Q4: 01A 입력에 없던 AVAILABLE_AS_OF 구별 근거를 1개 이상 가진 사례 비율. 성능 개선 주장은 하지 않는다.

## 7. manifest 필드 제안(코디네이터 입력용)
- research_question: 위 §1
- dataset: MIMIC-IV-Note 2.2(discharge, radiology), MIMIC-IV-ED 2.2(triage, edstays), [선택] MC-MED TRAIN(visits.CC, rads.Impression)
- unit_of_analysis: 문서×개념(추출 정확도), 환자(가용성 비율·부트스트랩 단위)
- split_strategy: 환자 해시 분할 DEV_RULES / EVAL_EXTRACTION(sampling.SPLIT_SALT). 01A/01B DEV 환자는 EVAL 에서 제외
- baseline: 01A asof_adapter 입력 개념(CC 정규식 존재만)
- proposed_method: extractor.py(규칙, 동결 SHA)
- primary_metric: (Q1/Q2) 개념별 AVAILABLE_AS_OF 근거 보유 사례 비율, (Q3) 개념별 언급 탐지 F1(REPRESENTATIVE 층만)
- statistical_test: 없음(기술). CI = 환자 단위 부트스트랩
- exclusion_criteria: Ext-PE TEST, MC-MED VAL/TEST, 봉인 결과, 색인 CTPA 판독문
- potential_confounders: 문서 작성 관행(사후 문서 편향), triage 시각 가정, 검증 편향(CTPA 시행 환자만 PE 라벨)
