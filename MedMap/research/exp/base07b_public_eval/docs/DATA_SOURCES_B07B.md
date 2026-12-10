# 데이터 출처표·확보 절차 — BASE-07B (2026-11-30 확인)

공식 페이지 확인일 2026-11-30. 수치는 각 공식 페이지 기재값(확인 못 한 값 = 확인 필요). 로컬 사본 위치: `~/medmap_b07b_data/`(신뢰하지 않는 자료 폴더 — 코드 실행 금지).

| 데이터셋 | 출처 | 버전·공개일 | 접근 | 라이선스 | 규모 | 원본 의료정보 | 정답 생성 | 지원 질환(MedMap) | 시간 정보 | 상태 |
|---|---|---|---|---|---|---|---|---|---|---|
| pyAKI | datastore.uni-muenster.de/records/4wp8d-tzy85 · github.com/aidh-ms/pyAKI · doi 10.1371/journal.pone.0315325 | 2024-01-23 / 코드 커밋 7b82978(2026-11-27) | 공개 | 자료 ODbL 1.0 · 코드 MIT | 체류 15·시간 2,666행(AKI 14·대조 1 — 논문) | MIMIC-IV Demo 2.2 ICU(크레아티닌·소변량·체중·RRT) | 의사 3인(최초) + 시니어 2인(pyAKI 판정과 비교 조정) | AKI | 시간 단위, 날짜 임의 | 확보·실행 |
| MIMIC-IV Demo 2.2 icustays | physionet.org/content/mimic-iv-demo/2.2 | 2.2 | 공개 | ODbL 1.0 | — | stay→subject 대응용 | — | — | — | 확보(sha256 SHA256SUMS 일치) |
| ER-REASON | physionet.org/content/er-reason/1.1.0 | 1.1.0 | 인증+저자 승인 | PhysioNet Contributor Review 1.5.0 | 환자 3,437·방문 3,984·노트 25,174 | UCSF ED | SCT: 응급의학 전문의 2인 독립 + 조정 1인(194 방문) · 근거 72 | PE 일부(EXP-MAI-005: SCT 후보 PE 25행) | 시간 단계 | 로컬 보유·이번 미열람(개발 노출) |
| DiReCT | physionet.org/content/mimic-iv-ext-direct/1.0.0 · github.com/wbw520/DiReCT | 1.0.0(2025-01-21) | Restricted DUA | PhysioNet Restricted 1.5.0 | 노트 511·25 질환 범주 | MIMIC-IV 3.1 노트(SOAP 6 구역) | 의사 9인 + 시니어 3인 검증 | 공개 페이지에 신장 질환 언급 없음 — 확인 필요 | 언급 없음 | 미확보 |
| MIMIC-IV-Ext-SDBench | physionet.org/content/mimic-iv-ext-sdbench/1.0.0 | 1.0.0(2026-10-22) | 인증+CITI | Credentialed 1.5.0 | 증례 488(163/254/71) | MIMIC-IV 3.1·ED 2.2·Note 2.2 | 퇴원 요약 주 진단(Claude Opus 4.1 보조) + 시험 증례 의사 검토(13건 정정) | 확인 필요 | 퇴원 요약 | 미확보 |
| Dual-Inf(Open-XDDx) | doi 10.1038/s44401-025-00015-6 · github.com/betterzhou/Dual-Inf | 커밋 a8ea4a9 | 공개(GitHub) | **표기 없음** | 노트 570 | 공개 임상 노트 | 전문가 해석(논문) | 확인 필요 | 없음 | 확보(구조만) |
| MedCaseReasoning | huggingface.co/datasets/zou-lab/MedCaseReasoning | @469a5365(2025-06-02) | 공개 | MIT | 13,092/500/897 | PMC 증례 보고 | 논문 기재 최종 진단 + 추론 서술 | 시험 최종 진단 중 PE 1·나머지 0 | 서술 | 확보(집계) |
| eICU-CRD | physionet.org/content/eicu-crd/2.0 | 2.0(2019-04-15) | 인증 | Credentialed 1.5.0 | 환자 139k+·208 병원·2014–2015 | 다기관 ICU | 전문가 판정 없음 | AKI(계산만) | 분 단위 | 미확보 |
| MIMIC-IV ICU | physionet.org/content/mimiciv/3.1 icu/ | 3.1 | 인증 | Credentialed 1.5.0 | — | icustays·d_items·outputevents·chartevents·procedureevents | — | AKI 소변량·RRT | 분 단위 | 미확보 |

## 인증 자료 다운로드 절차(사용자가 직접 — 에이전트는 인증 우회·대리 로그인 안 함)
1. physionet.org 로그인 → 각 프로젝트 페이지 'Files' 에서 DUA 서명(SDBench·ER-REASON 은 CITI 'Data or Specimens Only Research' 증빙 필요).
2. 받을 파일:
   - DiReCT 1.0.0: `samples.rar`, `diagnostic_kg.rar`, `SHA256SUMS.txt`
   - SDBench 1.0.0: `dataset.json`, `SHA256SUMS.txt`
   - eICU 2.0: `lab.csv.gz`, `intakeOutput.csv.gz`, `treatment.csv.gz`, `diagnosis.csv.gz`, `patient.csv.gz`, `SHA256SUMS.txt`(파일명은 eICU 문서 기준 — 로그인 후 목록과 대조 필요)
   - MIMIC-IV 3.1 icu: `icu/icustays.csv.gz`, `icu/d_items.csv.gz`, `icu/outputevents.csv.gz`, `icu/procedureevents.csv.gz`, `icu/chartevents.csv.gz`(대용량) — base07a_real_eval/docs/ICU_DATA_ACQUISITION_B07A.md
3. 각 파일을 `~/medmap_b07b_data/<자료명>/` 새 빈 폴더에 두고 SHA256SUMS 대조.
4. 사용 전: 프로젝트 이용 범위 기록 갱신(docs/GOVERNANCE_UPDATE_DRAFT_B07B.md — 사용자가 직접) → 지원 질환 개수는 `tools/inventory_cases_b07b.py` 형식의 개수 전용 스크립트로만.

## 지원 질환 개수 확인 절차(안전)
- 로컬 프로세스 안에서 진단 열·서술을 정규식으로 세고 **개수만** 저장(원문·진단 문장 출력 금지). 키워드 일치는 확인 진단이 아님을 표시.
- 인증 자료(MIMIC 계열)의 개수는 1~9 가림 후 공개. 공개 자료(MIT·ODbL)는 가림 불필요하나 원문은 ZIP 에 넣지 않음.
