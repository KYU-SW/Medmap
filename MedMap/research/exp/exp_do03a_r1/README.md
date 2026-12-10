# EXP-DO-03A-R1 — 계약·COPD 매핑 수정(PART A) + 실데이터 구조 검증 준비(PART B) + §22 성능 감사

사양: `SPEC_USER_EXP-DO-03A-R1.md`. 승인: `governance/approvals/USER_APPROVAL_EXP-DO-03A-R1.json`. **실데이터 미실행**(RG gate·RUN 은 코디네이터). 진단 성능 평가 아님.
PART C(`research_c/`)·PART D(`research_d/`)는 다른 담당 산출물 — 이 README 의 범위 밖.

| 경로 | 내용 |
|---|---|
| PROTOCOL.md | 사전 등록 프로토콜(사양 §9 전 항목, 실행 명령, 예상 자원 근거) |
| r1/contract_r1.py | R1 계약 v2(§5 22필드, 개념별 필수/선택, 진단·질병·검사 상태 열거, 기존 계약 양방향 어댑터) |
| r1/copd_mapping.py | 일반 질병 개념 + 환자 진단 기록 + 표준 매핑 표 + 진단 상태·시간, 투영 규칙 |
| r1/structural.py | 구조 평가 경로(01A as-of → R1 → 02B KG → 03A 모듈·M0~M3 → 사례 요약). 참조 라벨 없음 |
| r1/aggregate.py | 지표 A~G 봉인 집계 + 봉인 내부 가림 미리보기(공개 아님 — 공개 파일은 verdict 라벨만, 5키·수치 0) |
| r1/cohort.py | 코호트 층(01A 로더 무수정 호출·관찰, DEV 재확인, 라벨 폐기) — run_r1 만 import |
| r1/perf_cache.py | §22 정확성 불변 개선(relations 메모, 버전 해시 캐시) — 실행기는 사용하지 않음 |
| run_r1.py / make_freeze_r1.py / FREEZE_R1.json | 실행기(다중 관문, 테스트 프로세스 무조건 거부, 공개 파일 = 수치 없는 5개 키·라벨 무관 작성 조건) / 사전 고정 SHA |
| tools/extract_copd_terminology_ids.py → knowledge/copd_terminology_ids.json | 로컬 SNOMED·UMLS 에서 COPD 관련 ID 만 추출 |
| perf/profile_r1.py → outputs/perf_audit_*.json | 성능 프로파일·전후 동일성 |
| tests/ | R1 테스트 78(tests/ 6개 파일) |
| docs/ | AUDIT_R1(감사 7항), CONTRACT_V2_DIFF, PERF_AUDIT, EXTERNAL_PUBLIC_CELLS(01A·01B 공개 칸 대조) |
| governance/RG_POINTER_NOTE.md | rg.py new-exp 후 current 원복 기록 |
| logs/ | 용어 추출·성능·회귀(01B 82·02A 80·02B 88·03A 58)·R1 테스트 로그 |

외부 변경: `.research-guardian/experiments/EXP-DO-03A-R1/manifest.yaml` 생성(계획 필드 작성, review_status 등은 rg.py 소유 그대로). current 는 EXP-DO-03A 로 원복.
