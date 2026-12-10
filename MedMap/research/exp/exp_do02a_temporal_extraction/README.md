# EXP-DO-02A 시점 기준 임상 근거 추출

- 사양: `../exp_do02_common/SPEC_USER_20261124.md` PART A·C.
- 공통 계약: `../exp_do02_common/contract.py`(수정 안 함, 제안은 `../exp_do02_common/CONTRACT_CHANGES.md`).
- 이 폴더의 코드는 **합성 입력으로만 검증**됐다.
  - 실데이터 실행·사람 검증·실제 정확도는 BLOCKED(승인·전문가 대기)다.
  - 임상 성능 주장은 없다.

## 실행 (합성 테스트만)
```
cd exp/exp_do02a_temporal_extraction
python3 -m unittest discover -s tests -t tests -v
```
- 모든 테스트 모듈은 첫 import 에서 `data_guard.install()` 을 한다(감사 훅).
- 원자료·봉인 경로를 열거나 나열하거나 zcat 하려는 시도는 즉시 막힌다.

## 파일
| 파일 | 산출물 | 내용 |
|---|---|---|
| DATA_AVAILABILITY.md | 1 | 데이터셋별 실제 문서 종류·시각·제한(공식 문서·헤더 근거) |
| TIME_POLICY.md · time_policy.py | 2 | 문서 유형별 이용 가능 시각, R0~R8 규칙 |
| CONCEPT_DICTIONARY.md · concepts.py | 3 | HPO 확인 ID, 표현 출처, 매핑 상태 |
| extractor.py | 4 | STEP1~6 규칙 추출기 → contract.ClinicalEvidence |
| evidence_adapter.py | 5 | ClinicalEvidence → graph_engine.EvidenceRecord/PatientRecord |
| annotation/ (tasks.py, annotate_cli.py, adjudicate.py) | 6 | 블라인드 과제·로컬 CLI·불일치 조정 |
| LABELING_GUIDE.md | 7 | 라벨 정의·판정 규칙·표본 추출·저장·조정 |
| evaluation.py · sampling.py | 8 | P/R/F1·kappa·층 분리·소수 칸 가림 / 환자 단위 분할·대표·보강 표본 |
| tests/ | 9 | 필수 합성 27종 + 정책·사전·어댑터·도구·가드·PART C |
| ADDITIONAL_INFO_PLAN.md | 10 | 기존 입력 대비 추가 정보 분석 계획 |
| pretest_research.py | — | Geneva 연구 계산(범위, REFERENCE_ONLY). Wells 는 계산 불가 |
| run_realdata.py · PROTOCOL_REALDATA_DRAFT.md | A8 | 3중 게이트 실행기(미실행) · RG 사전 등록 초안 |
| data_guard.py · _paths.py | — | 실데이터 차단 가드 · import 경로 |
