# 87회차 실제 자료 평가 사전 고정(결과 보기 전, 2026-12-09 03:1x KST)

기여: (1) 의사 판단 검증 정확성 — 응급실 판단 중 '재검토 필요'(최종 퇴원 진단과 다름)를 얼마나 가려내는가, 적절한 판단에 불필요한 경고를 얼마나 내는가.

## 자료·분할
- MIMIC-IV-ED 2.2 + hosp 3.1 + Note 2.2 + ECG 1.0 + Ext-PE 1.0. 허용 = DEV2·EXTPE_DEV·DEMO + SEALED_NBI(docs/UNSEAL_NBI_87.md). TEST·TEST2 봉인.
- 코호트: 응급실 진단 1순위가 PE·HF·폐렴·MI·COPD 악화인 체류(real87/cohort87.py). 환자 단위 해시(seed 87): 1/3 평가(eval87), 2/3 개발.
- 개발 분할에서 코드·규칙 점검만. 평가 분할은 코드 고정 후 한 번 실행(FULL·LIMITED 두 입력 구성). 이후 수정하면 '사후 수정'으로 따로 보고.

## 판단·정답
- 의사 판단 = 응급실 진단(단계 WORKING, 판단 시각 = 응급실 퇴실). 이유 미기재(NOT_GIVEN).
- 정답 = 같은 입원 퇴원 진단에 같은 질환 있음(CONFIRMED_AT_DISCHARGE) / 없음(NOT_AT_DISCHARGE). 입원 없는 체류는 정답 없음(분모 제외, 수 보고).
- '퇴원 진단과 다름' ≠ '당시 판단이 부적절'(연구 원칙 §5). 결과 해석에 그대로 적는다.

## 입력(판단 시각까지 이용 가능했던 것만)
- FULL: 첫 평가 활력·주호소(코드) + 응급실 활력 극값 + 검사(트로포닌 첫·최고, 나머지 최근값) + 심전도 기계 판독 + 흉부 영상 범주(CTPA·흉부 X선·CT) + 과거력·최근 시술 — real87/build_cases87.py
- LIMITED(85회차 수준): D-dimer·NT-proBNP·크레아티닌·백혈구 + CTPA.

## 시스템 출력에서 읽는 값(정의 고정)
- STAGE 축 판정(SUFFICIENT/INSUFFICIENT/CONTRADICTED/SUFFICIENT_WITH_CONFLICT/UNDETERMINABLE), 진단 기준 상태(MET/NOT_MET/UNDETERMINED), SUPPORT 축(반박 근거 유무), 대안·동반 질환 목록.
- 경고(concern) = STAGE ∈ {INSUFFICIENT, CONTRADICTED, SUFFICIENT_WITH_CONFLICT} 또는 SUPPORT 반박 근거 있음 또는 진단 기준 NOT_MET.
- 대안 적중 = NOT_AT_DISCHARGE 이면서 퇴원 진단에 5질환 중 다른 질환이 있는 체류에서, 시스템 대안·동반 목록에 그 질환이 있는 비율.

## 보고(질환별 + 전체)
- 경고율: NOT_AT_DISCHARGE 군(탐지율) vs CONFIRMED 군(불필요 경고율), 두 군 차이의 95% 부트스트랩 구간(환자 단위 2,000회).
- 진단 기준 MET 비율(두 군), 대안 적중률, 판정 불가(UNDETERMINABLE) 비율, 실행 오류 수, 체류당 처리 시간.
- FULL − LIMITED 차이(같은 체류 대응 비교).
- 좋은 결과만 고르지 않음: 모든 질환·두 입력 구성 전부 보고.

## 변경 기록(평가 분할 결과를 보기 전, 2026-12-09 04:3x) — 심사(medical-ai-reviewer BLOCK) 반영
- 1차 평가 실행(ev1)은 집계 전에 중단·무효(local_protected/invalid_ev1/). 사유: 봉인 겹침 환자 혼입(UNSEAL 정정), 시술 날짜 미래 누출.
- 코호트: NBI∩(SEALED_EXTPE_TEST·TEST·TEST2) 1,332명 제외 → 7,079 체류. 개발/평가 배정은 v1 값 유지.
- 정답: 퇴원 진단 행 0인 입원은 정답 없음. 민감도 정의(final_dz_sens: 급성 심부전 코드만·흡인성/인플루엔자 폐렴 포함·MI 410.x2 제외)를 보조로 함께 보고.
- 입력(FULL): 시술은 도착 전날까지·현재 입원 제외 · 심전도는 문구가 있을 때만 PRESENT(없음 입력 안 함), 오래된·불확실 경색 문구 제외 · 주호소의 진단명·병력 코드 입력 안 함 · 트로포닌 연속값 전부(최대 6), '<x' 결과 보존.
- 보고 추가: FULL−LIMITED 같은 체류 Δ경고율의 환자 단위 부트스트랩 95% 구간.
- 사후 추가(derive87: 간이 Geneva·트로포닌 상승/하강)는 이번 평가 결론에 쓰지 않음(사후 탐색으로만).
