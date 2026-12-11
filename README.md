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
  <a href="#시장조사"><b>시장조사</b></a> ·
  <a href="#왜-medmap인가"><b>왜 MedMap인가</b></a> ·
  <a href="#어떻게-동작하나"><b>동작 방식</b></a> ·
  <a href="#기술적-강점"><b>기술적 강점</b></a> ·
  <a href="#데이터-처리와-누수-방지"><b>데이터 처리</b></a> ·
  <a href="#결과"><b>결과</b></a> ·
  <a href="#바로-실행"><b>바로 실행</b></a>
</p>

<br>

<p align="center">
  <img src="docs/readme/screens.png" alt="의사 진료 화면(진료 대화·환자 상태·MedMap 진단 지원)과 환자 앱" width="100%">
</p>
<p align="center"><sub>의사 진료 화면 — 진료 대화 · 환자 상태 · 판단 검토 · 학습판 &nbsp;|&nbsp; 환자 앱 — 이번 주 관리 · 병원 연결 · 몸 상태 기록</sub></p>

<br>

## 시장조사

### 문제의 크기
| 근거 | 내용 |
|---|---|
| 미국 외래 진단 오류 | 성인 외래의 약 **5%**, 연 **1,200만 명** 추정 <sup>[1]</sup> |
| 내과 진단 오류의 원인 | 가장 흔한 단일 원인은 첫 진단 뒤 다른 가능성을 더 보지 않는 **조기 종결** <sup>[2]</sup> |
| 국내 의료분쟁 | 한국의료분쟁조정중재원 감정 처리(2015–2019, 의과) 중 **진단** 관련 **12.5%**, 감정 결과 상위 유형 **진단 지연 8.9%** <sup>[3]</sup> |
| 감별진단 도구의 효과 | 정답 포함률 0.70, 임상의보다 낫지는 않음 — **자기 판단을 다시 검토할 기회**가 있을 때 개선 <sup>[4]</sup> |

### 시장 규모
세계 임상 의사결정 지원(CDSS) 시장은 조사기관마다 정의가 달라 규모 차이가 큽니다.

| 조사기관 | 2024년 | 2030년 전망 | 연평균 성장률 |
|---|---|---|---|
| MarketsandMarkets <sup>[5]</sup> | 22.5억 달러 | 38.9억 달러 | 9.6% |
| Frost & Sullivan <sup>[6]</sup> | 107.5억 달러 | 166.7억 달러 | 7.6% |

두 기관 모두 북미가 가장 크고, Frost & Sullivan은 아시아·태평양을 가장 빠르게 성장하는 지역으로 꼽습니다.

### 국내 서비스
| 서비스 | 회사 | 무엇을 하나 | 입력 → 출력 |
|---|---|---|---|
| **DeepCARS** | 뷰노 | 입원 환자 심정지 위험 예측 | 활력징후 → 위험 점수 |
| **바이탈케어** | 에이아이트릭스 | 패혈증·심정지·사망 위험 조기 예측 | 활력징후·검사 → 위험 점수 |
| **루닛 인사이트 CXR** | 루닛 | 흉부 X선 판독 보조 | 영상 → 병변 위치·점수 |
| **닥터앤서** | 정부 사업(과기정통부) | 8대 질환 진단 보조 소프트웨어 | 질환별 자료 → 질환별 판정 |

<details>
<summary><b>국내 서비스 상세 보기</b></summary>

**뷰노 DeepCARS** — 입원 환자의 심정지 위험을 활력징후로 예측합니다. 2025년 9월 보도 기준 누적 도입 병상 약 6만 5천 개(회사 발표), 2023년 미국 FDA 혁신의료기기(Breakthrough Device) 지정 <sup>[7]</sup>. 병동 전체를 감시하는 **예측 경보**로, 의사가 세운 진단을 검토하지는 않습니다.

**에이아이트릭스 바이탈케어** — 일반 병동·중환자실에서 패혈증, 심정지, 사망 위험을 예측합니다. 2024년 8월 보도 기준 국내 50곳 이상 병원 사용, 패혈증 예측 AUROC 0.87~0.88 보고, 일부 예측 항목은 2023년부터 비급여 청구 가능 <sup>[8]</sup>. 마찬가지로 **악화 위험 점수**를 내는 도구입니다.

