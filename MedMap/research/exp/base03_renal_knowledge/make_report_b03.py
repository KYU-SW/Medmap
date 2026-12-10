"""최종 보고서 생성(REPORT_BASE03.md) — 숫자는 전부 결과 파일에서 읽는다(손으로 적지 않음)."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
O = HERE / "outputs"


def j(p):
    return json.loads((O / p).read_text(encoding="utf-8"))


def tests_line(p):
    t = (O / p).read_text(encoding="utf-8")
    m = re.search(r"Ran (\d+) tests", t)
    return (int(m.group(1)) if m else None), bool(re.search(r"^OK\s*$", t, re.M)) and not re.search(r"^FAILED", t, re.M)


def main():
    before, after = j("repro_before_fix.json"), j("repro_after_fix.json")
    mut, reg, q = j("mutation_results.json"), j("regression_results.json"), j("quote_verification.json")
    cases = j("cases_b03_results.json")
    av = j("avail_public_RUN_B03AVAIL_01.json")["availability"]
    rows = list(csv.DictReader(open(O / "KNOWLEDGE_RULE_MAP.csv", encoding="utf-8")))
    st = Counter(r["execution_status"] for r in rows)
    n3, ok3 = tests_line("test_results_base03.txt")
    n2, ok2 = tests_line("test_results_base02.txt")
    na, oka = tests_line("test_results_avail.txt")
    suites = (O / "existing_suites.txt").read_text(encoding="utf-8")
    suite_rows = re.findall(r"=== (\S+) (\S+)\n-+\nRan (\d+) tests.*?\n\n(OK|FAILED[^\n]*)", suites, re.S)
    mk = [k for k, v in mut.items() if k.startswith("M") and isinstance(v, dict) and "detected" in v]
    mdet = sum(mut[k]["detected"] for k in mk)
    import yaml
    kd = yaml.safe_load((HERE / "knowledge" / "renal_modules_v2.yaml").read_text(encoding="utf-8"))
    nrules = sum(len(m["rules"]) for m in kd["modules"]) + sum(len(e["rules"]) for e in kd["extends"])
    L = ["# MedMap BASE-03 — 질병별 의료 지식 + 실행 가능한 진단 규칙(신기능 첫 적용) 최종 보고서", "",
         "작성 2026-11-29. 단일 에이전트(서브에이전트·별도 AI 심사자 없음). TRACK A(`~/medmap-worktrees/main-ai/exp/base03_renal_knowledge/`, BASE-02 수정분 `exp/base02_integration/`). "
         "**자체 검증이며 독립 검증 아님.** 합성 입력만 엔진에 넣음(실제 환자 자료 미사용). 커밋·push·merge 없음. 제품·팀 앱·TRACK B·C 수정 없음.", "",
         "## 0. 상태 분리(요구 §9)", "",
         "| 단계 | 판정 | 근거(결과 파일) |", "|---|---|---|",
         f"| 1 의료 지식 등록 | **완료(신기능 3모듈)** | 등록 항목 {len(rows)}개 — EXECUTABLE {st['EXECUTABLE']} · PARTIAL {st['PARTIAL']} · REGISTERED_ONLY {st['REGISTERED_ONLY']} (`outputs/KNOWLEDGE_RULE_MAP.csv`), 원문 인용 대조 {q['n_quotes']}건 {q['status']} |",
         f"| 2 실행 규칙 구현 | **완료(합성 기준)** | v2 규칙 {nrules}개(aki_b03·renal_safety_b03 신규, ckd04a 확장) → 기존 엔진 04B-B0 실행 |",
         f"| 3 합성 사례 검증 | **완료(자체)** | 사례 A~J {len(cases)}개 시점, BASE-03 시험 {n3}개 {'통과' if ok3 else '실패'}, 변이 {mdet}/{len(mk)} 검출 |",
         f"| 4 실제 자료 적용 가능성 | **확인(가용성 집계만)** | 사용자 승인 후 봉인 집계 RUN_B03AVAIL_01: ED 방문 DEV {av['cohort:dev_subjects_with_ed_visit']}명 중 AKI 48h 비교 가능 {av['aki_delta_evaluable:YES']}, 7일 측정 기저치 {av['aki_ratio_7d_baseline:YES']}, CKD 만성성 평가 가능 {av['ckd_egfr_chronicity_evaluable:YES']}, 소변량 원천 없음 — `docs/DATA_AVAILABILITY_RESULT_B03.md` |",
         "| 5 실제 임상 타당성 | **미검증** | 실환자 적용·전문가 검수 없음 |", "",
         "## 1. BASE-02 결함 재현·수정", "",
         "| 결함 | 수정 전(재현 `outputs/repro_before_fix.json`) | 수정 후(`outputs/repro_after_fix.json`) | 수정 위치 |", "|---|---|---|---|"]
    fixmap = {"D1_future_withdraw_affects_past": ("D1_future_withdraw_affects_past", "hypothesis.active_hypotheses_at · bridge(time_aware)"),
              "D1b_future_hypothesis_at_T": ("D1b_future_hypothesis_at_T", "같은 함수 — T 이후 입력 가설 제외(평가 중단 대신)"),
              "D2_correction_before_known_drops_old": ("D2_correction_before_known_drops_old", "merge.assemble(as_of)·known_at, 정정 시각 불명 → 대상 보류"),
              "D3_dedup_mismatch": ("D3_dedup_mismatch", "bridge: 검사 사건을 통합 근거 병합 결과로 거름"),
              "D3b_correction_not_applied_to_lab_events": ("D3b_correction_not_applied_to_lab_events", "같은 곳"),
              "D4_same_specimen_not_detected": ("D4_same_specimen_not_detected", "adapter_lab.specimen_event_key(검체 번호 또는 환자·검사·채취 시각)"),
              "D5_other_patient_hypothesis_accepted": ("D5_other_patient_hypothesis", "bridge: 가설 환자 키 명시 검사"),
              "D5b_other_visit_hypothesis_accepted": ("D5b_other_visit_hypothesis", "bridge(encounter_key): 다른 방문 가설 제외"),
              "D6_mimic_engine_test_missing": ("D6_mimic_engine_connection", "bridge: MIMIC 근거 → r1_to_event 복원 + 시험 추가")}
    for k, (k2, where) in fixmap.items():
        note = " (수정 전에도 다른 오류 경로로 거부 — 명시 검사 추가)" if before[k]["status"] == "NOT_OBSERVED" else ""
        L.append(f"| {k} | {before[k]['status']}{note} | {after[k2]['status']} | {where} |")
    L += ["", "관측 시각(observed_at)·기록 시각(provenance documented_at)·가용 시각(available_at) 분리 유지. 정정은 정정 근거가 판단 시점에 알려졌을 때만, 가설 수정·철회도 입력 시각 기준. "
          "수정 전 원본은 `outputs/base02_before_fix/`(SHA256SUMS) 에 보존. BASE-02 기존 호출(time_aware=False·as_of 없음)은 재현용으로 남김.",
          f"BASE-02 시험 {n2}개 {'통과' if ok2 else '실패'}(수정 후 재실행).", "",
          "## 2. 공통 의료 지식 모듈 구조", "", "`docs/MODULE_FORMAT_V2.md` — 재사용 구조 대조표, 기존 엔진 조건 지원표(시간 창·변화량·비율·소변량만 미지원 → `renal_interp.py` 최소 확장), 관계 구분 강제 규칙.", "",
          "## 3. 공식 지침 원문 대조", "", f"`docs/GUIDELINE_CROSSWALK.md`(자동 생성) — 인용 {q['n_quotes']}건 명시 쪽 일치 {sum(r['status'] == 'FOUND_ON_STATED_PAGE' for r in q['rows'])}건. "
          "발행 상태는 2026-11-29 KDIGO 공식 페이지 재확인: AKI 2012·CKD 2024 정식, 2027 AKI/AKD·2027 CKD FU 는 공개 검토 초안(실행 규칙 출처 금지 — 검증기 강제).", "",
          "## 4. 지식 ↔ 실행 규칙 대응표", "", "`outputs/KNOWLEDGE_RULE_MAP.csv`. 실행 아님 항목과 사유: `docs/NOT_EXECUTABLE_AND_LIMITS.md` §1·§2.", "",
          "## 5. 의사 잠정 진단 연결 시험(사례 A~J)", "", "`docs/CASES_B03.md`(자동 생성, 사례별 의사 진단·적용 기준·지지·미충족·미확인·중증도·감별·추가 확인·규칙 출처·원본 사건·병합/정정).", "",
          "| 사례@시점 | AKI | 최소 단계 | CKD | G·A | 엔진(aki/ckd) |", "|---|---|---|---|---|---|"]
    for k, a in cases.items():
        ak, ck = a["diseases"]["MM:AKI"], a["diseases"]["MM:CKD"]
        L.append(f"| {k} | {ak['assessment']} | {ak['severity']['stage_at_least']} | {ck['assessment']} | {'/'.join(ck['gfr_category']) or '-'}·{'/'.join(ck['albuminuria_category']) or '-'} | "
                 f"{a['engine_decisions'].get('aki_b03')}/{a['engine_decisions'].get('ckd04a')} |")
    L += ["", "기대값은 `tests/expected_from_guideline.yaml`(지침 수치를 손으로 적용, 구현 파라미터 미사용)과 시험 안 독립 eGFR 식(NKF 계수)으로 만들었다.", "",
          "## 6. 경계값·시간·누락·충돌 시험", "",
          f"`tests/test_base03.py` {n3}개 {'통과' if ok3 else '실패'}(`outputs/test_results_base03.txt`): 0.3 상승(1.29/1.3/1.31)·48시간(47:59/48:00/48:01)·1.5배·7일(7일/7일+1분)·병기 비율(1.99/2.0/2.99/3.0)·4.0 정의 선충족·소변량(0.4986/0.5, 5.5/6시간, 공백)·G·A 경계·만성성 89/90일·소변량 미확인·체중 없음·단위 오류·같은 시각 충돌·반복·중복·미래 결과·환자 혼입·보고/계산 eGFR·가설 자기 지지(가설 TRUE 주입 포함)·가설 변경 시 원본 불변·AKI·CKD 공존·출처 정식 여부·검증기 거부(초안 출처·위험인자 지지·병기 지지·사유 없음)·인용 대조.", "",
          "### 변이 시험(시험의 오류 검출 능력, `outputs/mutation_results.json`)", "", "| 변이 | 검출 | 실패한 시험 |", "|---|---|---|"]
    for k in mk:
        v = mut[k]
        L.append(f"| {k} | {'예' if v['detected'] else '**아니오**'} | {', '.join(v.get('failing_tests', [])[:4]) if isinstance(v.get('failing_tests'), list) else v.get('how', '')} |")
    L += ["", f"기준선(변이 없음): {mut.get('BASELINE_NO_MUTATION')}.", "",
          "## 7. 기존 질병 모듈 회귀", "",
          f"`outputs/regression_results.json`: 04A 합성 {reg['n_cases']}사례에서 기존 모듈(copd·pe·t2d04a·ckd04a 원 규칙)의 판단·발화 규칙·행동이 K1 대 K_B03 동일 — 해석 확장 없이 {reg['same_without_interp']}/{reg['n_cases']}, 포함 {reg['same_with_interp']}/{reg['n_cases']}. "
          f"대조군(03A 기본 대 K1) 차이 {reg['control_base_vs_K1_cases_differing']}/{reg['n_cases']}(비교가 차이를 잡음).", "", "기존 시험 묶음 재실행(`outputs/existing_suites.txt`):", "",
          "| 폴더 | 시험 | 개수 | 결과 |", "|---|---|---|---|"]
    for d, p, n, res in suite_rows:
        L.append(f"| {d} | {p} | {n} | {res} |")
    L += ["", "## 8. 실제 의료정보 가용성 조사", "", f"`docs/DATA_AVAILABILITY_B03.md`(파일 존재·원천·다운로드 위치) + `docs/DATA_AVAILABILITY_RESULT_B03.md`(공개 가림 집계). 사용자 승인 파일 생성(2026-11-29) 후 봉인 실행 1회(SEALED_WRITTEN, 공개본 기계 점검 통과). "
          f"지표 크레아티닌 {av['scr_index_24h:YES']}명, AKI 48h 비교 가능 {av['aki_delta_evaluable:YES']}, 7일 측정 기저치 {av['aki_ratio_7d_baseline:YES']}, 이전 측정 없음 {av['aki_no_prior_scr:YES']}, CKD 만성성 {av['ckd_egfr_chronicity_evaluable:YES']}, UACR 지속 {av['uacr_chronicity_evaluable:YES']}, eGFR 보고값 {av['egfr_reported_numeric:YES']}. "
          f"실행기 합성 시험 {na}개 {'통과' if oka else '실패'}. 소변량·체중·시술 시각 원천은 로컬 없음(새 다운로드 필요 — 사용자 결정).", "",
          "## 9. 구현됐지만 사용할 수 없는 지식 / 한계", "", "`docs/NOT_EXECUTABLE_AND_LIMITS.md` — 특히 (1) 의사 가설 사건이 엔진 안에서 UNKNOWN(R2 가용 시각 없음, BASE-02 부터) (2) eGFR 계산기 mg/dL 전용 (3) 소변량 적용 방식 미정(지속 감소 선택) (4) 약물 일반 용량 규칙 없음.", "",
          "## 10. BASE-04 에서 보완할 검사 해석", "", "`docs/BASE04_LAB_INTERPRETATION_TODO.md`.", "",
          "## 11. 다음 단계(하나)", "", "GPT 검토 후 BASE-04(검사 해석 보완 — 단위 환산 eGFR·소급 기저치 등) 또는 신기능 개발 코호트 사전 등록 중 하나를 사용자가 선택."]
    (HERE / "REPORT_BASE03.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("REPORT_WRITTEN", len(L))


if __name__ == "__main__":
    main()
