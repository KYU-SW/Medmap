# RG current 포인터 관리 기록 (EXP-DO-03A-R1)

- 2026-11-24 21:2x KST: `rg.py new-exp --id EXP-DO-03A-R1` 실행 → manifest `.research-guardian/experiments/EXP-DO-03A-R1/manifest.yaml` 생성.
- rg.py new-exp 는 `.research-guardian/current` 를 새 실험으로 바꾼다(동작 확인: 실행 전 `EXP-DO-03A\n`, 실행 후 `EXP-DO-03A-R1\n`).
- 사양 §9 "03A current 임의 변경 금지" 에 따라 **원래 값 `EXP-DO-03A`(끝 줄바꿈 포함, 바이트 동일)로 되돌렸다.**
- 이후 R1 관련 rg.py 호출은 항상 `--exp EXP-DO-03A-R1` 을 명시한다(current 에 의존하지 않음). gate 는 코디네이터가 실행한다.
- 참고: git HEAD 의 current 값은 `EXP-MAI-010`(이 작업 이전부터 미커밋 변경 상태) — R1 은 그 상태를 건드리지 않았다.
