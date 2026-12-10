# 데이터 이용 조건 확인(EXP-DO-04-R1 v5, 확인일 2026-11-27, 공식 페이지 재조회)

| 자료 | 적용 버전·날짜 | 접근 | 라이선스·DUA | 교육 | URL |
|---|---|---|---|---|---|
| MIMIC-IV | 3.1 (2024-10-11 공개) | 자격 인증 + DUA 서명자만 | PhysioNet Credentialed Health Data License 1.5.0 / DUA 1.5.0 | CITI Data or Specimens Only Research | https://physionet.org/content/mimiciv/3.1/ |
| MIMIC-IV-ED | 2.2 (2023-01-05 공개) | 같음 | 같음 | 같음 | https://physionet.org/content/mimic-iv-ed/2.2/ |
| MIMIC-IV-Ext-PE | 1.0.0 (2026-03-23 공개, 유일 버전) | 같음 | 같음 | 같음 | https://physionet.org/content/mimic-iv-ext-pe/ |
| MIMIC-IV-Note | 2.2 (2023-01-06 공개) — radiology 의 note_id·charttime·storetime 만(01A 코호트·T1 산정). 판독문 본문은 입력 아님 | 같음 | 같음 | 같음 | https://physionet.org/content/mimic-iv-note/2.2/ |
| 라이선스 | 1.5.0 | — | 9개 조항 | — | https://physionet.org/about/licenses/physionet-credentialed-health-data-license-150/ |
| LLM 지침 | 2025-09-24 게시 | — | — | — | https://physionet.org/news/post/llm-responsible-use |

## 조항별 판단

| 질문 | 공식 문서 내용 | 이 실험 판단 |
|---|---|---|
| 원본 데이터 외부 전송 | 라이선스 3항: 다른 사람과 접근 공유 금지. LLM 지침: API 전송·온라인 플랫폼 사용 = 제3자 공유 | 불가. 원본·환자 수준 결과를 로컬 밖으로 보내지 않음 |
| 외부 AI 에이전트의 데이터 접근 | 데이터 미보관·학습 미사용·사람 검토 없음을 검증할 수 있을 때만 조건부. 검증 불가면 사용 금지. 로컬 LLM 권장 | 이 계정(Claude Code)의 해당 조건은 **미확인** → 에이전트가 실데이터·봉인 결과를 읽지 않는 구조만 허용, 관문 C12 가 에이전트 세션 안 실행 거부 |
| 로컬 프로그램 분석 | 라이선스 6항: 합법적 과학 연구 목적 사용 | 가능(사용자 본인 터미널, 자격 인증 사용자 본인) |
| 결과 공개 | 2항: 공개물에서 신원 노출 방지, 8항: 발표 관련 코드 공개 | 판정 라벨·작은 셀 점검 통과 집계만. 코드 공개는 발표 시 의무 |
| 식별 정보 발견 | 5항: PHI-report@physionet.org 신고 | 발견 시 신고 |
| 소속 기관 승인 | 라이선스에 IRB·기관 승인 조항 없음(7항 교육 유지만). MIMIC-IV 페이지: 원 수집은 BIDMC IRB 가 동의 면제·공유 승인 | **미확인** — 사용자 소속 기관 규정 확인 필요. '조항 없음'을 'IRB 불필요'로 해석하지 않음 |
| IRB 심의·면제 | 위와 같음 | **미확인** |
| 사용자 정책 승인 = 기관 승인? | — | 아님. 사용자 정책 변경 승인은 기관·IRB·데이터 제공기관 승인으로 쓰지 않음 |

## Ext-PE 구조(참조 기준 보호 관련)
- MIMIC-IV-Ext-PE.csv: note_id, subject_id, hadm_id, CTPA 판독문 전문(text), Type_of_PE(Acute/Subsegmental/Chronic/Equivocal/Negative), charttime, storetime. 공식 TRAIN/TEST 분할 언급 없음 — 'DEV/TEST' 는 01A 의 사전 고정 해시 규칙(프로젝트 정의).
- 실행기 입력에 판독문·Type_of_PE 를 쓰지 않는다(01A 가 코호트·T1 산정에만 사용, v5 로더 미적재).

## 사용자가 직접 확인할 항목
1. 소속 기관(학교·연구실)의 공개 데이터셋 2차 이용 규정 — IRB 심의 대상/면제/불필요 여부를 서면(규정 조문·메일·면제 확인서)으로 확인.
2. 학생 연구라면 지도교수 승인 필요 여부.
3. (선택) Anthropic 계정의 데이터 보관·학습 사용 설정 — 확인돼도 이 실험 설계는 에이전트 문맥에 실데이터를 넣지 않는다.
