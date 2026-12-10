# 1. 기존 기술 재사용 목록 (81회차, 2026-12-06)

판정 기준: **코드 확인** = 이번에 파일을 열어 함수 본문을 읽었거나 실제 호출해 실측함 · **이름만 확인** = 함수 목록만 봄(구현 완료로 판정 안 함) · **미확인** = 이번에 열지 않음.
판정: 재사용 = 수정 없이 import · 일부 수정 = 코어에서 감싸거나 보정 · 미구현 = 기존 코드에 없음.
엔진 경로 약어: `FP` = `exp/b19fp_engine_20261206`, `B10` = `exp/base10b_general`, `PRD` = `~/medmap-worktrees/cdss-integration`.

## A. 의료정보 추출

| 기술 | 위치·함수 | 입력→출력 | 확인 | 실측·결함 | 제품 연결 | 판정 · 이번 사용 |
|---|---|---|---|---|---|---|
| 개념 추출·동의어 정규화 | FP `extract/extractor_b19.py` `extract()` · `lexicon()` · `Ev` | 영문 문장 → Ev(cid·type·assertion·temporality·experiencer·dx_status·span·수치·단위·lab_group) | 코드 확인 + 실측 | 'shortness of breath' 단독이면 다의(AMBIGUOUS) 처리. 후보 3개가 어휘 체계만 다른 같은 의미 | 없음(제품은 시연 어휘 `consult/lexicon.js` 24개) | 일부 수정 — `vcore/record.py` 가 그대로 호출하고, 같은 의미 다의 후보는 연결함(`kbx.same_meaning`) |
| 긍정·부정·불확실 | 같은 `extract()` assertion | PRESENT/ABSENT/UNCERTAIN/HISTORICAL/CONDITIONAL/NOT_PATIENT | 실측 | 'Denies fever' → ABSENT 정상. **'No evidence of malignant neoplasm' 은 부정형 개념 하나로 PRESENT 처리** | 없음 | 일부 수정 — 부정형 개념은 제외 사유를 기록(`NEGATED_CONCEPT`) |
| 환자 본인/타인 구분 | 같은 experiencer | PATIENT/FAMILY | 실측 | 'Mother had breast cancer' → FAMILY 정상 | 없음 | 재사용(`subject`) |
| 과거력/현재 | 같은 temporality | CURRENT/PAST | 실측 | 'Medical History: hypertension' 은 CURRENT 로 나옴 | 없음 | 일부 수정 — 같은 줄 앞 병력 제목이면 PAST(`HIST_HEAD_RX`) |
| 관찰 시점 | `extract(available_at)` 인자 | 문서 단위 시각만 | 코드 확인 | 문장 안 시각 해석 없음 | 제품 Obs·Lab 에 at·available_at 있음 | 재사용 — 관측마다 observed_at·available_at 필드 |
| 검사 수치·단위 | FP `extract/labs_b19.py` `interpret()` · `text_lexicon()` · `groups()` | 값·단위·기준범위 → NORMAL/ABNORMAL_*·UNKNOWN·PENDING | 코드 확인 + 실측 | **'D-dimer 1200 ng/mL.' → 단위 'ng/ml.'(마침표 포함)로 추출, 판정 UNKNOWN:UNIT_INCOMPATIBLE(원인이 마침표인지 확인 필요).** 단위 변환 없음(기준 범위 있어야 판정) | 제품 Lab 에 ref 있음 | 일부 수정 — 저장 단위의 끝 마침표 정리(판정은 기준 범위로만), 다른 단위끼리는 '비교 불가' |
| 검사 결과·시행 상태 | `qual_state()` · `qualitative()` | 정성 결과(QPOS·QNEG·PENDING_TEXT…) | 코드 확인 | **'CT pending' 은 개념 추출 안 됨.** 'Troponin was negative' 는 ABSENT(미시행인지 음성인지 구분 없음) | 없음 | 일부 수정 — test_status(RESULTED/PENDING/NOT_DONE) 분리, 검사의 ABSENT 는 음성 결과(QNEG)로 |
| 비임상 표현·제목 제거 | FP `engine_b19.GENERIC_SEEDS`(9개) | 일반어 후보 씨앗 제외 | 코드 확인 | 감사에서 'Medical History'·'Abnormal'·'Unmarried' 가 설명 부족 소견으로 들어감 | 없음 | 미구현 → 코어에서 **표시만**(의미 유형 TUI + 질환 관계 0). 제외 규칙은 회귀 점검에서 실제 소견('Mass of left adrenal gland')까지 걸러서 표시로 바꿈 |
| 원문·출처 추적 | Ev.span·original_text·evidence_id | 문장 위치 | 코드 확인 | — | 없음 | 재사용 — source{record_id, span, text} |
| 한국어 추출 | FP `extract/korean_b19.py` | 한국어 환자 발언 | **미확인** | — | 없음 | 이번 범위 밖(제품 대화 연결 단계) |

