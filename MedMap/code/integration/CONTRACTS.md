# MedMap 통합 경로 계약 조사 (TRACK B-1, 2026-11-23)

- 기준 코드: 제품 `~/medmap` master `977877f`(이 worktree), 팀원 환자 앱 `KYU-SW/Medmap` `Medmap_minwoo/apps/web`(origin/main `89ca16a`, 읽기만), 개인 사본 `~/medmap-team/MedMap` `integration/structured-handoff-v2` `c69e126`(MM2/MM2F, 읽기만), 팀 저장소 로컬 브랜치 `local/issue1-mm1-qr-import` `e99eb82`(미push, 읽기만).
- 표기: **연결됨**(코드와 시험으로 확인) / **미연결** / **이번에 연결**(이 worktree 의 새 파일, 시험 통과).

## 1. 시스템은 둘로 나뉘어 있다

| | A. 제품(우리 저장소 `medmap/`, `medmap-web/`) | B. 팀원 환자 앱(`Medmap_minwoo/apps/web`, 개인 사본) |
|---|---|---|
| 실행 위치 | FastAPI 서버 + 웹 | 휴대폰 웹앱/Capacitor, 서버 없음 |
| 증상 표현 | DDXPlus evidence ID(`E_n`) + 답 6상태 | 한국어 증상 이름 + `present/absent/uncertain` |
| 과거력 | DDXPlus 과거력 질문(E_123 COPD 등) | 문자열 목록 `medical_history`(있음만 전송) |
| 약·알레르기 | 없음 | 문자열 목록(현재 복용 여부 unknown) |
| 시각 | 없음(세션 순서만) | 기록 저장 시각 `recordedAt`, 환자가 말한 시작 `onset`, 계산 날짜 `onset_date` |
| 인계 | 8자리·15분·1회용 서버 코드(`/v1/handoff/*`) | MM1(요약 글 QR), MM2(구조화 QR), MM2F(암호 파일), 12자리 번호 |
| 진단 엔진 | STEP16B 49질환 모델 + IG 다음 질문 | 없음 |

**두 시스템 사이의 자동 연결은 원래 없었다.** 팀 저장소 로컬 브랜치 `e99eb82`가 제품 의사 웹에서 MM1 을 열지만, MM1 은 읽기용 요약 글이라 엔진 입력이 되지 않는다.

## 2. 인계 형식 4종 — 같은 것으로 보지 않는다

| 형식 | 내용 | 버전 표기 | 암호 | 만료·중복 | 미확인 vs 음성 | 개인정보 |
|---|---|---|---|---|---|---|
| 8자리 코드 | `medmap-session-v1` + cache(`{evidence_id,status}`) | `schema_version` | 없음(서버 메모리, TLS 는 배포 몫) | 15분·1회용·실패 잠금(전체 20/5분, 기기 5/5분) | UNASKED=키 없음, NEGATIVE·UNKNOWN 구분 저장 | 이름·연락처 필드 없음(`extra=forbid`), 로그는 이벤트·대기 수만 |
| MM1 | `visitSummaryText()` 한국어 요약 글 | 접두어 `MM1.` | PBKDF2-SHA256 60만 회 → AES-256-GCM, AAD 없음 | 규칙 없음 | '없음'만 기록된 증상은 빠짐 | 글 안에 나이·성별 |
| MM2 | ClinicalHandoffV2(기록 전체) compact wire(`f:"mmh", v:2`) | 접두어 `MM2.` + `v` | 위와 같은 키, 접두어를 AAD 로 묶음 | 규칙 없음. 의사 화면이 같은 `handoffId`/`contentDigest` 1회 표시 | `notMentioned:"unknown"`, absent·uncertain 명시 | 원문 선택 포함, 묶음 이름 제외, `clinicallyVerified:false` 고정 |
| MM2F | MM2 와 같은 내용, 파일 | 접두어 `MM2F.` | 같음(접두어 AAD 가 달라 MM2↔MM2F 바꿔치기 불가) | 같음, 5MB 상한 | 같음 | 같음 |

## 3. 단계별 입력·출력과 연결 상태

