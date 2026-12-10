# integration/ — TRACK B 통합 계층 (브랜치 feat/cdss-integration-20261123, 미커밋)

기존 `medmap/`·`medmap-web/`·팀원 앱 파일은 수정하지 않았다. 모든 것이 이 폴더의 새 파일이다.

| 파일 | 내용 |
|---|---|
| `CONTRACTS.md` | 단계별 입력·출력·연결 상태, 인계 형식 4종 비교, 변환 규칙, 계약 차이 |
| `DEMO.md` | 실제 실행으로 확인한 시연 절차와 미검증 항목 |
| `medmap_integration/mm_crypto.py` | MM1/MM2/MM2F Python 판(팀 TS 벡터와 교차 검증) |
| `medmap_integration/mm2_schema.py` | MM2 검사·wire 복원·counts/digest 재계산 |
| `medmap_integration/mm2_to_session.py` | MM2 → `medmap-session-v1` 변환 + 보고 |
| `medmap_integration/api_integration.py`, `app.py` | `/v1/integration/mm2/convert`, `/v1/integration/doctor/view-from-mm2` |
| `medmap_integration/receiver.py` | 수신 쪽 중복·시각 점검 |
| `medmap_integration/research_panel.py` | P3 연구 근거 '실험 기능' 패널 스키마·검증(제품 미연결) |
| `medmap_integration/lab_results.py` | P4 검사 결과 입력 스키마·as-of 투영(제품 미연결) |
| `medmap_integration/mappings/` | 증상·과거력·기본정보 → DDXPlus 매핑표(생성 출처 SHA 기록) |
| `tools/` | 매핑표 생성, 합성 MM2 벡터 생성(팀 TS 코드로), 시연 스크립트 |
| `tests/` | 61개(시나리오 1~12, 교차 구현, P3/P4) |
| `PROPOSED_PATCHES/` | 기존 파일 변경이 필요한 항목(미적용, 승인 대상) |

## 후속(2026-11-23 저녁)
| 파일 | 내용 |
|---|---|
| `CHANGES_EXISTING_FILES.md` | 이 worktree 에서 수정한 기존 파일 2개(medmap-web)의 diff 요약·이유·되돌리기 |
| `B6_RESEARCH_PANEL_REVIEW.md` | 연구 근거 패널 연결 보류 판정과 조건 |
| `tools/mm2_browser_demo.e2e.mjs`, `demo_screens/` | 실제 Chromium 시연 17항목과 스크린샷 9장 |
| `tests/test_followup_api.py` | wire 입력·수신 종류·6종 상태·질문 수 구분 |
| `../medmap-web/src/doctor/mm2/`, `sections/Mm2*.jsx` | 의사 웹 MM2 입력 UI(브라우저 복호화, 번호 비전송) |
