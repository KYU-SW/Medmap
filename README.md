# MedMap — 의사 판단 검증 보조 (연구용 시연)

[![demo-tests](https://github.com/KYU-SW/Medmap/actions/workflows/demo.yml/badge.svg)](https://github.com/KYU-SW/Medmap/actions/workflows/demo.yml) [![app-tests](https://github.com/KYU-SW/Medmap/actions/workflows/app.yml/badge.svg)](https://github.com/KYU-SW/Medmap/actions/workflows/app.yml) [![repo-checks](https://github.com/KYU-SW/Medmap/actions/workflows/repo-checks.yml/badge.svg)](https://github.com/KYU-SW/Medmap/actions/workflows/repo-checks.yml) [![license: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)

> 의사가 진료 중 말한 판단(예: "흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다")을 받아, **진료 지침 기준으로 근거가 충분한지 · 무엇이 빠졌는지 · 무엇과 감별해야 하는지 · 위험한 판단은 아닌지**를 1초 안팎에 보여 주고, 환자 앱과 진료 전·중·후를 연결합니다.

> 연구용 시연입니다(의료기기 아님). 시연은 합성 환자(`SYN-0000`)만 받습니다.

| 의사: 판단 검증(상충 설명·판정 취약성) | 의사: 증상 설명 조합 | 환자 앱: 증상 상태 답 · 내 건강 지도 |
|---|---|---|
| ![판단 검증](docs/screens/verify_conflict.png) | ![증상 설명 조합](docs/screens/consult_explain.png) | ![증상 답](docs/screens/app_symptom_choice.png) ![건강 지도](docs/screens/app_health_map.png) |

## 1. 왜 필요한가
- 미국 외래 진단 오류율은 약 5%(성인 연 1,200만 명)로 추정되고[2], 내과 진단 오류의 가장 흔한 단일 원인은 첫 진단 뒤 대안을 더 보지 않는 **조기 종결**이었습니다[4].
- 국내에서도 한국의료분쟁조정중재원 의료사고 감정 처리(2015–2019년, 의과) 중 **진단** 행위 관련이 12.5%였고, 감정 결과 상위 유형에 **진단 지연** 8.9%가 있었습니다[6](통계연보 보도 기준).
- 감별진단 생성 도구는 정답 포함률이 0.70이었지만 임상의보다 낫지는 않았고, **자기 진단을 다시 검토할 기회**가 있을 때 작은 개선이 보였습니다[5].
- 그래서 MedMap 은 질환 목록을 더 보여 주는 대신, **의사가 이미 세운 판단을 지침 근거와 대조해 빈틈만 알려 주는** 쪽을 택했습니다.

## 2. 누가 · 언제 쓰는가
| 시점 | 사용자 | 하는 일 |
|---|---|---|
| 진료 전 | 환자(휴대폰 `#/app`) | 몸 상태 기록(말·글 → 증상) → 1회용 코드로 병원 연결 → 진료 전 기록 보내기 |
| 진료 중 | 의사(`#/consult`, `#/verify`) | 대화에서 판단·소견 추출 → 지침 기준 검토(충족·불충족·판정 불가, 빠진 조건, 감별, 안전 경고, 다음 확인) → 검사 설명을 환자 앱으로 → 환자가 증상마다 '요즘 있음·평소에도 있음·없음' 답 → 판단 다시 계산 |
| 진료 후 | 의사 → 환자 | 의사가 승인한 기록(진단·관리 지침·내 건강 지도)을 환자 앱으로, **HL7 FHIR R4** 로 내보내기 · 재진 때 복약 체크·증상 경과 대조 |

## 3. 바로 실행 (외부 다운로드·자격 자료·GPU 없음)
```bash
pip install -r demo/requirements.txt
python demo/run_demo.py          # 예시 발화 7개: 판정·빠진 조건·감별·안전 경고·상충 설명·판정 취약성
pytest -q demo/tests             # 데모 시험

# 전체 시연(웹 + 서버 + 판단 엔진 + 환자 앱) — 이 저장소만으로, 127.0.0.1 에서만
pip install -r MedMap/code/requirements-api.txt
bash MedMap/code/scripts/run_full_demo.sh    # http://127.0.0.1:8790/#/consult (의사) · /#/verify · /#/app (환자, 휴대폰 폭)
```
입력 → 출력 예(`python demo/run_demo.py`의 한 사례):
```text
발화: 호흡수 26회, 맥박 102, 산소포화도 89%, CRP 15, COPD 급성 악화 같습니다
  - (지침 표 기반 파생) → rome_moderate_criteria_met = MODERATE_OR_SEVERE (PRESENT)
  ⚠ 안전: 중등도 이상(Rome 5항목 중 3개 이상) [GOLD26]        ← GOLD 2026 Figure 4.2(Rome 기준) 인용
```
**시연 순서(전체 시연)**: ① `#/app` 몸 상태 기록 → ② `#/consult` '연결 코드 만들기' → 앱에 입력 → '진료 전 기록 보내기' → ③ 의사 화면 '이 기록으로 진료 준비'(증상 설명 조합 확인) → ④ '초진' → '자동 진행'(진료 대화 재생, 판단 검토·검사 제안) → ⑤ 검사 설명이 환자 앱으로 → 환자가 증상 상태 답 → 의사 화면 '환자 자기보고'에 반영 → ⑥ '진료 마무리' → 지침 승인 → 환자 앱에 기록·내 건강 지도 → ⑦ 방문 기록의 'FHIR 내보내기'. 자세한 설명: [`demo/README.md`](demo/README.md)

**판단 검증 학습판(선택)**: 서버에 `MEDMAP_LEARNED90=<모델 파일>` 을 주면 `#/verify` 결과에 학습판 카드(판단이 바뀔 위험도·대안 질환·결과에 따라 판단을 가장 크게 바꾸는 검사)가 붙습니다. 모델 파일은 MIMIC-IV 자격이 있는 환경에서 [`export_learned90.py`](MedMap/research/exp/jv90_20261210/tools/export_learned90.py)로 만듭니다.

**실제 대화 입력(PC 마이크, 선택)**: 진료 화면 `PC 마이크(실제 대화)` → `환자 목소리 등록`(환자가 4초 말하기) → `듣기 시작`. 쉼에서 발화를 나누고, 환자 목소리 샘플과 비교해 의사·환자를 정한 뒤(1초 미만 발화는 화자 미정), 발화마다 서버에서 받아쓰기 → 시연 대본과 같은 경로로 판단에 반영합니다. 화자 분리 코드는 팀원 작성([`consult/pctalk/`](MedMap/code/medmap-web/src/consult/pctalk/)). 필요한 것: 목소리 모델(`bash MedMap/code/medmap-web/scripts/fetch_voice_model.sh`, SHA-256 확인)과 음성 인식 모델(Whisper, 위 '전체 시연' 스크립트에는 없음 — 없으면 화면에 '받아쓰기 서버 응답 실패'). 확인: 합성 음성 두 음색 6발화에서 화자 6/6.

## 4. 구조
```mermaid
flowchart LR
  subgraph APP["환자 앱 #/app (React)"]
    A1["몸 상태 기록<br/>말·글 → 증상"] --> A2["진료 전 기록<br/>SHA-256"]
    A3["검사 설명 · 증상 상태 답"]
    A4["승인 기록 · 내 건강 지도"]
  end
  subgraph SRV["통합 서버 (FastAPI, 127.0.0.1)"]
    L["연결·중계<br/>1회용 코드 · 합성 환자만"]
    V["방문 기록<br/>판 이력 · FHIR R4 내보내기"]
    J["판단 검증 코어<br/>발화 해석 → 3값 논리"]
  end
  subgraph DOC["의사 화면 #/consult · #/verify"]
    D1["진료 대화 → 판단·소견"]
    D2["지침 기준 검토 · 감별 · 안전 경고<br/>상충 설명 · 판정 취약성 · 다음 확인"]
    D3["증상 설명 조합 · 승인 기록"]
  end
  subgraph KB["지식 (출처 붙은 YAML)"]
    K1["질환 10개 진단 기준·기각·감별·안전<br/>(ESC·GOLD·UDMI·ATS/IDSA·ADA 인용)"]
    K2["파생 규칙: 2단계 Wells · Rome"]
    K3["통합 증상 어휘<br/>HPO · DDXPlus · 환자 앱"]
  end
  A2 --> L --> D1
  D1 --> J --> D2
  J --- K1 & K2
  D3 --- K3
  D2 --> A3 --> L
  D3 --> V --> A4
```

## 5. 무엇이 다른가 — 기능과 근거
기존 감별 도구(DXplain·Isabel·Ada 류)는 **증상 → 질환 후보**를, EHR 규칙 경보는 **2값 조건 경보**를 냅니다. MedMap 은 **의사가 세운 판단을 입력으로 받아 지침 근거까지 추적**합니다. 아래 알고리즘은 모두 기존 이론의 적용이며 새 알고리즘이라고 주장하지 않습니다(같은 자료 비교에서 새 알고리즘 후보 9개 모두 기존 방법과 같은 답 — NO-GO).

| 기능 | 하는 일 | 확인한 것 | 코드 |
|---|---|---|---|
| **판단 검증 학습판(실제 자료)** | 의사 판단(응급실 진단) + 환자 자료 + 지침 판정으로 '퇴원 때 바뀔 판단'을 학습해 재검토 경고, 바뀐다면 어떤 질환인지(대안), 결과에 따라 판단이 가장 크게 바뀔 검사(근시적 정보가치) — 경고마다 지침 이유 | 봉인 시험 분할 1회(아래 결과 표) · 판단 검증 화면(`#/verify`)·진료 화면(`#/consult`)에 카드로 표시 | [`learned90.py`](MedMap/code/integration/medmap_integration/learned90.py) · [`final90.py`](MedMap/research/exp/jv90_20261210/tools/final90.py) · [`judge92.py`](MedMap/research/exp/jv90_20261210/tools/judge92.py) · [`voi93.py`](MedMap/research/exp/jv90_20261210/tools/voi93.py) |
| 진료 대화 PC판 | PC 마이크 → 쉼에서 발화 나누기 → 환자 목소리 샘플과 비교해 의사·환자 구분 → 발화별 받아쓰기 → 판단 검토에 반영 | 크롬 가짜 마이크(합성 두 음색) 화자 교대 정상 · 시험 | [`pcTalkSource.js`](MedMap/code/medmap-web/src/consult/pcTalkSource.js) · [`pctalk/`](MedMap/code/medmap-web/src/consult/pctalk/) |
| 판단 검증 | 판단·단계(의심/확정/배제)의 근거를 지침 기준(3값: 있음·없음·**모름**)으로 판정, '충족하려면 최소 무엇이 필요한가' | 발화 해석 시험·종단 시험 | [`vcore/mds.py`](demo/medmap_demo/vcore/mds.py) · [`public_demo87.py`](demo/medmap_demo/speech/public_demo87.py) |
| 다음 확인 | 어떤 결과든 판정이 확정되는 최소 확인 집합 + 평균 확인 수 최소 순서(정확 계산) | 정해진 순서 대비 −16%(단독)·−51%(합동), 보장 독립 검증 87/87·36/36 | [`decisive.py`](demo/medmap_demo/vcore/decisive.py) · [결과](docs/DECISIVE_CHECKS.md) |
| 상충 설명 | 진단 기준과 지침상 기각이 함께 충족되면, 둘을 가르는 관찰(값을 바꿔 재계산)과 확인 검사를 표시 | 예: PE 임상 확률 '중간'이 양쪽을 동시에 만족 | [`conflict.py`](demo/medmap_demo/vcore/conflict.py) |
| 판정 취약성 | 판정이 바뀌려면 기록된 사실이 최소 몇 개 틀려야 하는지와 그 사실 | 전 상태 독립 재계산 3,505건 불일치 0 | [`fragility.py`](demo/medmap_demo/vcore/fragility.py) |
| 지식 자동 검증기 | 지식 전체를 조건 배정 전수로 검사(충족 불가·진단/기각 동시 충족·입력 출처 없는 조건·발동 불가 안전 규칙) | 검토 필요 10건 발견, 발동 안 되던 안전 규칙 1건 → GOLD 원문 그림 대조 후 연결, 결함 주입 시험 11개 | [`kb_verify89.py`](MedMap/research/exp/jv89_20261210/tools/kb_verify89.py) |
| 점수 규칙 | 2단계 Wells(PE)·Rome(COPD 악화 중증도)을 파생 규칙(YAML)으로 — 모르는 항목이 있으면 구간이 확정될 때만 | 항목 참·거짓·모름 시험 | [`derived_documentation.yaml`](demo/medmap_demo/knowledge/derived_documentation.yaml) |
| 통합 증상 어휘 | 환자 앱·DDXPlus·발화 해석기 어휘 → 개념 하나 → HPO 코드·엔진 코드(의미가 같은 것만) | 환자 앱 105/105 · DDXPlus 증상 83/110(나머지는 통증 위치 같은 속성) · 해석기 25/64(나머지는 검사·영상 소견) | [`symptomVocab.js`](MedMap/code/medmap-web/src/consult/symptomVocab.js) |
| 증상 설명 조합 | 관찰 증상을 가장 적은 질환 조합으로 설명(최소 피복 전수, Reggia 파시모니 이론), 범위 밖 증상 따로 알림 | 아래 결과 표 | [`explain89.js`](MedMap/code/medmap-web/src/consult/explain89.js) |
| 환자 증상 답 → 판단 | 검사 설명에서 환자가 고른 '요즘 있음·평소에도 있음·없음'을 소견으로 넣어 엔진 재계산(대화 확인 소견 우선) | 브라우저 왕복 확인 · 시험 | [`session.js`](MedMap/code/medmap-web/src/consult/session.js) |
| 내 건강 지도 | 승인 기록 안에 '내 증상·검사 → 의사가 확인한 병 → 관리 방법'(지식상 관련만, 원인 아님 명시) | 시험 · 환자 앱 표시 | [`healthMap.js`](MedMap/code/medmap-web/src/consult/healthMap.js) |
| **FHIR R4 내보내기** | 승인 기록 → Bundle(Patient·Encounter·Condition[ICD-10]·Observation[HPO]·CarePlan) | **HL7 공식 R4 JSON 스키마 검증 오류 0**, 결함 주입 거부 확인 | [`fhir_export.py`](MedMap/code/integration/medmap_integration/fhir_export.py) |
| 진료 전·중·후 연결 | 1회용 코드 연결 · 진료 전 기록 형식·SHA-256 재검사 · 검사 설명·응답 중계 · 승인 기록 판 이력 | 통합 서버 시험 | [`api_link.py`](MedMap/code/integration/medmap_integration/api_link.py) |
| 진료 중 음성 | 로컬 음성 인식(LocalAgreement-2·한국어 환각 가드·발화 끝 판정) → 판단·검사값·부정·시점 해석 | 실시간 자막 p95 465ms(합성 음성) | [`parse87.py`](demo/medmap_demo/speech/parse87.py) · [`stt_stream.py`](MedMap/code/medmap/stt_stream.py) |

## 6. 결과 (분모 · 분할 · 95% 구간 · 결과 파일)
**실제 환자 기록 — 봉인 시험 분할 최종 1회(가장 중요한 결과)**

MIMIC-IV 응급실, 개발 분할에서 모델·조건을 고정한 뒤 처음 연 시험 분할 2,549 체류(환자 1,974명, 판단이 퇴원 때 달라짐 570). 같은 경고 수(886 = MedMap 규칙 경고 수). [조건](MedMap/research/exp/jv90_20261210/docs/PREREG_TEST90.md) · [해제 기록](MedMap/research/exp/jv90_20261210/docs/UNSEAL_TEST_90.md) · [결과](MedMap/research/exp/jv90_20261210/outputs/final90_test.json)

| 기능 | MedMap(판단 검증 학습판) | 비교 | 차이 95% 구간 |
|---|---|---|---|
| 재검토 필요 판단 잡기 | **63.0%**(359/570) · AUROC 0.757 | MedMap 규칙 55.1% · 독립 2차 의견 59.1% · 판단 모름 51.2% | 규칙 대비 [0.034, 0.122] **우위** · 2차 의견 대비 [−0.009, 0.084] 확인 안 됨 · 판단 정보 효과 [0.073, 0.161] |
| 대안 질환 제시 | **57.2%**(123/215) | 규칙 대안 목록 35.3% | [0.137, 0.296] **우위** |
| 확인할 검사 추천(정보가치) | 추천 검사를 실제로 한 110건 중 결과가 정답 쪽 69.1% | 무작위 23.4% · 가장 흔한 검사 36.9% | — |
| 경고에 지침 이유 | 90.1%(798/886) | — | — |


**실제 환자 기록 — 후향(개발·이전 평가 분할)**
| 평가 | 자료 | 분모 | 결과 | 출처 |
|---|---|---|---|---|
| 판단 검증 | MIMIC-IV 응급실, 환자 단위 평가 분할, 사전 고정 | 2,301 체류(정답 있음 2,092) | 퇴원 진단과 달라진 판단 경고 53.8% vs 같은 판단 26.6%, 차이 0.27 [0.22, 0.32] · 대안 질환 적중 122/187 — **이 차이의 상당 부분은 질환 구성 효과**(아래 행) | [12주차](MedMap/week12_2026-12-07_to_12-13/) |
| 같은 경고량 비교(사후) | 같은 평가 분할, 기준선 경고 수를 MedMap 과 같게(677건) · 기준선은 개발 분할로만 학습 | 2,092 체류(달라짐 444) | 질환별: 5질환 모두 로지스틱 회귀와 **차이 확인 안 됨**(질환별 합 53.8% vs 58.8%, 차이 [−0.102, 0.002]) · 질환 구분 없이: 통합 회귀 65.8% · '응급실 진단 종류만' 규칙 59.6% > MedMap 53.8% — **MedMap 열세** [−0.171, −0.070] | [jv90](MedMap/research/exp/jv90_20261210/REPORT.md) |
| 결합(사후) | 같은 경고량, 통계 모델 + MedMap 판정 입력 · 개발 분할 4,778 체류에 MedMap 실행 후 학습 | 2,092 체류(달라짐 444) | 결합 258 vs 통계 모델 단독 261, 차이 [−0.024, 0.011] — **MedMap 판정이 더하는 정보 확인 안 됨** | [jv90](MedMap/research/exp/jv90_20261210/REPORT.md) |
| **판단 검증형 학습**(개발 분할 교차검증만) | 4,321 체류 · 5겹 · 참고: Safer Dx e-trigger·CoDoC·2차 의견 시험·근시적 정보가치 | 달라짐 935 | ① 의사 판단을 아는 검증 모델 594 vs **독립 2차 의견 방식 535(5겹 모두 검증 모델 우세)** vs 판단 모름 467 vs MedMap 규칙 471(AUROC 0.774·0.740·0.662·0.615) ② 대안 질환(396): 검증 경고+학습 대안 245 vs MedMap 규칙 141 ③ 확인 검사 추천(정보가치): 나중에 실제 그 검사를 한 272건에서 결과가 정답 쪽으로 움직임 60.7% vs 무작위 42.6%·가장 흔한 검사 37.5% | [judge92](MedMap/research/exp/jv90_20261210/outputs/judge92_cv.json) · [voi93](MedMap/research/exp/jv90_20261210/outputs/voi93_cv.json) |
| MedMap 학습판 2차(자료 추가: 응급실 진단 목록·응급실 투약·집 약 분류·나이·이전 입원·영상 판독문 본문) | 개발 분할 교차검증으로만 후보 9개 비교 → 그래디언트 부스팅 선택(판독문 추가는 0.774→0.778 로 작아 단순한 쪽) · 평가 분할 1회 | 2,092 체류(달라짐 444), 경고 677 | 탐지 **67.6%(300)** vs MedMap 규칙 53.8% [0.089, 0.188] · 불필요 경고 377 vs 438 · AUROC 0.803 · 경고 92.6%에 지침 이유 · 질환별 예산으로 맞추면 60.8% [0.018, 0.121](심부전 5 vs 1, 심근경색 37 vs 25, 폐색전증 2 vs 3) | [train91](MedMap/research/exp/jv90_20261210/outputs/train91_final_pooled.json) |
| MedMap 학습판(보유 MIMIC 자료 전부로 학습) | 개발 분할 4,321 체류 학습 · 후보 4개를 개발 분할 5겹 교차검증으로 선택(회귀+부스팅 앙상블, MedMap 판정 입력 포함) · 평가 분할 1회(다른 방법 결과를 이미 본 분할) | 2,092 체류(달라짐 444), 경고 677 | 탐지 65.5%(291) vs MedMap 규칙 53.8% — **차이 [0.069, 0.163], 우위** · 단순 회귀 65.8%와는 차이 없음 [−0.036, 0.031] · AUROC 0.799 vs 0.779 · 경고의 93.6%(634/677)에 MedMap 지침 이유 부착 · 심부전·폐색전증은 경고 0(질환 구분 없는 예산이 폐렴·COPD 로 몰림) | [train90](MedMap/research/exp/jv90_20261210/outputs/train90.json) |
| 지식 결합 개발 | 개발 분할만, 환자 단위 5겹 교차검증 | 4,321 체류(대안 필요 396) | 통계 모델에 MedMap 대안·판정을 더해도 대안 적중 239 → 238·236(개선 겹 0) — **효과 없음** · 통계 모델 경고의 89.9%(1,263/1,405)에 MedMap 지침 이유를 붙일 수 있음 | [cv90](MedMap/research/exp/jv90_20261210/outputs/cv90.json) |
| 대안 질환 제시(사후) | 같은 경고량, 경고 + 실제 퇴원 질환을 대안으로 제시 | 187 체류 | MedMap 38.5% vs 통계 모델(대안 1개) 63.6% — **MedMap 열세** [−0.333, −0.166] | 같은 곳 |
| 입력 범위 효과 | 같은 체류, 전체 입력 − 제한 입력 | 1,648 · 444 | 불필요 경고 −40.9%p [−43.6, −38.2] · 달라진 판단 경고 −40.5%p [−45.1, −36.3] | 같은 곳 |
| 응답 시간 | 실제 기록 · 합성 발화 | 2,301 체류 · 8문장 | 중앙값 0.72초(95% 1.18초) · 0.16–0.71초 | 같은 곳 |
| 판독문 → PE | MIMIC-IV-Ext-PE, 시험 분할 1회 | 시험 분할 | F1 0.875 · 특이도 0.967 | [EXP-02](MedMap/research/exp/exp02_mimic_graph/) |


**합성 자료 — 개발 평가(실제 성능 아님)**
| 평가 | 자료·분모 | 결과 |
|---|---|---|
| 발화 해석 | 직접 작성한 의사 발화 49문장(개발 20·보류 10·결함 재현 19) | 판단·관측 49/49 · 보류 세트 첫 채점 관측 18/21 |
| 증상 설명 조합 | DDXPlus 검증 분할, 두 질환 혼합 315건 · 범위 밖 단일 294건 | 정답 쌍을 하나로 맞힘 71.7% vs 같은 범위 모델 상위 2 70.8% · 범위 밖 질환 오경고 15.3% → 범위 규칙 후 2.7% · 다른 분할 재확인 72.7% vs 71.4%, 17.7% → 4.4% |
| 외부 진단 모델 비교 | DDXPlus 보류 표본 1,800명(대상 질환 1,400 · 그 밖 400), 외부 모델 BASD(NeurIPS 2022) 공식 코드로 재현 학습 | 정답 질환 상위 3 포함: MedMap(증상 의심 규칙 포함) 0.80 vs BASD 0.90 · 그 밖 질환 환자 오경고(k=3): 0.29 vs 0.51 · 둘 결합 0.97(오경고 0.55) |
| 판정 취약성 | 10질환 진단 기준 전 상태 1,442개 | 충족 판정 583/627이 사실 1개에 기댐 · 독립 재계산 3,505건 불일치 0 |
| FHIR 내보내기 | 합성 승인 기록 · 개발 서버 저장 기록 | 공식 R4 스키마 오류 0 · 끊긴 참조 0 |

세부: [`jv89 보고서`](MedMap/research/exp/jv89_20261210/REPORT.md) · 이전 실험 전체(NO-GO 포함): [`docs/PROJECT_DETAILS.md`](docs/PROJECT_DETAILS.md)

## 7. 공개 범위
| 항목 | 이 저장소 | 이유 |
|---|---|---|
| 판단 검증 코어·지침 지식 10질환·파생 규칙 | 있음(연구용 전체판과 같은 파일) | — |
| UMLS 기반 지식 DB·개념 번호 | 없음 | UMLS 라이선스(파생물 재배포 금지) |
| 실제 환자 자료(MIMIC-IV 등) | 집계 수치·스크립트·사전 고정 문서만 | PhysioNet 자격 약정 |
| 실제 자료로 학습한 모델 가중치(판단 검증 학습판) | 없음 — 학습·평가 코드만 | PhysioNet 자격 약정 |
| 지침 원문 | 위치·짧은 인용만 | 저작권 |

그래서 실제 자료 결과는 이 저장소만으로 다시 계산할 수 없고, 데모·시험은 이 저장소만으로 실행됩니다. 자료별 라이선스: [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md)

## 8. 시험 · 재현
| 시험 | 개수 | 명령 |
|---|---|---|
| 공개 데모(발화 해석·지침 판정·다음 확인·상충·취약성·Rome) | 80 | `pytest -q demo/tests` |
| 웹(의사 화면·환자 앱·어휘·설명 조합·건강 지도·PC 진료 대화) | 423 | `cd MedMap/code/medmap-web && npm ci && npm run build && npx vitest run` |
| 통합 서버(연결·중계·방문 기록·FHIR·진단 검토 엔진) | 128 | `cd MedMap/code/integration && PYTHONPATH=..:. python -m unittest discover -s tests` |
| 백엔드(문진·음성·인계) | 410(건너뜀 6: 실제 음성 모델·GPU 필요) | `cd MedMap/code && python -m unittest discover -s tests` |
| 저장소 검사(개인·절대 경로 0건 · 문서 상대 링크) | 2단계 | `bash scripts/check_no_personal_paths.sh` · `python3 scripts/check_doc_links.py` |

모두 GitHub Actions(위 배지)에서 매 커밋 실행합니다. 의존성 버전은 `requirements*.txt`·`package-lock.json` 에 고정했습니다.

## 9. 저장소 지도 — 어디가 현재 코드인가
| 경로 | 내용 |
|---|---|
| `demo/` | 공개 데모(판단 검증 코어·지침 지식·파생 규칙·시험) — **가장 먼저 볼 곳** |
| `MedMap/code/medmap-web/src/consult/` · `src/app/` · `src/verify/` | 의사 화면 · 환자 앱 · 판단 검증 화면 |
| `MedMap/code/integration/` | 통합 서버(연결·중계·방문 기록·FHIR·엔진 연결) |
| `MedMap/research/exp/jv87_20261209/` | 판단 검증 전체판 코어(UMLS DB 가 있을 때) |
| `MedMap/research/exp/jv89_20261210/` | 통합 어휘·증상 관계·설명 조합 평가·지식 검증기 |
| `Medmap_minwoo/` | 팀원 김민우: 환자용 '진료 전 기록' 앱(증상 말하기 → 정리 → 환자 확인 → 진료 전 요약, 폰 안 음성 인식·진료 대화 화자 분리) — [minu2246/MedMap](https://github.com/minu2246/MedMap) 동기화본, 자체 README |
| `MedMap_산출물/` | 팀 공식 산출물(제안·계획·분석·설계·시험·완료·회의록) |
| `MedMap/research/exp/base*` · `MedMap/week*/` | 이전 실험·주차별 기록(보존용, [진행 기록](docs/PROJECT_DETAILS.md)) |

## 10. 팀 구성과 기여
| 구성원 | 담당 | 위치 |
|---|---|---|
| 박진형 | 의사 화면·판단 검증 코어·발화 해석기·지침 지식 10질환·지식 검증기·통합 어휘·FHIR 내보내기·환자 앱 웹판(`#/app`)·실제 자료(MIMIC-IV) 판단 검증 학습과 평가·PC 진료 대화 의사 화면 연결(`pcTalkSource.js`, `/v1/stt/utterance`) | `MedMap/` · `demo/` |
| 김민우 | 환자용 진료 전 기록 앱(Capacitor, 폰 안 음성 인식·증상 정리·암호화 QR 전달) · 진료 대화 화자 분리(발화 나누기·목소리 모델·환자 목소리 비교) | `Medmap_minwoo/` · `MedMap/code/medmap-web/src/consult/pctalk/` |
| 팀 | 제안·계획·분석·설계·시험·완료 산출물, 회의록 | `MedMap_산출물/` |

지난 평가 지적에 대한 대응: [`docs/EVAL_RESPONSE.md`](docs/EVAL_RESPONSE.md)

## 11. 참고 문헌 · 라이선스
1. National Academies. *Improving Diagnosis in Health Care.* 2015.
2. Singh H, et al. The frequency of diagnostic errors in outpatient care. *BMJ Qual Saf.* 2014;23(9):727-31.
3. Newman-Toker DE, et al. Burden of serious harms from diagnostic error in the USA. *BMJ Qual Saf.* 2024;33(2):109-120.
4. Graber ML, et al. Diagnostic error in internal medicine. *Arch Intern Med.* 2005;165(13):1493-9.
5. Riches N, et al. The Effectiveness of Electronic Differential Diagnoses (DDX) Generators. *PLoS One.* 2016;11(3):e0148991.
6. 한국의료분쟁조정중재원. *2019년도 의료분쟁 조정중재 통계연보.* 2020 — [메디칼타임즈 보도(2020-04-23)](https://medicaltimes.com/Main/News/NewsView.html?ID=1133342).

코드: [MIT](LICENSE) · 자료: DDXPlus(CC BY 4.0) · HPO · 진료 지침(인용만) — [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md). 작성: [jammi123852](https://github.com/jammi123852)
