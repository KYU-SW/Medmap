# 공식 진료지침 확보 목록(BASE-02 §8, 2026-11-29)

무료 공개 자료만, 결제·로그인 없음. 원문 PDF 는 로컬 `guidelines_local/`(저작권 자료 — ZIP·외부 반출 제외). SHA256: `guidelines_sha256.txt`.
위치는 PyMuPDF 문자열 검색으로 찾은 **후보 쪽**(PDF 쪽 번호)이며, BASE-03 에서 원문 대조로 확정한다(미검수).

| ID | 문서 | 상태 | 발행·판 | 출처 URL(KDIGO 공식) | SHA256 앞 12 | 관련 위치(후보) |
|---|---|---|---|---|---|---|
| KDIGO-AKI-2012 | KDIGO Clinical Practice Guideline for Acute Kidney Injury. Kidney Int Suppl 2012;2(1) | **정식 지침** | 2012-03 (vol 2 issue 1) | https://kdigo.org/wp-content/uploads/2019/01/KDIGO-2012-AKI-Guideline-English.pdf (2016/10 경로와 동일 파일) | 20db2b44ea22 | AKI·AKD·CKD 정의 표 p36("Increase in SCr by 50% within 7 days, OR … by 0.3 mg/dl within 2 days, OR Oliguria"), 병기 요약 p11, 조영제 관련 장 p9–20 후보, 메트포르민 p76·92 |
| KDIGO-AKI-AKD-2027-DRAFT | KDIGO 2027 AKI·AKD Guideline — Public Review Draft, Summary of Recommendations and Practice Points | **공개 검토 초안 — 정식 지침으로 쓰지 않음** | 표지 "DRAFT MARCH 2026" | https://kdigo.org/wp-content/uploads/2016/10/KDIGO-2027-AKI-AKD-Guideline-Public-Review-Draft-Summary-of-Recommendations-and-Practice-Points.pdf | 20659ce3bdd4 | 정의 p2·6, 소변량 p4, 약물 관리 p23–24, 조영 p21–23 (참고·변경 추적용) |
| KDIGO-CKD-2024 | KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD. Kidney Int 2024;105(4S):S117–S314 | **정식 지침** | 2024-04 | https://kdigo.org/wp-content/uploads/2026/04/KDIGO-2024-CKD-Guideline.pdf | 0b77a9e32ca6 | eGFRcr = CKD-EPI 2021(인종 항 제거) p29, GFR 범주 G3a 등 p11·20·22, 알부민뇨 A3 p11–12, 약물 관리(drug stewardship) p49–52, 메트포르민 p45·50, 조영 p32·50·56 |
| KDIGO-CKD-2024-ES | 같은 지침 Executive Summary. Kidney Int 2024;105:684–701 | 정식(요약) | 2024 | https://kdigo.org/wp-content/uploads/2017/02/KDIGO-2024-CKD-Guideline-Executive-Summary.pdf | b1bc562dab89 | 약물 p14–16 |
| KDIGO-CKD-2027-FU-DRAFT | KDIGO 2027 CKD Guideline Focused Update — Public Review Draft Summary | **공개 검토 초안** | 표지 "DRAFT OCTOBER 2026" | https://kdigo.org/wp-content/uploads/2017/02/KDIGO-2027-CKD-Guideline-Focused-Update-Public-Review-Draft-Summary-of-Recs-and-Practice-Points.pdf | dabea01f52c6 | 시스타틴 C p3 (참고) |
| NKF-CKDEPI-2021 | National Kidney Foundation, "CKD-EPI Creatinine Equation (2021)" 웹 페이지 | 공식 기관 공개 공식(식) | 접근 2026-11-29 | https://www.kidney.org/ckd-epi-creatinine-equation-2021-0 | 0b3ac0943594 | eGFR = 142 × min(Scr/κ,1)^α × max(Scr/κ,1)^−1.200 × 0.9938^Age × 1.012(여성), κ 0.7/0.9, α −0.241/−0.302 — 기존 `exp_do07_timing_cohort/lib_07.py` 구현 계수와 일치 확인 |
| (기존) KD22·CON22·FDA-MET | KDIGO 2022 당뇨-CKD, ADA·KDIGO 합의, FDA 메트포르민 라벨 | 정식(04A 에서 확보) | — | `exp_do04a_knowledge_extension/knowledge/sources.yaml` | — | 약물 안전성(메트포르민·SGLT2i·조영) — 04A 모듈 |

원 논문 Inker LA et al. NEJM 2021;385:1737–1749(KDIGO 2024 참고문헌 147)는 무료 여부 미확인 → 받지 않음(공식은 NKF 페이지로 대체).
신기능 기반 일반 약물 용량 조정 지침(KDIGO 별도 문서)은 이번에 찾지 않았다 — KDIGO 2024 CKD 4장(약물 관리)을 1차 근거로 쓴다(확인 필요: 별도 용량 지침 존재 여부).
