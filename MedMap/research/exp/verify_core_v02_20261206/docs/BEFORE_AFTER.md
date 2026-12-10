# 수정 전후 반례 비교(같은 입력, v0.1 ↔ v0.2) — tools/before_after.py 생성

| 반례 | v0.1 | v0.2 |
|---|---|---|
| 1-1a 환자 양성 09:00 + 가족 양성 09:30 | [["Syncope", "S001", "NOT_COMPARABLE"]] | [["Syncope", "S000", "DIRECT_SUPPORT"]] |
| 1-1b 환자 양성 + 가족 음성(같은 시각) | {"flags": ["PATIENT_EVIDENCE_INSUFFICIENT", "CONFLICT_FOUND", "NEEDS_FURTHER_CHECK"], "conflict": ["Syncope"]} | {"flags": ["SUPPORT_FOUND"], "conflict": []} |
| 1-2a 확인 시각 없는 관측(판단 시점 있음) | {"flags": ["SUPPORT_FOUND"], "direct": 1} | {"flags": ["PATIENT_EVIDENCE_INSUFFICIENT", "NEEDS_FURTHER_CHECK"], "direct": 0} |
| 1-2b 시간대 혼합(판단 +09:00 · 관측 naive) | "오류 TypeError: can't compare offset-naive and offset-aware datetimes" | {"flags": ["PATIENT_EVIDENCE_INSUFFICIENT", "NEEDS_FURTHER_CHECK"]} |
| 1-3 같은 검체 100 vs 120 · 인용 120 | [["MATCH", "인용 120 mg/dL ↔ 기록 120 mg/dL"]] | [["RECORD_CONFLICT", "같은 관측(SPEC:S1)에 해소되지 않은 서로 다른 기록 [\"('LAB', 'RESULTED', 'UNKN"]] |
| 1-4a 단위 없는 기록 · 같은 수치 | [["MATCH", "인용 7 % ↔ 기록 7 "]] | [["NOT_COMPARABLE", "단위 확인 필요(인용 % / 기록 None)"]] |
| 1-4b 음성 ↔ 정상 | [["MATCH", "인용 NEG ↔ 기록 S000 NORMAL"]] | [["NOT_COMPARABLE", "'음성'과 '정상'은 검사마다 의미가 달라 같은 상태로 보지 않음(검사별 의미 확인 필요)"]] |
| 1-4c 불확실 개념 연결(HPO↔UMLS 호흡곤란) | [["MATCH", "기록 S000 PRESENT (연결 UNCERTAIN_LINK)"]] | [["NOT_COMPARABLE", "상·하위 또는 불확실한 개념 연결만 있음(['UNCERTAIN_LINK']) — 사실 일치로 판정하지 않음"]] |
| 1-5 같은 근거·배제 단계 | {"flags": ["SUPPORT_FOUND"], "stage_review": "출력 없음"} | {"flags": ["SUPPORT_FOUND"], "stage_review": ["REVIEW_REASON_FOR_EXCLUSION"]} |
| 1-6a 'Family history of DVT in her father' | [["History of deep vein thrombosis", "PATIENT"]] | [["History of deep vein thrombosis", "FAMILY"]] |
| 1-6b 'CT pending' | [] | ["CT"] |
| 2 기준 연결부 입력(가설 언급·가족력 포함 문장) | {"observations": [], "as_of": "2150-03-10T10:00:00+00:00"} | {"observations": [], "as_of": "2026-01-01T10:00:00+00:00", "withheld": [{"oid": "N1:000", "reason": "판단 대상 질환의 언급(가설) — 환자 관측으로 전달하지 않음"}, {"oid": "N1:001", "reason": "환자 본인 관측 아님"}]} |
