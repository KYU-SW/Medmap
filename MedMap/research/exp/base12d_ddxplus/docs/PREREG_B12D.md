# BASE-12D 사전 등록 — DDXPlus 감별 성능 보강(증거 연결·증상 기반 의심 경로·BASD 후보 생성)과 복합질환 합성 평가 (2026-12-03, holdout A·B 채점 전 작성)

> 자료 상태: DDXPlus 학습 자료 holdout(합성 라벨, 개발 자료). 시험·검증 분할·봉인 폴더 미사용. MIMIC 자료 미사용(BASE-12C 병행 세션 범위). 외부 LLM API 미사용. BASD 재학습 없음(BASE-11 가중치·추론 포획 결과 재사용).
> 지식·코드 해시: `logs/knowledge_hash_before_eval_*.txt`(채점 전 기록). 스모크(코드 동작 확인)에 holdout B 9행을 봤고 그 뒤 규칙·대응표를 바꾸지 않는다.

## 1. 증거 연결(대응표 v1, `knowledge/evidence_map_b12d.yaml`)
- 223개 증거 각각을 문항 의미로만 ① 기존 MedMap 관찰 코드(EXISTING) ② 새 어휘 B12D:*(NEW) ③ 대응 없음(NOT_MAPPED, 사유)으로 분류. 정답 라벨·질환별 증상 표(release_conditions.json) 미참조.
- 'A 또는 B' 혼합 문항은 좁은 코드에 붙이지 않는다(E_67·E_89·E_174·E_175·E_217·E_13). 양성 증거만 입력(목록에 없는 증거 = 모름).
- 감사표: `tools/evmap_audit_b12d.py` → `outputs/evidence_map_audit_b12d.{csv,md}`.

## 2. 방법
- D(BASE-10B 원본) · E(BASE-11 수정판) · F(BASE-11 복합질환): BASE-10A 대응 12개 증거만 — BASE-11 그대로.
- R0 = E + 대응표 v1 중 기존 관찰 코드로 가는 증거(새 규칙 없음) → **증거 연결 효과**(R0 − E).
- R1 = R0 + 증상 기반 의심 규칙(`knowledge/suspicion_b12d.yaml`) → **규칙 효과**(R1 − R0).
- F1 = R1 위 복합질환 검토(combo_b11 코드·지식 그대로).
- H1 = R1 후보 집합 그대로, 순서만 BASD 순위로(묶음 안 동률 해소) → **BASD 순서 효과**(H1 − R1). 후보 집합·보류는 R1 과 같다.
- H2 = R1 + BASD 후보 생성: BASD 49질환 순위 상위 3 안에 든 공통 7조건 중, 규칙 엔진 의심 상태가 INFO_NEEDED(일부 근거 관측·나머지 미확인)인 질환만 tier 3 으로 추가(WEAK·반박·근거 없음은 추가하지 않음), 순서 = tier → BASD 순위 → **BASD 후보 생성 효과**(H2 − H1). 상위 3 은 고정(조정 안 함).
- 확정 판정(진단 기준 충족 = tier 1)은 모든 방법에서 기존 규칙 엔진 그대로. 확률·가중치 없음. 참고: B_BASD(외부, BASE-11 포획) · MODEL_k10(BASE-11 값 인용).

### 2-1. 증상 기반 의심 규칙(0점 4질환, 원문 인용 자동 대조 — 전부 VERIFIED)
| 질환(MedMap) | 규칙 | 출처(원문) | 등급 |
|---|---|---|---|
| 급성 심근경색 | 흉부 불편감 + 상지·턱·명치 불편감 조합 | UDMI4 2018 'Possible ischaemic symptoms include various combinations of chest, upper extremity, mandibular, or epigastric discomfort…' | OPERATIONAL(비특이 — 원문도 명시) |
| 폐렴 | (발열 또는 오한) + 기침 | Prim Care 2018 'A diagnosis of pneumonia should be considered in patients presenting with acute onset fever or chills and cough.' (교과서형 리뷰 — ATS/IDSA 2019 는 증상 기준을 다루지 않음) | OPERATIONAL(급성 발병 미확인) |
| 심부전 | 밤에 숨참으로 깨는 발작 / 호흡곤란 + 누우면 악화·앉으면 완화 | KSHF 2019 급성 심부전 지침 'AHF symptoms include orthopnea and paroxysmal nocturnal dyspnea as typical symptoms of congestion' | OPERATIONAL(객관 근거 없음) |
| 철결핍성 빈혈 | 창백 + (피로·어지럼·호흡곤란·두근거림·오한 중 1개) | EHA HemaSphere 2024 Recommendation 2.a 증상·징후 목록 | OPERATIONAL(조합 운영 정의) |
- 반대 근거(표시만, 상태 불변): 심근경색 — 깊은 숨·움직임에 심해지는 통증(UDMI4 'not … affected by movement').