| # | 단계 | 입력 → 출력 | 상태 |
|---|---|---|---|
| 1 | 제품 환자 화면 자유 입력 | 한국어 문장 → `/v1/intake/extract` 후보(`E_n`, POSITIVE/NEGATIVE) | 연결됨(기존 시험) |
| 2 | 제품 세션 시작 | age·sex·initial_evidence·exact-k 답 → `/v1/session/start` turn | 연결됨 |
| 3 | 제품 방문 요약 | 세션 → `/v1/session/summary`(clinical-summary-v1) | 연결됨 |
| 4 | 제품 8자리 인계 | 세션 → `/v1/handoff/codes` → `/v1/handoff/claim` | 연결됨(플래그 `MEDMAP_HANDOFF_CODES=1`) |
| 5 | 제품 의사 화면 | 세션 + WD → `/v1/doctor/view`(blind, 후보 8, 질문 ≤3) | 연결됨 |
| 6 | 팀 앱 기록 → MM2/MM2F 봉인 | 저장 기록 → `MM2.`/`MM2F.` | 연결됨(팀 vitest, 실기기 카메라 미시험) |
| 7 | MM2 → PC 에서 열기·검사 | 암호문 + 12자리 → ClinicalHandoffV2 | **이번에 연결**(Python 교차 구현, 팀 TS 벡터 4개 일치) |
| 8 | MM2 → 제품 세션 | ClinicalHandoffV2 → `medmap-session-v1` + 변환 보고 | **이번에 연결**(`mm2_to_session.py`) |
| 9 | 세션 → 엔진 → 의사 화면 | `/v1/integration/doctor/view-from-mm2` 또는 8자리 코드 경유 | **이번에 연결**(제품 경로 그대로 호출) |
| 10 | MM1 → 엔진 | 요약 글 | **미연결(설계상 불가)** — 글을 다시 해석해야 함. MM2 를 써야 함 |
| 11 | 제품 웹 화면에서 MM2 열기 | — | **미연결**: 제품 의사 웹 UI 에 MM2 입력 화면 없음(API 만 있음) |
| 12 | 의사 가설 ↔ 엔진 후보 비교 | — | 미구현(제품은 에코만, 설계 원칙) |
| 13 | 연구 근거(지지·약화) 표시 | — | 인터페이스만(`research_panel.py`, 실험 표시 강제) |
| 14 | 검사 결과 입력 | — | 인터페이스만(`lab_results.py`) |

## 4. 변환 규칙(MM2 → 제품 세션)과 그 근거

| MM2 | 제품 | 규칙 |
|---|---|---|
| 기록에 없는 증상 | UNASKED(세션에 없음) | 팀 `notMentioned:"unknown"` 과 제품 "UNASKED ≠ NEGATIVE" 가 같은 뜻 |
| present | POSITIVE | |
| uncertain | UNKNOWN | 특징을 켜지 않고 다시 묻지 않음 |
| absent | NEGATIVE **조건부** | 제품 `negative_policy.json` 허용 + 다대일 아님. 아니면 abstained 보고. 예: "흉통 없음" → E_53(어딘가 통증) 음성 아님 |
| 여러 기록에서 상태가 바뀜 | 최신 `recordedAt` | conflicts 에 이력. 같은 기록 안 상충은 보류 |
| 증상 이름 → `E_n` | 매핑표 `mappings/mm2_symptom_ddxplus.json` | 팀 vocabulary 코드 27, 제품 alias 23, 미매핑 50, 충돌 1(야간 호흡곤란 E_67↔E_66) — 101개 이름 중 50개 매핑 |
| 과거력 | POSITIVE 만 | 수작업 표 10개 이름. 신부전·만성 신장 질환·암·고혈압은 의미 불일치/질문 없음 → 표시 전용 |
| profile.smoking/pregnancy/drinking | E_79·E_191 / E_167 / E_78 | 구조화 답이라 음성 사용. drinking=yes 는 '과음'과 달라 미매핑 |
| profile.age·sex 없음 | 세션 생성 거부(`PROFILE_AGE_MISSING`) | 기본값 금지 |
| 복용약·알레르기·주변 사람·정리 못 한 표현 | 표시 전용 | DDXPlus 입력 아님 |
| 주호소(initial_evidence) | 호출자가 고른 값만 | 후보 목록만 제공, 자동 선택 안 함 |
| transcript·source_text | 버림 | 응답·로그에 없음(시험 S10·S12) |

## 5. 확인된 계약 차이(수정은 승인 대상)

1. **가져온 관측 수 ≠ 학습 조건(k)**: 제품 API 는 `n_additional − k` 를 '이미 쓴 질문 수'로 센다. MM2 에서 관측 6개를 가져오면 질문을 하나도 하지 않았는데 `questions_used=3`, `BUDGET_REACHED` 가 된다(시험 S11 에 현재 동작 고정). 또 k3 모델은 추가 관측 3개 조건에서 학습되어 그 이상은 학습 조건 밖이다(`model_context_match=false` 로 표시됨). → `PROPOSED_PATCHES/01`.
2. **증상 어휘 불일치**: 팀 앱 101개 이름 중 50개만 DDXPlus 로 간다. 나머지는 의사 화면에 표시만 된다(엔진은 모름).
3. **시각 의미**: MM2 `recordedAt` 은 저장 시각. 증상 시작 시각과 다르다. 제품 세션에는 시각이 없다.
4. **MM2 에는 만료 규칙이 없다**: 8자리 코드(15분)와 다르다. 수신 쪽은 경과 시간만 보고(`receiver.freshness`).
