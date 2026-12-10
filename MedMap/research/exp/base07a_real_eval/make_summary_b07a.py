"""BASE-07A 최종 보고서(Q1~Q13 답) — 숫자는 공개 집계(outputs/b07a_public_RUN_B07A_02.json)·결함 기록에서 읽어 넣는다. 출력 REPORT_BASE07A.md."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = "RUN_B07A_02"
P = json.loads((HERE / "outputs" / f"b07a_public_{RUN}.json").read_text(encoding="utf-8"))
C, RT = P["counts"], P["rates"]
M = "<10"


def g(k):
    v = C.get(k, 0)
    return "가림" if v == M else v


def r(k):
    v = RT.get(k)
    if isinstance(v, dict):
        return f"{v['rate']:.3f}({v['num']}/{v['den']}, 95% {v['wilson95'][0]:.3f}–{v['wilson95'][1]:.3f})"
    return "가림"


def main():
    S = ("MET", "NOT_MET", "UNDETERMINED")
    xtf_ckd = {f"{a}->{b}": g(f"XTF:CKD:{a}:{b}:N") for a in ("MET", "ABNORMAL_UNPROVEN", "NOT_MET", "UNDETERMINED") for b in ("MET", "ABNORMAL_UNPROVEN", "NOT_MET", "UNDETERMINED") if f"XTF:CKD:{a}:{b}:N" in C}
    xtf_aki = {f"{a}->{b}": g(f"XTF:AKI:{a}:{b}:N") for a in S for b in S if f"XTF:AKI:{a}:{b}:N" in C}
    W = []
    w = W.append
    w("# MedMap BASE-07A 최종 보고서 — 실제 환자 신기능 기준 적용 평가·기존 CDSS 직접 비교\n")
    w(f"작성 2026-11-30. 단일 에이전트(서브에이전트 없음). TRACK A `exp/base07a_real_eval/`. 실데이터 실행 {RUN}(사용자 승인 파일·관문 통과, 봉인 출력). "
      "에이전트는 봉인 결과를 열람하지 않았고 아래 수치는 모두 가림 적용 공개 집계에서 나온다. **일치 지표는 독립 KDIGO 구현 대비 '규칙 구현 일치도'이며 임상 진단 정확도가 아니다.** "
      "실제 의사 잠정 진단·전문가 정답 없음. 제품·TRACK B·C 수정 없음. 커밋 없음.\n")
    w("세부 결과표(공개 집계 전체): `REPORT_BASE07A_RESULTS.md`. 사전 등록: `PREREG_B07A.md`(변경 1 포함). 논문 발표 성능(표 1): `docs/TABLE1_PUBLISHED_PERFORMANCE.md`.\n")
    w("## 실행 경과\n")
    w("1. BASE-06 잔여 결함 5건 수정(`docs/REPRO_FIX_B07A.md`, 변이 20/20).\n2. 사전 등록 고정 → 승인(사용자) → RUN_B07A_01(2026-11-30 15:01–17:46).\n"
      "3. RUN_01 공개 집계에서 결함 발견: ① MedMap 표본 2,000명 중 846명만 검토 — 요 비중 공백 단위로 통합 근거 계약이 환자 전체 중단(D10, 합성 재현·수정) ② 공개 보완 가림이 표끼리 연쇄·표 사이 합계로 역산 가능. "
      "사전 등록 '변경 1'(지표 정의 불변) → 재동결 → 새 승인(사용자) → RUN_B07A_02(18:1x–21:46). RUN_01 공개본은 로컬 보존만(외부·ZIP 제외).\n")
    w("## Q1~Q13\n")
    w(f"**Q1 실제 평가 환자** — 결과 보류(RENAL07 25%)·Ext-PE TEST 제외 후 첫 ED 방문 {g('COHORT:first_ed_visit_after_exclusions:ALL:N')}명, 성인 {P['n_cohort']}명. "
      f"MedMap 규칙·검토 표본 {P['n_sample_F']}명(도착~24h 크레아티닌 있는 환자, 해시 순), 추가 정보 선택 표본 {P['n_sample_H']}명.\n")
    w(f"**Q2 기준 적용 가능 환자(ED24, 가용성 v3)** — 크레아티닌 기록 {g('V3:ED24:SCR:A:YES')}, 해석 가능 {g('V3:ED24:SCR:F:YES')}, AKI 48h 기준 {g('V3:ED24:AKI_DETAIL:48H_CRITERION:YES')}, "
      f"7일 기저치 기준 {g('V3:ED24:AKI_DETAIL:7D_BASELINE_CRITERION:YES')}, 크레아티닌 병기 {g('V3:ED24:SCR:H:YES')}, CKD 만성성 자료 {g('V3:ED24:CKD_DETAIL:CHRONICITY_DATA:YES')}, "
      f"G 범주(안정 상태 확인) {g('V3:ED24:CKD_DETAIL:G_CATEGORY:YES')}, A 범주 {g('V3:ED24:CKD_DETAIL:A_CATEGORY:YES')}, G·A 동시 {g('V3:ED24:CKD_DETAIL:G_AND_A:YES')}. "
      f"보고 eGFR 은 기록 {g('V3:ED24:EGFR_REPORTED_DETAIL:RECORD_IN_FRAME:YES')}명이지만 수치 해석 가능 {g('V3:ED24:EGFR_REPORTED_DETAIL:NUMERIC_INTERPRETABLE:YES')}(기록 ≠ 해석 가능). "
      f"전해질 4종 모두 {g('V3:ED24:ELECTROLYTES:F_ALL4:YES')} / 하나 이상 {g('V3:ED24:ELECTROLYTES:F_ANY:YES')}. 소변량 0(원천 없음).\n")
    w("**Q3 단순 KDIGO·논문 알고리즘과의 일치(독립 KDIGO A 대비, 둘 다 판정한 환자)**\n")
    w("| 기준선 | 판정 일치 | KDIGO 일치 민감도 | KDIGO 일치 특이도 | MET 비율 차(− A, 붓스트랩 95%) |\n|---|---|---|---|---|")
    for n in ("B1_EHMANN", "B2_EHMANN", "B3_EHMANN", "C_NHS", "D1_CHEN", "D2_CHEN", "E_MIMIC"):
        w(f"| {n} | {r(n + ':agreement_determinate')} | {r(n + ':kdigo_concordance_sensitivity')} | {r(n + ':kdigo_concordance_specificity')} | {P['paired_bootstrap_ci_met_rate_diff_vs_A'].get(n + ':met_rate_minus_A')} |")
    w("\n'가림' = 구성 칸 중 1~9 칸(또는 보완 가림 칸)이 있어 비율을 공개하지 않음 — 값이 낮다는 뜻 아님. MET 비율 차는 환자 단위 붓스트랩(가림 대상 아님).\n")
    w(f"MedMap(K_B06) 대 A(표본): AKI {xtf_aki} · CKD {xtf_ckd}.\n")
    cz = lambda n, k: g(f"CAUSE:{n}:{k}:N")   # noqa: E731
    w(f"**Q4 차이 원인** — `REPORT_BASE07A_RESULTS.md` §3. '7일보다 오래된 기저치만'이 공개 칸 중 가장 큼(Ehmann ① {cz('B1_EHMANN', 'OLDER_BASELINE_ONLY')}·NHS 변형 {cz('C_NHS', 'OLDER_BASELINE_ONLY')}·Chen {cz('D1_CHEN', 'OLDER_BASELINE_ONLY')}명 — 180일·90일 기저치를 쓰는 기준선은 AKI 7일 정의 밖 변화를 AKI 로 판정). "
      f"결과 대기(채취 ≤T·저장 >T — mimic 변형 {cz('E_MIMIC', 'RESULT_PENDING_AT_T')}명, 원 코드가 storetime 을 쓰지 않음), 같은 시각 충돌(Ehmann ① {cz('B1_EHMANN', 'SAME_TIME_CONFLICT')}명). "
      f"**이탈**: 사전 등록 원인 목록의 '기저치 선택 방식 차이'·'지표 측정 선택 차이'·'시간 기준 차이(storetime 미사용)'·'eGFR 계산 불가'·'보고 eGFR 사용'을 원인 분류 코드에 구현하지 않아 그 몫이 '설명 안 됨'(Chen D1 {cz('D1_CHEN', 'UNEXPLAINED')}·Ehmann ③ {cz('B3_EHMANN', 'UNEXPLAINED')}명 등)으로 집계됨 — 재실행하지 않고 이탈로 보고(BASE-07B 에서 원인 분류 보완 후 재집계).\n")
    w(f"**Q5 검사 해석·근거 추적** — 표본 {g('GSUM:patients_reviewed:ALL:N')}명 엔진 예외 0(RUN_01 의 공백 단위 중단 해소), 검토 출력 소견 {g('GSUM:G_finding_rows:ALL:N')}행 중 원본 사건 ID 불일치 {g('GSUM:G_dangling_ids:ALL:N')}, 가설 누출 {g('GSUM:G_leaks:ALL:N')}. "
      "근거 추적은 형식상 정확(정확 ID). 해석의 임상적 정확성은 전문가 검수 전 평가 불가.\n")
    w(f"**Q6 AKI 병기·CKD 범주** — 둘 다 AKI 충족: 병기 교차 {{1:1 {g('XTF:STAGE:1:1:N')}, 2:2 {g('XTF:STAGE:2:2:N')}, 3:3 {g('XTF:STAGE:3:3:N')}}}(불일치 칸은 공개 집계에 없음 = 0). "
      f"CKD 둘 다 충족 {g('XTF:CKD:MET:MET:N')}명의 G 교차·A 교차는 대부분 가림(작은 칸). **CKD 판정 차이: A 'NOT_MET'(최근 eGFR ≥60) → MedMap 'UNDETERMINED' {g('XTF:CKD:NOT_MET:UNDETERMINED:N')}명** — "
      "MedMap 은 eGFR 정상만으로는 만성성 기준 '관측 미충족'을 표시하지 않고 정보 부족으로 둠(UACR 미확인). 규칙 정의 차이 — 결함 후보(Q12).\n")
    w(f"**Q7 판단 보류** — 코호트 전체 AKI 보류: 독립 KDIGO {r('B1_EHMANN:A_undetermined_rate')}, Ehmann {r('B1_EHMANN:undetermined_rate')}, Chen 보류형 {r('D2_CHEN:undetermined_rate')}. 주된 원인 = 도착~24h 크레아티닌 없음({g('STRAT:scr_in_ed24:NO:N')}명)·비교 측정 없음.\n")
    w(f"**Q8 BASE-05 진단 검토 실제 입력 동작** — 연구용 가설(AKI·CKD, RESEARCH_ASSIGNED) 2,000명 전원 출력 생성, 소견 범주 A {g('GCAT:A:ALL:N')}·B {g('GCAT:B:ALL:N')}·C {g('GCAT:C:ALL:N')}·F {g('GCAT:F:ALL:N')}·G {g('GCAT:G:ALL:N')}·H {g('GCAT:H:ALL:N')}·I {g('GCAT:I:ALL:N')}, "
      f"감별 후보 {g('GSUM:G_candidates:ALL:N')}, 복용 기록 없는 메트포르민 결론 {g('GSUM:G_safety_metformin_without_record:ALL:N')}. 정상 동작(형식) — 임상적 적절성 미평가. G(해석 불가) 비중이 큼 → 원인 점검 필요(Q12).\n")
    w(f"**Q9 BASE-06 추가 정보 선택 vs 단순 방식** — 150명: 항목 수 B {g('HSUM:B:n:N')} / C {g('HSUM:C:n:N')} / D {g('HSUM:D:n:N')}, 이미 확보 정보 재요청 B {g('HSUM:B:rerequest_valid:N')} / C {g('HSUM:C:rerequest_valid:N')} / D {g('HSUM:D:rerequest_valid:N')}, "
      f"결과 대기 재권고 0. AKI 충족 환자 반복 크레아티닌 유지 {g('HSUM:repeat_kept_when_aki_met:True:N')}. T→T2(최대 72h) 판정 변화 {g('HSUM:retro_judgment_changed:True:N')}/150. 동순위 묶음 {g('HSUM:D_tied_groups:ALL:N')}. "
      "개선된 점 = 재요청 제거·항목 수 감소(규칙상 보장된 동작). 소변량이 원천에 없어 소변량 확인이 150명 전원 핵심 항목 — 자료 공백이 선택을 지배. 최적 검사 선택·임상 유용성 아님.\n")
    w("**Q10 독립 참조 정답** — 없음. 진단 정확도(민감도·특이도·PPV·NPV·F1) **NOT_EVALUABLE**. 청구 코드(N17·584) 교차는 탐색용(결과 표 §6) — 코드 = 사후 청구 정보, 정답 아님.\n")
    w("**Q11 논문 성능과 공정 직접 비교 범위** — 같은 자료·같은 시점·같은 입력에서 '기저치 규칙' 비교까지(표 2). 논문의 정답(의사·신장내과 판정)이 없어 논문 수치(표 1)와 직접 비교 불가. "
      "NHS 는 기저치 원 사양 미확인(변형), mimic-code 는 ICU 원 구현이 아닌 크레아티닌 논리의 ED 적용(변형), Chen 은 본문 정의 부분 재현.\n")
    w("**Q12 추가로 고칠 핵심 결함**\n1. CKD '관측 미충족' 표시 누락(최근 eGFR ≥60 → MedMap UNDETERMINED, A NOT_MET) — 기준별 관측 상태 정의 보완.\n"
      "2. 원인 분류 코드 미구현 항목(기저치 방식·지표 선택·storetime·eGFR 계산 불가) → '설명 안 됨' 과대.\n3. 소견 범주 G(해석 불가) 비중 — 실제 표기(공백 단위 외 단위·검체 표기) 점검.\n"
      "4. 공개 가림 설계: 작은 칸이 섞인 표(NHS·mimic 교차표)는 핵심 비율이 가려짐 → 다음 공개는 '일치/불일치/보류' 3칸 요약 등 더 굵은 표로 사전 등록.\n5. 실행 시간이 사전 예상(약 1시간)의 약 3배(RUN_02: 18:1x–21:46) — 다음 실행 전 단계별 시간 측정.\n")
    w("**Q13 BASE-07B·전문가 검수 남은 작업** — `docs/BASE07B_PLAN.md`: ICU 자료(사용자 다운로드·프로젝트 기록 갱신 — `docs/ICU_DATA_ACQUISITION_B07A.md`), mimic-code 원 구현, 소변량 포함 비교, Q12 결함 수정, "
      "전문가 2인 검수(`docs/EXPERT_REVIEW_PLAN_B07A.md`, 층화 200명·양식 3종), RENAL07 보류 집합 독립 평가 1회.\n")
    w("## 공개·보호\n\n봉인 `~/medmap_base07a_sealed/RUN_B07A_0{1,2}`(권한 700, 에이전트 미열람). 공개 = 표 단위 1~9 가림·보완 가림·표 사이 합계 관계 보호·비율은 공개 칸으로만. "
      "이전 공개본(BASE-03·04 release)과 차이 1~9 쌍 점검(`outputs/cross_release_check_b07a.json`): 같은 주제 쌍 1건(정의·코호트 다름 — 소집단 노출 아님).\n")
    w("## 기능별 검증 상태(갱신)\n\n| 기능 | 구현 | 합성 검증 | 실제 환자 검증 | 전문가 검증 |\n|---|---|---|---|---|")
    for f, real in (("의료정보 입력·표준화·검사 해석", "동작 확인(2,000명 예외 0 — 형식)"), ("AKI 기준·병기(크레아티닌)", "독립 KDIGO 대비 일치 측정(규칙 구현 일치도)"),
                    ("CKD 만성성·G·A", "일치 측정 — 관측 미충족 표시 차이 발견"), ("지지·약화·모순·소견 대조", "동작 확인(연구용 가설)"), ("감별 후보", "동작 확인"),
                    ("추가 정보 선택", "동작 지표(150명)"), ("재평가(T→T2)", "동작 확인(150명)"), ("소변량 기준", "평가 불가(원천 없음)")):
        w(f"| {f} | 구현 | 완료 | {real} | 없음 |")
    (HERE / "REPORT_BASE07A.md").write_text("\n".join(W) + "\n", encoding="utf-8")
    print("SUMMARY", len(W))


if __name__ == "__main__":
    main()
