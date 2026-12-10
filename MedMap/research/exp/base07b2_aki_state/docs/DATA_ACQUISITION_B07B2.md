# 독립 평가 자료 확보 — 사용자 인증 필요 항목 한 번에 정리 (2026-12-01)

에이전트는 인증을 우회하거나 대신 로그인하지 않는다. 아래는 사용자가 직접 할 일이다. 파일 크기는 공식 목록(로그인 후 보임)에서 확인 필요 — 아래 크기는 확인되지 않은 대략값을 적지 않는다.
저장 위치: C 드라이브 여유 173GB(2026-12-01 df). WSL 루트도 물리적으로 C 드라이브이므로 같은 공간을 쓴다.

## 우선순위 1. MIMIC-IV 3.1 icu 모듈 (같은 MIMIC DUA — 이미 인증·교육 완료로 프로젝트 기록에 있음)
- 필요한 이유: 소변량(outputevents)·체중(chartevents 체중 itemid)·신대체요법(procedureevents)·ICU 체류(icustays)·항목 사전(d_items) 없이는 KDIGO 소변량 기준과 RRT 기준, mimic-code 원 구현 비교가 불가능.
- 파일(로컬 `mimiciv_3.1_SHA256SUMS.txt` 에 있는 이름·해시로 대조):
  - `icu/icustays.csv.gz` — 3c590ed37f1f…
  - `icu/d_items.csv.gz` — 7f223a9570da…
  - `icu/outputevents.csv.gz` — 67734d621add…
  - `icu/procedureevents.csv.gz` — 5ec6c252aae1…
  - `icu/chartevents.csv.gz` — fd0387653084… (대용량 — 체중·필요 항목만 스트리밍 추출 예정, 전체 메모리 적재 안 함)
- 링크: https://physionet.org/content/mimiciv/3.1/ (Files 섹션, 로그인 후) · 직접 경로 형식 `https://physionet.org/files/mimiciv/3.1/icu/<파일>`
- 방법: 기존 `<WINDOWS_HOME>\Downloads\mimic_raw\dl_mimic.ps1` 는 `<WINDOWS_HOME>\_netrc_physionet.txt` 가 있을 때만 인증 파일을 받는다(현재 없음). 브라우저 로그인 후 직접 받아 `mimic_raw\mimiciv_3.1\icu\` 에 두면 에이전트가 SHA256 만 대조한다.
- 이용 범위: 프로젝트 기록(PROJECT_DATA_GOVERNANCE.json)의 allowed_datasets 에 'MIMIC-IV 3.1 icu' 추가가 필요(사용자 `!` 로 v2 생성 — 에이전트는 초안만). 같은 DUA 범위이며 IRB 재질문 없음.

## 우선순위 2. eICU-CRD 2.0 (별도 프로젝트 DUA — Credentialed 1.5.0)
- 필요한 이유: 다른 기관(208 병원) ICU 자료로 KDIGO 규칙 일치도 평가. **전문가 AKI 정답 없음** — 규칙 일치도만(임상 정확도 아님).
- 파일(eICU 문서 기준 이름 — 로그인 후 목록과 대조 필요): `patient.csv.gz`, `lab.csv.gz`, `intakeOutput.csv.gz`, `treatment.csv.gz`, `diagnosis.csv.gz`, `SHA256SUMS.txt`
- 링크: https://physionet.org/content/eicu-crd/2.0/ — 프로젝트 페이지에서 DUA 서명 필요.

## 우선순위 3. DiReCT 1.0.0 (Restricted DUA — 별도 서명)
- 필요한 이유: 진단 근거 연결 평가. 노트 511 · 25 질환 범주(신장 질환 포함 여부 공개 페이지에서 확인 못 함 — 받은 뒤 개수 집계).
- 파일: `samples.rar`, `diagnostic_kg.rar`, `SHA256SUMS.txt` — https://physionet.org/content/mimic-iv-ext-direct/1.0.0/
- 독립성: MIMIC-IV 노트 원본 → note_id → subject_id 대응을 받아 BASE-07A 코호트·lab-gap·Ext-PE 와 환자 중복 확인 필요(대응 불가면 '독립성 미확인').

## 우선순위 4. MIMIC-IV-Ext-SDBench 1.0.0 (Credentialed + CITI)
- 파일: `dataset.json`(488 증례, `mimic_note_id` 포함) — https://physionet.org/content/mimic-iv-ext-sdbench/1.0.0/
- 주의: 공식 평가는 LLM 게이트키퍼·판정자(외부 AI) 사용 → 보호 자료 외부 전송 금지와 충돌. 정답 일부 LLM 보조 생성. `mimic_note_id` → subject 대응 후 중복 확인.

## 독립 평가로 쓰지 않는 자료
pyAKI(개발 노출 15/15) · ER-REASON(EXP-MAI-005~008 학습 노출) — 개발·재현 비교로만.
