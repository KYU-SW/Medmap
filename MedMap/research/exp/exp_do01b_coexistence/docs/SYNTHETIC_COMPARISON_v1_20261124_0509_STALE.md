> **이전 판(보존용, 2026-11-24 05:09 생성).** 05:20 의 M4 정의 수정(소견만 덮개) 이전 결과라 M4 열이 현재 코드와 다르다(예: S11, relations 분포). 현재 판은 `SYNTHETIC_COMPARISON.md`.

# EXP-DO-01B 합성 비교 (지식: SYNTHETIC_FIXTURE) — 논리 검증, 성능 아님

- 사례 11개는 설계 의도를 시험하려고 만든 합성 사례다.
- '합성 기대'는 설계상 바라는 동작이며 임상 정답이 아니다.
- M0 는 DisMech 지식만, M1·M3 는 같은 지식(위 출처)을 쓴다.

## 비교 A — 같은 증거·같은 지식(M0/M1/M3/M4)

- M4 = parsimonious covering 최소 덮개(선행기술 대표, `docs/PRIOR_ART.md` P5).
- Noisy-OR 은 출처 있는 확률 매개변수가 없어 NOT_APPLICABLE 이다.

| 사례 | 설명 | 합성 기대 | M0 | M1 | M4(PCT) | M3 |
|---|---|---|---|---|---|---|
| S01 | 공유 소견만(호흡곤란+저산소), 구별 근거 미확인 — 01A F1 형 | UNDETERMINED | NO_SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S02 | 공유 소견 + 하지 증상(구별 관계, 합성) | REVIEW | NO_SIGNAL | SIGNAL | SIGNAL | COEXISTENCE_REVIEW |
| S03 | 빈맥+빈호흡(악화 범위), 구별 근거 전부 음성 — 01A F5 형 | NO_REVIEW | SIGNAL | NO_SIGNAL | NO_SIGNAL | NO_ADDITIONAL_SIGNAL |
| S04 | 빈맥+빈호흡, 구별 근거 미확인 | UNDETERMINED | SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S05 | 빈맥 + D-dimer 이상 | REVIEW | SIGNAL | SIGNAL | SIGNAL | COEXISTENCE_REVIEW |
| S06 | 객혈(지지만, 구별 관계 없음), 구별 근거 음성 | UNDETERMINED | SIGNAL | SIGNAL | SIGNAL | HOLD_INSUFFICIENT_EVIDENCE |
| S07 | 일반 흉통 + 기침(지식 없음) | UNDETERMINED | NO_SIGNAL | NO_SIGNAL | HOLD | HOLD_MISSING_INFORMATION |
| S08 | 같은 원천 기록의 D-dimer·하지 증상 | REVIEW | HOLD | SIGNAL | SIGNAL | COEXISTENCE_REVIEW |
| S11 | 과거 VTE(위험인자) + D-dimer 미측정 | UNDETERMINED | NO_SIGNAL | SIGNAL | SIGNAL | HOLD_MISSING_INFORMATION |
| S09 | 호흡곤란만, 구별 근거 전부 음성 | NO_REVIEW | NO_SIGNAL | NO_SIGNAL | NO_SIGNAL | NO_ADDITIONAL_SIGNAL |
| S10 | D-dimer 결과 대기(시점 이후) | UNDETERMINED | HOLD | HOLD | NO_SIGNAL | HOLD_MISSING_INFORMATION |

설계 의도와 논리 일치 수(11개 중): M0 3, M1 6, M4 6, M3 11
- 이 수는 합성 사례를 만든 사람의 의도와 맞는지일 뿐이다. 성능·우월성 근거가 아니다.
- M3 는 이 의도에 맞춰 설계됐으므로 일치는 순환적이다.

## 비교 B — 01A C1·C2 원 적용 조건 유지(T1, PE 임상 의심 시점)

| 사례 | C1 Geneva+D-dimer | C2 COPD-PE 예측인자 |
|---|---|---|
| S01 | HOLD | HOLD |
| S02 | HOLD | HOLD |
| S03 | HOLD | HOLD |
| S04 | HOLD | HOLD |
| S05 | SIGNAL | HOLD |
| S06 | HOLD | HOLD |
| S07 | HOLD | HOLD |
| S08 | SIGNAL | HOLD |
| S11 | HOLD | HOLD |
| S09 | HOLD | HOLD |
| S10 | HOLD | HOLD |

- HOLD = 원 규칙의 입력 부족·적용 불가다. 실패가 아니다.
- C1 은 D-dimer 가 없으면 보류하고, C2 는 부동 자료가 없어 NO_SIGNAL 이 구조적으로 불가하다.

