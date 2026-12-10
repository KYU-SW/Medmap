# 지침 원문 받기(인용 대조 시험용 — 저작권으로 패키지 미포함)
`knowledge/sources_b09.yaml` 의 local_text 이름으로 `sources_local/` 에 둔다. PDF 는 PyMuPDF 로 쪽 표시([[PAGE n]])를 넣어 텍스트로 바꾼다(BASE-09 방식).
| 파일 | 원문 | 받는 방법 |
|---|---|---|
| GOLD2026_pocket.txt | GOLD Pocket Guide 2026 v1.1 | goldcopd.org PDF(sha256 eeae84de…) |
| ESC_PE2019.txt | ESC 2019 PE | archive-ouverte.unige.ch/unige:137278 PDF(sha256 0a337014…) |
| UDMI4_2018.txt | Fourth UDMI | sfmu.org/upload/definition_IDM2019.pdf(sha256 13080bf8…) |
| ATSIDSA_CAP2019.txt | ATS/IDSA CAP 2019 | Europe PMC REST PMC6812437 fullTextXML → 태그 제거(sha256 XML cf6cf99d…) |
| ADA2026_S2.txt | ADA 2026 Section 2 | PMC12690183 — 브라우저 렌더링 본문(innerText) 저장(자동 다운로드 차단) |
| HF_UNIVDEF_REVIEW2022_PMC9254673.txt | 심부전 보편 정의 리뷰 | PMC9254673 — 브라우저 렌더링 본문 |
| WHO_FERRITIN2020_ExecSummary.txt | WHO 페리틴 2020 요약 | NCBI Bookshelf NBK569877 — 브라우저 렌더링 본문 |
| NCI_PDQ_NSCLC.txt | NCI PDQ NSCLC | cancer.gov — 브라우저 렌더링 본문 |
| KDIGO-2024-CKD-Guideline.txt | KDIGO CKD 2024 | kdigo.org PDF → 텍스트 |
렌더링 본문은 날짜에 따라 바뀔 수 있다 — 인용 대조가 실패하면 원문 판본 차이부터 확인.