**루닛 인사이트 CXR** — 흉부 X선에서 폐 결절, 기흉, 폐 경화 등 병변을 찾아 표시합니다. 2018년부터 세대별로 식약처 허가 <sup>[9]</sup>. **영상 한 장**을 해석하는 도구로, 진료 전체의 판단 흐름은 다루지 않습니다.

**닥터앤서** — 정부가 2018년부터 3년간 약 357억 원을 투입한 한국형 AI 정밀의료 사업으로, 8대 질환 21개 소프트웨어 개발을 목표로 했습니다 <sup>[10]</sup>. 질환마다 별도 소프트웨어(예: CT 관상동맥 석회화 점수 자동 측정)로, **질환별 판정 도구**의 묶음입니다.

</details>

### 해외 서비스
| 서비스 | 무엇을 하나 | 입력 → 출력 |
|---|---|---|
| **Isabel DDx** | 감별진단 생성 | 증상·소견 → 질환 후보 목록 |
| **DXplain** | 감별진단 생성 | 증상·소견 → 질환 후보 목록 |

<details>
<summary><b>해외 서비스 상세 보기</b></summary>

**Isabel DDx** — 입력한 임상 정보로 감별진단 목록을 제안합니다. 메타분석에서 정답 진단 포함률 0.89로 가장 높은 축에 속했고, 독일어판 응급실 평가에서는 정답 포함 71~82% <sup>[11]</sup>. 2012년 비교 평가에서 DXplain과 함께 가장 권할 만한 도구로 꼽혔습니다 <sup>[12]</sup>.

**DXplain** — 증상·검사 소견으로 관련 질환 목록을 순위로 보여 주는 감별진단 도구입니다 <sup>[12]</sup>.

두 도구 모두 **증상에서 질환 후보를 늘어놓는 방식**입니다. 후보가 많아질수록 의사가 다시 걸러야 하고, 의사가 이미 세운 판단이 근거로 충분한지는 알려 주지 않습니다.

</details>

### MedMap의 자리
| | 예측 경보(DeepCARS·바이탈케어) | 영상 판독 보조(루닛) | 감별진단 생성(Isabel·DXplain) | **MedMap** |
|---|---|---|---|---|
| 입력 | 활력징후 | 영상 1장 | 증상·소견 | **의사가 말한 판단** + 대화·검사·환자 기록 |
| 출력 | 위험 점수 | 병변 위치 | 질환 후보 목록 | **판단의 빈틈**(빠진 조건·위험·다음 질문·검사) |
| 근거 | 학습 모델 | 학습 모델 | 질환 지식 DB | **진료 지침 원문 인용** + 실제 진료 기록 학습 |
| 진료 흐름 | 병동 감시 | 판독 단계 | 진단 단계 | **진료 전·중·후 연결** |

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

### 예시로 따라가기
의사가 진료 중 이렇게 말했다고 하겠습니다.

> **“임상 확률 높은데 디다이머 음성이라 폐색전증 배제하려고 합니다”**

| 단계 | MedMap이 하는 일 | 결과 |
|---|---|---|
| ① 판단 추출 | 문장에서 판단과 소견을 뽑음 | 판단 `폐색전증 · 배제`, 소견 `임상 확률 = 높음`, `D-dimer = 음성` |
| ② 지침 대조 | 진료 지침 진단·기각 기준에 3값으로 대입 | 진단 기준 **판정 불가(정보 부족)**, 기각 기준 **판정 불가** |
| ③ 빈틈 | 판정에 필요한 최소 조건 계산 | `CTPA 분절 결손` 또는 `V/Q 스캔 고확률`이 필요 |
| ④ 위험 | 지침의 금지 권고와 대조 | ⚠ **임상 확률 높음에서는 D-dimer 음성으로 배제하지 않음(ESC III A)** |
| ⑤ 다음 확인 | 확인 수가 가장 적은 순서 계산 | 다음 검사 **CTPA**(평균 1.5개로 판정 확정) |
| ⑥ 재계산 | 검사 결과·환자 답이 들어오면 다시 ①~⑤ | CTPA 결손이 들어오면 진단 기준 충족으로 바뀜 |

<details>
<summary><b>실제 출력 보기</b> (<code>python demo/run_demo.py</code>, 처리 1.4ms)</summary>

