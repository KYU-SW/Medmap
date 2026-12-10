# <EXP-ID> 결과 기록 — run <run_id>

## 0. 판정
- 공식 판정: <SUCCESS | FAILURE | INCONCLUSIVE> (사전 기준 근거: manifest §)
- 검증: rg-verify <VERIFIED | PARTIALLY | FAILED | 미실행>

## 1. 실행 정보
| 항목 | 값 |
|---|---|
| git HEAD | |
| RG lock | |
| config SHA256 | |
| 입력 SHA256 | |
| 실행 시간 / 피크 RAM / GPU | |
| FINAL 사용 횟수 | |
| 실패·중단 run | (삭제하지 않고 목록으로) |

## 2. 결과 표 (산출 CSV 에서 자동 생성 — 손으로 쓰지 않는다)
`outputs/<run_id>/metrics.csv` → 표 생성 스크립트 경로:

## 3. 사전 지정 비교 (paired bootstrap, Holm)
| 비교 | 지표 | 차 | 95% CI | 보정 p | 판정 |
|---|---|---|---|---|---|

## 4. 안전성
- 중요 후보 누락률 / 잘못된 분기 종료율 / 오답 WD 조건:

## 5. 누출 체크리스트 (protocol.md §2 복사 후 체크)

## 6. 해석 구분
- [사실] 산출 파일로 확인:
- [문헌]:
- [가설]:
- [미검증 제안]:

## 7. 부정 결과·한계

## 8. 다음 실험에 넘길 것
