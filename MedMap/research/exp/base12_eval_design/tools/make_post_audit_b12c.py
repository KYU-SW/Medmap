"""BASE12C_POST_AUDIT.md 생성 — 숫자는 outputs/*.json 에서 읽는다."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((HERE / p).read_text(encoding="utf-8"))  # noqa: E731
pa, sc, t2, lock = J("outputs/post_audit_b12c.json"), J("outputs/score_t24_TEST_FLAT_M10B_M12.json"), J("outputs/test2_lock_public.json"), J("outputs/test_lock_b12c_public.json")
T = pa["TEST"]
L = []
w = L.append


def ci(c):
    return f"[{c[0]:+.3f}, {c[1]:+.3f}]"


def tab(d, keys):
    out = ["| 방법 | 민감도 | 100입원당 경고 | 정밀도 | TP | FP |", "|---|---|---|---|---|---|"]
    for k in keys:
        v = d[k]
        out.append(f"| {k} | {v['sens']:.3f} | {v['alerts_per_100']:.1f} | {v['ppv']:.3f} | {v['tp']} | {v['fp']} |")
    return "\n".join(out)


m12, m10b, fl = T["M12"], T["M10B"], T["FLAT"]
w("# BASE12C_POST_AUDIT — BASE-12C 사후 기술·연구 설계 감사 (2026-12-03, 세션 dc)")
w("")
w("범위: 기존 파일·결과 무수정. 시험군 재실행 없음 — 저장된 예측 파일의 기록(M10B 후보·R1 충족·R2 제외)으로 다시 채점한 **사후 기술 분석**이며 확인 실험이 아니다. 숫자는 `outputs/post_audit_b12c.json`·`score_t24_TEST_FLAT_M10B_M12.json` 에서 생성(`tools/make_post_audit_b12c.py`).")
w("")
w("## 1. BASE-12C 실제 성과")
w(f"- 시험군(MIMIC-IV 3.1, 개발 미노출 환자, 이전 CKD·HF 보유·이전 AKI 없음 성인 입원 {sc['n_adm']:,}건·{sc['n_subj']:,}명, 퇴원 AKI 코드 양성 {m12['pos']:,})에서 입원 24시간 시점 AKI 후보: M10B 민감도 {m10b['sens']:.3f}·100입원당 {m10b['alerts_per_100']:.1f} → M12 {m12['sens']:.3f}·{m12['alerts_per_100']:.1f}, 차이 {T['diff_vs_M10B']['M12']['diff']:+.3f} {ci(T['diff_vs_M10B']['M12']['ci'])}. 정밀도 {m10b['ppv']:.3f} → {m12['ppv']:.3f}.")
w(f"- 건수: 양성 탐지 {m10b['tp']} → {m12['tp']}(+{m12['tp']-m10b['tp']}), 코드 음성 경고 {m10b['fp']} → {m12['fp']}({m12['fp']-m10b['fp']:+d}).")
w("- 측정한 것 = '입원 초기에, 퇴원 시 AKI 코드가 붙을 입원을 후보로 올린 비율'. 실제 임상 AKI 진단 정확도가 아님.")
w("")
w("## 2. 사전 등록 성공 조건별 충족 여부 (정정)")
w("| 조건(PREREG v1 §6, AMEND2 §5 '그대로') | 채점 코드 구현 | 판정 |")
w("|---|---|---|")
w(f"| ① M12−M10B 민감도 차 CI 하한 > 0 '같은 경고 부담' | 경고 맞춤 없음. AMEND2 가 경고 부담을 '≤ M10B×1.1' 로 운영(③) | **조건부 충족** — 차이 CI 하한 {T['diff_vs_M10B']['M12']['ci'][0]:+.3f} > 0, 경고는 같지 않고 ×{m12['alerts_per_100']/m10b['alerts_per_100']:.2f} |")
w(f"| ② FLAT 대비 '같은 경고 부담에서' 차 CI 하한 > −0.02 | **구현 안 됨** — 각자 원래 경고량(FLAT {fl['alerts_per_100']:.1f} vs M12 {m12['alerts_per_100']:.1f}, ×{m12['alerts_per_100']/fl['alerts_per_100']:.2f}) | **검증 안 됨** |")
w(f"| ③ 경고 부담 ≤ M10B×1.1 | 구현됨 | 충족(×{m12['alerts_per_100']/m10b['alerts_per_100']:.3f}) |")
w("")
w("- **정정**: 최종 보고서(00_REPORT_BASE12_FINAL.md §3-3)의 '3개 모두 충족 → 성공'은 과장이다. 올바른 판정 = **①조건부 충족·②검증 안 됨·③충족 → 사전 등록 성공 조건 완전 충족 아님**. FLAT·M12 는 둘 다 예/아니오 출력이라 같은 경고량으로 맞출 등급이 없다 — 다음 실험은 등급 출력(동작점) 설계가 필요.")
w("- FINAL_DECISION_B12C.md 의 PARTIAL GO 는 시험 전 '평가 설계 단계' 판정(시험 결과 판정 아님).")
w("")
w("## 3. R1(추정 기저치)의 의료적 타당성")
w("- KDIGO 2012 Rec 2.1.1: 'Increase in SCr to ≥1.5 times baseline, which is known or presumed to have occurred within the prior 7 days'(로컬 원문 대조 일치).")
w("- 구현: 엔진 신장 경로가 계산한 '판단 창 안 SCr ÷ 7일보다 오래된 SCr 중 **최저값**(최대 730일)' ≥ 1.5 → 후보.")
r1 = T["r1_added"]
w(f"- 시험군에서 R1 이 새로 더한 후보 {r1['alerts']}건(정밀도 {r1['ppv']:.3f}): 기저(최저값)까지 경과 일수 중앙 {r1['baseline_age_days_p25_p50_p75'][1]}일(사분위 {r1['baseline_age_days_p25_p50_p75'][0]}–{r1['baseline_age_days_p25_p50_p75'][2]}), 90일 초과 {r1['pct_baseline_older_than_90d']:.0%}, 1년 초과 {r1['pct_baseline_older_than_365d']:.0%}. **7일 이전 가장 최근 값** 대비로도 1.5배 이상인 경우는 {r1['pct_ratio_vs_most_recent_older_value_ge_1_5']:.0%} 뿐.")
w("- 판정: R1 은 'KDIGO 시간 조건(7일 안 상승)을 확인한 AKI' 가 아니라 '**과거 최저값 대비 1.5배 이상 — 상승 시점 미확인 의심 후보**'다. 다수가 몇 달~1년 이상 전 최저값 기준이라 만성 진행(CKD 악화)도 함께 잡을 수 있다. KDIGO 도 '기저치 오분류가 미진단 CKD 를 AKI 로 표시할 위험'을 적고 있다. 'KDIGO 기준 충족' 으로 표현하지 않는다.")
w("")
w("## 4. R2(투석 제외)의 안전성")
r2 = T["r2_esrd"]
w(f"- 시험군 투석·말기 신부전 이력 입원 {r2['esrd_admissions']:,}건 중 AKI 코드 양성 {r2['esrd_aki_pos']}건. R2 로 제거된 M10B 후보 {r2['m10b_alerts_removed']}건 — 그중 양성 {r2['m10b_tp_removed']}건(전체 양성의 {r2['m10b_tp_removed']/m12['pos']:.1%}) 을 놓침. R1 후보도 {r2['r1_alerts_suppressed']}건(양성 {r2['r1_tp_suppressed']}) 억제.")
w("- 투석 환자에도 급성 문제(잔여 신기능 손실 등)가 생길 수 있으나 이 규칙은 기존 M10B 후보까지 전부 제거한다. 지침 원문 인용 없는 운영 정의. 다음 실험에서는 '제외' 가 아니라 '투석 환자는 SCr 기준 대신 별도 표시' 등 대안과 놓치는 양성을 함께 보고해야 한다.")
w("")
w("## 5. 기존 질환 정보의 실제 입력 여부")
w("- 엔진 요청 키(실측): patient_id·as_of·encounter_start·demographics·labs·working_diagnoses(12개 고정 목록). **이전 CKD·HF 진단은 입력에 없음** — 환자군 선별에만 사용. M12 에는 이전 투석 표지만 별도 전달.")
w("- 따라서 이번 결과는 '기존 CKD·HF 보유 집단에서 AKI 후보 탐지 개선' 이며 '기존 질환과 새 질환의 관계를 추론' 한 결과가 아니다. R1 은 환자 자신의 과거 수치를 기준으로 삼아 결과적으로 '원래 높은 수치'를 보정하지만 CKD 진단 자체를 쓰지는 않는다.")
w("")
w("## 6. DEV-A/B 환자 중복")
o = pa["dev_overlap"]
w(f"- DEV-A {o['devA_subjects']:,}명·DEV-B {o['devB_subjects']:,}명 중 **겹치는 환자 {o['overlap_subjects']}명**, DEV-B 1,000입원 중 {o['devB_admissions_from_overlap']}건이 겹치는 환자의 입원(입원 단위 해시 분할 때문). DEV-B 는 독립 환자 확인이 아니다.")
nb = o["devB_nonoverlap"]
w(f"- 겹치는 환자를 뺀 DEV-B({nb['M12']['n']}입원): M10B {nb['M10B']['sens']:.3f} → M12 {nb['M12']['sens']:.3f}, 차이 {o['devB_nonoverlap_diff']['diff']:+.3f} {ci(o['devB_nonoverlap_diff']['ci'])} — 방향 같음. 시험군은 환자 단위 분할이라 이 문제 없음.")
w("")
w("## 7. FLAT 오류의 영향")
w(f"- 시험군 FLAT 실행 오류 {T['flat_errors']['n']}건(그중 AKI 양성 {T['flat_errors']['of_which_aki_pos']}) · DEV-A {pa['DEV_A']['flat_errors']['n']}건(양성 {pa['DEV_A']['flat_errors']['of_which_aki_pos']}) · DEV-B {pa['DEV_B']['flat_errors']['n']}건. 오류가 모두 경고였다고 가정해도 시험군 FLAT 민감도 변화 ≤ {1/fl['pos']:.4f} — 결론 영향 없음.")
w("- 다음 실험 기준선 제안(별도 판, 동결 FLAT 은 그대로): SCr ≤ 0 은 '무효 값'으로 입력에서 빼고 개수 보고(엔진 카탈로그 invalid 규칙과 같게). 기존 결과는 교체하지 않음.")
w("")
w("## 8. 데이터 확보 현황 정정")
w("- DATA_AUDIT_MIMIC31.md 는 추가 다운로드 **전** 작성 후 갱신하지 않았다. 실제: `Downloads/mimic_raw/dl_mimic_b12c.log` 에 icu icustays·d_items·outputevents, hosp omr·procedures_icd·d_icd_procedures·transfers·microbiologyevents, note discharge_detail **9개 SHA_OK**(PhysioNet SHA256SUMS 대조, 임시 인증 파일 삭제 확인). 이 로그는 ZIP 에 없었다.")
w("- hash_audit_b12c.tsv 의 SHA_OK 9개는 별개(그 전에 받은 diagnoses·prescriptions·pharmacy·poe·emar·discharge 등).")
w("- BASE-12C 실험 입력에는 위 추가 자료(소변량 등)를 **쓰지 않았다** — SCr 등 검사 8종만.")
w("")
w("## 9. 현재 결과로 주장할 수 있는 범위")
w("- 주장 가능: 단일 병원 후향 자료의 개발 미노출 환자에서, 이전 CKD·HF 보유 입원의 '퇴원 AKI 코드' 를 입원 24시간 시점에 후보로 올린 비율이 M10B 대비 크게 높았고(경고 ×1.08), 정밀도도 높았다.")
w("- 주장 불가: 사전 등록 성공 조건 완전 충족 · FLAT 대비 같은 경고 부담 우월 · KDIGO 기준 AKI 진단 · 기존 질환-새 질환 관계 추론 · 투석 환자 안전 · 다른 병원·다른 질환 일반화.")
rr = T["diff_vs_M10B"]
w(f"- R1·R2 분해(사후, 시험군): R1만 {T['R1only']['sens']:.3f}/{T['R1only']['alerts_per_100']:.1f} (M10B 대비 {rr['R1only']['diff']:+.3f}) · R2만 {T['R2only']['sens']:.3f}/{T['R2only']['alerts_per_100']:.1f} ({rr['R2only']['diff']:+.3f}) · 둘 다 {m12['sens']:.3f}/{m12['alerts_per_100']:.1f}. → **탐지 향상은 R1, 경고 억제는 R2** — 같은 경고량 근처의 결과는 두 규칙의 상쇄 결합이다.")
w("")
w("### R1·R2 분해 표(사후 기술)")
for t in ("DEV_A", "DEV_B", "TEST"):
    w(f"**{t}**"); w(tab(pa[t], ("FLAT", "M10A", "M10B", "R1only", "R2only", "M12"))); w("")
w("## 10. 다음 AKI 실험 설계 (BASE-12E 안)")
w("- A. 참조 정답: 퇴원 ICD 외에 **SCr 시계열 기반 KDIGO 정답**(입원 전체, 7일 창·48시간 0.3, 기저 = 입원 전 7–365일 외래·이전 입원 값 규칙 사전 고정) + 발생 시각. T24 입력과 겹치는 순환을 줄이려고 'T24 이후 발생' 과 'T24 이전 발생' 을 따로 채점. 소변량(outputevents, 확보됨)은 ICU 입원 부분집단 보조.")
w("- B. 기존 질환 입력: 이전 입원 진단(CKD·HF·투석)을 `known_conditions` 로 엔진에 전달(BASE-11 계약), '기존 질환으로 설명' 표시와 새 AKI 후보를 분리 출력.")
w("- C. R1·R2 재설계: R1 기저 = 입원 전 7–365일 중 최근 안정값(최저값 아님) + 상승 시점 확인 가능 여부 표시. R2 = 제외 대신 별도 표시, 놓친 양성 보고. 각 규칙 단독·결합을 DEV 에서 비교.")
w("- D. 같은 경고 부담: 방법별 등급 출력(예: 비율 1.5/2.0/3.0 단계, FLAT 은 같은 단계형 변형)을 DEV 에서 정의 → 같은 100입원당 경고 수(사전 고정 동작점)에서 비교.")
w(f"- E. 새 시험군 TEST2 **잠금 완료**: {t2['rule']} — {t2['n_subjects']:,}명, 이전 CKD·HF 보유 입원 {t2['n_admissions_prior_ckd_or_hf']:,}건(목록 해시 {t2['sha256_subject_list'][:12]}…). 기존 TEST({lock['n_test_subjects']:,}명)는 튜닝에 다시 쓰지 않는다. (참고: 잠금 전 감사 스크립트가 미사용 DEV 전체 풀의 현재 AKI 코드 입원 수 집계를 출력함 — 규칙 결정에는 쓰지 않음)")
w("- F. 평가: 1차 = 같은 경고 부담에서 KDIGO 정답 기준 새 AKI 탐지(ICD 기준은 보조), 기존 질환 부분집단(CKD·HF·투석) 별 표, 환자 군집 붓스트랩. DEV 분할은 환자 단위.")
w("- 새 규칙은 TEST2 잠금 이후 DEV(TEST·TEST2 제외)에서만 개발·동결.")
w("")
w("## 11. 다른 질환 확장 가능성 (지금 추가 여부)")
w("| 질환 | T24 검사 가용(시험군 CKD) | 참조 정답 | 판정 |")
w("|---|---|---|---|")
w("| 심근경색 | cTnT 약 0.35 | 퇴원 ICD + cTn 시계열(가능) · 허혈 근거(ECG 판정·증상)는 자유 문장 | 보류 — AKI 완료 후 1순위 |")
w("| 심부전(새) | NT-proBNP 약 0.16 | LVEF·증상 구조화 없음 | 보류 |")
w("| 폐렴 | 구조화 근거 없음 | 판독·미생물(확보) — 변환기 필요 | 보류 |")
w("| 폐색전증 | D-dimer 약 0.02 | CTA 판독(자유 문장) · COPD→PE 시험 42건 | 보류 |")
w("- 연구 목표(기존 질환이 새 질환을 가림)는 바꾸지 않는다.")
w("")
w("## 12. 다음 단계 우선순위 3개")
w("1. 최종 보고서 정정 문구 반영(성공 조건 판정 · R1 표현 · 데이터 현황) — 새 판 보고서로(기존 파일 보존).")
w("2. BASE-12E 사전 등록: KDIGO 시계열 정답 · known_conditions 입력 · R1/R2 재설계 · 같은 경고 동작점 · TEST2 1회 평가.")
w("3. BASE-12E DEV 개발(TEST·TEST2 제외 환자 단위 DEV) → 동결 → TEST2 평가.")
(HERE / "docs/BASE12C_POST_AUDIT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", len(L))
