# EXP-DO-04-R1 실제 자료 검증 계획 (초안 — 미실행·미승인)

상태: **BLOCKED(사용자 승인·RG RUN 없음)**. 03A-R1 승인(USER_APPROVAL_EXP-DO-03A-R1.json)은 이 계획에 적용하지 않는다.
실행기는 아직 없다. 만들 때 첫 줄에서 `governance/realdata_guard.require_realdata_authorization()` 을 호출해야 한다(명시 플래그 + RG RUN lock + EXP-DO-04-R1 사용자 승인 파일, 테스트 프로세스에서는 무조건 거부).

| 항목 | 계획 |
|---|---|
| 목적 | 04 구조(활성 부분 그래프 추출·통합·재추론)가 실제 기록 구조에서 (a) 실행 오류 없이 돌고 (b) 판단 의미를 보존하며 (c) 03A-R1 대비 정보 전달이 개선되는지 — **진단 성능 평가 아님** |
| 코호트 | 03A-R1 과 같은 Ext-PE DEV(01A 정의: sha256('EXTPE\|'+subject_id)[0]∈0~3, 이전 COPD 엄격 정의, 24h 첫 CTPA, 환자당 1방문). Ext-PE TEST·MC-MED VALIDATION/TEST·기존 holdout 접근 금지 |
| 환자 선택 | 01A·03A-R1 과 동일(코호트 재현 확인: 사례 수·해시 일치를 첫 단계에서 검사, 불일치면 중단) |
| 판단 시점 | 01A T0(도착)·T1(첫 CTPA 직전) 그대로 |
| COPD 매핑 변형 | MAP-0(03A-R1 LOCAL_TERM_CONFIRMED, 주 비교 기준) · MAP-1(공식 자료 확인 매핑 + 출처 검증 질병군 포함 관계 — 담당 A `part_a/copd_map.py`) · MAP-2(연구자 정의 목록, 민감도 전용·주 분석 승격 금지) |
| 진단 가설 변형 | H0(과거 진단 기록만) · H1(실험 부여 악화 가설 — 결과에 EXPERIMENTAL 표시, 의사 판단 분석이 아님) · H2(판단 시점 이전 의사 잠정 진단 기록 — 자료에 없으면 NOT_AVAILABLE) |
| 비교군 | 04-B0(03A-R1) · B1 · B2 · B3 · B5 · B6 · B7(증분=전체 확인). B4 는 COPD/PE 지식에 행동 권고·제약이 없어 제외(실행해도 공집합 — 그 사실만 보고) |
| 새 의학 지식 | 없음(K0 = 01B relations.yaml FREEZE). 담당 D 의 다른 질병 조합 모듈은 COPD/PE 판단과 무관 — 실데이터 실행에 넣지 않는다(지식 확장 효과 혼입 방지) |
| 구조 지표 | 실행 오류 0, MAP 변형별 COPD 기록 전달 수(봉인·공개 라벨만), 검사 정보 6단계 전달(담당 A INFO_LOSS_AUDIT 기준), E 추출 의미 보존(B1 vs B2 판단 동일 수), B3/B5 와 B1 판단 차이 수와 원인 태그, 증분=전체 동일 |
| 임상 성능 평가 | 하지 않음(NOT_EVALUABLE). 참조 라벨(CTPA 결과)은 입력 금지, 사용하지 않음 |
| 실행 명령(예정) | `nohup ~/scripts/run_with_done_marker.sh <done> <log> -- ~/ai_env/bin/python -I r1/run_04r1.py --i-have-approval --variant MAP-0,MAP-1,MAP-2 --hyp H0,H1 > /dev/null 2>&1 &` + `ram_guard.sh` |
| 예상 비용 | 계정 과금 없음(로컬 CPU). 03A-R1 실측 217s·peak RSS 172.7MiB 기준 변형 6개 × 비교군 6개 → 수십 분 예상(30초 실측 후 확정) |
| 데이터 보호 | 결과 로컬 전용(봉인 폴더 `~/medmap_exp_do04_r1_sealed/`, 권한 600). 공개는 판정 라벨만(같은 코호트 이전 공개물 01A pilot_public_v2.json·01B RESULTS_DO01B.md 와 교차 역산 방지). 작은 셀 공개 금지. GPT 제출 ZIP 에 봉인·로컬 보고서·로그·done marker 제외 |
| 중단 조건 | 코호트 해시 불일치 · 실행 오류율 >0 · RAM 90% · 공개 가림 검사 실패 · 금지 split 경로 접근 시도(가드 예외) |
| RG | 새 실험 ID EXP-DO-04-R1 로 `/rg-plan` → `/rg-gate`. `.research-guardian/current` 는 사용자 지시 없이 바꾸지 않는다 |
| 사용자 결정 필요 | ① 실데이터 재실행 승인 여부 ② MAP-1 을 주 분석에 쓸지(담당 A 판정 결과에 따라) ③ H1 을 실데이터에 다시 쓸지 |