## B. 의료진 판단 처리

| 기술 | 위치 | 확인 | 결함 | 제품 | 판정 |
|---|---|---|---|---|---|
| 판단 질환 연결 | FP `engine_b19.prepare()` 1030-1071행(prefer_kb2 다의 처리) | 코드 확인 | 감사: 소견 개념으로 연결 14(INSUFFICIENT) + SUPPORTED 10(회귀에서 발견: 'Elevated troponin'·'Abdominal Pain' 등이 판단 질환으로 SUPPORTED) | 제품은 label 문자열(`WD.label`) | 일부 수정 — `vcore/judgment.py` 가 질환 개념 아니면 `JUDGMENT_LINK_FAILED` |
| 의심·확정·배제 단계 | extractor `DX_STATUS` 정규식 | 코드 확인 | 기록 속 질환 언급에만 적용, 의사 판단 입력에는 없음 | **제품 계약에 단계 없음**(SET/REVISE/WITHDRAW 만) | 코어 입력 필드 `stage` 신설(입력 없으면 UNSPECIFIED) |
| 판단 시점 | 제품 `WD.entered_at` | 코드 확인 | 연구 엔진은 판단 시점 미사용 | 있음 | 재사용 — `judgment.at` 으로 판단 이후 정보를 분리 |
| 판단 이유 추출 | — | — | **어디에도 없음** | 제품 계약에 없음 | 미구현 → 구조화 입력(`reasons`)으로 받고, 없으면 NOT_GIVEN(생성 안 함) |
| 가설·환자 관측 분리 | FP `compare()` 726-734행 | 코드 확인 | **질환 언급(MENTION)을 등급 6(최고) 지지로 계산** | — | 수정 — 코어는 `judgment_mentions` 로 따로 보관, 근거로 세지 않음 |
| 제품 판단 전달 | PRD `integration/medmap_integration/api_cdss.py` `ReviewBody`·`WD` | 코드 확인 | — | POST `/v1/integration/cdss/review` → BASE-11 | 어댑터 `vcore/product_adapter.py` |

## C. 의료 지식·진단 기준

