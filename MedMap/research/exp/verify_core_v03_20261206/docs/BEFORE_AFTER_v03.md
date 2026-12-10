# v0.2 ↔ v0.3 수정 전후(같은 입력)

| 반례 | v0.2 | v0.3 |
|---|---|---|
| 1-1 판단 시각 없음 + 직접 관계 + 인용 | {"flags": ["TIME_UNVERIFIED", "SUPPORT_FOUND"], "cited": ["MATCH"]} | {"flags": ["TIME_UNVERIFIED", "RELATION_FOUND_TIME_UNVERIFIED", "NEEDS_FURTHER_CHECK"], "cited": ["TIME_UNVERIFIED"]} |
| 1-2 제품 검사: 09:00 채취·확인 시각 없음·10:00 판단 | {"labs_sent_to_BASE10B": 1} | {"labs_sent_to_BASE10B": 0} |
| 1-3 같은 시각 다른 검체 HbA1c 2개(다른 시점 반복 아님) | {"criteria_state": "UNDETERMINED"} | {"criteria_state": "UNDETERMINED"} |
| 1-3b 같은 시각 다른 검체 HbA1c 7.0·7.0(값 같음 — 상충 아님, 다른 시점 아님) | {"criteria_state": "MET"} | {"criteria_state": "UNDETERMINED"} |
| 2-4 가설 2개·대상 미지정 | {"status": null, "reviewed": "폐색전증"} | {"status": "TARGET_HYPOTHESIS_REQUIRED", "reviewed": null} |
