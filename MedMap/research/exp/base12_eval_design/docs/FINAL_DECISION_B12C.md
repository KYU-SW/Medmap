# FINAL_DECISION_B12C — 2026-12-03

## 판정: PARTIAL GO

| 항목 | 결과 |
|---|---|
| 평가 정의 분리(A·B·C) | 완료 — A(판단 시점 현재 질환)는 시점 정답이 없어 평가 불가로 제외, B·C 는 T24 로 정의(PREREG v1 + 변경 1) |
| 기존 결과와 새 정의 차이 | BASE-10B M10A 는 퇴원 시점 1회 판단 → B·C 성능으로 재계산하지 않음. BASE-10B 수치 변경 없음 |
| MIMIC-IV 3.1 인벤토리 | hosp 12표·Note 3표·ED·ECG·Ext-PE 실존, 해시 11/11 대조(공식 목록 9 SHA_OK, zip·Ext-PE 는 계산값). icu·omr·미생물 없음 |
| 승인 범위 | 사용자 결정(2026-12-03): 로컬 PhysioNet 자료 사용, 시험 자료만 개발 제외. 에이전트가 PhysioNet 자격을 직접 확인하지는 않음. MC-MED 는 조건 미확인 → 사용 안 함 |
| 개발 노출 감사 | Demo 100 · Ext-PE 15,854 · NBI 3,270 제외(봉인 폴더 미열람, NBI 는 코호트 정의로 상위 집합 제외) |
| 독립 시험군 | **확보·잠금** — 86,337명(RENAL07 미사용 보류 − 노출), 목록 해시 d7d77fd3… |
| COPD+PE | **1차 NO-GO** — 시험군 42건. 탐색 분석으로만 |
| 1차 평가 대상 | 기존 만성질환 환자의 새 AKI(시험군 양성 수백~천여 건, T24 SCr 가용 90%+) |

## 토요일까지 가능한 작업 (사용자 승인 후)

1. T24 입력 생성기(DEV 전용 가드): 검사 확장(SCr·Hb·cTnT·NT-proBNP·페리틴·철·CRP·A1c·UACR) + 이전 입원 진단(known_conditions). 시험군은 생성하지 않음.
2. DEV 표본(예: 기존 만성질환 입원 2,000건)에서 FLAT·M10A·M10B 기준선 실행 → 개선 대상 확인.
3. 개선판(새 계층, BASE-10B 무수정): AKI 기저치(이전 입원 SCr 사용·KDIGO '추정 기저치' 출처 있음) — DEV 에서만 개발·동결.
4. 시험군 1회 평가(약 28,000입원 × 방법 3~4개 — BASE-10B 처리 속도 기준 방법당 수 시간, 백그라운드).

## 추가 승인·사용자 조치가 필요한 항목

- 소형 표 다운로드(icu 소변량·omr·미생물·procedures 등): 사용자가 `powershell.exe -ExecutionPolicy Bypass -File "<WINDOWS_HOME>\Downloads\mimic_raw\dl_mimic_b12c.ps1"` 실행(아이디·비밀번호 입력 창, 임시 인증 파일 자동 삭제).
- COPD+PE 를 계속 대표 시나리오로 할지, 'CKD·HF 환자의 새 AKI' 로 바꿀지.
- Ext-PE TEST(이미 1회 소모)를 PE 탐색 평가에 '2차 사용' 으로 쓸지.

## 다음 개발 우선순위

1. T24 입력 생성 + DEV 기준선(FLAT·M10A·M10B)
2. AKI 기저치·CKD 환자 AKI 판정 개선(DEV)
3. 시험군 1회 평가(1차: 새 AKI, 같은 경고 부담)
4. (이후) 판독·주호소 변환기 — 폐렴·PE·COPD 악화 입력 확보
