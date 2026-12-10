<p align="center">
  <img src="docs/readme/banner.svg" alt="MedMap — 의사가 말한 판단을 진료 지침과 대조해 빠진 근거와 놓친 위험을 알려 주는 진료 지원" width="100%">
</p>

<p align="center">
  <a href="https://github.com/KYU-SW/Medmap/actions/workflows/demo.yml"><img src="https://github.com/KYU-SW/Medmap/actions/workflows/demo.yml/badge.svg" alt="demo-tests"></a>
  <a href="https://github.com/KYU-SW/Medmap/actions/workflows/app.yml"><img src="https://github.com/KYU-SW/Medmap/actions/workflows/app.yml/badge.svg" alt="app-tests"></a>
  <a href="https://github.com/KYU-SW/Medmap/actions/workflows/repo-checks.yml"><img src="https://github.com/KYU-SW/Medmap/actions/workflows/repo-checks.yml/badge.svg" alt="repo-checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/code-MIT-0B5661" alt="license: MIT"></a>
</p>

<p align="center">
  <a href="#왜-medmap인가"><b>왜 MedMap인가</b></a> ·
  <a href="#어떻게-동작하나"><b>동작 방식</b></a> ·
  <a href="#기술적-강점"><b>기술적 강점</b></a> ·
  <a href="#결과"><b>결과</b></a> ·
  <a href="#바로-실행"><b>바로 실행</b></a>
</p>

<br>

<p align="center">
  <img src="docs/readme/screens.png" alt="의사 진료 화면(진료 대화·환자 상태·MedMap 진단 지원)과 환자 앱" width="100%">
</p>
<p align="center"><sub>의사 진료 화면 — 진료 대화 · 환자 상태 · 판단 검토 · 학습판 &nbsp;|&nbsp; 환자 앱 — 오늘 할 일 · 몸 상태 기록</sub></p>

<br>

## 왜 MedMap인가

> **진단은 의사가 합니다. MedMap은 그 판단을 근거로 다시 확인하게 돕습니다.**

| AI가 진단을 대신할 때 | MedMap의 방식 |
|---|---|
| 근거를 확인할 수 없어 믿기 어려움 | 모든 판정에 **지침 이름 · 절 · 원문 문장** |
| 학습 자료 밖의 환자에서 틀림 | 판단은 의사, MedMap은 **빈틈만** 검토 |
| 한 번 계산한 답이 진료 중 변화를 놓침 | 새 발화 · 검사 결과 · 환자 답마다 **다시 계산** |

<br>

## 어떻게 동작하나

<p align="center">
  <img src="docs/readme/flow.svg" alt="진료 전 환자 앱 기록, 진료 중 판단 추출과 지침 검토, 진료 후 승인 기록과 FHIR 내보내기" width="100%">
</p>

### 의사의 판단을 강화하는 방법

| 기능 | 의사에게 주는 것 |
|---|---|
| **빠진 근거 찾기** | "확정"이라 말했지만 아직 확인 안 된 진단 조건 |
| **위험한 판단 막기** | 임상 확률 높음 + D-dimer 음성으로 폐색전증 배제 → 경고(ESC III A) |
| **다른 가능성** | 증상을 질환 하나로 설명 못 하면 동반 질환 조합, 판단이 바뀔 위험이 높으면 대안 질환 |
| **다음 확인** | 판단을 가장 크게 바꿀 질문 · 검사 |
| **환자 참여** | 검사 설명을 환자 앱으로, 환자가 답한 증상 상태를 판단에 반영 |

<br>

## 기술적 강점

<table>
<tr>
<td width="50%" valign="top">

### 진료 지침 온톨로지
진료 지침을 문장에서 **계산 가능한 지식 구조**로

- **10개 질환** — 소견 52 · 진단 기준 16 · 기각 기준 7 · 감별 18 · 동반 질환 13 · 중증도 8
- **출처 12종** — ESC · GOLD · UDMI4 · ATS/IDSA · ADA · KDIGO
- **원문 인용 175개** — 기준·소견 76개 중 75개에 지침 절·문장
- **통합 증상 어휘** — 개념 126개, HPO 코드 104개 연결
- **역할형 관계 921개** — 나타날 수 있음 · 위험 요인 · 진단 기준 소견
- **지식 자동 검증기** — 충족 불가 조건 · 진단·기각 동시 충족 · 발동 안 되는 안전 규칙 전수 검사

</td>
<td width="50%" valign="top">