```text
발화: 임상 확률 높은데 디다이머 음성이라 폐색전증 배제하려고 합니다
알아들은 판단: [('MM:PE', '배제')]
  - 임상 확률 높 → OBS:PE_CLINICAL_PROBABILITY = HIGH (PRESENT)
  - 디다이머 음성 → OBS:DDIMER_INTERPRETATION = NEGATIVE (PRESENT)
판단: 급성 폐색전증 · 배제
  진단 기준: 판정 불가(정보 부족) (충족 ≠ 확정)
    근거 임상 확률 중간 또는 높음: T · 결과 HIGH
    충족하려면 필요: CTPA 분절 이상 근위부 충전 결손
    충족하려면 필요: V/Q 스캔 고확률
  다음 확인(평균 확인 수 최소): CTPA 분절 이상 근위부 충전 결손 — 평균 1.5개로 확정
  어떤 결과든 판정 확정: CTPA 분절 이상 근위부 충전 결손 + V/Q 스캔 고확률
  ⚠ 안전: 임상 확률 높음에서는 D-dimer 음성으로 배제하지 않음(ESC III A) [B09-ESC19]
  확인 정보: CTPA(분절 이상 결손 여부) [B09-ESC19]
```
</details>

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

### 어떻게 구현했나

<details>
<summary><b>진료 지침 온톨로지 — 지침을 계산 가능한 지식으로</b></summary>

- **형식**: 질환마다 YAML 1개([`demo/medmap_demo/knowledge/diseases/`](demo/medmap_demo/knowledge/diseases/)). 소견(`findings`)·진단 기준(`criteria`)·기각 기준(`refuting`)·감별(`differential`)·동반 질환(`coexistence`)·중증도(`severity`)·안전 규칙(`safety`)·확인 정보(`info_items`).
- **근거**: 기준마다 `source: {id, location, quote}` — 지침 이름, 절, 원문 문장. 출처 목록은 [`sources.yaml`](demo/medmap_demo/knowledge/sources.yaml).
- **예**: 폐색전증 C1 = `CTPA 분절 이상 결손` AND `임상 확률 중간·높음` → 진단 수용(ESC 2019 §4.11 원문).
- **점수 규칙**: 2단계 Wells·Rome 을 파생 규칙([`derived_documentation.yaml`](demo/medmap_demo/knowledge/derived_documentation.yaml))으로 — 모르는 항목이 있어도 구간이 확정될 때만 사용.
- **증상 관계 그래프**: [`build_vocab89.py`](MedMap/research/exp/jv89_20261210/tools/build_vocab89.py) 가 DDXPlus 질환 정의·HPO 온톨로지·환자 앱 어휘·지침 YAML을 읽어 개념 126개로 통합(HPO 동의어·상위 개념), 질환 56 · 개념 215 · 관계 921개를 역할과 출처로 생성. 확률·가중치는 만들지 않음.
- **자동 검증**: [`kb_verify89.py`](MedMap/research/exp/jv89_20261210/tools/kb_verify89.py) 가 조건 조합을 전수로 대입해 충족 불가 조건, 진단·기각 동시 충족, 발동 안 되는 안전 규칙을 찾음.

</details>

<details>
<summary><b>판단 검토 엔진 — 3값 논리와 정확 계산</b></summary>

- **3값 판정**([`vcore/mds.py`](demo/medmap_demo/vcore/mds.py)): 소견을 있음(T)·없음(F)·모름(U)으로 두고 기준 논리식(AND·OR)을 평가 → 충족·불충족·판정 불가. 판정 불가면 '충족하려면 필요한 최소 조건'을 함께 계산.
- **최소 확인 검사**([`decisive.py`](demo/medmap_demo/vcore/decisive.py)): 모르는 소견 조합을 전수로 따져, 어떤 결과든 판정이 확정되는 최소 집합과 평균 확인 수 최소 순서를 구함. 독립 검증 87/87 · 36/36.
- **상충 설명**([`conflict.py`](demo/medmap_demo/vcore/conflict.py)): 진단 기준과 기각 기준이 함께 맞으면 관찰값을 하나씩 바꿔 다시 계산해 둘을 가르는 관찰을 찾음.
- **판정 취약성**([`fragility.py`](demo/medmap_demo/vcore/fragility.py)): 판정이 뒤집히려면 바뀌어야 하는 기록 사실의 최소 개수(최소 뒤집기 집합). 전 상태 독립 재계산 3,505건 일치.
- **증상 설명 조합**([`explain89.js`](MedMap/code/medmap-web/src/consult/explain89.js)): 관찰 증상을 덮는 가장 작은 질환 집합을 전수 계산(파시모니 최소 피복).