| 기술 | 위치 | 확인 | 내용·결함 | 판정 |
|---|---|---|---|---|
| 지식 DB | `~/medmap_ext_data/cache/b19_kb/kb.sqlite`(읽기 전용) 표 concept(cid·kind·name·tuis)·term·crel·uhier·urel·edge | 코드·DB 확인 | edge 관계: PHENOTYPE 462,616 · LIT_COOCCUR 157,253 · DRUG_INDICATION 58,174 · DRUG_CONTRA 11,379 · DX_TEST 5,192 · DIFFERENTIAL 3,675 · EXPOSURE 2,391 · RISK_ENV 1,223 | 재사용 |
| 개념 동의 묶음 | `knowledge_b19.equiv()` · crel `NAME_SAME`·`UNCERTAIN` | 코드 확인 | **UMLS Dyspnea(CUI_REDACTED) ↔ HPO Dyspnea(HP:0002094) 는 UNCERTAIN(같은 이름 6개)으로 묶이지 않음** → 폐색전증 DisMech 호흡곤란 관계를 놓침 | 재사용 + 불확실 연결은 '간접 지지'로만(`kbx.uncertain_links`) |
| 질환-소견 직접 관계 | `disease_profile()` (HPO·DisMech·UMLS) | 코드 확인 | 관계 종류 PHENO_FREQ·PHENO·UMLS_FINDING·PHENO_NOT·UMLS_EXCLUDES | 재사용 — 직접 지지 판정 |
| 계층 확장 | `finding_family()`(1단계 상·하위) | 코드 확인 | — | 재사용 — 간접 지지 |
| 문헌 관계 | edge LIT_COOCCUR(HSDN) | 코드 확인 | 폐색전증 관계 169 중 LIT 105 | 재사용 — 지지로 쓰지 않음(RELATION_UNCONFIRMED) |
| 검사·위험요인 | edge DX_TEST·RISK_ENV·EXPOSURE | DB 확인 | 폐색전증 DX_TEST 3(CTPA·D-dimer 등)·RISK_ENV 3 | 재사용 — 보조 정보(결과 해석 기준은 지식에 없음) |
| 환자군 통계·빈도 | FP `engine_b19` CCLik·LabLik·Prior · HPO 빈도 band | 이름·호출부 확인 | 확률로만 쓰임 | 이번 사용 안 함(빈도 ≥80% 음성은 '참고'로만) |
| 진료지침 진단 기준 | B10 `knowledge/diseases/*.yaml` 10질환 · `registry_b09.py` · `review_b09.assess_pack()` · `engine_b09.run()` | 코드 확인(assess_pack·lit_status 본문, yaml) | 아래 표 | 재사용 — `vcore/criteria.py` 가 기존 bridge 로 호출해 결과 기록 |
| 기준 연결 bridge | FP `criteria_b09_bridge.py` `build_request()`·`assess()`·`_review()`(b09_worker 상주 프로세스) | 코드 확인 + 실측(시험 16 호출 성공) | **관찰 시각을 고정 합성 시각으로 보냄 → 시간 조건 평가 불가** · 범주형 관찰(CTPA 결과 등) 대응 없음 | 재사용(한계 기록) |
| BASE-01~08 | `exp/base0*` | **미확인** | — | 판정 안 함 |

진단 기준 묶음 논리 표현(yaml 집계, 코드 확인): `all_of`(AND) 29 · `kind: ANY`(OR) 11 · 부정 리터럴 `-` 접두 · `COUNT_DISTINCT`(min n개 이상) 1 · `LAB_THRESHOLD`(op·value·unit) 6 · `OBS_THRESHOLD` 7 · `OBS_CATEGORY` 13 · `SERIAL_CHANGE_ASSERTED`(window_hours) 1 · `uncertain_if_any`(예외→불확실) · `refuting`(기각 규칙) · `applicability`(텍스트, 실행 안 됨) · 사실 상태 TRUE/FALSE/CONFLICT/UNKNOWN(`lit_status`).

## D. 환자별 근거 검토(BASE-19)

| 기술 | 위치 | 확인 | 결함(81회차 감사) | 판정 |
|---|---|---|---|---|
| 지지·반대·설명 부족 | FP `engine_b19.compare()` 644-735 · 7단계 1208-1226 | 코드 확인 | SUPPORTED = 지지 조건 없는 기본값(185 중 임상 지지 0 이 141) | 대체 — 코어 `evidence.py` |
| 판단·근거 분리 | 같은 곳 | 코드 확인 | 언급이 지지로 계산 | 대체 |
| 근거 충분성 감사 | `exp/b19_review_suff_20261206/tools/s8_rv.py` `review_audit()` | 코드 확인(이번 세션 작성) | — | 회귀 기준으로 재사용 |
| 직접/간접 구분 | `compare()` EXACT/HIER(등급 −1) | 코드 확인 | 등급만 다르고 둘 다 '지지' | 수정 — 직접·간접 분리 |
| 동일 관측 중복 | `compare()` 소견당 최고 등급 1개 | 코드 확인 | 같은 질환 언급 반복은 중복 계산(감사 23) | 수정 — 관측 묶음 단위 1항목 |
| 지식 부족/근거 부족 | 7단계 `n_prof == 0` | 코드 확인 | 문헌·약물 관계만 있어도 '지식 있음' | 수정 — 표현형 지식 유무로 판정(회귀: 기존 SUPPORTED 23 이 지식 부족) |

