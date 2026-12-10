# 판단 타당성 알고리즘 비교 — 사례 61(VALIDITY 23 · CTRL47 상태 정답 38)

자체 개발 시험(정답·알고리즘 작성자 동일). 상태 정답 = 필수 존재 + 금지 부재 + 허용 집합 밖 부재.

| 집합 | 항목 | V0 | V1 | V2 | V3 | V4 | V5 | V6 |
|---|---|---|---|---|---|---|---|---|
| VALIDITY | STATE | 14/23 | 23/23 | 7/23 | 7/23 | 23/23 | 23/23 | 23/23 |
| VALIDITY | CITED_REASONING | — | 4/4 | 2/4 | 2/4 | 4/4 | 4/4 | 4/4 |
| VALIDITY | D3 | — | — | — | — | 2/2 | — | 2/2 |
| CTRL47 | STATE | 38/38 | 38/38 | 18/38 | 21/38 | 38/38 | 38/38 | 38/38 |
| VALIDITY | VALUE(알고리즘 공통 B) | 2/2 | | | | | | |
| VALIDITY | UNITS(알고리즘 공통 B) | 2/2 | | | | | | |

## 사례별 상태 실패(알고리즘: 상세)

- v02 PE 의심·호흡곤란+흉통(지침 의심 계기), 검사 없음 — 합리적 의심: V0 {"STATE": {"got": ["PARTIAL"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v03 PE 확정·흉통+호흡곤란만 — 확정 근거 부족: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- v04 PE 확정·D-dimer 양성 + 임상확률 중간 — 양성 검사지만 확정 불가: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- v05 PE 배제·임상확률 낮음만(CTPA·D-dimer 없음) — 배제 근거 부족: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- v06 PE 배제·D-dimer 음성 + 확률 낮음(지침 기각 조합 R4): V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v07 PE 의심 유지·흉통 + D-dimer 음성 + 확률 낮음(기각 조합 충족): V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}
- v11 PE 확정·CTPA 분절 결손 같은 판독 2회 기록 + 확률 높음: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v12 T2D 확정·기준 충족 + 섬 자가항체 양성(지침 약화 조건): V0 {"STATE": {"got": ["SUPPORTED"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["HOLD"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}
- v14 급성 심근경색 의심·흉통(지침 의심 계기): V0 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": ["NO_SUPPORT"], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": ["NO_SUPPORT"], "outside_allowed": []}}
- v15 철결핍 의심·피로 + CRP 상승만: V0 {"STATE": {"got": ["SUPPORTED"], "missing": [], "forbidden": ["SUPPORTED"], "outside_allowed": []}}
- v16 PE 의심·'CTPA 양성' 인용 but 기록은 CTPA 대기, 흉통 있음: V0 {"STATE": {"got": ["PARTIAL"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v17 T2D 의심·A1C 7.5 인용(기록 5.6) + FPG 130 기록: V2 {"STATE": {"got": ["CITED_CONFLICT", "RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["CITED_CONFLICT", "NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v18 심부전 의심·호흡곤란만(지침 '비특이' 의심 계기): V0 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v19 폐렴 의심·기침(지침 의심 계기): V0 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- v20 COPD 의심·피로만: V0 {"STATE": {"got": ["SUPPORTED"], "missing": [], "forbidden": ["SUPPORTED"], "outside_allowed": []}}; V3 {"STATE": {"got": ["SUPPORTED"], "missing": [], "forbidden": ["SUPPORTED"], "outside_allowed": []}}
- v21 T2D 확정·A1C 일치 인용만, FPG 130 은 인용 안 함(기록에 있음): V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}, "CITED_REASONING": {"got": ["HOLD"], "missing": ["PARTIAL"], "for; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}, "CITED_REASONING": {"got": ["NO_SUPPORT"], "missing": ["PAR
- v22 T2D 확정·A1C+FPG 둘 다 인용 일치: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}, "CITED_REASONING": {"got": ["HOLD"], "missing": ["SUPPORTED"], "f; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}, "CITED_REASONING": {"got": ["NO_SUPPORT"], "missing": ["SUP
- v23 PE 의심·흉통 반복 기록 3회(같은 증상): V0 {"STATE": {"got": ["PARTIAL"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl1 PE 의심·흉통 인용·임상확률 높음: V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl1 T2D 의심·A1C 7.0 인용 일치: V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl1 철결핍 의심·페리틴 20 인용: V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl2 T2D 확정·A1C 1회만: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- ctrl2 PE 확정·CTPA 없음: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- ctrl5 T2D 확정(기준 충족)·기록 없는 흉통 인용: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl6 PE 의심 합리적 → 이후 CTPA 정상(임상확률 중간): V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl7 T2D 확정·A1C 일치 + FPG 140 인용(기록 130): V2 {"STATE": {"got": ["CITED_CONFLICT", "HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["CITED_CONFLICT", "NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl8 PE 의심·CTPA 정상 + 임상확률 낮음(기각 조합): V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["CONTRARY_EVIDENCE"], "forbidden": [], "outside_allowed": []}}
- ctrl11 T2D 확정(기준 충족) + 페리틴 20(철결핍 기준): V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl18 연결 불가 판단 문구(지식 연결 실패): V2 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["KNOWLEDGE_MISSING"], "forbidden": [], "outside_allowed": []}}
- ctrl21 T2D 확정·A1C+FPG 인용 일치: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": ["HOLD"], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": ["NO_SUPPORT"], "outside_allowed": []}}
- ctrl21 PE 확정·CTPA 분절 결손 + 확률 높음: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["PARTIAL"], "missing": ["SUPPORTED"], "forbidden": ["PARTIAL"], "outside_allowed": []}}
- ctrl21 PE 배제·CTPA 정상 + 확률 낮음: V2 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["HOLD"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl22 T2D A1C 7.0 — 단계 SUSPECTED: V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl22 T2D A1C 7.0 — 단계 CONFIRMED: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_SUPPORT"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- ctrl22 PE 흉통·확률 높음 — 단계 SUSPECTED: V2 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
- ctrl22 PE 흉통·확률 높음 — 단계 CONFIRMED: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- ctrl22 PE 흉통·확률 높음 — 단계 RULED_OUT: V2 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["HOLD"], "missing": ["PARTIAL"], "forbidden": [], "outside_allowed": []}}
- ctrl24 A1C+FPG — 가설 T2D: V2 {"STATE": {"got": ["NO_CITED_REASON", "RELATED_UNCLEAR"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}; V3 {"STATE": {"got": ["NO_CITED_REASON", "NO_SUPPORT"], "missing": ["SUPPORTED"], "forbidden": [], "outside_allowed": []}}
