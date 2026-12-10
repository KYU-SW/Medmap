# BASE-10A 공개 CDSS·기준선 재검토(실제 비교 가능 여부) — 2026-12-01

| 대상 | 공식 코드·판본 / 논문 | 입력 형식 | 평가 방식·정답 생성 | 로컬 상태 | MedMap 같은 입력 실행 | 이번 결정 |
|---|---|---|---|---|---|---|
| A MedMap BASE-08 | 로컬 base08_cdss | 구조화 검사·소변량·플래그 | — | 있음 | 가능 | MIMIC 데모 실행(방법 A) |
| B MedMap BASE-09 | 로컬 base09_general | 구조화 검사·관찰 | — | 있음 | 가능 | MIMIC 데모 실행(방법 B) |
| C 질환별 단순 진료지침 기준 | 이번 독립 구현(eval_mimic_demo_b10a.flat — 엔진 미사용) | 같은 검사 | 닫힌 세계(자료 없음=미충족) | 있음 | 가능 | MIMIC 데모 실행(방법 C) |
| D DDXPlus 49질환 모델 | 제품 medmap(STEP16B MODEL_k10) / Fansi Tchango et al. NeurIPS 2022 DDXPlus | DDXPlus 증거 코드(합성 환자 문답) | 합성 생성기 라벨, 상위 k | 학습 자료·모델 있음, 시험·검증 분할은 STEP16B 봉인 | 입력 체계 다름 — 대응되는 증상 코드만 MedMap 관찰로 변환 가능 | 학습 holdout 20%(모델 학습 제외)에서 나란히 실행(eval_ddxplus_b10a) |
| E-1 DiReCT | Wang et al. 2024(NeurIPS D&B), MIMIC-IV-Note 기반 | 퇴원 기록 자유 서술 + 진단 추론 그래프 | 전문의 주석 | 미확보 — PhysioNet 인증 필요 | 자유 서술 → 새 NLP 필요 | 실행 불가(인증·입력 변환) |
| E-2 ER-REASON | MIMIC 기반 응급실 추론 자료 | 자유 서술 | 전문의 주석 | 이전 EXP-MAI-005~008 에서 사용 — handoff §7 'ER-REASON 독립 시험' 폐기 결정 | 자유 서술 | 되살리지 않음 |
| E-3 SDBench(MAI-DxO) | Nori et al. 2025, NEJM CPC 기반 순차 진단 | 증례 문답(게이트키퍼 모델) | NEJM 최종 진단 | 미확보(공개 범위·라이선스 확인 필요) | 대화형 — 구조화 입력 아님 | 실행 불가 |
| E-4 Dual-Inf / Open-XDDx | Zhou et al. 2024, Open-XDDx 570증례 | 자유 서술 + 감별 목록 | 전문가 감별·해석 | Open-XDDx.xlsx 570행 로컬 | 자유 서술 → 새 NLP 필요 | 입력 변환 불가(억지 변환 금지) |
| E-5 MedCaseReasoning | Wu et al. 2025, PMC 증례 13,092/500/897 | 증례 자유 서술 + 최종 진단 | 증례 보고서 최종 진단 | 로컬(@469a5365) | 자유 서술 — 시험 분할 지원 질환 21건(PE 1·HF 1·폐렴 6·MI 8·IDA 1·폐암 4, 키워드 기준) | 적용 범위만 보고, 실행 안 함 |
| F pyAKI | Porschen et al. 2024 arXiv 2401.12930, 코드 7b82978 | ICU 시간 자료(SCr·소변량·투석) | 의사 판정·조정 판정 | 공개 자료 12체류(MIMIC 데모 ICU 원천) — 개발 노출 | hosp 입원 단위 입력과 다름 | 기존 BASE-08 개발 자료 결과만(발표 성능·개발 성능 분리), 추가 최적화 안 함 |
| G MedMap BASE-10A | 이번 | 구조화 검사·관찰 | — | — | — | MIMIC 데모·DDXPlus holdout·합성 대표 사례 |

공통 평가 과제 정의: (1) 같은 구조화 검사 입력에서 입원별 질환 기준 충족 판정 ↔ 퇴원 진단 코드(독립·불완전 참조) — A·B·C·G. (2) 같은 증상 입력에서 질병 예측(D) vs 잠정 진단 기준 검토(G) — 과제가 달라 나란히 보고. (3) 진료지침 구현 일치도 — 합성 대표 사례(같은 지침에서 만든 정답 → 규칙 구현 일치도로만 보고).