## E. 추가 질환 검토

| 기술 | 위치 | 확인 | 판정 |
|---|---|---|---|
| 독립 후보 생성 | FP `engine_b19.candidates()` · `prepare()` | 코드 확인(호출부) | 재사용 예정(6단계). 후보 폭발(중앙 4,747) 해결 전 |
| 집합 피복·복합질환 | FP `graph_b19.py` `g_cover`·`g_union`·`g_noisyor`·`g_typed`·`g_mech` · `exp/base11_combo` | **이름만 확인** | 판정 안 함 — 6단계 착수 시 확인 |
| 유지·대체·공존 가설 | FP `engine_b19` 6단계 hyps(DOCTOR_ONLY·REPLACE·DOCTOR_PLUS_NEW·INDISTINGUISHABLE) | 코드 확인 | 재사용 가능(근거 장부의 직접 지지로 다시 계산 필요) |
| 후보별 추가 지지 | `compare()` 를 후보마다 | 코드 확인 | 코어 `evidence.review()` 를 후보 질환마다 부르면 같은 구조로 얻음 |

## F. 질문 선택·판단 갱신

| 기술 | 위치 | 확인 | 판정 |
|---|---|---|---|
| 의사 판단 중심 질문 | FP `engine_b19.medmap_core()`(BASE-16 `b16_sim.medmap_scores` 수식) · `questions()` 850-900 | 코드 확인 | 재사용 예정 — 수치 질문은 h·대안 모두 빈도가 있을 때만(81회차 감사: SUPPORTED 5/185 만 질문) |
| 일반 정보이득 비교군 | `exp/base16_eval/tools/b16_sim.py`·`b16_score.py` | 이름만 확인 | 판정 안 함 |
| 확률 부족 시 보조 | `questions()` 서열 모드(ORDINAL_EXPLICIT_OPPOSITION) · S_C 기록 통계 | 코드 확인 | 재사용 예정 |
| 재확인 질문 | FP 9단계 confirm(x8 규칙) | 코드 확인 | 재사용 가능 |
| 가상 응답 재평가 | FP `prepare(inp, prev)` + `retract`·`confirmed` · **코어 `with_hypothetical()`** | 코드 확인 · 코어 구현 | 코어: 원 case 를 바꾸지 않고 가상 관측을 덧붙여 같은 `verify()` 재실행(origin=HYPOTHETICAL 표시) |
| 기록 정정 | `prepare()` retract·prev 병합 | 코드 확인 | 재사용 예정 |

## G. 실제 제품 연결

| 항목 | 위치 | 확인 | 상태 |
|---|---|---|---|
| 의사 웹·서버 엔진 | PRD `api_cdss.py` → `exp/base11_combo` service_b11.review(BASE-10B 기준 판정) | 코드 확인 | 제품은 **BASE-19·검증 코어를 쓰지 않음** |
| 판단 입력 계약 | `ReviewBody.working_diagnoses`(label·entered_at·action·supersedes) | 코드 확인 | 단계·이유 없음 |
| 관측·검사 입력 | `Obs`(MM: 코드·PRESENT/ABSENT·at·available_at) · `Lab`(test 약어·value·unit·collected_at·available_at·ref) | 코드 확인 | 어댑터가 읽음 |
| 갱신 구조 | `ReviewBody.previous` | 코드 확인 | 어댑터 미사용(다음 단계) |
| 대화 입력·추출 | PRD `medmap-web/src/consult/simSource.js`(시연 대본) · `extract.js`·`lexicon.js`(규칙 24개, 엔진 코드 약 8) | 코드 확인 | 실제 추출 아님 |
| 음성 | PRD `stt/stt_whisper.py` · `medmap-web/src/voice/*` | 이름만 확인 | 진료 화면 미연결 |
| 환자 앱 | `~/medmap-team/MedMap-v8` | 미확인 | — |
