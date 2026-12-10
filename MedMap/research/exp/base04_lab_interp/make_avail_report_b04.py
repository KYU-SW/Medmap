"""BASE-04-AVAIL 결과·승인 체계 정정 문서 생성(숫자는 외부 공유용 공개본 avail_v2_public_RUN_B04AVAIL_02_release.json 에서만 — 봉인 파일 읽지 않음).
출력: docs/AVAIL_RESULT_B04.md, docs/GOVERNANCE_CORRECTION_B04.md"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
O, D = HERE / "outputs", HERE / "docs"


def main():
    p = json.loads((O / "avail_v2_public_RUN_B04AVAIL_02_release.json").read_text(encoding="utf-8"))
    c, nr, v1 = p["counts_v2"], p.get("near_total_ranges", {}), p["counts_v1_same_rows"]
    cr = json.loads((O / "cross_release_check.json").read_text(encoding="utf-8"))

    def g(k):
        return nr.get(k) or c.get(k, 0)
    N = c["COHORT:subjects:ALL:N"]
    L = ["# BASE-04-AVAIL 실데이터 가용성 결과(RUN_B04AVAIL_02, 외부 공유용 공개본 — 자동 생성)", "",
         f"Ext-PE DEV 환자 {c['COHORT:dev_subjects_in_extpe:ALL:N']} 중 ED 방문 {N}명(분모). TEST 분할 미계수, PE 라벨 미사용. 가용성일 뿐 진단 가능률·CDSS 정확도 아님. 정상·이상 값은 세지 않음.",
         "표기: `<10` = 가림(1~9 작은 칸 **또는** 역산 방지 차분·보완 가림 — 실제 값이 10 이상일 수 있음). `a–b` = '없음'이 1~9 라 가려진 '있음'의 범위. 0 = 해당 환자 없음.",
         f"labevents 이상 행 {c.get('QA:labevents_malformed_or_unmatched_rows:ALL:N')}. 실행: 사용자 승인(프로젝트 기록 경로) → 관문 통과 → 봉인 출력 → 공개 가림 → 이전 공개본 역산 점검(관련 지표 차이 1~9 칸 추가 가림: UACR ED24 E·F·A 범주).", "",
         "## 1. 검사 묶음별 단계(환자 수, YES)", "", "| 묶음 | 틀 | A 기록 | B 유효 값 | C 단위 | D 검체·방법 | E 틀 안 가용 | F 해석 가능 | G 기준 적용 | H 중증도 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for grp in ("SCR", "EGFR_REPORTED", "UACR", "URINALYSIS", "ELECTROLYTES", "BUN", "BLOOD_GAS"):
        for f in ("ED24", "RETRO"):
            row = [str(g(f"{f}:{grp}:{s}:YES")) if (f"{f}:{grp}:{s}:YES" in c or f"{f}:{grp}:{s}:NO" in c) else "-" for s in "ABCDEFGH"]
            L.append(f"| {grp} | {f} | " + " | ".join(row) + " |")
    L += ["", "## 2. AKI 평가 가능 범위", "", "| 항목 | ED24(도착+24h 판단) | RETRO(입원 종료까지 사후) |", "|---|---|---|"]
    lab = {"48H_CRITERION": "48시간 기준 적용 가능", "7D_BASELINE_CRITERION": "7일 측정 기저치 기준 적용 가능", "OLDER_BASELINE_PRESUMPTION_NEEDED": "과거(7~365일) 기저치만 — 발생 시점 추정 필요",
           "NO_PRIOR_SCR": "이전 크레아티닌 없음", "UO_CRITERION": "소변량 기준 적용 가능", "SCR_STAGING": "크레아티닌 기준 병기 평가 가능", "FULL_STAGING_SCR_AND_UO": "전체 병기(크레아티닌+소변량)"}
    for k, t in lab.items():
        L.append(f"| {t} | {g(f'ED24:AKI_DETAIL:{k}:YES')} | {g(f'RETRO:AKI_DETAIL:{k}:YES')} |")
    L += ["", "## 3. CKD 평가 가능 범위", "", "| 항목 | ED24 | RETRO |", "|---|---|---|"]
    lab = {"EGFR_REPORTED": "eGFR 직접 보고값 이용 가능(틀 안)", "EGFR_CALCULABLE": "eGFR 계산 가능", "LONGTERM_COMPARISON": "장기 신장 기능 비교(≥90일 전 크레아티닌)",
           "CHRONICITY_DATA": "만성성 판단 자료 확보", "G_CATEGORY": "G 범주 평가 가능", "A_CATEGORY": "A 범주 평가 가능", "G_AND_A": "G·A 모두"}
    for k, t in lab.items():
        L.append(f"| {t} | {g(f'ED24:CKD_DETAIL:{k}:YES')} | {g(f'RETRO:CKD_DETAIL:{k}:YES')} |")
    L += ["", f"추가: eGFR 계산용 인구학 정보(성인·나이·성별·비식별 아님) {g('EXTRA:egfr_calculable_demographics:YES')}명, 도착 전 투석 진단 코드 {g('EXTRA:krt_dx_code_before_arrival:YES')}명(청구 코드·시각 없음), 소변량·체중 원천 없음.", "",
          "## 4. v1(BASE-03) 대 v2 비교 — 같은 행 재계산", "", "v1 지표를 이번 실행에서 같은 자료로 다시 계산한 값이 BASE-03 공개본(RUN_B03AVAIL_01)과 17개 항목 모두 같음(재현). v1 은 미래 결과·가용 시각 없는 기저치·빈 값·0/NaN 을 포함한 정의.", "",
          "| 내용 | v1(결함 포함) | v2 ED24 | v2 RETRO | 차이의 의미 |", "|---|---|---|---|---|",
          f"| 48시간 비교 가능 | {v1.get('aki_delta_evaluable:YES')} | {g('ED24:AKI_DETAIL:48H_CRITERION:YES')} | {g('RETRO:AKI_DETAIL:48H_CRITERION:YES')} | v1 은 판단 시점 이후 값 포함(결함 1) — ED24 에서 줄어듦 |",
          f"| 7일 측정 기저치 | {v1.get('aki_ratio_7d_baseline:YES')} | {g('ED24:AKI_DETAIL:7D_BASELINE_CRITERION:YES')} | {g('RETRO:AKI_DETAIL:7D_BASELINE_CRITERION:YES')} | v1 은 가용 시각 없는 기저치 포함(결함 2) |",
          f"| 과거 기저치만 | {v1.get('aki_ratio_older_baseline_only:YES')} | {g('ED24:AKI_DETAIL:OLDER_BASELINE_PRESUMPTION_NEEDED:YES')} | {g('RETRO:AKI_DETAIL:OLDER_BASELINE_PRESUMPTION_NEEDED:YES')} | |",
          f"| 지표 크레아티닌(도착~24h) | {v1.get('scr_index_24h:YES')} | E={g('ED24:SCR:E:YES')} | E={g('RETRO:SCR:E:YES')} | v2 는 0·NaN·단위 불명 제외(결함 5) |",
          f"| CKD 장기 비교(≥90일) | {v1.get('ckd_egfr_chronicity_evaluable:YES')} | {g('ED24:CKD_DETAIL:LONGTERM_COMPARISON:YES')} | {g('RETRO:CKD_DETAIL:LONGTERM_COMPARISON:YES')} | v2 는 가용 시각 조건 |",
          f"| UACR 있음 | {v1.get('uacr_any:YES')} | B={g('ED24:UACR:B:YES')}, E={g('ED24:UACR:E:YES')} | E={g('RETRO:UACR:E:YES')} | v2 는 틀 안 가용만 |",
          f"| UACR 90일 지속 | {v1.get('uacr_chronicity_evaluable:YES')} | {g('ED24:UACR:G:YES')} | {g('RETRO:UACR:G:YES')} | v1 은 미래 UACR 포함(결함 3) |",
          f"| 전해질 | {v1.get('electrolytes_index_24h:YES')}(4종 모두, 빈 값 포함 — 결함 4) | F={g('ED24:ELECTROLYTES:F:YES')}(4종 중 하나 이상 해석 가능) | F={g('RETRO:ELECTROLYTES:F:YES')} | 정의가 달라 직접 비교 불가 |",
          f"| eGFR 보고값 | {v1.get('egfr_reported_numeric:YES')}(아무 때) | C={g('ED24:EGFR_REPORTED:C:YES')}, E={g('ED24:EGFR_REPORTED:E:YES')} | E={g('RETRO:EGFR_REPORTED:E:YES')} | 수치 보고값은 첫 ED 방문 입원 안에 없음 |", "",
          "## 5. 해석(이 집계로 말할 수 있는 것만)",
          f"- 크레아티닌 기록·유효 값·단위·검체는 거의 전원({g('ED24:SCR:A:YES')}명 범위), AKI 48시간 기준 적용 가능 ED24 {g('ED24:AKI_DETAIL:48H_CRITERION:YES')}명·사후 {g('RETRO:AKI_DETAIL:48H_CRITERION:YES')}명. 7일 측정 기저치·크레아티닌 병기 수치는 가림으로 공개 불가.",
          "- 소변량 기준·전체 병기: 원천 없음 → 0. AKI 병기는 크레아티닌 기준까지만 가능.",
          f"- eGFR 계산 가능 ED24 {g('ED24:CKD_DETAIL:EGFR_CALCULABLE:YES')}명. 검사실 보고 eGFR 은 수치 보고가 있어도 첫 방문 틀 안에는 없음(시점 분포: 보고값 행 대부분이 단위 없음·'>60' 형태 또는 이후 방문).",
          f"- RETRO 틀은 입원이 없는 ED 방문이면 ED 퇴실 시각에 끝남(사전 등록 정의) — 그래서 일부 지표가 ED24 보다 작을 수 있음(eGFR 계산 가능 ED24 {g('ED24:CKD_DETAIL:EGFR_CALCULABLE:YES')} 대 RETRO {g('RETRO:CKD_DETAIL:EGFR_CALCULABLE:YES')}).",
          "- 단계가 촘촘해(A~H, 두 틀, 세부 지표) 차분·보완 가림이 연쇄되어 많은 칸이 공개되지 못함 — 공개용 지표 묶음을 줄여 사전 등록해야 함(BASE-05).",
          f"- 이전 공개본과의 역산 점검: 서로 다른 공개본 정수 쌍 중 차이 1~9 {cr['n_small_diff_pairs']}쌍(대부분 무관 지표의 우연 근접) — 관련 지표 쌍은 UACR(추가 가림)·48시간(정의 양방향 상이 — 유지)."]
    (D / "AVAIL_RESULT_B04.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    G = ["# 연구 승인 체계 정정(BASE-04, 2026-11-30)", "", "상세 이력: `exp/project_governance/CHANGE_LOG.md`.", "",
         "## 공식 규정 확인 결과(원문, 2026-11-30)", "", "| 출처 | 확인 내용 |", "|---|---|",
         "| PhysioNet Credentialed Health Data Use Agreement(MIMIC-IV 3.1) | 10개 의무 — 재식별 금지, 신원 노출 방지, 접근 공유 금지, 보안, 식별정보 발견 시 PHI-report@physionet.org 신고, 연구 목적, 인간대상연구 보호·HIPAA 교육 이수, 목적 기재, 결과 공개 시 코드 공개, 종료 후 의무 유지. **IRB 조항 없음** |",
         "| 생명윤리법 제2조 제1호 | 인간대상연구 = 물리적 개입·상호작용 연구 또는 개인 식별 정보 이용 연구로서 복지부령이 정하는 연구 |",
         "| 같은 법 제15조 | ① 인간대상연구는 기관위원회 심의 ② 위험 미미 + 복지부령 기준 → 심의 면제 가능 |",
         "| 시행규칙 제2조 | ① 1 물리적 개입 2 상호작용 3 식별 정보 이용 연구 ② 제외 연구(공공 프로그램 평가, 통상 교육) |",
         "| 시행규칙 제13조 ① 3호 | '연구대상자등에 대한 기존의 자료나 문서를 이용하는 연구'(공개 정보 또는 개인식별정보 미수집·기록) → 심의면제 가능 |", "",
         "## 구분", "", "| 구분 | 이 프로젝트(비식별 MIMIC 후향 분석) |", "|---|---|",
         "| 정식 IRB 심의가 필요한 연구 | 해당 근거 확인 안 됨(식별 정보·개입·상호작용 없음) |",
         "| 심의면제 대상이 될 수 있는 연구 | 인간대상연구로 보더라도 시행규칙 제13조 ①3 '기존 자료 이용' |",
         "| 인간대상연구 비해당 가능성 | 있음 — 시행규칙 제2조 ① 세 유형 모두 해당 안 될 가능성(법령 해석, 공식 판정 아님) |",
         "| 기관 자체 규정 확인이 필요한 연구 | 소속 기관 규정 **미확인**(그대로 기록) — 법령·DUA 상 실행 금지 조건은 확인 안 됨 |", "",
         "## 과도했던 내부 조건", "- 실험마다 데이터 이용 조건 확인(C05)과 기관·IRB 상태(C06: IRB 승인·면제·불요 확인 또는 법령 근거 판단 기재)를 새로 요구 — 같은 범위 후속 실험에서도 반복",
         "- IRB 관련 항목이 비어 있으면 실행 차단(법령·DUA 에 그런 의무 없음)", "- BASE-03-AVAIL 승인 파일에 EXP-DO-08 값 자동 복사(안내 오류 — 기록 보존)", "",
         "## 수정한 승인 조건", "- 프로젝트 단위 기록(`project_governance/PROJECT_DATA_GOVERNANCE.json`, 2026-11-30 10:00 사용자 생성): 데이터 접근 자격·교육, DUA 의무, 연구 목적, 허용 데이터셋, 개인정보 보호, 로컬 분석, 외부 전송 제한, TEST 보호, 연구윤리 상태(IRB 승인·면제 NOT_OBTAINED, 기관 규정 UNCONFIRMED, 실행 차단 요건 미식별), 재검토 조건 7종",
         "- 실험 관문: 승인 파일이 프로젝트 기록(sha 일치)을 참조하면 C05·C06 대신 프로젝트 기록 확인. 실험별 범위 검사는 그대로",
         "- 기존 governance_v5·이전 실험 승인 파일 수정 없음", "",
         "## 그대로 유지한 보호 조건", "Ext-PE TEST 금지 · PE 참조 라벨 금지 · 봉인 평가 자료 접근 금지 · 환자별 결과·원본 외부 전송 금지 · 작은 칸·보완 가림 + 기계 점검 · 이전 공개본 역산 점검(이번 추가) · 사전 등록·코드 고정 해시 · 결과·실패 기록 보존 · 출력 격리(봉인 폴더 700, 표준출력 한 줄)", "",
         "## 확인된 사항 / 미확인 사항", "- 확인(사용자): PhysioNet 자격 승인·필수 교육 이수(프로젝트 기록), BASE-04-AVAIL 작업 범위 승인(지시문 §3 + 승인 파일)",
         "- 확인(원문): DUA 의무 10개, IRB 조항 없음, 생명윤리법·시행규칙 조문", "- 미확인: 소속 기관 자체 규정(UNCONFIRMED 로 기록 — 실행 차단 조건 아님으로 판단, 확인 시 프로젝트 기록 갱신)",
         "- 받지 않음: IRB 승인·심의면제(기록하지 않음)"]
    (D / "GOVERNANCE_CORRECTION_B04.md").write_text("\n".join(G) + "\n", encoding="utf-8")
    print("AVAIL_DOCS_WRITTEN")


if __name__ == "__main__":
    main()
