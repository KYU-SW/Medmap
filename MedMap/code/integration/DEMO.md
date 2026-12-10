# 시연 절차 — 환자 앱 MM2 → 제품 의사 화면 (2026-11-23 갱신)

확인 수준을 섞지 않는다.
- **브라우저 확인**: 실제 Chromium 에서 화면 조작·스크린샷(`integration/demo_screens/`)
- **API 확인**: 서버에 HTTP 로 요청해 응답 확인
- **실기기 미검증**: 휴대폰 카메라·두 기기 사이 전송은 하지 않음

합성 자료만 사용(`integration/fixtures/mm2_vectors_synthetic.json`, 팀 TS 코드로 생성).

## 준비
```bash
cd ~/medmap-worktrees/cdss-integration
# 모델·카탈로그는 gitignore 대상이라 원본을 읽기 전용 링크로 참조(복사·수정 없음)
ls -l data/ddxplus/en/release_evidences.json exp/step16b_next_information_validation/model_k*.pkl
(cd medmap-web && npm ci && npm run build)
```

## 1. 자동 시험
```bash
~/ai_env/bin/python -m unittest discover -s integration/tests -t integration/tests   # 71 OK
~/ai_env/bin/python -m unittest discover -s tests                                     # 404 OK, 5 skipped (dist 빌드 후)
(cd medmap-web && npm test)                                                           # 310/310 (기존 293 + MM2 17)
```

## 2. 브라우저 시연 — 브라우저 확인
```bash
PYTHONPATH=integration MEDMAP_HANDOFF_CODES=1 MEDMAP_SERVE_WEB_DIST=medmap-web/dist \
  ~/ai_env/bin/python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8766 --no-proxy-headers
node integration/tools/mm2_browser_demo.e2e.mjs http://127.0.0.1:8766 integration/demo_screens   # 17/17 PASS
```
Playwright MCP 는 이 PC 에 MCP 용 브라우저(chromium-1254)가 없어 쓰지 못했다. 그래서 기존 `medmap-web/e2e/*.e2e.mjs` 와 같은 방식으로 Playwright 라이브러리와 설치돼 있던 chromium-1252 를 썼다. 새로 내려받은 것은 없다.

| 화면 | 확인 내용 |
|---|---|
| `01_load_screen.png` | `#/doctor` 불러오기 화면에 MM2 열기·8자리 번호·JSON 불러오기가 함께 있음 |
| `02_mm1_refused.png` | MM1 요약 QR 은 "감별 후보 계산에 쓸 수 없음"으로 거부(복호화 시도 안 함) |
| `03_wrong_number.png` | 틀린 번호 → 고정 문구, 번호 칸 즉시 비움 |
| `04_age_missing_blocked.png` | 나이 없는 인계 → 세션을 만들지 않고 이유 표시 |
| `05_mm2_filled_before_open.png` | 번호 칸은 가림(password) |
| `06_opened_locked_before_hypothesis.png` | 환자 요약 + "구조화 인계 내용"(모델이 사용한 정보 / 사용하지 못한 정보), 가설 입력 전 후보 없음 |
| `07_candidates_after_hypothesis.png` | 건너뛰기 후 후보(49질환 범위 문구 포함), `실제 질문 0 / 3 · 인계된 관측 8개` |
| `08_duplicate_notice.png` | 같은 인계를 다시 열면 알림만, 다시 열지 않음 |
| `09_8digit_regression.png` | 기존 8자리 번호 불러오기 정상 동작 |

보안 확인(브라우저 확인): 12자리 번호가 콘솔·요청 URL·요청 본문·sessionStorage/localStorage 어디에도 없음. 암호문도 서버로 보내지 않음. 콘솔 오류 0. 서버 로그 38줄은 경로·상태 코드뿐이고, 번호·증상 이름·evidence ID·handoffId 는 0건.

## 3. API 시연 — API 확인
```bash
~/ai_env/bin/python integration/tools/demo_mm2_to_doctor.py http://127.0.0.1:8766
```
- 가설 전 `LOCKED`, 가설 후 후보 8개
- 8자리 코드: 발급 201, 첫 claim 200, 재사용 404
- `question_accounting`: 실제 질문 0, 인계된 관측 8, 제품 값 `questions_used=3` 은 그대로

## 4. 실기기 미검증
| 항목 | 남은 절차 |
|---|---|
| 휴대폰 카메라로 MM2 QR 읽기 | 팀 앱(안드로이드 Chrome)에서 QR 생성 → 다른 기기 카메라/스캐너로 읽은 글을 의사 화면에 붙여 넣기. 버전 25 QR·360px 표시의 판독률 기록 |
| 의사 화면 카메라 스캔 | 미구현(지금은 붙여넣기만) |
| 두 기기 간 LAN 8자리 인계 | 이번 미실행(기존 기록만) |
| 새로고침 후 MM2 변환 보고 | 메모리에만 있어 새로고침하면 사라짐. 세션은 기존 규칙대로 남음 |
