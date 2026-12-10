# rg.py deviation 승인 기본값 문제 (2026-11-24)

## 원인 (코드 확인: ~/.claude/research-guardian/bin/rg.py cmd_deviation)
- `status` 를 항상 `"APPROVED"` 로 기록한다.
- `--approved-by` 를 주지 않으면 `approved_by` 를 `"user"` 로 기록한다.
- 그래서 EXP-DO-01A(metric_unit)·EXP-DO-01B(run_command) 이탈이 실제 사용자 승인 없이 '사용자 승인'처럼 남았다.

## 이미 한 조치
- 두 실험 deviations.yaml 에 `field: approval_record_correction`, `approved_by: NONE_NO_USER_APPROVAL` 정정 항목을 추가했다(기존 항목은 보존, 소급 수정 없음).

## 개선안 (rg.py 는 사용자 전역 도구라 이번에 직접 수정하지 않음 — 사용자 승인 필요)
1. `cmd_deviation` 의 기본 status 를 `RECORDED_PENDING_APPROVAL` 로 바꾸고, `--approved-by` 는 필수로 한다.
2. `approved_by` 에 `user` 를 넣으려면 `--user-confirmed-at <ISO 시각>` 같은 별도 증적을 함께 요구한다.
3. 회귀 테스트: `test_rg_deviation_default.py` (이 폴더). 현재 동작을 문서화하는 테스트이며, 개선 후에는 기대값을 반대로 바꾼다.
4. 이번 EXP-DO-02 에서는 `safe_deviation.py` 래퍼만 쓴다(승인자 미지정·'user' 무증적 기록을 거부).