### 판단 검토 엔진
- **3값 판정** — 있음 · 없음 · 모름, 정보가 부족하면 판정에 필요한 최소 조건 제시
- **최소 확인 검사** — 어떤 결과든 판정이 확정되는 최소 검사와 순서를 정확히 계산, 확인 수 **−16%(단독) · −51%(합동)**
- **상충 설명** — 진단 기준과 기각 기준이 함께 맞을 때 둘을 가르는 관찰
- **판정 취약성** — 판정이 뒤집히려면 틀려야 하는 최소 사실 수, 독립 재계산 **3,505건 일치**
- **증상 설명 조합** — 가장 적은 질환 조합으로 증상 설명(파시모니 이론)
- **점수 규칙** — 2단계 Wells · Rome, 모르는 항목이 있어도 구간이 확정될 때만

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 음성 · 언어 처리
- **의사 발화 해석** — 판단 단계(의심·확정·배제) · 부정 · 이중 부정 · 다른 사람 증상 제외 · 한국어 숫자(삼십팔 점 오 → 38.5)
- **실시간 받아쓰기** — 병원 PC 안에서 동작, LocalAgreement-2 자막 확정, 한국어 환각 차단, 자막 지연 **p95 465ms**
- **화자 분리** — 환자 목소리 4초 등록으로 의사·환자 구분
- **영상 판독문 해석** — 폐색전증 소견 추출 **F1 0.875**

</td>
<td width="50%" valign="top">

### 실제 진료 기록 학습
- **판단 검증 학습판** — 실제 응급실 기록(MIMIC-IV) **4,321건** 학습
- 판단이 바뀔 위험 · 대안 질환 · 정보가치가 가장 큰 검사
- 경고의 **90.1%에 지침 근거** 자동 부착
- 응답 시간 중앙값 **0.72초**

### 연결 · 표준 · 보안
- **HL7 FHIR R4** — 질환 ICD-10, 증상 HPO, 공식 스키마 오류 **0**
- 1회용 코드 연결 · SHA-256 위변조 검사 · 승인 기록 판 이력
- 환자 QR **AES-256-GCM**, 서버는 병원 PC 안에서만

</td>
</tr>
</table>

<br>

## 결과

**실제 응급실 기록(MIMIC-IV) · 조건 사전 고정 후 봉인 시험 1회**
2,549건(환자 1,974명) 중 퇴원 때 판단이 바뀐 570건 · 같은 경고 수(886) 비교

| 항목 | MedMap 학습판 | 비교 대상 |
|---|:---:|:---:|
| 재검토가 필요한 판단 찾기 | **63.0%** <sub>359/570</sub> | 지침 규칙만 55.1% |
| 바뀐 판단의 대안 질환 제시 | **57.2%** <sub>123/215</sub> | 지침 규칙 목록 35.3% |
| 추천 검사 결과가 정답 쪽 | **69.1%** <sub>76/110</sub> | 무작위 검사 23.4% |

조건 · 질환별 결과 · 전체 실험 → [결과 보고서](MedMap/research/exp/jv90_20261210/REPORT.md) · [진행 기록](docs/PROJECT_DETAILS.md)

<br>

## 바로 실행

```bash
# 1) 판단 검증 데모 — 의사 발화 7개
pip install -r demo/requirements.txt
python demo/run_demo.py

# 2) 전체 시연 — 의사 화면 · 판단 검증 · 환자 앱
pip install -r MedMap/code/requirements-api.txt
bash MedMap/code/scripts/run_full_demo.sh
```

| 화면 | 주소 |
|---|---|
| 의사 진료 화면 | http://127.0.0.1:8790/#/consult |
| 판단 검증 | http://127.0.0.1:8790/#/verify |
| 환자 앱 | http://127.0.0.1:8790/#/app |

**시연 순서** 환자 앱 기록 → 연결 코드 → 진료 준비 → 자동 진행(진료 대화 재생) → 진료 마무리 · 승인 → 환자 앱 수신 → FHIR 내보내기

<br>

## 저장소 구조

| 경로 | 내용 |
|---|---|
| [`demo/`](demo/) | 판단 검토 엔진 · 진료 지침 온톨로지 · 시험 — **먼저 볼 곳** |
| [`MedMap/code/medmap-web/src/`](MedMap/code/medmap-web/src/) | 의사 화면 `consult/` · 판단 검증 `verify/` · 환자 앱 `app/` |
| [`MedMap/code/integration/`](MedMap/code/integration/) | 통합 서버 — 연결 · 방문 기록 · FHIR · 학습판 |
| [`MedMap/research/exp/`](MedMap/research/exp/) | 실험 코드 · 사전 고정 문서 · 결과 |
| [`Medmap_minwoo/`](Medmap_minwoo/) | 환자 휴대폰 앱(김민우) — 증상 말하기 · 정리 · 진료 전 요약 · 진료 대화 |
| [`MedMap_산출물/`](MedMap_산출물/) | 팀 공식 산출물 — 제안 · 계획 · 분석 · 설계 · 시험 · 완료 |

**시험** 웹 423 · 백엔드 410 · 통합 서버 128 · 공개 데모 80 — 매 커밋 GitHub Actions

<br>

## 팀

| 이름 | 역할 |
|---|---|
| **박진형** | 의사 화면 · 판단 검토 엔진 · 진료 지침 온톨로지 · 학습판 · 서버 · 연구 |
| **김민우** | 환자 휴대폰 앱 · 진료 대화 화자 분리 — [`Medmap_minwoo/`](Medmap_minwoo/) |

<sub>코드 <a href="LICENSE">MIT</a> · 자료 출처와 라이선스 <a href="docs/THIRD_PARTY.md">docs/THIRD_PARTY.md</a> · 연구용 시연(의료기기 아님)</sub>