</details>

<details>
<summary><b>음성·언어 — 대화에서 판단 뽑기</b></summary>

- **받아쓰기**([`stt_stream.py`](MedMap/code/medmap/stt_stream.py)): faster-whisper(CTranslate2) + Silero VAD. 부분 자막을 두 번 연속 같을 때 확정(LocalAgreement-2), 한국어 받아쓰기 환각 문구 차단, 말 끝 판정. 병원 PC 안에서 동작.
- **화자 분리**([`pcTalkSource.js`](MedMap/code/medmap-web/src/consult/pcTalkSource.js), [`pctalk/`](MedMap/code/medmap-web/src/consult/pctalk/)): 쉼에서 발화 나누기 → ONNX 목소리 모델로 특징 추출 → 환자 목소리 4초 견본과 비교해 의사·환자 결정. 1초 미만·애매한 발화는 판단에 쓰지 않음.
- **발화 해석**([`parse87.py`](demo/medmap_demo/speech/parse87.py)): 절 단위로 나눠 질환·소견 어휘를 찾고, 단계 단서(의심·잠정·확정·배제), 극성(있음·없음, 부정·이중 부정), 다른 사람 증상, 검사값·단위, 한국어 수 읽기를 처리. 해석 못 한 부분은 버리지 않고 따로 표시.

</details>

<details>
<summary><b>판단 검증 학습판 — 실제 진료 기록으로 학습</b></summary>

- **과제**: 응급실 의사 판단(응급실 진단)이 입원 뒤 퇴원 진단과 달라지는지 예측(재검토 경고), 달라진다면 어떤 질환인지(대안), 결과에 따라 판단을 가장 크게 바꿀 검사(정보가치).
- **입력**: 의사 판단 + 응급실 퇴실 시점까지의 활력징후·검사·심전도·영상 판독문·과거력·투약 + MedMap 지침 판정.
- **모델**: scikit-learn HistGradientBoosting. 후보 9개를 개발 분할 교차검증으로만 비교해 선택.
- **정보가치 검사**: 후보 검사마다 가능한 결과를 넣어 위험도가 얼마나 바뀌는지 계산(근시적 정보가치) → 1%p 이상 바꾸는 검사만 추천.
- **제품 연결**: [`learned90.py`](MedMap/code/integration/medmap_integration/learned90.py) — 서버에 모델 파일이 있을 때만 판단 검증 화면·진료 화면에 카드 표시.

</details>

<details>
<summary><b>진료 전·중·후 연결 — 서버와 표준</b></summary>

- **연결**([`api_link.py`](MedMap/code/integration/medmap_integration/api_link.py)): 1회용 코드로 환자 앱과 의사 화면 연결, 진료 전 기록은 형식 검사 + SHA-256 위변조 재검사, 검사 설명·환자 답 중계.
- **기록**([`api_visits.py`](MedMap/code/integration/medmap_integration/api_visits.py)): 의사가 승인한 진료 기록을 판 이력으로 저장, 환자 앱에 진료 기록·내 건강 지도 전달.
- **FHIR**([`fhir_export.py`](MedMap/code/integration/medmap_integration/fhir_export.py)): 승인 기록 → HL7 FHIR R4 Bundle(Patient·Encounter·Condition[ICD-10]·Observation[HPO]·CarePlan), 공식 R4 스키마 검증.
- **인계 QR**([`mm2Crypto.js`](MedMap/code/medmap-web/src/doctor/mm2/mm2Crypto.js)): AES-256-GCM, 12자리 번호는 브라우저 안에서만 사용.

</details>

<br>

## 데이터 처리와 누수 방지

실제 진료 기록 평가는 **MIMIC-IV**(미국 BIDMC 병원 응급실·입원 기록, PhysioNet 자격 인증 자료)로 했습니다.

