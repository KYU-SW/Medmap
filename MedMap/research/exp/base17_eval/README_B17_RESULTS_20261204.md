# MedMap BASE-17 결과 묶음 (2026-12-04 20시 기준, BASE-18 중간 ZIP 에 없는 내용)

> 숫자 원본 = `outputs/TABLES_B17.md`(결과 JSON 자동 생성) · `outputs/**/*.json`. DiagBench = 공개 PMC·MTSamples(재구성 경로), 정답 = 로컬 엄격 채점 v3(공식 GPT-4o 판정 대체). DDXPlus = 합성·모의 판단.

## DiagAgent-7B 공개 EVAL(475 사례, 4비트, 동시 생성 4) — 완료
| 항목 | 결과 |
|---|---|
| 최종 진단 정확도(정답 메시지 제외, 공정 조건) | 0.707 (완화 채점 0.787) |
| 공식 코드 그대로(입력에 정답 최종 진단 메시지 포함, 100건) | 0.960 — 정답 누출 효과 |
| 의사 판단을 알려 준 조건(B)에서 의사 판단과 다른 진단을 낸 비율 | 0.042 (재검토 필요 판단 표시 민감도 0.056) |
| 재검토 표시 민감도: DiagAgent 불일치 / MedMap 검토 층 / DisMech 지식 | 0.283 / 0.163 / 0.139 — 같은 표시 비율의 단계 번호 기준선(0.345 / 0.250)보다 낮음 |
| 다음 검사 = 기록된 다음 검사 | DiagAgent 0.157 · DisMech 진단 검사 지식 0.022~0.058(같은 단계) |
| 논문 7B 수치 | MIMIC-IV 750 전용·GPT-4o 판정 → 직접 비교 불가(`diagagent_paper_reference.json`) |
DEV 실행 진행 중(끝나면 갱신).

## 그 밖에 이 묶음에 있는 것
- 추가 실험 1~7(독립 모델 판단·낮은 오류 비율·질문 최적성·복합질환 H1/H3·입력 오류·중복 환자 제외·응답 시간 MedMap/BASD) — `outputs/x1~x7`, `PARALLEL_RESULTS_B17.md`.
- eICU 검사 연결 v2(시간 누출 수정) — `outputs/e2`.
- DiagAgent 실행 어댑터·실행 큐·DisMech 지식 색인·비교 채점기 코드 — `tools/`.
- 제외: 환자 단위 자료·원문(local_protected), DiagAgent 원 출력 jsonl, 모델 가중치, UMLS 파생 캐시, BASE-18 중간 ZIP 과 같은 파일.
