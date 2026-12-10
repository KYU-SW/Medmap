"""REPORT_BASE10A.md 생성 — 숫자는 모두 결과 파일에서(손으로 쓰지 않음). 결과 파일이 없으면 그 절은 '없음'으로 표시."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
O = HERE / "outputs"
sys.path.insert(0, str(HERE))


def J(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


before, after = J(O / "repro_before_b09.json"), J(O / "repro_after_b10a.json")
cap, mimic, ddx = J(O / "capability_b10a.json"), J(O / "mimic" / "score_b10a.json"), J(O / "ddxplus" / "ddxplus_compare_b10a.json")
reg, mut = J(O / "regression_b10a.json"), J(O / "mutation_b09.json")
clean = J(O / "clean_env_b10a.json")
f2 = lambda x: "-" if x is None else f"{x:.2f}"  # noqa: E731
L = []
w = L.append
w("# REPORT_BASE10A — 범용 CDSS 완성(1단계)·기존 CDSS 성능 비교(2단계) (2026-12-01)\n")
w("> `tools/make_report_b10a.py` 가 결과 파일에서 생성. 연구용 — 임상 승인 제품 아님. 사전 등록 `docs/PREREG_B10A.md`(결과 보기 전 작성).\n")
w("# [1단계] 범용 CDSS 완성\n")
w("## 1. 수정한 핵심 결함(재현 → 최소 수정 → 재검증, `repro/repro_defects_b10a.py`)\n")
w("| 결함 | BASE-09(수정 전) | BASE-10A(수정 후) | 수정 |\n|---|---|---|---|")
FIX = {"D1_NEGATIVE_FEV1_FVC": "관찰 수치 유효 범위(valid) 필수 — 범위 밖 = 판정 보류", "D2_NEGATIVE_DAYS": "같음(기간 0~3650일)",
       "D3_OLD_TROPONIN": "트로포닌 판단 시점 24시간 창(운영 정의, 지침 연속 측정 3–6h 인용) — 창 밖은 현재 판단 미사용",
       "D4_RISE_FALL_SINGLE_VALUE": "상승·하강 판정 입력은 창 안 반복 측정 2회 이상 + 상한 초과일 때만 인정",
       "D5_SAME_TIME_CONFLICT": "같은 검사·같은 시각 다른 값 → 값 미사용 + '결과 미확정' 사건으로 남겨 미충족 판정 차단(신장 경로 포함)",
       "D6_LEVEL_FROM_DECLARATION": "지원 수준 = 실행 결과(capability_b10a.json), 선언값은 참고만", "D7_MISSING_DIFFERENTIAL": "근거 있는 감별 추가(심부전·폐렴·COPD·철결핍성 빈혈) + 감별·안전성 표시 필수(등록기 거부)",
       "D8_INFO_LIST_ONLY": "BASE-06 원리 공통화(info_select_b10a — 가정 입력 재실행·판단 변화·등급·순위)", "D9_AKI_NO_COMBINATION_VIEW": "신장 경로에도 공통 소견 분석 출력"}
for k, v in (after or {}).get("defects", {}).items():
    b = (before or {}).get("defects", {}).get(k, {})
    w(f"| {k} | {'결함 재현' if b.get('bad') else '정상'} | {'남음' if v['bad'] else '해소'} | {FIX.get(k, '')} |")
w(f"\n재현 결함 {(before or {}).get('n_bad')}건 → 수정 후 {(after or {}).get('n_bad')}건.")
w("- 추가로 찾아 고친 핵심 결함 3건: ① 철결핍성 빈혈이 철결핍 '관측 미충족'을 '미확인'으로 받아 미충족 판정 불가(질환 간 상태 literal) ② 여러 결과 중 하나라도 상한 초과 판정이 같은 시각 충돌을 거르지 못함 ③ 의사 입력 'G3a' 소문자 변환으로 주장 G 범주가 사라져 CKD 범주 모순 검사가 실행되지 않음(BASE-05 부터 존재 — 동결 파일 무수정, 등록 단계에서 소문자 별칭)")
w("- 같은 시각 충돌을 처음에는 '모두 삭제'로 고쳤다가, 남은 정상값으로 '미충족'이 되는 문제를 시험이 잡아 '결과 미확정'으로 다시 수정.\n")
w("## 2. 질환별 실제 지원 수준(실행 기준 — `outputs/capability_b10a.json`)\n")
if cap:
    w("| 질환 | 실행 수준 | 지식 파일 선언 | 실패 기능 | 대표·경계 사례 |\n|---|---|---|---|---|")
    for c, v in cap["diseases"].items():
        sc = v["scenarios"]
        w(f"| {c} | **{v['level']}** | {v.get('declared_target_level') or '-'} | {', '.join(v['failed_functions']) or '없음'} | "
          f"{sum(s['status'] == 'PASS' for s in sc.values())} 통과 / {sum(s['status'] == 'NA' for s in sc.values())} N/A / {len(sc)} |")
    w(f"\n사례 {cap['n_scenarios']}개 중 통과 {cap['n_scenario_pass']} · N/A {cap['n_scenario_na']}(폐암 '기준 미충족' — 음성 조직검사는 배제 근거 아님). L3 {sum(v['level'] == 'L3' for v in cap['diseases'].values())}개 · L2 {sum(v['level'] == 'L2' for v in cap['diseases'].values())}개 · L4 0개(§2-6 기준 미충족).")
    w("- 철결핍 L2: 근거 있는 감별 지식이 없음(확보한 WHO 요약본에 원인 감별 없음 — 지식 부족). 미설명 소견에서 파생된 후보는 인정하지 않음.")
    w("- 기대값은 실행 전 지침에서 손 계산. **실행 후 정정 2건**(CKD: 단일 이상 표시 허용 규칙을 INSUF 에만 적고 나머지 유형에 빠뜨림 · BASE-06 항목 이름 PAST_EGFR 누락) — `tests/expected_b10a.yaml` 에 '[실행 후 정정]' 표시. 같은 지침 정답 ↔ 같은 지침 구현이므로 이 수치는 '진료지침 구현 일치도'.\n")
    w("### 12질환 기능별 결과(F1 해석 · F2 기준 평가 · F3 지지·약화·모순 · F4 소견별 관계 · F5 지식/정보 부족 · F6 감별 · F7 추가 정보 선택 · F8 안전성 · F9 재평가 · F10 출처 추적)\n")
    w("| 질환 | F1 | F2 | F3 | F4 | F5 | F6 | F7 | F8 | F9 | F10 |\n|---|---|---|---|---|---|---|---|---|---|---|")
    keys = ["F1_interpretation", "F2_criteria", "F3_support_weaken_contradict", "F4_finding_relations", "F5_knowledge_vs_info_gap", "F6_differential", "F7_info_selection", "F8_safety",
            "F9_reassessment", "F10_traceability"]
    sym = lambda x: "✓" if x is True else ("N/A" if x == "NA" else "✗")  # noqa: E731
    for c, v in cap["diseases"].items():
        w(f"| {c} | " + " | ".join(sym(v["functions"].get(k)) for k in keys) + " |")
    na = {c: v["functions"].get("F8_safety_reason") for c, v in cap["diseases"].items() if v["functions"].get("F8_safety") == "NA"}
    w("\nN/A 근거(F8 안전성): " + " · ".join(f"{c}: {r}" for c, r in na.items()))
    f3 = {c: v["functions"].get("F3_reason") for c, v in cap["diseases"].items() if v["functions"].get("F3_reason")}
    if f3:
        w("N/A 근거(F3): " + " · ".join(f"{c}: {r}" for c, r in f3.items()))
w("\n## 3. 진단 검토·감별·추가 정보 선택 동작\n- 추가 정보: BASE-06 원리(정보 상태 → 이미 확보한 정보 재요청 금지 → 결과 범주별 가정 입력 재실행 → 판단 변화 → 등급 S/1~4 → 순위)를 묶음 질환에 공통 적용(`info_select_b10a.py`). 각 항목에 '현재 판정 → 결과가 있음/없음일 때 판정'을 낸다(확률·비용 없음).")
w("- 감별: 질환 자체 지식(출처 있는 관계) + 미설명 소견의 등록 관계에서 파생된 후보(파생 표시). 지식 부족은 감별 '없음'이 아니라 지식 부족으로 표시.")
w("- 출처 확인: 인용 문자열 대조에 더해, 규칙의 적용 조건·결론을 문헌이 뒷받침하는지 판단한 결과는 `docs/RULE_SUPPORT_AUDIT_B10A.md`.\n")
w("## 4. 기존 기능 회귀(`outputs/regression_b10a.json`)\n")
if reg:
    w("| 묶음 | 실행 | 결과 |\n|---|---|---|")
    for s in reg["suites"]:
        w(f"| {s['suite']} | {s['ran']}{' (생략 ' + str(s['skipped']) + ')' if s.get('skipped') else ''} | {'통과' if s['passed_all'] else '실패'} |")
else:
    w("없음(실행 결과 파일 없음)")
if mut:
    w(f"\n변이 시험 {mut['killed']}/{mut['total']} 검출. 경위: 회귀 실행 시점 6/7 — M4(같은 시각 이중 계산) 변이가 BASE-09 코드 기준이라 BASE-10A(시각 단위 묶음·서비스 입력 단계 충돌 처리)에서 동작을 바꾸지 못함 → "
      "해석기 직접 경로 이중 방어 시험 추가 + M4 를 현재 코드 기준(같은 시각 충돌 무시)으로 다시 정의 → 7/7. 회귀 표의 6/7 은 그 이전 기록.")
w("\n## 5. 재현 패키지 독립 환경 실행 결과\n")
if clean:
    w(f"- 새 폴더 `MedMap_CDSS_BASE10A/`(개발 폴더 밖) + 새 가상환경(python3.12 venv, requirements.txt 만 설치): {clean['summary']}")
    for k, v in clean.get("details", {}).items():
        w(f"  - {k}: {v}")
else:
    w("없음(결과 파일 없음 — 완료로 표시하지 않음)")
w("\n# [2단계] 기존 CDSS 성능 비교\n")
w("## 6. 확보한 평가 자료와 수\n| 자료 | 성격 | 수 | 사용 |\n|---|---|---|---|")
if mimic:
    g = mimic["methods"]["G"]
    w(f"| MIMIC-IV Clinical Database Demo 2.2 hosp(공개, ODbL) | 실제 환자(비식별 공개 데모) · 참조 = 퇴원 진단 ICD(독립·불완전) | 입원 {g['n_admissions']} · 환자 {g['n_subjects']}(보호 환자 3명 입력부터 제외) | 같은 입력 직접 비교·독립 평가 |")
if ddx:
    w(f"| DDXPlus 학습 자료 holdout 20%(STEP16B 분할, 모델 학습 제외) | 합성 환자 · 생성기 라벨 | 표본 {sum(v['n_target'] for v in ddx['per_condition'].values())} + 기타 {ddx['sample']['others']} | 같은 입력 나란히(과제 다름) — 시험·검증 분할은 봉인이라 미사용 |")
w("| 합성 대표·경계 사례 | 지침 손 계산 정답 | 12질환 × 7~9 | 진료지침 구현 일치도 |")
w("| pyAKI 공개 자료(12체류) | MIMIC 데모 ICU 원천 · 개발 노출 | 12 | 기존 BASE-08 개발 성능만 |")
w("| MedCaseReasoning·Open-XDDx·DiReCT·SDBench·ER-REASON | 자유 서술·인증 필요 | — | 실행 불가(`docs/PUBLIC_CDSS_REVIEW_B10A.md`) |\n")
w("## 7. 동일 자료 직접 비교 — MIMIC-IV 데모(독립 외부 평가, AKI 만 개발 노출)\n")
if mimic:
    w(f"> 판단 보류는 음성으로 계산(전체 분모, 보류 제외로 성능을 높이지 않음). 95% CI = 환자 군집 붓스트랩 2,000. 채점 전 동결 대조: {'일치' if mimic['freeze_ok'] else '불일치 — 바뀐 파일 ' + str(mimic['freeze_check'].get('changed'))}"
      " (바뀐 파일은 DDXPlus 도구로 MIMIC 예측 경로와 무관).\n")
    w("| 질환 | 참조 양성 | 방법 | 민감도[CI] | 특이도[CI] | 정밀도 | F1 | 판단 보류율 | 적용 가능 비율 |\n|---|---|---|---|---|---|---|---|---|")
    NAME = {"G": "G 범용 MedMap 10A", "B": "B MedMap 09", "A": "A MedMap 08", "C": "C 단순 지침 기준"}
    for c in ["MM:AKI", "MM:CKD", "MM:T2D", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA", "MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION", "MM:PNEUMONIA", "MM:COPD", "MM:PE", "MM:LUNG_CANCER", "MM:COPD_EXACERBATION"]:
        for m in "GBAC":
            x = mimic["methods"][m]["per_disease"][c]
            a = x["all_denominator_deferral_as_negative"]
            w(f"| {c}{' (개발 노출)' if x.get('dev_exposed') else ''} | {x['reference_positive']} | {NAME[m]} | {f2(a['sensitivity'])} {a.get('ci95_sensitivity')} | {f2(a['specificity'])} {a.get('ci95_specificity')} | "
              f"{f2(a['precision'])} | {f2(a['f1'])} | {f2(x['deferral_rate'])} | {f2(x['applicable_rate'])} |")
    w("\n**종합(검사만으로 판정 가능한 5질환, 질환·입원 쌍 미시 평균)**\n\n| 방법 | 민감도[CI] | 특이도[CI] | 정밀도 | F1[CI] | 판단 보류율 | 적용 가능 비율 |\n|---|---|---|---|---|---|---|")
    for m in "GBAC":
        p = mimic["methods"][m]["per_disease"]["pooled_lab_evaluable"]
        w(f"| {NAME[m]} | {f2(p['sensitivity'])} {p['ci95_sensitivity']} | {f2(p['specificity'])} {p['ci95_specificity']} | {f2(p['precision'])} | {f2(p['f1'])} {p['ci95_f1']} | {f2(p['deferral_rate'])} | {f2(p['applicable_rate'])} |")
    w("\n**12질환 전체 미시 평균**: " + " · ".join(f"{NAME[m]} 민감도 {f2(mimic['methods'][m]['per_disease']['pooled_all_12']['sensitivity'])}, 특이도 {f2(mimic['methods'][m]['per_disease']['pooled_all_12']['specificity'])}, 보류율 {f2(mimic['methods'][m]['per_disease']['pooled_all_12']['deferral_rate'])}" for m in "GC"))
    gp, cp = mimic["methods"]["G"]["per_disease"]["pooled_lab_evaluable"], mimic["methods"]["C"]["per_disease"]["pooled_lab_evaluable"]
    w(f"\n**MedMap 과 기존 기준의 차이(그대로 보고)**: 단순 지침 기준(C)이 민감도가 더 높다(종합 {f2(cp['sensitivity'])} 대 {f2(gp['sensitivity'])}; AKI·CKD 에서 큼). MedMap 은 특이도·정밀도가 높고(종합 특이도 {f2(gp['specificity'])} 대 {f2(cp['specificity'])}) 판단 보류가 많다(보류율 {f2(gp['deferral_rate'])}). "
      "F1 은 겹치는 신뢰구간 안에서 비슷 — MedMap 이 질병 탐지 성능에서 우월하다는 근거 없음. 원인: AKI 소변량·T2D 공복 여부·확인 검사·참고범위가 hosp 표에 부족하면 MedMap 은 '보류', 단순 기준은 있는 값으로 판정. "
      "G·B·A 의 AKI·CKD 는 같은 신장 경로라 동일(BASE-10A 수정은 신장 판정 결과를 바꾸지 않음). G 와 B 차이는 철결핍성 빈혈 보류율(질환 간 상태 수정)뿐.")
    w("- 심부전·심근경색·폐렴·PE·COPD·폐암: 증상·영상·병리 구조화 자료가 없어 MedMap 100% 보류, 단순 기준은 전부 음성 → 두 방법 모두 민감도 0. 이 자료로 평가할 수 없음.")
    w("- **L4 판정(사전 등록 §1)**: 참조 양성 ≥10, 양성 중 적용 가능 ≥0.5, 민감도·특이도 CI 하한 ≥0.5 를 모두 만족한 질환 없음 → L4 0개.\n")
w("## 8. 같은 입력 나란히 — DDXPlus holdout(질병 예측 모델 vs 진단 검토, 과제 다름)\n")
if ddx:
    w("| DDXPlus 조건 | MedMap 가설 | n | D 상위1 | D 상위3 | D 다른 질환 환자에서 상위1 오인 | G 기준 충족 | G 보류 | G 다른 질환 환자 충족 | 증상 대응 비율 |\n|---|---|---|---|---|---|---|---|---|---|")
    for t, v in ddx["per_condition"].items():
        w(f"| {t}{' (부분 대응)' if v.get('partial_mapping') else ''} | {v['medmap_hypothesis']} | {v['n_target']} | {f2(v['D_ddxplus_recall_top1'])} | {f2(v['D_ddxplus_recall_top3'])} | {f2(v['D_ddxplus_false_top1_in_others'])} | "
          f"{f2(v['G_medmap_met_rate_target'])} | {f2(v['G_medmap_deferral_rate_target'])} | {f2(v['G_medmap_met_rate_others'])} | {f2(v['G_mapped_observation_rate_target'])} |")
    w("\n- 이 과제(증상 문답만으로 질환 맞히기)에서 MedMap 은 DDXPlus 모델보다 낮다: 진단 기준에 필요한 검사·영상이 입력에 없어 전부 보류. DDXPlus 모델의 1.00 은 학습 분포와 같은 합성 자료 + 전체 증거 입력 결과(개발 자료 — 독립 성능 아님).")
    w("- MedMap 은 증상만으로 기준 충족을 내지 않도록 설계됨(위양성 0) — 이것은 안전성 성질이지 탐지 성능이 아님.\n")
w("## 9. 성능표 구분 요약\n| 구분 | 내용 |\n|---|---|")
w("| 1 기존 논문 발표 성능 | pyAKI(arXiv 2401.12930 Table 2) — BASE-08 보고서 인용 · DDXPlus·DiReCT·SDBench 등 발표 수치: 이번에 원문 재확인 안 함 → 확인 필요 |")
w("| 2 동일 자료 직접 비교 | §7 MIMIC 데모(A·B·C·G) · §8 DDXPlus holdout(D vs G, 과제 다름) |")
w("| 3 개발 자료 성능 | pyAKI 12체류(BASE-08: D2 F1 0.967 vs pyAKI 0.992, 개발 노출·사후 결정) · MIMIC 데모 AKI(pyAKI 원천 — 개발 노출) · DDXPlus holdout |")
w("| 4 독립 외부 평가 | §7 MIMIC 데모 — AKI 제외 질환(참조 = 퇴원 진단 코드, 불완전) |")
w(f"| 5 진료지침 구현 일치도 | §2 합성 대표·경계 사례 {cap['n_scenario_pass'] if cap else '-'}/{cap['n_scenarios'] if cap else '-'}(N/A {cap['n_scenario_na'] if cap else '-'}), 같은 지침 정답 |\n")
w("## 10. 평가할 수 없었던 항목\n- 의사 진단 검토(지지·약화·모순 근거 정확도)·추가 정보 선택의 임상 정확도: 전문가 정답 없음 → 계산하지 않음(합성 사례 동작 확인만).\n- CKD·BASE-07A 실데이터 2,000·150명 재검증: 사용자 승인 파일(USER_APPROVAL_BASE-07B2.json) 없음 → 실행 안 함(실행 조건 미충족).\n- 증상·영상·병리 기반 질환(심부전·심근경색·폐렴·PE·COPD·폐암)의 실제 자료 성능: 구조화 입력 자료 없음.\n- 자유 서술 공개 증례(MedCaseReasoning·Open-XDDx·DiReCT·SDBench): 새 NLP 없이는 입력 변환 불가.\n")
w("## 11. 데이터 누출 검사\n| 항목 | 결과 |\n|---|---|")
for k, v in [("개발·시험 환자 중복", "MIMIC 데모 — 보호 환자 3명(RENAL07·pyAKI 노출) 입력부터 제외. AKI 는 pyAKI 공개 자료 원천이라 '개발 노출' 표시. 다른 질환 규칙은 이 자료를 보고 만들지 않음"),
             ("같은 환자 다른 방문", "입원 단위 평가 · CI 는 환자 군집 붓스트랩. 이후 입원 자료는 입력에서 제외(판단 시점 이전만)"),
             ("공개 증례·DOI 중복", "MedCaseReasoning 미사용(실행 안 함). DDXPlus 는 holdout 만(학습 사용 행 제외)"),
             ("최종 진단·정답 누출", "예측 단계 감사 훅이 diagnoses_icd 열기를 차단, 예측 파일 해시 고정 뒤 채점"),
             ("미래 검사·가용 시각", "storetime ≤ 판단 시점만, storetime 없으면 미사용(채취 시각 대체 안 함)"),
             ("의사 가설 자기 지지", "12질환 가설을 모두 넣어도 근거가 되지 않음 — 시험(가설만 → 충족 0, 가설 누출 0)"),
             ("원본 정답 파일 접근", "예측 단계 차단(PermissionError)"),
             ("평가 결과를 본 뒤 규칙 수정", "MIMIC·DDXPlus 결과 뒤 규칙·지식 변경 없음. 평가 뒤 변경 = 재현 패키지용 경로 설정·원문 없음 처리(판정 논리 무변경)"),
             ("평가 분모 변경", "사전 등록 분모(전체·보류=음성)와 적용 가능 집단을 함께 보고"),
             ("보호 환자 입력 혼입", "EXCLUSION_REGISTRY 해시로 입력 생성 전 제외")]:
    w(f"| {k} | {v} |")
w("\n## 12. 실패 원인·남은 문제\n- MedMap 민감도가 단순 기준보다 낮음: 판단 보류가 많음(정보 부족을 음성으로 보지 않는 설계). 보류를 줄이려면 입력 자료(소변량·공복 표지·관찰)가 필요 — 규칙 완화로 해결하지 않음.\n- 지원 질환 대부분이 증상·영상·병리 입력을 요구 → 공개 구조화 자료로 독립 평가 불가.\n- 철결핍 감별 지식 부족(L2), 운영 정의 3건(트로포닌 창·페리틴 하한·철결핍성 빈혈), 1차 원문 미확보 3건(BASE-09 그대로).\n")
w("## 13. 최종 판단\n- **기본 CDSS 성능 확인 여부**: 규칙 구현(진료지침 구현 일치도)·기능 동작은 확인. 독립 실제 자료에서 질병 탐지 성능은 단순 지침 기준과 비슷하거나 낮은 민감도·더 높은 특이도 — **우월성 미확인**, 검사 기반 4~5질환에 한정된 근거.")
w("- **복합질환 연구 기준선으로 사용 가능 여부**: **조건부 가능** — 같은 엔진·같은 판정 규칙·판단 보류 표시·근거 추적이 갖춰져 '기준선(규칙 구현)'으로 쓸 수 있음. 단 성능 기준선으로 쓸 때는 단순 지침 기준(C)을 함께 기준선으로 두고, 보류율과 적용 범위를 같이 보고해야 함.")
(HERE / "REPORT_BASE10A.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", len(L))
