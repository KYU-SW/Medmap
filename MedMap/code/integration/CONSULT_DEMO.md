# 실시간 진료 지원 의사 화면(#/consult) — 구조·데이터 흐름·실행 (2026-12-03, 미커밋)

연구용 시연. 합성 환자·합성 대화. 임상 승인 제품 아님.

## 1. 화면 흐름(진료 순서)
`#/consult`: ① 환자 선택 → ② 기본 정보·과거력·사전 입력 → ③ 진료 화면(왼쪽 대화 · 가운데 환자 상태/의사 판단/MedMap 검토 · 오른쪽 질문/검사·공유·결과) → ④ 요약.
`#/share`: 의사가 공유한 검사 설명(환자에게 보여 주는 같은 PC 의 다른 창, BroadcastChannel — 서버·외부 전송 없음). 공유 전에는 아무 진단 정보도 보이지 않음.

## 2. 데이터 흐름
```
대화 입력원(지금: simSource 시연 대본 / 연결 대기: 친구 음성·화자 분리 모듈)
  → 발화 조각(contract.js, consult-segment-v0.1) → 확정 조각만 extract.js(규칙 추출, 시연 어휘 lexicon.js)
  → session.js 상태(사전 입력 + 대화 소견 + 의사 판단 + 검사 결과)
  → engine.js buildRequest → POST /v1/integration/cdss/review (서버 연구 엔진 BASE-11, MEDMAP_RESEARCH_CDSS=1)
  → toView(엔진 출력 그대로 요약) → 소견 설명 지도·판단 검토·독립 검토·질문/검사 제안
```
- 엔진 재평가 = 엔진 입력이 바뀐 확정 조각·검사 결과마다, 차례대로(겹치면 마지막 상태로 한 번 더). 엔진 실패 시 결과를 꾸미지 않고 '연결 실패' 표시.
- 기존 질환(기록) → 엔진 과거 진단 literal(MM:HX_COPD_DIAGNOSED). 의사 판단은 working_diagnoses(검토 대상, 근거 아님).

## 3. 화자 분리 연결 규격 초안(친구 모듈과 합의 필요)
| 항목 | 형식 |
|---|---|
| session_id, segment_id | 문자열 |
| speaker_id | patient / doctor / unknown |
| text | 문자열 |
| start_time, end_time | 초(숫자) |
| is_final | 부분 인식 false / 확정 true |
| asr_confidence, diarization_confidence | 0~1 또는 null |
- 화자 신뢰 < 0.6(초안 값) 또는 unknown → 판단 미사용, 화면에 '화자 미확정'. 다른 형식이면 `adaptExternal(raw, mapping)`.
- 실제 모듈 연결: `createSimulatedSource` 와 같은 `subscribe/onEvent/play/pause/step/reset` 객체를 useConsult 에 넣으면 됨(예정: WebSocket 수신기).

