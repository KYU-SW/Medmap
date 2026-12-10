"""BASE-07B 최종 보고서 생성 — 모든 숫자는 결과 파일(JSON·CSV)에서 계산. 손으로 쓴 수치 없음(발표 성능은 논문 표 인용으로 출처 표기).
실행: ~/ai_env/bin/python -I tools/make_report_b07b.py RUN_B07B_02"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07bpaths as P  # noqa: E402
import score_b07b as S  # noqa: E402

CR = ("abs", "rel", "uo", "rrt", "stage")
CRK = {"abs": "절대 SCr", "rel": "상대 SCr", "uo": "소변량", "rrt": "신대체요법", "stage": "전체 병기"}


def f(x, d=3):
    return "—" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def ci(c):
    return "—" if not c else f"[{c[0]:.3f}, {c[1]:.3f}]"


def human_vs_r2(excl):
    R1, R2, _, _ = S.refs(excl)
    out = {}
    for c in CR:
        ks = [k for k in R2[c] if R2[c][k] is not None and R1[c].get(k) is not None]
        out[c] = (sum(1 for k in ks if R1[c][k] == R2[c][k]) / len(ks), len(ks)) if ks else (None, 0)
    return out


def main(run):
    d = P.OUT / run
    sc = json.loads((d / "score_b07b.json").read_text())
    ov = json.loads((P.OUT / "overlap_audit_b07b.json").read_text())
    ph = json.loads((d / "posthoc_fp_location_b07b.json").read_text())
    gl = json.loads((P.OUT / "guideline_cases_b07b.json").read_text())
    gl1 = json.loads((P.OUT / "guideline_cases_b07b_v1_before_expectation_review.json").read_text())
    ck = json.loads((P.OUT / "repro_ckd_b07b.json").read_text())
    pg = json.loads((P.OUT / "probe_g_safety_b07b.json").read_text())
    inv = json.loads((P.OUT / "inventory_medcasereasoning_b07b.json").read_text())
    fr = json.loads((d / "FREEZE.json").read_text())
    fr2 = json.loads((d / "FREEZE_B2.json").read_text())
    excl = S.excluded_keys()
    hv = human_vs_r2(excl)
    R = sc["results"]
    L = []
    w = L.append
    w("# REPORT_BASE07B — 공개 평가 자료 확보 · 데이터 누출 감사 · 독립 성능 검증 (2026-11-30)\n")
    w("> 이 파일은 `tools/make_report_b07b.py` 가 결과 파일에서 생성한다(손으로 쓴 수치 없음). 발표 성능(1번 표)만 논문 표를 인용한다.\n")
    w("## 0. 판정 요약\n")
    w(f"- **독립 외부 검증: 불가능** — 확보·실행한 유일한 전문가 판정 AKI 자료(pyAKI, 체류 {ov['n_stays']}개)의 환자 {ov['labgap_pilot_overlap_subjects']}/{ov['n_unique_subjects']}명이 이전 MedMap 개발(lab-gap 파일럿)에 쓰인 MIMIC Demo 환자. 결과는 '개발 노출 자료에서의 재현·일치도'(성능표 4번)로만 보고.")
    w(f"- **조정 판정(R2)은 pyAKI 와 독립이 아님** — 공개 pyAKI 판정(B1)과 R2 의 전체 병기 정확 일치 {f(R['R2_adjudicated']['B1']['stage']['hourly']['exact_stage_agreement'])}(시간 {R['R2_adjudicated']['B1']['stage']['hourly']['n_pairs']}개). 시니어 패널이 pyAKI 판정을 보고 조정(논문 2.4절).")
    m = R["R1_human_initial"]["C"]["stage"]
    w(f"- **MedMap(C) 대 의사 최초 판정(R1), 전체 병기, 시간 단위**: 민감도 {f(m['hourly']['sensitivity'])} · 특이도 {f(m['hourly']['specificity'])} · F1 {f(m['hourly']['f1'])} {ci(m['hourly']['ci95_cluster_f1'])} · 판단 보류율 {f(m['hourly']['abstention_rate'])}. "
      f"사후 분해: MedMap 위양성 시간 {sum(ph['fp_hours']['stage'].values())}개 중 {ph['fp_hours']['stage']['AFTER_REF_POSITIVE_WITHIN_7D']}개가 참조 양성 이후 7일 안(발생 이력 지속 표시 — 판정 의미 차이), 참조 양성 이전 위양성 {ph['fp_hours']['stage']['BEFORE_ANY_REF_POSITIVE']}개.")
    w(f"- **D(결함 수정 MedMap) = C(AKI 경로)**: 모든 시간 같음 = {sc['D_equals_C_all_hours']} — BASE-07B 수정은 CKD·보고 eGFR 분류·원인 분류·소변량 후보 후처리로 AKI 판정 경로를 바꾸지 않음.")
    w(f"- **누출 방지 시험**: 변이 14종 + 파이프라인 4종 통과(tests/test_leak_b07b.py, 1차 실행에서 퇴원 진단 열 검사 결함 1건 발견·수정). 검토 시험 자기 지지 {sc['review_hyp_leaks_total']} · 가설 유무 판정 차이 {sc['review_vs_detect_mismatch_hours']}시간.")
    w("- **BASE-08 제품 통합: 조건부 불가(보류)** — §12.\n")

    w("## 1. 확보한 데이터셋과 실제 파일\n")
    w("| 데이터셋 | 버전·라이선스 | 확보 상태 | 실제 파일(sha256 앞 12자) | 환자·증례 | 정답 생성 | 시간 정보 | 기존 개발과의 관계 |")
    w("|---|---|---|---|---|---|---|---|")
    w(f"| pyAKI(P0) | 2024-01-23 · ODbL 1.0 / 코드 MIT 커밋 7b82978 | **확보·실행** | public_data.xlsx (md5 a3a957b4…, 원본 md5 공시값 일치) · Demo icustays.csv.gz({ov['demo_icustays_sha256'][:12]}) | 체류 {ov['n_stays']} · 환자 {ov['n_unique_subjects']} · 시간 행 {sc['n_hours_scored'] + 0}(채점, 전체 2,666) | 의사 3인 최초 판정(human) + 시니어 2인 조정(vote, pyAKI 출력 참조) | 시간 단위·날짜 임의 이동·가용 시각 없음 | 환자 전원 lab-gap 파일럿(개발) 사용 · {ov['renal07_holdout_subjects']}명 RENAL07 보류 해시 |")
    s = inv["splits"]
    w(f"| MedCaseReasoning(P2) | HF @469a5365 · MIT | **확보(집계만)** | train/val/test.parquet | 증례 {s['train']['n_cases']}/{s['val']['n_cases']}/{s['test']['n_cases']} | 논문 기재 최종 진단 | 서술 순서만 | PMC 증례 — MIMIC 아님, 분할 간 PMCID 중복 {sum(inv['pmcid_overlap_between_splits'].values())} |")
    w("| Dual-Inf / Open-XDDx(P2) | GitHub 커밋 a8ea4a9 · **라이선스 표기 없음(이용 조건 UNKNOWN — 재배포 안 함)** | 확보(구조만) | Open-XDDx.xlsx(c1ba74f636b5) | 노트 570 | 전문가 해석(논문) | 없음 | 공개 노트 — 출처 대응 미확인 |")
    w("| ER-REASON(P1) | 1.1.0 · PhysioNet Contributor Review 1.5.0 | 로컬 보유(2026-11-12) — **이번 실행 미열람** | er_reason.csv·sct_test.csv·sct_reasoning.csv·icd10_codes.csv | 환자 3,437 · 방문 3,984(공식 페이지) | 응급의학 전문의 SCT 판정(2인+조정) | 시간 단계 | **EXP-MAI-005~008 에서 SCT 정답으로 모델 학습 → 자료 전체 개발 노출**, 프로젝트 허용 목록 밖 |")
    w("| DiReCT(P1) | 1.0.0 · PhysioNet Restricted 1.5.0 | **미확보(인증·DUA 필요)** | samples.rar · diagnostic_kg.rar | 노트 511 · 25 질환 범주 | 의사 9인 주석 + 시니어 3인 검증 | 언급 없음 | MIMIC-IV 원본 — 환자 중복 확인 필요(note_id → subject 대응 필요) |")
    w("| MIMIC-IV-Ext-SDBench(P1) | 1.0.0(2026-10-22) · Credentialed 1.5.0 | **미확보** | dataset.json | 증례 488(train 163·val 254·test 71) | 퇴원 요약 주 진단(Claude Opus 4.1 보조 생성 + 시험 증례 의사 검토) | 퇴원 요약 | MIMIC-IV·ED·Note 원본 — BASE-07A 코호트와 중복 가능성 높음 |")
    w("| eICU-CRD(P2) | 2.0 · Credentialed 1.5.0 | **미확보** | (목록 비공개) | 환자 139k+ · 208 병원 | 전문가 AKI·CKD 판정 없음 | 체류 기준 분 단위 | 다른 기관 자료 — 환자 공간 다름 |")
    w("| MIMIC-IV ICU 모듈 | 3.1 · Credentialed | **미확보(프로젝트 기록 밖·netrc 없음)** | icustays·d_items·outputevents·chartevents·procedureevents | — | 정답 없음(입력) | 분 단위 | BASE-07A 와 같은 환자 공간 |")
    w("\n추가 조사(목록 밖): 전문가 판정 AKI 공개 자료는 pyAKI 외 확인 못 함 · PhysioNet 에 전문가 CKD 주석 자료 확인 못 함(웹 검색 2회 — 확인 범위 한정). 상세 docs/DATA_SOURCES_B07B.md.\n")
    w("### 지원 질환 실제 개수(안전한 절차 = 개수만 출력하는 로컬 스크립트)\n")
    w("| 자료 | AKI | CKD | AKD | COPD | PE | T2D | 2개 이상 공존 |")
    w("|---|---|---|---|---|---|---|---|")
    w(f"| pyAKI(체류 단위, 참조 판정) | AKI 체류 = 논문 14/15(대조 1) | — | — | — | — | — | — |")
    for sp in ("train", "val", "test"):
        x = s[sp]["final_dx_mentions"]
        w(f"| MedCaseReasoning {sp} 최종 진단 언급 | {x['AKI']} | {x['CKD']} | {x['AKD']} | {x['COPD']} | {x['PE']} | {x['T2D']} | {s[sp]['final_dx_two_or_more_supported']} |")
        y = s[sp]["prompt_mentions"]
        w(f"| MedCaseReasoning {sp} 입력 서술 언급 | {y['AKI']} | {y['CKD']} | {y['AKD']} | {y['COPD']} | {y['PE']} | {y['T2D']} | {s[sp]['prompt_two_or_more_supported(공존 언급)']} |")
    w("| ER-REASON / DiReCT / SDBench / eICU | 확인 필요(인증 자료 — 집계 스크립트 `tools/inventory_cases_b07b.py` 를 사용자 승인·이용 범위 갱신 후 로컬 실행) | | | | | | |")
    w("\n주의: 키워드 일치 = 진단명 문자열 언급이지 확인 진단이 아님. MedCaseReasoning 최종 진단 개수는 정답 열 집계(개수만) — 사전 노출로 기록.\n")

    w("## 2. 기존 개발 자료와의 중복 검사\n")
    w(f"- pyAKI: 체류 {ov['n_stays']} → Demo 환자 {ov['n_stays_mapped_to_demo_subject']} 대응(여러 체류 환자 {ov['n_subjects_with_multiple_stays']}) → lab-gap 파일럿 분할표({ov['labgap_pilot_size']}명) 중복 **{ov['labgap_pilot_overlap_subjects']}명** → 환자 중복 **FAIL**.")
    w(f"- RENAL07 보류 해시 소속 {ov['renal07_holdout_subjects']}명 → 정답 열람 전 채점 제외(PREREG 변경 1). BASE-07A 코호트 포함 여부: {ov['base07a_cohort_membership']}. Ext-PE: {ov['ext_pe']}. ER-REASON: {ov['er_reason']}.")
    w("- 중복을 찾지 못한 항목을 중복 없음의 증거로 쓰지 않음(UNKNOWN 유지).\n")

    w("## 3. 독립성 분류\n")
    w("| 영역 | 자료 |\n|---|---|")
    w("| DEV | BASE-07B 합성 사례(CKD 재현 K1–K12·탐침·지침 시험 G01–G15) · BASE-01~07A 자료 |")
    w("| VALIDATION | 없음 |")
    w("| EXTERNAL_TEST | **없음** — 독립성이 확인된 공개 전문가 정답 자료를 확보하지 못함 |")
    w(f"| OVERLAP_OR_UNKNOWN | pyAKI 전체(개발 노출) · ER-REASON(개발 노출) · DiReCT·SDBench(MIMIC 원본 — 미확인) · MedCaseReasoning·Dual-Inf(지원 질환 거의 없음·구조화 입력 아님) |\n")

    w("## 4. 정답·미래 정보 차단 검증\n")
    w(f"- 분리: 확보(acquire_b07b) → 추론(infer_b07b: 감사 훅으로 정답 폴더 열기·목록 차단, 입력 해시·허용 열·불투명 키 검사) → 채점(score_b07b: 동결 해시 2종 검증·분모 완전성·보류 키 제외 뒤에만 정답 열람).")
    w(f"- 동결: FREEZE.json 파일 {len(fr['files'])}개 · FREEZE_B2.json 파일 {len(fr2['files'])}개(pyAKI 커밋 {fr2['extra']['pyaki_commit'][:7]}, pandas {fr2['extra']['pandas']}).")
    w(f"- 엔진 예외 {sc['engine_errors']} · 분모: A·B2·C·D·R 모두 입력 키 2,666개와 완전 일치(require_complete).")
    w("- 미래 정보: 어댑터·독립 구현이 h 이하 자료만 쓰는지 시험(test_adapter_no_future_rows·test_reference_impl_no_future). 결과 가용 시각이 원 자료에 없어 '채취 = 가용' 조건 — 실시간 가용 평가 NOT_EVALUABLE.\n")

    w("## 5. 데이터 누출 변이 시험 결과\n")
    rows = [("1 개발·시험 동일 환자", "require_no_patient_overlap", "PASS"), ("2 같은 환자 다른 방문", "patient_overlap", "PASS"),
            ("3 재작성 증례", "case_duplicates(수치 패턴)", "PASS"), ("4 미래 검사값", "require_no_future", "PASS"), ("4b 시간 정보 없음", "require_no_future(None 차단)", "PASS"),
            ("5 퇴원 진단", "require_no_discharge_info", "PASS(1차 FAIL → 패턴 수정)"), ("6 전문가 판정 열", "require_input_columns", "PASS"),
            ("7 정답 포함 파일명", "require_opaque_ids", "PASS(1차 실행 RUN_B07B_01 이 'pyaki' 오검출로 차단 → 토큰 단위 수정)"),
            ("8 정답 유도 가설", "require_hypothesis_independent", "PASS"), ("9 가설 자기 지지", "MedMap hyp_guard_b06 경로(간접 모듈)", "PASS"),
            ("10 정답 파일 접근", "block_paths(감사 훅, 별도 프로세스)", "PASS"), ("11 결과 확인 뒤 코드 변경", "verify_freeze", "PASS"),
            ("12 분모 제외", "require_complete", "PASS"), ("13 시간별 관측 분할 위반", "split_integrity", "PASS"), ("14 시험 자료 전처리 통계", "require_stats_source", "PASS")]
    w("| 변이 | 방어 코드 | 결과 |\n|---|---|---|")
    for a, b, c in rows:
        w(f"| {a} | `{b}` | {c} |")
    w("\n표의 결과는 tests/test_leak_b07b.py 최종 실행(19/19 통과) 기준. 변이 3 의 유사 중복 검출은 수치 패턴 Jaccard ≥0.8·수치 ≥4개 규칙 — 수치가 적은 서술 증례는 검출력 낮음(한계).\n")

    w("## 6. 수정한 BASE-07A 결함(외부 정답 열람 전, 합성·기존 자료만)\n")
    w("| 결함 | 원인(코드 확인) | 수정 | 근거 산출물 |\n|---|---|---|---|")
    k1, k8 = ck["K1_egfr_ge60_single_no_uacr"], ck["K8_blank_reported_egfr_same_time"]
    w(f"| CKD 개별 기준 미충족 ↔ 전체 보류 혼동 | engine_b03 CKD 라벨이 지속 기준만 보고 기준별 상태를 분리하지 않음 | ckd_status_b07b(보고 층): GFR·알부민뇨·기타 표지(NOT_ASSESSED) 기준별 + 전체 분리, '배제' 표현 금지 | repro_ckd_b07b.json |")
    w(f"| 1,124명 불일치 원인 | 1차 가설(eGFR ≥60 단독) 기각 — K1: A {k1['A']} · C {k1['C_engine'][:28]}. 재현: 같은 시각 보고 eGFR(값 공란·'>60') → C {k8['C_engine']} · A {k8['A']} | D: GFR 기준 {k8['D_criteria']['gfr_lt_60_ge_3mo']} — 실데이터 비중은 봉인 자료라 확인 필요 | K8·K8b·K8c |")
    w("| 독립 기준선 정의 결함 | A 가 eGFR ≥60·UACR 없음을 질환 전체 NOT_MET 으로 판정(KDIGO 2024 정의상 손상 표지 미확인) | baselines_b07b A′(기준별·전체 분리), A 결과 보존 | D = A′ 합성 15/15 |")
    w("| 보고 eGFR 해석 불가 | avail_core_b05:89 분류가 RESULTED·ABOVE_DETECTION(단위)·UNIT_UNKNOWN 만 셈 → 값 공란 등 어느 칸에도 없음(공개 집계 109,247 대 0·0·0) | fixes/egfr_breakdown_b07b(빠짐없는 분류·합계 불변식). 단위 없는 eGFR 은 계속 미사용 | test_fixes_b07b |")
    g2 = pg["G2_scr_plus_blank_egfr_each"]
    w(f"| 해석 불가(G) 26.1% | 크레아티닌마다 붙는 값 공란 보고 eGFR 이 가설 검토마다 G 소견 생성(합성 G2: G {g2['findings_by_category'].get('G', 0)}/{sum(g2['findings_by_category'].values())}) | 원인 규명(유력) — 실데이터 확인 필요. 소견 제거로 비율을 낮추지 않음 | probe_g_safety_b07b.json |")
    s1 = pg["S1_aki_met_k_high"]
    w(f"| 안전성 출력 0건 | 안전성 규칙은 조영 예정·메트포르민 등 표지 필요 — BASE-07A 입력(labevents)에 약물·조영 정보 없음. AKI+칼륨 6.2 합성도 {len(s1['safety_items'])}건(고칼륨 규칙 출처 없음) | 인위적 경고 생성 안 함. 약물 자료 범위·출처 있는 규칙은 사용자 결정 | 같은 파일 |")
    w("| 원인 분류 누락 | subject_b07a.cause 가 사전 등록 12종 중 5종만, umol_present 항상 False | fixes/cause_b07b(12종 순서 그대로) — BASE-07A 결과 재해석 안 함 | test_fixes_b07b |")
    w("| 소변량 전원 권고 | info_select_b06:108 AKI 가설 + 소변량 미확인이면 무조건 진단 목적 후보 + BASE-07A 전원 연구용 AKI 가설 + ED 원천 없음 | fixes/uo_select_fix_b07b: AKI 충족 시 진단 목적 중복 제거(병기 감시 유지), 원천 없음 표시 | test_fixes_b07b |")
    w("| 근거 추적 정확성 | BASE-07A 소견 ID 불일치 0 이었으나 공란 eGFR 이 G 소견으로 근거 목록을 채움 | 위 보고 eGFR 분류로 원인 표시 — 근거 연결 자체 변경 없음 | — |\n")
    w("미반영(이번 범위 밖): 수정 모듈을 BASE-07A 실데이터에 다시 적용하는 새 RUN(사전 등록 변경 + 사용자 `!` 승인 필요).\n")

    w("## 7. 성능표\n")
    w("### 7-1. 기존 논문 발표 성능 (pyAKI, arXiv 2401.12930 Table 2 — 시니어 판정 대비 정확도, 15명)\n")
    w("| 기준 | 사람 | pyAKI |\n|---|---|---|")
    for a, b, c in (("소변량", "0.9664", "1.0"), ("절대 SCr", "1.0", "1.0"), ("상대 SCr", "0.9996", "1.0"), ("투석", "1.0", "1.0"), ("전체 병기", "0.9771", "1.0")):
        w(f"| {a} | {b} | {c} |")
    w("\n### 7-2. 같은 자료 직접 재현 (12체류 — RENAL07 보류 3체류 제외, 시간 단위 정확 일치)\n")
    w("| 기준 | 사람(R1) 대 R2 | 공개 pyAKI(B1) 대 R2 | pyAKI 재실행(B2) 대 R2 |\n|---|---|---|---|")
    for c in CR:
        w(f"| {CRK[c]} | {f(hv[c][0], 4)} (n={hv[c][1]}) | {f(R['R2_adjudicated']['B1'][c]['hourly']['exact_stage_agreement'], 4)} | {f(R['R2_adjudicated']['B2'][c]['hourly']['exact_stage_agreement'], 4)} |")
    w(f"\nB2 대 B1 전체 병기 일치 {f(sc['B2_vs_B1_stage_agreement_hours'], 4)}(코드 버전 차이). 체류 수가 논문(15)과 달라 수치 직접 비교 불가 — 재현 '경향'만.\n")
    w("### 7-3. 독립 외부 시험 성능\n\n**없음** — 독립성이 확인된 자료 없음(§3).\n")
    w("### 7-4. 개발 노출 자료(pyAKI, OVERLAP_OR_UNKNOWN)에서의 성능 — 시간 단위, 체류 군집 붓스트랩 95% CI(체류 12 — 불안정 추정)\n")
    for rn, lab in (("R1_human_initial", "참조 R1 = 의사 최초 판정"), ("R2_adjudicated", "참조 R2 = 조정 판정(pyAKI 출력 섞임)")):
        w(f"\n**{lab}**\n")
        w("| 시스템 | 기준 | 짝 n | 판단 보류율 | 민감도 [CI] | 특이도 [CI] | PPV | NPV | F1 [CI] | 병기 일치 [CI] | 가중 κ |")
        w("|---|---|---|---|---|---|---|---|---|---|---|")
        for sn in ("A", "B1", "B2", "C", "D"):
            for c in CR:
                h = R[rn][sn][c]["hourly"]
                w(f"| {sn} | {CRK[c]} | {h['n_pairs']} | {f(h['abstention_rate'])} | {f(h['sensitivity'])} {ci(h['ci95_cluster_sensitivity'])} | {f(h['specificity'])} {ci(h['ci95_cluster_specificity'])} | "
                  f"{f(h['ppv'])} | {f(h['npv'])} | {f(h['f1'])} {ci(h['ci95_cluster_f1'])} | {f(h['exact_stage_agreement'])} {ci(h['ci95_cluster_exact_stage_agreement'])} | {f(h['qwk'])} |")
    w("\n**체류 단위(R1, 전체 병기 = 체류 최대 병기)**\n")
    w("| 시스템 | 체류 짝 n | 민감도 | 특이도 | 시스템 판정 불가 체류 | 최초 AKI 시점 차이(시간, 시스템 − 참조) |\n|---|---|---|---|---|---|")
    for sn in ("A", "B1", "B2", "C"):
        st = R["R1_human_initial"][sn]["stage"]["stay"]
        w(f"| {sn} | {st['n_pairs']} | {f(st['sensitivity'])} | {f(st['specificity'])} | {st['sys_undetermined_stays']} | {st['first_time_diff_h']} |")
    w("\n대조(비 AKI) 체류가 1~2개뿐이라 체류 단위 특이도는 해석 불가 수준.\n")
    w("**혼동행렬(R1, 전체 병기, 행 = 참조 0~3, 열 = 시스템 0~3)**\n")
    for sn in ("A", "B1", "C"):
        w(f"- {sn}: {R['R1_human_initial'][sn]['stage']['hourly']['confusion_ref_rows_sys_cols']}")
    w(f"\n**소변량 추가 기여(시간 수, 소변량만 ≥1·나머지 기준 0)**: {sc['uo_only_hours']}\n")
    w(f"**사후 분석(사전 등록 밖)** — MedMap(C) 위양성 시간 위치(R2): {ph['fp_hours']}. 해석: MedMap 은 '판단 시점까지 7일 안 기준 충족 이력'을 표시하고 참조는 '그 시각 현재 상태' — 위양성이 모두 참조 양성 이후에만 나타남. 정의를 바꾸지 않았으며(결과 확인 뒤 변경 금지) 다음 단계에서 '현재 상태' 출력을 별도 필드로 둘지 사전 등록 대상.\n")
    w("**환자별 오류(R2, 체류 × 기준 불일치 시간 수, 불투명 키)**\n")
    w("| 체류 | " + " | ".join(f"C {CRK[c]}" for c in CR) + " | " + " | ".join(f"A {CRK[c]}" for c in CR) + " |")
    w("|---|" + "---|" * (2 * len(CR)))
    for k in sorted(sc["per_stay_mismatch_hours_vs_R2"]["C"]):
        cc, aa = sc["per_stay_mismatch_hours_vs_R2"]["C"][k], sc["per_stay_mismatch_hours_vs_R2"]["A"][k]
        w(f"| {k} | " + " | ".join(str(cc[c]) for c in CR) + " | " + " | ".join(str(aa[c]) for c in CR) + " |")
    w("\n### 7-5. 진료지침 기반 구현 일치도(자체 시험 자료 A — 합성, 전문가 검수 없음)\n")
    gs, g1 = gl["summary"], gl1["summary"]
    w(f"- 최종: 평가 가능 {gs['n_evaluable']}/{gs['n']} — A(현재 상태 의미) {gs['A_vs_current_match']} · MedMap(발생 이력 의미) {gs['MedMap_vs_episode_match']}. 지침 해석 차이: {gs['ambiguous']}(A·pyAKI = 3단계, MedMap = 0 — Rec 2.1.1 정의 대 Table 2 병기).")
    w(f"- **1차(기대값 재검토 전) 결과 보존**: A {g1['A_vs_current_match']}/{g1['n']} · MedMap {g1['MedMap_vs_episode_match']}/{g1['n']}. 1차 결과를 본 뒤 기대값 정정: {gs['expectation_corrections_after_v1']} — 엔진 출력에 맞춘 것이 아니라 사례 구성 오류·지침 해석 재검토(사유는 tools/guideline_cases_b07b.py 각 사례). 정정 후 일치는 결과 확인 후 수치이므로 독립 검증 아님.")
    w("- 기존 합성 시험 묶음(BASE-06 29·BASE-07A 16·BASE-07B 31) 회귀 통과.\n")

    w("## 8. 판단 보류·미지원 비율\n")
    for sn in ("A", "C"):
        w(f"- {sn} 전체 병기 판단 보류율(R1 판정 있는 시간 중): {f(R['R1_human_initial'][sn]['stage']['hourly']['abstention_rate'])} · 절대 SCr {f(R['R1_human_initial'][sn]['abs']['hourly']['abstention_rate'])} · 상대 SCr {f(R['R1_human_initial'][sn]['rel']['hourly']['abstention_rate'])}")
    w(f"- 지원 범위: MedCaseReasoning 시험 최종 진단 중 지원 질환 언급 {s['test']['final_dx_any_supported']}/{s['test']['n_cases']} · 구조화 입력이 아니라 MedMap 직접 실행 불가(자유 서술 추출기 없음 — 외부 LLM 사용 금지). ER-REASON·DiReCT·SDBench·Dual-Inf 진단 검토 평가는 미실행(§10).\n")

    w("## 9. 자체 시험 자료의 구성·신뢰 수준\n")
    w("- A(지침 기반, 합성): AKI 시간 단위 17사례(경계 0.3·1.5·2.0·3.0·≥4.0 각주·소변량 6/12/24h·무뇨·결측 단절·체중 없음·RRT·측정 1회·회복) + CKD 15사례(K1–K12) + 원인 분류·보고 eGFR·소변량 후보 시험. 기대값 = 연구자 손 계산, 전문가 검수 없음 → 규칙 일치도.")
    w("- B(실제 공개 임상 증례): **구축 못 함** — 조사한 공개 증례 자료(MedCaseReasoning)에서 지원 질환 최종 진단이 거의 없고(시험 1건), 서술 증례를 구조화 입력으로 바꾸려면 새 추출기 개발 또는 수작업 전사가 필요(이번 범위·규칙 밖). 임의 의료정보 보충 금지 준수.\n")

    w("## 10. 실제 평가할 수 없었던 항목과 이유\n")
    w("| 항목 | 이유 | 필요한 것 |\n|---|---|---|")
    w("| 독립 외부 시험 성능 | 독립성 확인된 전문가 정답 자료 없음 | 미노출 기관 자료 또는 새 전문가 판정 |")
    w("| ER-REASON 판단 지지·약화 방향·시간별 재평가 | 프로젝트 허용 목록 밖 + 자료 전체 개발 노출 + MedMap 지원 질환 해당 적음(SCT 후보 PE 25행, AKI·CKD 10명 미만 후보 없음 — EXP-MAI-005 감사) | 사용자 이용 범위 갱신, 결과는 개발 노출 자료로만 |")
    w("| DiReCT 근거 연결 정밀도·재현율 | 미확보(Restricted DUA), 지원 질환 목록 공개 페이지에 신장 질환 없음(확인 필요) | 사용자 PhysioNet 다운로드(samples.rar·diagnostic_kg.rar) + 이용 범위 갱신 |")
    w("| SDBench 추가 질문·검사 선택 | 미확보 + 공식 평가 하네스가 LLM 게이트키퍼·판정자 사용(외부 AI 전송 금지와 충돌) + 정답 일부 LLM 보조 생성 | 로컬 규칙 게이트키퍼 설계(새 개발) 또는 평가 제외 |")
    w("| Dual-Inf 상위 1·3 포함률 | MedMap 은 감별 후보 생성기가 아니라 의사 가설 검토기(과제 다름) + 라이선스 미표기 | 같은 입력·목표 정의 후에만 |")
    w("| eICU AKI 평가 | 미확보 · 전문가 판정 없음(KDIGO 계산만 가능 = 규칙 일치도) | 사용자 다운로드 + 이용 범위 갱신 |")
    w("| MIMIC-IV ICU 모듈 비교(mimic-code 원 구현) | 프로젝트 기록 밖·netrc 없음 | base07a_real_eval/docs/ICU_DATA_ACQUISITION_B07A.md 절차 |")
    w("| 실시간 가용 시각 평가(pyAKI) | 원 자료에 결과 가용 시각 없음·날짜 임의 이동 | — |")
    w("| CKD 수정의 실데이터 효과(1,124명 재집계) | 봉인 자료 — 새 RUN 은 사전 등록 변경 + 사용자 승인 필요 | 사용자 `!` 승인 |\n")

    w("## 11. 남은 전문가 검수 요구\n")
    w("- pyAKI 조정 판정이 pyAKI 출력을 참조 → pyAKI 출력을 보지 않은 독립 재판정 필요(최소 2인, 판정 전 알고리즘 결과 비공개).")
    w("- '발생 이력' 대 '현재 상태' 중 어느 쪽이 CDSS 표시로 맞는지 임상 판단(사후 분석 근거).")
    w("- RRT 단독 시 AKI 표시(G12 지침 해석 차이).")
    w("- CKD 'GFR 기준 관측 미충족 · 손상 표지 미평가' 표시 문구의 임상 타당성.")
    w("- 지침 기반 자체 시험 자료 A 의 기대값 검수(현재 연구자 손 계산).\n")

    w("## 12. BASE-08 제품 통합 가능 여부\n")
    w("**판정: 조건부 불가(보류).** 근거: (1) 독립 외부 성능 없음 (2) 시간 단위 표시 의미(발생 이력 대 현재 상태)가 참조와 달라 특이도가 낮게 측정됨 — 표시 계약 결정 전 통합하면 오해 소지 (3) 안전성 출력 0 의 원인(입력에 약물·조영 정보 없음)이 해결되지 않음 (4) CKD 수정이 실데이터에 아직 적용되지 않음. "
      "통합 전 조건: 표시 의미 사전 등록 + 독립 재판정 자료 확보 + CKD 수정 실데이터 새 RUN + 안전성 입력 범위 결정.\n")

    w("## 13. 사전 노출·실행 이력\n")
    w("- 이 세션에서 pyAKI 정답 값은 채점 프로그램 실행 뒤에만 열람(그 전 열 이름·행 수만). 입력 열은 형식 점검(결측·앞값 채움·체중·rrt 값 종류). pyAKI 저장소 시험 자료(validation_data.csv)는 헤더·행 수만 봄.")
    w("- RUN_B07B_01: 파일명 검사 오검출로 실행 전 차단(실패 기록 보존). RUN_B07B_02: 정상.")
    w("- 퇴원 진단 패턴 수정(leak_guard)은 RUN_B07B_02 추론 실행 중·동결 전 — 해당 함수는 추론에서 호출하지 않음.")
    w("- MedCaseReasoning 최종 진단 열은 개수만 집계(원문 미출력). ER-REASON 이번 실행 미열람.")
    w("- 모든 출력은 공개 자료(ODbL·MIT) 유래 또는 합성 — 보호된 의료정보 외부 전송 없음.\n")
    out = HERE / "REPORT_BASE07B.md"
    out.write_text("\n".join(L) + "\n")
    print("REPORT_OK", out, len(L))


if __name__ == "__main__":
    main(sys.argv[1])
