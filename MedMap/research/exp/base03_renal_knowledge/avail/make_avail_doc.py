"""공개 가림 집계(outputs/avail_public_<RUN>.json) → docs/DATA_AVAILABILITY_RESULT_B03.md(숫자는 파일에서 생성). 봉인 파일은 읽지 않는다."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H / "avail"))
import public_avail as PA
RUN = sys.argv[1] if len(sys.argv) > 1 else "RUN_B03AVAIL_01"
p = json.loads((H / "outputs" / f"avail_public_{RUN}.json").read_text(encoding="utf-8"))
assert PA.check(p) == [], "기계 점검 실패 — 문서 생성 중단"
a = p["availability"]
LAB = {"scr_any": "크레아티닌 수치 한 번 이상", "scr_index_24h": "지표 크레아티닌(도착~24h 채취·가용)", "aki_delta_evaluable": "AKI 정의 1 비교 가능(지표 앞뒤 48h 다른 SCr)",
       "aki_ratio_7d_baseline": "AKI 정의 2 측정 기저치(지표 전 7일)", "aki_ratio_older_baseline_only": "7~365일 전 기저치만", "aki_no_prior_scr": "지표 이전 SCr 없음",
       "aki_scr_criterion_evaluable": "AKI 크레아티닌 기준 적용 가능(정의 1 또는 2)", "ckd_egfr_chronicity_evaluable": "CKD 만성성 평가 가능(지표 전 ≥90일 SCr)",
       "egfr_reported_numeric": "eGFR 보고값 수치", "uacr_any": "UACR 한 번 이상", "uacr_chronicity_evaluable": "UACR 90일 간격 2회 이상", "urinalysis_any": "요검사(혈·단백·비중)",
       "electrolytes_index_24h": "도착~24h Na·K·HCO3·BUN 모두", "ref_scr_48h": "지표 후 48h SCr(AKI 참조 후보)", "ref_scr_7d": "지표 후 7일 SCr", "ref_scr_90_365d": "지표 후 90~365일 SCr(CKD 참조 후보)",
       "krt_dx_code_before_T": "T 이전 투석 진단 코드(청구 코드)"}
L = [f"# 신기능 자료 가용성 결과({RUN}, Ext-PE DEV, 환자 단위 — 공개 가림본)", "",
     "봉인 실행: 사용자 승인 파일(USER_APPROVAL_BASE-03-AVAIL.json, 2026-11-29 사용자 생성) → 관문 통과 → 봉인 파일만 출력(SEALED_WRITTEN) → 공개 가림(1~9 칸·차분·보완 가림) 기계 점검 통과.",
     "TEST 분할 행은 세지 않음. 진단 성능 평가 아님(라벨 미사용).", "",
     f"- Ext-PE DEV 환자 {a['cohort:dev_subjects_in_extpe']} 중 ED 방문 있는 환자 {a['cohort:dev_subjects_with_ed_visit']}(분모). labevents 이상 행 {a['qa:labevents_malformed_or_unmatched_rows']}.",
     "- 주의: AKI·참조 지표의 NO 에는 지표 크레아티닌이 없는 환자도 포함된다(분모 = ED 방문 환자 전체).", "",
     "| 지표 | YES | NO |", "|---|---|---|"]
for k, lab in LAB.items():
    L.append(f"| {lab} (`{k}`) | {a[f'{k}:YES']} | {a[f'{k}:NO']} |")
L += ["| 소변량 기준 적용 가능 | 원천 없음(icu outputevents 로컬 없음) | — |", "| 체중 | 원천 없음(omr·chartevents 로컬 없음) | — |",
      "| 약물·영상 소견 | 승인 범위 밖(세지 않음) | — |", "", "`<10` = 1~9 또는 같은 묶음 역산 방지를 위한 보완 가림.",
      "", "## 해석(이 집계로 말할 수 있는 것만)",
      f"- AKI 크레아티닌 기준: 지표 크레아티닌 {a['scr_index_24h:YES']}명 중 48시간 비교 가능 {a['aki_delta_evaluable:YES']}명, 7일 측정 기저치 {a['aki_ratio_7d_baseline:YES']}명, 이전 측정 없음 {a['aki_no_prior_scr:YES']}명 — 비율 기준은 측정 기저치가 적어 대부분 '추정 필요(UNCERTAIN)'가 될 것.",
      "- AKI 소변량 기준: 이 자료로는 0명(원천 없음) — 소변량 기준 AKI·병기는 실데이터에서 평가 불가.",
      f"- CKD 만성성(지표 전 ≥90일 SCr) {a['ckd_egfr_chronicity_evaluable:YES']}명, UACR 지속 평가 {a['uacr_chronicity_evaluable:YES']}명 — G 범주 평가 후보는 있으나 A 범주는 소수.",
      f"- 참조 기준 구성 후보: 지표 후 48h SCr {a['ref_scr_48h:YES']}명, 90~365일 SCr {a['ref_scr_90_365d:YES']}명(판단 시점 이후 값 — 입력과 같은 크레아티닌이라 순환 위험은 사전 등록에서 따로 다룰 것).",
      f"- eGFR 보고값은 {a['egfr_reported_numeric:YES']}명만 — 대부분 계산값(CKD-EPI 2021)에 의존."]
(H / "docs" / "DATA_AVAILABILITY_RESULT_B03.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("DOC_WRITTEN")
