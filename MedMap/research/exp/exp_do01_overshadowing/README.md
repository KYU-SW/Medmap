# EXP-DO-01A — COPD 환자의 별개 질병(PE) 누락: 기존 방법 기준선 준비 (연구용)

- 상태(2026-11-23)
  - 어댑터·기준선·태깅은 구현했고 합성 테스트를 통과했다(86/86 — gate 1·2차 NEEDS_FIX 보완 + 사용자 결정 D1~D10 반영).
  - 실데이터 파일럿은 **미실행**이며 RG gate 와 사용자 승인을 기다린다.
- 임상 성능·우월성 주장 없음. 새 알고리즘 없음(기존 방법 비교 준비만).

| 파일 | 내용 |
|---|---|
| `PROTOCOL.md` | 사전 등록 초안(연구 질문, 코호트, 시점, 입력 범위, 기준선, F1~F7, 지표, 누수, 중단 조건) |
| `REUSE_CONTRACTS.md` | 재사용한 기존 함수의 입출력 계약 + 코드로 확인한 구조적 사실 |
| `asof_adapter.py` | 시점 T 입력. 6상태와 오더·시행·결과가용 시각을 구분하고, 참조 기준을 차단하며, 실험 부여 가설을 표시한다(`medmap_final_demo` replay·EventStore 재사용) |
| `knowledge_pe_copd.py` | DisMech PE·COPD 그래프(EXP-01b 간선화 함수 재사용) |
| `do01_baselines.py` | A `assess_working_dx` / B 하이브리드 PE 규칙 / C1 Geneva+D-dimer / C2 COPD-PE 예측인자 / REF |
| `do01_failure_types.py` | F1~F7 태깅(CONFIRMED / HYPOTHESIS / NOT_OBSERVABLE) |
| `run_dev_pilot.py` | `--dry-run`(합성, 파일 미생성) / `--real RUN_ID`(승인 + RG RUN 필수) |
| `RUN_PLAN.md` | 실행 명령·입력·출력·자원·중단 방법 |
| `ALGORITHM_GAP_HYPOTHESES.md` | 새 알고리즘이 추가로 다뤄야 할 부분(가설) |
| `DECISIONS_NEEDED.md` | 설계 결정 D1~D10(사용자 결정·반영 위치 + 원래 선택지) |
| `tests/` | 합성 단위 테스트 |

테스트: `~/ai_env/bin/python -B -m unittest discover -s tests`
