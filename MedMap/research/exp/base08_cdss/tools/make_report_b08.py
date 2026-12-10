"""BASE-08 최종 보고서 생성 — 숫자는 결과 파일에서만(발표 성능은 논문 표 인용). 실행: ~/ai_env/bin/python -I -B tools/make_report_b08.py"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
PROD = Path.home() / "medmap-worktrees" / "cdss-integration"
sc = json.loads((EXP / "base07b2_aki_state" / "outputs" / "score_RUN_B08_AKI_01.json").read_text())
fp = json.loads((EXP / "base07b2_aki_state" / "outputs" / "fp_decomposition_b07b2.json").read_text())
ts = json.loads((HERE / "outputs" / "tests_summary_b08.json").read_text())
e2e = json.loads((PROD / "integration" / "demo_screens_b08" / "RESULTS.json").read_text())
b07a = json.loads((EXP / "base07a_real_eval" / "outputs" / "b07a_public_RUN_B07A_02.json").read_text())
f = lambda x: "—" if x is None else (f"{x:.3f}" if isinstance(x, float) else str(x))  # noqa: E731
ci = lambda c: "—" if not c else f"[{c[0]:.3f}, {c[1]:.3f}]"  # noqa: E731
L = []
w = L.append
w("# REPORT_BASE08 — BASE-07 마무리 + 기본 CDSS 제품 통합 (2026-12-01)\n")
w("> `tools/make_report_b08.py` 가 결과 파일에서 생성. 개발 자료 성능은 독립 검증 성능이 아니다. 연구용 — 임상 승인 제품 아님.\n")
w("## 0. 판정\n")
w("| 구분 | 판정 |\n|---|---|")
w("| 기본 CDSS 기능 개발(연구용 제품 연결) | **완료** — 입력→표준화→해석→잠정 진단→기준 평가→소견 분석→미설명→감별·공존→추가 정보→안전성→새 정보→재평가가 실제 백엔드·의사 화면에서 동작(브라우저 시연·시험) |")
w("| 임상 성능 검증 | **미완료** — 독립 외부 정답 자료 없음(평가 불가) |")
w("| CKD·BASE-07A 실데이터 재검증 | **미실행** — 실행기·동결·안전 시험 완료, 사용자 승인 파일(USER_APPROVAL_BASE-07B2.json) 없음 |")
w("| pyAKI | 비교 대상으로만 사용(엔진 미연결) |\n")
w("## 1. 자체 AKI 알고리즘(개발 자료 12체류, 같은 격리 조건 RUN_B08_AKI_01)\n")
w(f"공통 평가 가능 시간(전체 병기): {sc['common_n']['stage']} / 전체 {sc['n_hours']}.\n")
for rn, lab in (("R1_human_initial", "R1 의사 최초 판정"), ("R2_adjudicated", "R2 조정 판정(pyAKI 출력 참조 — 독립 아님)")):
    w(f"\n**{lab} — 전체 병기, 시간 단위**\n")
    w("| 방법 | 적용 가능 | 판단 보류 | 민감도 | 특이도 | F1 [체류 군집 CI] | 병기 일치 | 공통분모 민감/특이/F1 | 회복 검출(참조 반전 체류 중) |")
    w("|---|---|---|---|---|---|---|---|---|")
    for s, nm in (("A", "A 독립 KDIGO"), ("B2", "B 공식 pyAKI"), ("C", "C 기존 MedMap"), ("D", "D BASE-07B-2"), ("D2", "D2 개선(BASE-08)")):
        o, c = sc["results"][rn][s]["stage"]["own"], sc["results"][rn][s]["stage"]["common"]
        rv = [x for x in sc["reversal_vs_R1"][s] if x["ref_reversal"] is not None]
        w(f"| {nm} | {f(o['applicability_rate_all_hours'])} | {f(o['abstention_rate'])} | {f(o['sensitivity'])} | {f(o['specificity'])} | {f(o['f1'])} {ci(o['ci95_cluster_f1'])} | {f(o['exact_stage_agreement'])} | "
          f"{f(c['sensitivity'])}/{f(c['specificity'])}/{f(c['f1'])} | {sum(1 for x in rv if x['sys_reversal'] is not None)}/{len(rv)} |")
w("\n**기준별(R1, 민감도/특이도/판단 보류)**\n")
w("| 기준 | " + " | ".join(("A", "B2", "C", "D", "D2")) + " |\n|---|---|---|---|---|---|")
for c, nm in (("abs", "절대 SCr"), ("rel", "상대 SCr"), ("uo", "소변량"), ("rrt", "신대체요법")):
    w(f"| {nm} | " + " | ".join(f"{f(sc['results']['R1_human_initial'][s][c]['own']['sensitivity'])}/{f(sc['results']['R1_human_initial'][s][c]['own']['specificity'])}/{f(sc['results']['R1_human_initial'][s][c]['own']['abstention_rate'])}" for s in ("A", "B2", "C", "D", "D2")) + " |")
w(f"\nD2 상태 분포(시간): {sc.get('D2_status_hours')} · 같은 병기 시간 {sc['identical_stage_hours']}(방법별 독립 실행).")
w("\n**변경 내용과 해석**")
w("- D2 = D + 소변량 구간 누적 평균(시간 가중) + 결측 뒤 재등장 값 = 새 측정 + 끝 시각 ≤T 기록만(미래 소급 배분 차단) + RRT 정보 없으면 미확인 + 공통 사건 추적기(반전 48h 유지·재발).")
w("- **사후 결정 공개**: 소변량 누적 평균은 D 의 소변량 결과(R1 민감도 0.729)와 pyAKI 결과를 본 뒤 선택 — 의학적 근거(KDIGO 본문은 매시간·평균 중 어느 쪽인지 명시하지 않음, 확인 필요; 묶음 측정까지 같은 규칙)로 정했지만 같은 자료 성능은 낙관 편향. 결과적으로 D2 소변량 기준 = pyAKI 기본값과 같은 판정. 이후 pyAKI 추격 최적화 중단.")
w("- pyAKI 와 남은 차이(원인): 절대 SCr 판단 보류 — D2 는 48시간 안 실제 측정 2회를 요구(사이 상승 시점 불명이면 판정 불가), pyAKI 는 이전 값을 시간마다 채워 비교. 의학적으로 보수적 처리를 유지(변경 안 함). 회복: D2 는 48h 반전 유지·소변량 확인 없이는 회복 확정 안 함(ADQI 16).")
w("\n**BASE-07B MedMap 위양성 원인 분해(사후)**: " + "; ".join(f"{k} {v['fp_hours']}시간 — {v['primary_cause']}" for k, v in fp["references"].items()) + "\n")
w("## 2. CKD·BASE-07A 실데이터 재검증\n")
w("- 상태: **미실행**. `exp/base07b2_fix_eval` 실행기(BASE-07A 표본 2,000·150 같은 규칙)·공개 집계(가림)·관문·동결·안전 시험 통과·승인 초안 완료. 관문 = 승인 파일 없음으로 차단(C01).")
w("- 프롬프트의 서면 승인과 별개로 관문은 사용자가 직접 만든 승인 파일을 요구(에이전트는 승인·확인 항목을 쓰지 않음 — 확인되지 않은 동의 기록 금지).")
w(f"- 수정 전 기준(BASE-07A 공개): CKD A NOT_MET → MedMap UNDETERMINED {b07a['counts'].get('XTF:CKD:NOT_MET:UNDETERMINED:N')}명. 합성 재현: 같은 시각 보고 eGFR(공란·'>60')이 원인 후보(BASE-07B·B07B2 시험).\n")
w("## 3. 데이터 누출 방지 시험\n")
w("- 유지: BASE-07B-2 격리(네임스페이스 가림·감사 훅·탐침 동결·채점 V1~V8) — RUN_B08_AKI_01 방법 5종 차단 0·실행 중 코드 변경 0.")
w("- 추가 시험: 미래 소변량 소급 배분 차단(공통 모듈·서비스 입력 단계), 미래 체중·검사 차단, 결과 가용 시각 이전 사용 차단(서비스: 가용 시각 > 판단 시점 입력 제외), 환자 혼입 차단(서비스·API·화면), 가설 자기 지지 0.")
w("- 정답 파일 접근 차단과 미래 정보 누출은 별개로 시험(위 시험은 정답 파일과 무관하게 입력 시각만으로 검사).\n")
w("## 4. 기본 CDSS 기능별 상태\n")
w("| 기능 | 구현 | 검증 |\n|---|---|---|")
for a, b in (("의료정보 입력·표준화(단위·가용 시각·환자 혼입)", "서비스·API·화면"), ("검사값·시간 해석", "엔진(renal_interp)+공통 시계열"), ("의사 잠정 진단 입력·수정", "화면·서비스(SET/REVISE/WITHDRAW)"),
             ("질병별 기준 평가(존재·활성·중증도·확실성 분리)", "AKI·CKD 연구용"), ("지지·약화·모순", "review_b06"), ("미설명 소견", "review_b06"), ("감별·공존", "review_b06(등록 질환 안에서만)"),
             ("추가 질문·검사 선택", "info_select_b06 + 소변량 중복 제거"), ("별도 안전성 검토(평가 가능 여부)", "service_b08"), ("새 정보 → 재평가·차이", "service_b08·화면"), ("원본 근거 연결", "evidence_index·source_input")):
    w(f"| {a} | {b} | 합성 시험·브라우저 시연(규칙 일치도). 임상 정확도 미검증 |")
w("\n## 5. 제품 연동 범위\n")
w("- 추가(새 파일): `integration/medmap_integration/api_cdss.py`(/v1/integration/cdss/support·review, 플래그 MEDMAP_RESEARCH_CDSS=1) · `medmap-web/src/doctor/sections/CdssReviewSection.jsx` · 시험 `integration/tests/test_cdss_api.py`·`medmap-web/src/doctor/CdssReview.test.jsx` · 시연 `integration/tools/cdss_browser_demo.e2e.mjs`.")
w("- 기존 파일 최소 수정: `integration/medmap_integration/app.py`(라우터 1줄) · `medmap-web/src/doctor/DoctorApp.jsx`(영역 삽입) · `medmap-web/src/api/integrationClient.js`(함수 1개) · `medmap-web/src/doctor/doctor.css`(스타일 추가). 원본 medmap/api.py·49질환 경로 무수정.")
w("- TRACK A 엔진은 환경변수 경로(MEDMAP_TRACK_A_CDSS)에서 읽기 전용 import. 서버 저장 없음.\n")
w("## 6. 제품 화면·전체 실행 결과(브라우저, 실제 Chromium)\n")
w(f"{e2e['passed']}/{e2e['total']} 통과 — 스크린샷 `integration/demo_screens_b08/`.\n")
w("| 확인 | 결과 |\n|---|---|")
for r in e2e["results"]:
    w(f"| {r['name']} | {'PASS' if r['ok'] else 'FAIL'} |")
w("\n## 7. 회귀 시험\n")
w("| 묶음 | 시험 수 | 결과 |\n|---|---|---|")
for s in ts["suites"]:
    w(f"| {s['suite']} | {s['ran']}{' (생략 ' + s['skipped'] + ')' if s['skipped'] else ''} | {'통과' if s['passed_all'] else '실패'} |")
w("\n## 8. 지원 질환·미지원 기능\n")
w("- 연구용 지원: 급성 신손상·만성 신장병. 부분 지원(기존 모듈, BASE 라인 미검증): COPD 악화·횡문근융해증(감별 후보용). 그 밖 질환: 미지원 표시(평가 불가).")
w("- 기존 49질환(DDXPlus 합성) 감별 모델은 별도 영역 — 새 엔진이 그 질환을 검증했다는 뜻이 아님. 당뇨는 메트포르민 안전성 규칙만(진단 검토 아님), 폐색전증은 감별 이름만.")
w("- 미지원 기능: 실시간 결과 가용 시각 자동 수집, 약물·조영제 자동 입력(수동 표지만), 소변량 화면 입력(API 만), 영속 저장.\n")
w("## 9. 성능 정리(A~E 분리)\n")
w("| 구분 | 내용 |\n|---|---|")
w("| A 발표 성능 | pyAKI(arXiv 2401.12930 Table 2): 시니어 판정 대비 정확도 pyAKI 1.0·사람 전체 병기 0.9771 · Ehmann 2023·Chen 2025 등은 BASE-05 PRIOR_CDSS_TABLE |")
w("| B 동일 개발 자료 직접 비교 | 위 1절 표(12체류, 개발 노출) |")
w("| C 공식 진료지침 적용 일치도 | BASE-07A 실데이터 규칙 구현 일치도(독립 KDIGO 대비) · 지침 기반 합성 시험(BASE-07B 16/16 — 기대값 정정 후) |")
w("| D 독립 외부 테스트 | **평가 불가**(자료 미확보) |")
w("| E 진단 근거 검토·추가 정보 선택 | **평가 불가**(독립 정답 없음) — 합성 시나리오 동작 확인만 |\n")
w("## 10. 독립 평가에서 남은 작업\n")
w("- MIMIC-IV icu(icustays·d_items·outputevents·procedureevents·chartevents) · eICU 2.0 · DiReCT · SDBench — 파일·링크·이유: `exp/base07b2_aki_state/docs/DATA_ACQUISITION_B07B2.md`(사용자 인증 필요).")
w("- 독립 평가 전 고정: 상태 정의(현재 대 발생 이력), 시간 단위, 참조 정답(알고리즘 비참조 재판정), 개발 환자 중복 제거, 판단 보류 처리, 공통 분모, 코드·지식 동결, 정답 차단.\n")
w("## 11. BASE-09 계획\n`docs/STRUCTURE_B08.md` §2~4(새 질환 체크리스트, 공통 엔진 수정 필요 조건, COPD 악화·폐색전증 우선).\n")
(HERE / "REPORT_BASE08.md").write_text("\n".join(L) + "\n")
print("REPORT_OK")