## 3. 평가 대상 정합(채점 전 결정)
- 새 질환 개념을 만들지 않는다(출처로 뒷받침되는 원인 미상 빈혈·급성 폐부종 증상 기준을 확보하지 못함 — NCBI StatPearls 접근 차단(reCAPTCHA), 우회하지 않음).
- Anemia ↔ MM:IRON_DEFICIENCY_ANEMIA = **부분 대응**(DDXPlus 빈혈은 원인 무관 — 철결핍성은 그 일부). Acute pulmonary edema ↔ MM:HEART_FAILURE = **부분 대응**(급성 폐부종 ⊂ 급성 심부전 ⊂ 심부전, KSHF 표 7 하위형). Possible NSTEMI/STEMI ↔ MM:MYOCARDIAL_INFARCTION = 근접 대응('가능' 라벨). BASE-11 과 같은 대응.
- 보고: 질환별 표에 대응 수준 표시. 요약은 7조건 전체와 '완전 대응 4조건(PE·폐렴·COPD 악화·폐 신생물)'을 따로. 부분 대응 질환 숫자를 완전 대응처럼 쓰지 않는다.

## 4. 평가 자료·절차
- 개발: holdout A(BASD 조기 종료 검증용, 102,532명)에서 공통 7조건 × 200 + 그 밖 400(seed 20261203) — 코드 동작·출력 확인용. 결과를 보고 규칙을 바꾸면 버전·실행 번호를 바꾸고 기록.
- 보고: holdout B = BASE-11 비교 표본 그대로(`~/medmap_b11_external/data/compare_sample.csv` 1,800 · 공통 입력 1,545). 두 조건: 공식 입력(환자 전체 증거 — MedMap 은 대응표로 읽을 수 있는 것만) / 공통 입력(BASE-10A 12개 증거만 — 모든 방법 동일, BASD 포획도 같은 입력). 실행 번호 `b12d_r1`. 결과를 본 뒤 바꾸면 `b12d_r2` 로 다시(이전 결과 보존).
- 지표(BASE-11 채점 함수 그대로 재사용): 대상 환자 상위 1·2·3 포함(MedMap 은 묶음 동률 기대값·비관값), 보류율(대상 환자 후보 0), 그 밖 환자 경고율(상위 k 에 7조건 하나라도, k=1·2·3), 대상 환자 다른 공통 질환 경고(k=3), 환자당 후보 수, 질환별 상위 1·3. 같은 k 에서 비교(같은 경고 부담 비교는 그 밖 환자 경고율을 함께 제시).
- D·E·F 는 새로 실행해 BASE-11 예측 파일과 일치 확인(불일치 시 중단).

## 5. 복합질환 합성 평가(생성 규칙 — 규칙 작성과 독립, 채점 전 고정)
- 원천: holdout B 풀(`compare_pool_holdoutB.csv`)에서 BASE-11 비교 표본 행 제외, seed 20261204.
- 기존 질환 K ∈ {COPD, 심부전, CKD, 제2형 당뇨병}(기록된 확진 — known_conditions) + 해당 DDXPlus 병력 증거(E_123·E_106·E_113·E_69)를 토큰에 추가.
- 양성: 새 질환 N ∈ 공통 7조건 환자 행(N 의 DDXPlus 라벨 = 생성기 정답). 제외 쌍: (COPD, COPD 악화)·(심부전, 급성 폐부종) — 기존 질환 악화라 '새 질환' 아님. 26쌍 × 25명.
- 음성: K + 공통 7조건 밖 환자 100명씩(K마다) · (COPD + COPD 악화 환자 50) · (심부전 + 급성 폐부종 환자 50).
- 지표: 새 질환 후보 포함률(어느 순위든)·상위 3 포함(기대값), 잘못된 경고율(후보 중 정답·기존 질환·기존 질환의 악화 개념(COPD→COPD 악화) 밖 7조건 개념이 하나라도), 환자당 후보 수. 생성 결과 1,150건(양성 650·음성 그 밖 400·음성 악화 100) — 채점 전 기록. 방법 D·E·F(12개 증거)·R1·F1(대응표 v1). 모든 방법에서 기존 질환 개념은 후보에서 제외.
- BASE-11 합성 사례 45개는 BASE-11 기대값 그대로 R1·F1 계층(합본 지식)에서 다시 실행해 결과 변화를 보고.
- 합성 자료 결과 — 실제 환자 성능 아님, 타 논문 대비 우월 주장 안 함.

## 6. 하지 않는 것
결과 본 뒤 규칙·대응표·대응 수준·분모 변경(바꾸면 새 실행 번호) · 보류 제외 성능만 보고 · 부분 대응을 완전 대응처럼 · BASD 재학습·공식 코드 수정·가중치 배포 · 다른 분할(논문 시험 분할) 수치와 같은 분할처럼 비교 · commit/push.
