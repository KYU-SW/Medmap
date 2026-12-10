# 기존 파일 변경 내역 (TRACK B 후속, 2026-11-23, 미커밋)

범위: worktree `~/medmap-worktrees/cdss-integration`(브랜치 `feat/cdss-integration-20261123`) 안에서만. 원본 `~/medmap`·팀원 저장소는 수정하지 않았다. `git diff --stat` 기준 기존 파일 2개, +30/−6.

## 1. `medmap-web/src/doctor/DoctorApp.jsx` (+21/−3)
| 변경 | 이유 |
|---|---|
| `Mm2HandoffImport`·`Mm2ConversionSection`·`questionAccounting` import, `useRef`/`useState` import | MM2 입력 UI 연결 |
| props `integrationApi`, `mm2Opener` 추가(선택, 시험 주입용) | 기존 `api`·`handoffApi` 와 같은 주입 방식 |
| `mm2` 상태(변환 보고, 메모리만)·`mm2Seen`(이 화면에서 연 인계 id/digest) 추가 | '사용한 정보 vs 사용 못한 정보' 표시, 같은 인계 중복 열기 알림 |
| `openMm2Session`: 변환된 세션을 **기존 `doctor.importSession`** 으로 연다 | 가설 입력 전 잠금·후보·질문 경로를 새로 만들지 않고 재사용 |
| 불러오기 화면에 `<Mm2HandoffImport>` 추가(8자리·JSON 불러오기 사이) | 접근 경로 `#/doctor` |
| 상담 화면 왼쪽에 `<Mm2ConversionSection>`(MM2 로 연 경우만) | 환자 임상정보·매핑 상태 표시 |
| `NextInformationSection` 에 `accounting` 전달(MM2 로 연 경우만) | 실제 질문 수와 인계된 관측 수 구분 |
| '다른 상담 불러오기'가 `mm2` 도 지움(`restart`) | 이전 환자 변환 보고가 남지 않게 |

기존 동작 영향: MM2 를 쓰지 않으면 `mm2 === null` → 이전과 같은 화면·같은 문구(기존 DoctorApp 시험 전부 통과).

## 2. `medmap-web/src/doctor/sections/NextInformationSection.jsx` (+9/−3)
| 변경 | 이유 |
|---|---|
| 선택 prop `accounting`(기본 `null`) | 없으면 기존 카운터(`질문 n / 3`)·기존 문구 그대로 |
| `accounting` 이 있으면 카운터를 `실제 질문 a / 3 · 인계된 관측 n개` 로 | 질문 한도 규칙(제품 `questions_used`)은 바꾸지 않고 표시만 나눔 |
| `displayStatus === IMPORTED_OBSERVATIONS_FILL_BUDGET` 이면 "실제로 물어본 질문은 없습니다" 문구 | BUDGET_REACHED 가 '질문을 다 썼다'로 읽히는 문제(PROPOSED_PATCHES/01 의 선택지 2) |

## 3. 새 파일(기존 파일 아님, 참고)
- `medmap-web/src/doctor/mm2/mm2Crypto.js`(브라우저 복호화), `mm2/mm2Status.js`(6종 상태 문구·분리·질문 수 계산), `mm2/mm2Crypto.test.js`
- `medmap-web/src/doctor/sections/Mm2HandoffImport.jsx`, `Mm2ConversionSection.jsx`, `medmap-web/src/doctor/Mm2Doctor.test.jsx`
- `medmap-web/src/api/integrationClient.js`
- `integration/` 아래(이번 회차에 이 세션이 만든 파일 수정): `mm2_to_session.py`(symptom_report·history_report), `api_integration.py`(wire 입력·received_kind·receipt·question_accounting), `tests/test_followup_api.py`, `tools/mm2_browser_demo.e2e.mjs`, `demo_screens/`, `B6_RESEARCH_PANEL_REVIEW.md`

## 되돌리기
`git -C ~/medmap-worktrees/cdss-integration checkout -- medmap-web/src/doctor/DoctorApp.jsx medmap-web/src/doctor/sections/NextInformationSection.jsx` 후 새 파일 삭제. 원본 저장소에는 영향 없음.

## 2026-12-03 — 실시간 진료 지원 시연(#/consult)
- `medmap-web/src/main.jsx` (+7줄): import 2개, 라우트 `#/consult`(ConsultApp)·`#/share`(ShareApp) 추가. 기존 `#/doctor`·`#/handoff`·환자 앱 분기 그대로. 되돌리기: 추가한 7줄 삭제.
- 그 밖 새 파일만: `medmap-web/src/consult/*`, `integration/CONSULT_DEMO.md`, `integration/tools/consult_demo.e2e.mjs`, `integration/demo_screens_consult/`.