---

# EXP-DO-01B 합성 비교 (지식: RELATIONS_YAML) — 논리 검증, 성능 아님

- 사례 11개는 설계 의도를 시험하려고 만든 합성 사례다.
- '합성 기대'는 설계상 바라는 동작이며 임상 정답이 아니다.
- M0 는 DisMech 지식만, M1·M3 는 같은 지식(위 출처)을 쓴다.

## 비교 A — 같은 증거·같은 지식(M0/M1/M3/M4)

- M4 = parsimonious covering 최소 덮개(선행기술 대표, `docs/PRIOR_ART.md` P5).
- Noisy-OR 은 출처 있는 확률 매개변수가 없어 NOT_APPLICABLE 이다.

| 사례 | 설명 | 합성 기대 | M0 | M1 | M4(PCT) | M3 |
|---|---|---|---|---|---|---|
| S01 | 공유 소견만(호흡곤란+저산소), 구별 근거 미확인 — 01A F1 형 | UNDETERMINED | NO_SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S02 | 공유 소견 + 하지 증상(구별 관계, 합성) | REVIEW | NO_SIGNAL | NO_SIGNAL | HOLD | HOLD_MISSING_INFORMATION |
| S03 | 빈맥+빈호흡(악화 범위), 구별 근거 전부 음성 — 01A F5 형 | NO_REVIEW | SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S04 | 빈맥+빈호흡, 구별 근거 미확인 | UNDETERMINED | SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S05 | 빈맥 + D-dimer 이상 | REVIEW | SIGNAL | NO_SIGNAL | HOLD | HOLD_MISSING_INFORMATION |
| S06 | 객혈(지지만, 구별 관계 없음), 구별 근거 음성 | UNDETERMINED | SIGNAL | SIGNAL | SIGNAL | COEXISTENCE_REVIEW |
| S07 | 일반 흉통 + 기침(지식 없음) | UNDETERMINED | NO_SIGNAL | NO_SIGNAL | HOLD | HOLD_MISSING_INFORMATION |
| S08 | 같은 원천 기록의 D-dimer·하지 증상 | REVIEW | HOLD | NO_SIGNAL | HOLD | HOLD_MISSING_INFORMATION |
| S11 | 과거 VTE(위험인자) + D-dimer 미측정 | UNDETERMINED | NO_SIGNAL | SIGNAL | SIGNAL | HOLD_MISSING_INFORMATION |
| S09 | 호흡곤란만, 구별 근거 전부 음성 | NO_REVIEW | NO_SIGNAL | NO_SIGNAL | NO_SIGNAL | HOLD_MISSING_INFORMATION |
| S10 | D-dimer 결과 대기(시점 이후) | UNDETERMINED | HOLD | HOLD | NO_SIGNAL | HOLD_MISSING_INFORMATION |

- '합성 기대' 열은 합성 픽스처의 관계 의미로 정한 것이다. 실제 지식(relations.yaml)에서는 관계가 다르다.
  - 예: 좌우 구분 없는 하지 증상은 구별 근거가 아니다(R036).
  - 예: 객혈은 추가 검토 근거다(R035).
  - 따라서 일치 수를 세지 않는다.
- M0 판정 분포: {'NO_SIGNAL': 5, 'SIGNAL': 4, 'HOLD': 2}
- M1 판정 분포: {'NO_SIGNAL': 8, 'SIGNAL': 2, 'HOLD': 1}
- M4 판정 분포: {'NO_SIGNAL': 5, 'HOLD': 4, 'SIGNAL': 2}
- M3 판정 분포: {'HOLD_MISSING_INFORMATION': 10, 'COEXISTENCE_REVIEW': 1}

## 비교 B — 01A C1·C2 원 적용 조건 유지(T1, PE 임상 의심 시점)

| 사례 | C1 Geneva+D-dimer | C2 COPD-PE 예측인자 |
|---|---|---|
| S01 | HOLD | HOLD |
| S02 | HOLD | HOLD |
| S03 | HOLD | HOLD |
| S04 | HOLD | HOLD |
| S05 | SIGNAL | HOLD |
| S06 | HOLD | HOLD |
| S07 | HOLD | HOLD |
| S08 | SIGNAL | HOLD |
| S11 | HOLD | HOLD |
| S09 | HOLD | HOLD |
| S10 | HOLD | HOLD |

- HOLD = 원 규칙의 입력 부족·적용 불가다. 실패가 아니다.
- C1 은 D-dimer 가 없으면 보류하고, C2 는 부동 자료가 없어 NO_SIGNAL 이 구조적으로 불가하다.