| 원칙 | 어떻게 했나 |
|---|---|
| **환자 단위 분할** | 같은 환자의 다른 방문이 학습과 평가에 나뉘어 들어가지 않도록 환자 번호 해시로 개발 2/3 · 평가 1/3 분할, 그와 별도로 시험 분할(TEST·TEST2)을 처음부터 봉인 |
| **판단 시점 이후 정보 차단** | 의사 판단 시각 = 응급실 퇴실. 입력은 그때까지 알 수 있는 정보만(영상 판독문은 도착 6시간 전 ~ 퇴실 사이에 저장된 것만). 정답(퇴원 진단)은 입력에 쓰지 않음 |
| **모델 선택은 개발 분할에서만** | 후보 비교·설정 선택은 개발 분할 환자 단위 5겹 교차검증으로만 |
| **사전 고정 → 봉인 시험 1회** | 모델·지표·비교 대상을 문서로 먼저 고정([`PREREG_TEST90.md`](MedMap/research/exp/jv90_20261210/docs/PREREG_TEST90.md))한 뒤 봉인 시험 분할을 한 번만 열어 평가, 해제 기록 보관([`UNSEAL_TEST_90.md`](MedMap/research/exp/jv90_20261210/docs/UNSEAL_TEST_90.md)). TEST2 는 계속 봉인 |
| **봉인 파일 접근 차단** | 봉인 분할 경로를 실험 코드가 읽지 못하게 막는 검사 |
| **같은 조건 비교** | 기준선과 같은 경고 수에서 비교, 신뢰구간은 환자 단위 부트스트랩 2,000회 |
| **원자료 보호** | 원자료·환자별 결과·학습 모델은 자격 인증 컴퓨터 안에만 두고, 저장소에는 집계 수치·코드·사전 고정 문서만 공개 |

<details>
<summary><b>평가 대상과 정답 정의</b></summary>

- **대상**: 응급실 1순위 진단이 폐색전증·심부전·폐렴·심근경색·COPD 악화인 체류.
- **입력 자료**: MIMIC-IV-ED 2.2(응급실), hosp 3.1(검사·투약), Note 2.2(영상 판독문), ECG 1.0, MIMIC-IV-Ext-PE 1.0.
- **정답**: 같은 입원의 퇴원 진단에 응급실 진단과 같은 질환이 있는지. 없으면 '판단이 바뀐 체류'.
- **비교 지표**: 같은 경고 수에서 판단이 바뀐 체류를 몇 개 잡았나(탐지율), AUROC, 대안 질환 적중, 추천 검사 결과의 방향.

</details>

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

## 참고 문헌
1. Singh H, et al. The frequency of diagnostic errors in outpatient care. *BMJ Qual Saf.* 2014;23(9):727-31.
2. Graber ML, et al. Diagnostic error in internal medicine. *Arch Intern Med.* 2005;165(13):1493-9.
3. 한국의료분쟁조정중재원. *2019년도 의료분쟁 조정중재 통계연보.* 2020 — [메디칼타임즈 보도(2020-04-23)](https://medicaltimes.com/Main/News/NewsView.html?ID=1133342).
4. Riches N, et al. The Effectiveness of Electronic Differential Diagnoses (DDX) Generators. *PLoS One.* 2016;11(3):e0148991.
5. [MarketsandMarkets, Clinical Decision Support Systems Market](https://www.marketsandmarkets.com/PressReleases/clinical-decision-support-systems.asp).
6. [Frost & Sullivan, Clinical Decision Support System Market, Global, 2024–2030](https://store.frost.com/clinical-decision-support-system-market-global-2024-2030.html).
7. [메디게이트뉴스(2025-09-05), 뷰노 딥카스 6만5000 병상](https://medigatenews.com/news/2135861904) · [한국경제(2025-05), DeepCARS CE MDR](https://www.hankyung.com/article/202505126252P).
8. [뉴시스(2024-08-09), 바이탈케어 패혈증 예측](https://www.newsis.com/view/NISX20240809_0002844760) · [데일리팜, 바이탈케어 도입 후 코드블루 감소](https://m.dailypharm.com/user/news/2754).
9. [메디게이트뉴스(2019-10-30), 루닛 인사이트 CXR 식약처 허가](https://medigatenews.com/news/1337523539) · [메디게이트뉴스(2020-10-26)](https://medigatenews.com/news/2365382471).
10. [데일리팜, 정부 AI의사 닥터앤서 3년간 357억원](https://dailypharm.com/user/news/87383) · [메디게이트뉴스(2019-07-27)](https://medigatenews.com/news/1218190790).
11. [Diagnosis 2023, Isabel Pro 독일어판 응급실 평가](https://www.degruyterbrill.com/document/doi/10.1515/dx-2023-0047/html).
12. [Bond WF, et al. Differential diagnosis generators: an evaluation of currently available computer programs. *J Gen Intern Med.* 2012](https://pubmed.ncbi.nlm.nih.gov/21789717/).
