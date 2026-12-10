# M0 기준선 정의 (사양 §5) — 실제 존재하는 코드만, 무수정 호출

코드 SHA 는 실행마다 `md03a/baselines_m0.code_shas()` 로 다시 계산해 결과 JSON(`code_shas_m0`)에 남긴다. 아래 값은 2026-11-24 실행값이며
01B FREEZE.json 의 decision_code SHA 와 같다(tests/test_m0_guard_exclusion.py 가 확인).

| 후보 | 함수(무수정) | 입력 | 출력 | 코드 SHA(앞 16) | 이번 역할 |
|---|---|---|---|---|---|
| **M0a** 현 연구 엔진 | `do01_baselines.baseline_a(ai, wd="DX:COPD")` → `graph_engine.infer` + `assess_working_dx` | 01A `AsOfInput` + `Hypothesis("COPD","EXPERIMENTAL_ASSIGNED")`, 지식 = `knowledge_pe_copd.build_graph()`(DisMech PE·COPD phenotypes) | SIGNAL / NO_SIGNAL / HOLD (+ reasons·used·ignored) | graph_engine 6fe925ea…, do01_baselines 54dbfaf5…, asof_adapter e8ff76a3…, knowledge_pe_copd f7e46d7e… | **주 M0**(사양 'M0 = 기존 MedMap 현 엔진 그대로'에 가장 가까운 실재 코드) |
| **M0b** 01B 공존 감사 | `coexistence_audit.audit(asof, chronic, kb=relations.yaml)` | 02B `to_m3_inputs(store, kg)` 로 같은 KG 에서 만든 AsOfInput·ChronicContext·extra_items | COEXISTENCE_REVIEW / NO_ADDITIONAL_SIGNAL / HOLD_* / NOT_APPLICABLE | coexistence_audit d1c887f0…, knowledge_loader f38896b5…, relations.yaml a1a45f01… | 가장 강한 기존 연구 기준선(같은 46관계 지식) |
| **M0c** PCT | `baseline_m1.baseline_m4_pct(asof, kb, exacerbation_hypothesis)` | M0b 와 같은 입력 | SIGNAL / NO_SIGNAL / HOLD | baseline_m1 6986b2ae… | 선행기술(PCT) 대표 |
| 제품 DiagnosisEngine | `medmap.diagnosis.DiagnosisEngine.diagnose(state)` | DDXPlus 문항 상태(E_xx 223 문항 + 나이·성별) | 학습 분류기 predict_proba(상호배타 클래스 확률) | diagnosis.py 0af411f2…(worktree = ~/medmap 사본 diff 없음) | **M0 로 쓰지 않음** — 아래 |

## 제품 DiagnosisEngine 이 COPD+PE 합성 사례를 받을 수 있는가 — 부분적(형식상)·비교 불가(판정)
- 문항 공간에 COPD 보유(E_123, E_31), COPD 악화 과거(E_72), 호흡곤란(E_66), 기침(E_201), 객혈(E_45), 흡기 시 통증(E_220), 과거 DVT(E_109),
  최근 수술(E_196), 활성 암(E_34), 부종(E_151/E_152) 문항이 있다(release_evidences.json 문항 텍스트만 확인 — 환자 행 아님).
- 그러나 (1) 활력징후·검사(SpO2·HR·RR·D-dimer·BNP) 입력 칸이 없다, (2) 03A 개념 → E_xx 매핑이 존재하지 않는다(만들면 새 지식 작성),
  (3) 출력이 상호배타 확률 분포라 '두 질병 동시 유지'·질병별 근거·출처(§6)로 바꿀 수 없다,
  (4) 모델 파일(pickle) 로드는 이번 세션에서 권한 분류기가 거부 → 클래스 목록(COPD 악화·PE 클래스 존재)은 [확인 필요].
- 결론: NOT_COMPARABLE_INPUT_OUTPUT. 연구 기준선 M0a(주)·M0b·M0c 를 M0 후보로 쓴다.

## M0 적용 범위
- M0a·M0c 는 '현재 진단 COPD' 가 전제라 COPD 기록이 없는 사례(S02)에서는 NOT_RUN(분모 제외, 따로 표시).
- M0b 는 COPD 없으면 설계상 NOT_APPLICABLE(PE 를 평가하지 않음) — 이것도 결과로 센다(PE 미표시).
- M0a 의 HOLD 는 원 엔진 출력에 PE 가 없다는 뜻이므로 'PE 미표시'로 센다(docs/METRICS.md).