## 4. 구현 상태(2026-12-03 실행 근거)
| 구분 | 항목 |
|---|---|
| 실제 구현 완료 | 화면 흐름 ①~④·환자 창, 연결 규격 검사·어댑터, 확정 조각만 추출, 화자 미확정 제외, 의사 확실성 4단계 구분(추정/의심/검사로 확인/확정), 엔진 요청·응답 요약, 이전 판단 대비 변화, 환자 공유·결정 전달, 결과 입력·재평가, 요약 |
| 실제 엔진 결과 | MedMap 독립 검토·판단 검토·질문 판단 변화 = 서버 연구 엔진(BASE-11) 실제 출력. 임상 검증 없음 |
| 시뮬레이션 | 대화 입력(시연 대본, 부분→확정 재생), 의료정보 추출(시연 대본 어휘의 규칙 — 일반 대화 추출기 아님), 시연 자동 진행의 환자 결정·검사 결과(‘시연 자동’ 표시) |
| 연결 대기 | 친구 화자 분리·실시간 음성 모듈, 친구 환자 앱 MM2 → 이 화면(MM2 열기는 #/doctor 에 구현됨, #/consult 에는 합성 사전 입력) |
| 미구현 | 일반 한국어 진료 대화 의료정보 추출, 치료 계획 추출, 진료 기록 저장 |
| 시연용 설명문 | 검사 카드·환자 설명 문구(의료진 검수 전, 지침 근거 문장은 ESC 2019·GOLD·Prim Care 2018 원문 인용) |

## 5. 실행
```bash
cd ~/medmap-worktrees/cdss-integration
(cd medmap-web && npx vite build)
PYTHONPATH=integration MEDMAP_RESEARCH_CDSS=1 MEDMAP_SERVE_WEB_DIST=medmap-web/dist \
  ~/ai_env/bin/python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8767 --no-proxy-headers
# 브라우저: http://127.0.0.1:8767/#/consult  (환자 창: http://127.0.0.1:8767/#/share)
```
시험:
```bash
(cd medmap-web && npx vitest run)                                     # 326 통과(새 consult 11 포함)
PYTHONPATH=integration ~/ai_env/bin/python -m unittest discover -s integration/tests -t integration/tests   # 81 통과
node integration/tools/consult_demo.e2e.mjs http://127.0.0.1:8767 integration/demo_screens_consult       # 22/22
```

## 6. 76회차 변경(2026-12-03 밤): 가독성 재배치 · 대화 창 · 환자 기록 저장 · 재방문
전제 변경: 병원 단독망은 구현 범위에서 뺌(의사·환자 연결 가정). 질문 대비는 `HOSPITAL_NETWORK_QA.md`.

### 화면
| 영역 | 내용 | 파일 |
|---|---|---|
| 상단 환자 띠 | 이름·나이·ID, 기존 질환·과거력·복용 약·알레르기, 초진/재진 회차, 방문 상태(진료 중·검사 결과 대기·결과 확인·진료 종료) | `Clinical.jsx` PatientBand |
| 왼쪽 대화 창 | 말풍선(환자 왼쪽·의사 오른쪽·화자 미확정 가운데 점선), 발화자·시각, 인식 중 문장 1개만 점선으로 갱신, 추출 정보 칩, '기록에 연결', 독립 스크롤·새 발화 버튼, 접기(세로 띠)·폭 조절(끌기·방향키 300~560px) | `Messenger.jsx` |
| 가운데 환자 상태 | 주호소, 활력징후(참고 범위 밖 ▲▼ 표시만), 지난 방문과 비교(재진), 증상 경과, 검사(오늘: 미시행·설명함·결과 대기·결과 / 이전 검사 분리), 기록 연결 발화, 진행 기록 | `ConsultApp.jsx`, `Clinical.jsx` |
| 오른쪽 MedMap 진단 지원 | 위험 신호(엔진 급성 대상 + 활력징후), 의사 판단 검토, 새 병 후보(근거·겹침·미확인), 증상×병 설명 격자, 물어볼 것·검사 | 기존 `Review.jsx`·`Actions.jsx` 재사용 |
| 진료 마무리 | 치료·약·다음 진료 입력 → 어려운 말 알림 → 환자 MedMap 화면 미리보기 → 확인 체크 → 승인·저장 → 수정 시 새 판 | `Summary.jsx` |
| 환자 MedMap 화면 | 검사 설명(진료 중, 같은 PC 창 연결) + 방문별 진료 기록(서버, 최신이 위). 의사 미리보기와 같은 부품 | `PatientMedMap.jsx`, `PatientRecord.jsx`, `ShareView.jsx` |
반응형: 1100px 미만 = 대화 창 기본 접힘 + 한 열, 700px 미만 = 한 줄 흐름.

### 기준 데이터 1개
`record.js buildPatientRecord(state, input, visit)` → 미리보기·저장·환자 화면이 같은 객체. 넣는 것 = 환자용 문장(catalog 환자 설명·쉬운 결과 문장·MedlinePlus 주의 사항)과 의사가 직접 쓴 안내만. 넣지 않는 것 = MedMap 엔진 판정·확률·의사용 점수(Wells/Geneva)·대화 원문. 질환은 의사 발화 단계 그대로(확정 = '확인됨', 그 외 = 의심·확인 중).
`buildDoctorNote` = 의사 내부 기록(소견·판단·검사·활력징후·연결 발화·엔진 후보). 재방문 비교의 원자료.

### 저장 API (실제 구현, 저장소는 시연용 파일)
| 경로 | 설명 |
|---|---|
| `POST /v1/integration/visits/{pid}/{visit_id}/records` | `{record_kind: PATIENT|DOCTOR, visit:{visit_no,date,kind}, content, approved_by}`. PATIENT 는 승인자 없으면 422. 내용 SHA-256 이 마지막 판과 같으면 DUPLICATE(저장 안 함), 다르면 판 추가 |
| `GET /v1/integration/visits/{pid}` | 의사용: 방문별 최신 판(환자 공개 + 의사 내부) |
| `GET /v1/integration/visits/{pid}/{visit_id}/history?record_kind=` | 판 이력 |
| `GET /v1/integration/patient-app/{pid}/records` | 환자용: 승인된 공개 기록만 |
- 합성 환자(SYN-0000)만 받음. 저장 위치 `MEDMAP_VISIT_STORE`(기본 `integration/.demo_visit_store/`, git 제외). 임시 파일 → 검증 → 교체.
- 친구 환자 앱 DB 연결 아님. 연결 시 환자 앱이 위 환자용 경로(또는 같은 스키마 `medmap-patient-visit-record/v1`)를 읽으면 됨.

### 재방문
첫 진료 저장본이 있어야 '재방문 진료 시작' 활성. 지난 방문 의사 기록에서 확정 병 → 기존 질환, 결과 있는 검사 → 엔진 입력(원래 날짜, prior 표시, 오늘 검사로 세지 않음). 사전 입력은 그 뒤 환자 앱 기록만. 시나리오 `SCENARIO_REVISIT`(합성, 12-13).

### 구분
| 구분 | 항목 |
|---|---|
| 실제 작동 | 화면 전부, 저장 API·중복 방지·판 이력·공개/내부 분리, 재방문 불러오기·비교, 엔진 실제 호출(연구용) |
| 시뮬레이션 | 대화(대본), 추출(대본 어휘 규칙), 자동 진행의 환자 결정·검사 결과, 활력징후·이전 검사 값(합성) |
| 연결 대기 | 친구 화자 분리·실시간 음성, 친구 환자 앱의 기록 수신, 인증 |
| 미구현 | 일반 대화 추출, 치료·처방 자동 추출(지금은 의사 입력), 병원 망 배치 |

### 실행·시험
```bash
PYTHONPATH=integration MEDMAP_RESEARCH_CDSS=1 MEDMAP_SERVE_WEB_DIST=medmap-web/dist MEDMAP_VISIT_STORE=<폴더> \
  ~/ai_env/bin/python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8768 --no-proxy-headers
node integration/tools/consult_flow.e2e.mjs http://127.0.0.1:8768 integration/demo_screens_consult_v2   # 빈 저장소에서 49/49
```
web 328 · integration 85(+4 방문 저장) · 브라우저 6개 시나리오 49/49(2026-12-03 22:5x). 이전 배치용 `consult_demo.e2e.mjs`는 선택자가 달라 기록으로만 남김.

## 7. 76회차 2차(2026-12-03 밤): 방문 4종 · 질문 카드 · 판단 버튼 · 환자 앱으로 보내기
| 항목 | 내용 | 파일 |
|---|---|---|
| 방문 4종 | 초진(당일 검사·결과) / 초진(검사 의뢰 후 귀가) / 검사 결과 확인 방문(다음 날, 지난 방문에 결과 대기 검사가 있을 때만) / 경과 재진(1주 뒤, 확정 병이 있을 때만). 지난 방문들의 확정 병 → 기존 질환, 결과 → 엔진 입력(원래 날짜), 바로 앞 방문 결과 대기 검사 → 오늘 '결과 대기(지난 방문 의뢰)', 결과 확인 방문은 확정 전 판단도 이어 받음 | `scenario.js` VISIT_SCENARIOS, `ConsultApp.jsx` followupPatient·visitOptions, `session.js` |
| 지금 물어볼 질문 | 오른쪽 맨 위, 가장 적합한 질문 1개를 크게(24px) + 근거(지금 단계, 예/아니요면 바뀌는 단계, 의심 근거 소견 = 엔진 출력). 나머지 질문은 아래 목록. '이 질문 하기' → 대본에 그 문답이 있으면 바로 재생(시연), 없으면 예/아니요/모름 버튼으로 의사가 답 기록 → 엔진 재검토 → 다음 질문. 질문이 없으면 다음 단계 검사 안내 | `DecisionPanel.jsx` BestQuestion, `simSource.js` playAsk |
| 진단 판단표 | 질환마다 의사 판단(버튼: 의심·검사로 확인·확정·배제, 마지막 선택 기준) + MedMap 단계 + 근거 / 맞지 않는 소견 / 확인 안 된 것. 검사 결과 없이 확정하면 '검사 결과 없이 확정' 표시. 배제한 병은 엔진 검토 대상에서 뺌 | `DecisionPanel.jsx` DxBoard |
| 말로 확정·배제 | 환자에게 설명하며 '~입니다/~이에요'(망설임 표현 없을 때) = 확정, '아닙니다/아니고/배제' = 배제, 절 단위로 질환별 판단 | `lexicon.js`, `extract.js` |
| 환자 앱으로 보내기 | 검사 설명 미리보기 창 아래 '환자 앱으로 보내기', 진료 마무리 '승인하고 환자 앱으로 보내기'(서버 저장 + 환자 앱 갱신) | `ConsultApp.jsx`, `Summary.jsx` |
| 가독성 | 검사 카드는 '가를 수 있는 병·결과에 따라'만 펼치고 나머지는 접기, 상세 검토(판단 변화·가설 비교)는 접기 | `Actions.jsx`, `consult.css` |
시험: web 331 · integration 85 · 브라우저 `consult_visits.e2e.mjs` 39/39(방문 A→B→C→D, 빈 저장소).

## 8. V7(2026-12-04): 판단 분리·환자 앱 중계·검사 상태·방문 예외
- 의사 판단 / MedMap 독립 검토 / 진단 기준(객관) 3칸. 배제해도 엔진 검토 대상으로 계속 보냄(엔진은 근거로 안 씀). 배제 뒤 새 근거·단계 상승이면 'MedMap 재검토 필요'(의사 판단은 그대로, '확인함' 뒤 같은 근거로 재알림 없음) — `DecisionPanel.jsx` reconsiderOf
- 말에서 뽑은 판단 = '확인 대기' + 원문. 의사가 '맞음' 또는 버튼으로 확인한 것만 환자 기록. 과거 진단·일반 설명은 판단 아님, 감별 필요·높은 가능성 구분 — `lexicon.js`, `extract.js`, `record.js` latestVerified
- 서버 중계 `api_relay.py`: 의사 → 환자(검사 설명·기록 저장 알림), 환자 → 의사(결정·증상 체크). 수신 확인(delivered_at), 실패 시 다시 보내기, 다른 환자·다른 방문 응답 409 — 전송 상태가 실제 값
- 검사 상태: 미시행·설명함·추가 설명 요청·동의(미시행)·거절·시행 후 결과 대기·결과(정상/이상/불명확). 동의 ≠ 시행('검사 시행(의뢰) 기록' 버튼 또는 대본 ORDER)
- 방문: 날짜 지정 가능, 결과 확인 방문 = 지난 방문 결과 대기·동의 미시행 검사가 있을 때, 재진 = 지난 기록만 있으면(확정 불필요). 비교는 증상마다 마지막으로 기록된 방문 기준, '평소와 달리 새로 시작'·'새로 생김' 구분
- 엔진 계약 `ENGINE_CONTRACT_V7.md`, 시연 흐름 `DEMO_SCRIPT_V7.md`, 판넬 캡처 `panel_captures_v7/`(2배 해상도 12장)
- 시험: web 336 · integration 88(중계 3 추가) · 브라우저 consult_visits 39/39 + consult_v7 32/32
