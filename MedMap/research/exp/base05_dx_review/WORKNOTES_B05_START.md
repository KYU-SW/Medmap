# BASE-05 착수 메모(2026-11-30, 71회차 — 사용 한도로 중단, 코드 수정 없음)

## 확인된 BASE-04 잔여 결함 위치(코드 읽기로 확인, 재현 스크립트 미작성)
1. 첫 크레아티닌만 비교: `base04_lab_interp/avail/avail_core_b04.py` subject_stages — `t0 = idx[0]["t"]`(두 곳). ED24 안 이후 지표 크레아티닌의 48h·7일 비교를 보지 않음. (엔진 쪽 `renal_interp.scr_criteria` 는 7일 창 안 모든 지표를 봄 — 결함 아님)
2. 급격한 변화 중 CKD G 평가 가능: 같은 파일 `g_ok = egfr_any and steady` — steady = 365일 안 이전 값 존재일 뿐, 값 변화 확인 없음. 수정안: `renal_interp.steady_state` 재사용(ABSENT 일 때만 G 평가 가능).
3. A~D 전체 기록 vs 판단 시점: `st = {"A","B","C","D"}` 가 틀(frame) 무관 전체 기록 기준. 수정안: 틀 안 A~D + 전체 기록 ALLREC_ 키 분리.
4. 전해질 하나 이상 vs 전체: GROUPS ELECTROLYTES 의 F = any. 수정안: ANY 와 ALL4 분리.
5. eGFR 원본 기록 vs 해석 가능: 그룹 E 는 B(단위 불명 포함) 기준, EGFR_REPORTED 는 RESULTED 기준 — 이름 혼동. 수정안: RECORD_IN_FRAME / NUMERIC_INTERPRETABLE / LOWER_BOUND_ONLY('>60') 분리.
6. 사건 ID 부분 문자열: `base04_lab_interp/engine_b04.py` assess_b04 `any(e.event_id in str(x) for x in ps)` → 정확 일치로.
7. CX06·CX08: `engine_b04.separate_hypothesis_states` 는 직접 hyp 전제 상태만 잡고 sev:·risk: 결론은 제외. 수정안: 가설 의존 상태를 전이적으로 계산(모든 생성 규칙이 가설 의존 전제를 가지면 오염) + sev:·risk: 도 근거 기반 상태로 치환, do: 만 유지. 출력 층에 발화 규칙 의존 추적(간접 자기 지지 검출) 추가.

## 실데이터 표기(공개 release 본 unit_strings·qualitative_terms 확인)
- EGFR 단위 <none> 58,854행 · mL/min/1.73m2 1,668행. 현재 단위 없음 → UNIT_UNKNOWN(bound 정보도 버림). 안: '>60' = 하한(<60 아님, G1·G2 구분 불가). 단위 없음 수용은 정책 스위치(기본 꺼짐, 사용자 확인 필요).
- UPCR 'Ratio' 1,022행 · mg/mg 1,992행. 'Ratio' 는 질량/질량 vs 질량/몰 미확인 → 변환 안 함 유지.
- 요단백 딥스틱(mg/dL): NEG·TR·30·100·300 외에 10·15·20·25·50·70·75·150·200·500·600·>300·>=300·>600 존재 — 척도 근거 없는 숫자는 UNINTERPRETABLE 유지 검토, 하한 표기 처리 결정 필요.
- 요혈액 딥스틱: NEG·TR·SM·MOD·LG·LGE·MO·L·1.020·___ — LGE 추가 검토, MO·L·1.020 은 의미 미확인.

## 설계안(미구현): exp/base05_dx_review/
dx_review(진단별 13항목) · finding_contrast(소견 A~H) · evidence_deps(원본→파생→규칙→판단, 정확 ID, 독립 원본 수) · differential(필요 시 1~3, AKI·CKD 공존) · info_needs(목적별 6분류, 안전성 분리) · timeline(시점별 재검토·변화 원인) · contract(12절 출력) · 합성 15사례·변이·회귀 · 선행연구 표 · BASE-06/07 계획 · ZIP.
모두 기존 엔진(engine_b04.run → E3.assess) 결과 위 보고 층. 새 엔진 없음.
