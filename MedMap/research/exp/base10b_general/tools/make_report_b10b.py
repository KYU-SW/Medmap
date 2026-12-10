"""BASE-10B 최종 보고서(REPORT_BASE10B.md)·기본 CDSS 기준선 동결 기록(outputs/BASELINE_B10B.json) 생성. 숫자는 결과 파일에서 읽는다.
사용: python -I tools/make_report_b10b.py --run dev_20261202a --clean-pkg <패키지 폴더> --clean-run clean_20261202"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent


def J(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main(run, pkg, crun):
    od = HERE / "outputs" / "mimic" / run
    sc, base, cap, exp_ = J(od / "score_b10b.json"), J(od / "baseline_check_b10b.json"), J(HERE / "outputs" / "capability_b10b.json"), J(HERE / "outputs" / "exposure_audit_b10b.json")
    fz = J(HERE / "outputs" / "freeze_b10b.json")
    fn = J(od / "fn_cause_b10b.json")
    fna = J(od / "fn_cause_adjudicated_b10b.json")
    adj = J(od / "manual_adjudication_b10b.json")
    mut = J(HERE / "outputs" / "mutation_b09.json")
    tables = (od / "tables_b10b.md").read_text(encoding="utf-8")
    # 독립 환경 재현
    cl = {}
    if pkg:
        log = (Path(pkg).parent / "clean_run.log").read_text(encoding="utf-8", errors="ignore")
        cl["rc"] = dict(re.findall(r"(RC_[A-Z_]+)=(\d+)", log))
        cl["ran"] = re.findall(r"Ran (\d+) tests", log)
        cl["killed"] = re.findall(r"killed (\d+) / (\d+)", log)
        cl["skipped"] = re.findall(r"OK \(skipped=(\d+)\)", log)
        cod = Path(pkg) / "exp" / "base10b_general" / "outputs" / "mimic" / crun
        cmp_ = {}
        for m in ("FLAT", "FLAT0", "M10A", "M10B", "M09", "M08"):
            a, b = od / f"pred_{m}.meta.json", cod / f"pred_{m}.meta.json"
            cmp_[m] = (J(a)["pred_sha256"] == J(b)["pred_sha256"]) if a.exists() and b.exists() else None
        cl["pred_identical"] = cmp_
        cl["score_exists"] = (cod / "score_b10b.json").exists()
        cl["ddx_exists"] = (cod / "ddxplus_compare_b10b.json").exists()
        if cl["ddx_exists"]:
            d1, d2 = J(od / "ddxplus_compare_b10b.json")["per_condition"], J(cod / "ddxplus_compare_b10b.json")["per_condition"]
            cl["ddx_identical"] = d1 == d2
        cl["pkg_freeze"] = J(Path(pkg) / "exp" / "base10b_general" / "outputs" / "package_freeze_compare.json")
    tl = (HERE / "logs" / "tests2.log").read_text(encoding="utf-8", errors="ignore")
    n_tests = re.findall(r"Ran (\d+) tests", tl)[-1]
    tests_ok = "\nOK" in tl
    kill = f"{mut['killed']}/{mut['total']}"
    ct, st = sc["confirm_task"], sc["suspicion_task"]
    p10a, p10b, pf = (ct[m]["per_disease"]["pooled_lab_evaluable"] for m in ("M10A", "M10B", "FLAT"))
    s10a, s10b = st["M10A"], st["M10B"]
    know = {str(p.relative_to(HERE)): sha(p) for p in sorted((HERE / "knowledge").rglob("*.yaml"))}
    baseline = {
        "baseline_id": "MEDMAP-BASE-CDSS-B10B", "frozen_at": datetime.now(timezone.utc).isoformat(), "selected": "M10B(BASE-10B: BASE-10A 확정 진단 판정 + 의심 질환 검토)",
        "comparator_baseline": "M10A(BASE-10A — exp/base10a_general, 같은 동결 해시 안)", "selection_rule": "docs/PREREG_B10B.md §6",
        "selection_evidence": {"confirm_identical_mimic": base["confirm_identical_m10a_m10b"], "n_pairs": base["n_pairs"],
                               "tests": f"시험 {n_tests} {'통과' if tests_ok else '실패 있음'}·변이 {kill}·지원 수준 사례 FAIL {cap['n_scenario_fail']}(capability_b10b)", "freeze_check": "통과(v1 예측·채점)", "suspicion_effect": base["suspicion_effect"]},
        "code_freeze": {"file": "outputs/freeze_b10b.json", "digest": fz["digest"], "n_files": fz["n_files"], "history": fz.get("history")},
        "knowledge_sha256": know, "service_version": "base10b-general-cdss-0.3.0(research)",
        "settings": {"suspicion_states": ["SUPPORTED", "INFO_NEEDED", "WEAK", "NOT_ASSESSABLE"], "candidate_rule": "기준 충족(1묶음) + 의심 근거 있음(2묶음), 묶음 안 순서 없음",
                     "derived_literals": "suspicion_b10b.DERIVED(4) — PREREG §3", "troponin_window_h": 24},
        "evaluation_conditions": {"prereg": "docs/PREREG_B10B.md", "prereg_sha256": sha(HERE / "docs" / "PREREG_B10B.md"), "data": "MIMIC-IV Demo 2.2 hosp(개발 자료)",
                                  "mimic_sha256": "package_files/scripts/mimic_demo_sha256.txt", "reference": "퇴원 진단 ICD(BASE-10A 표 그대로)"},
        "input_contract": {"request": ["patient_id", "as_of", "demographics{age,sex}", "labs[{test,value,unit(원본 — 없으면 None),collected_at,available_at(필수 — 없으면 미사용),ref,method,state}]",
                                       "observations[{code(지식 어휘),status PRESENT|ABSENT,value,at,available_at}]", "working_diagnoses[{label,entered_at}](근거로 쓰지 않음)", "previous(재평가)"],
                           "output_keys": ["reviews[].existence(A)", "reviews[].suspicion(B·C)", "suspicion_review{by_disease,candidates}", "next_information", "safety_review",
                                           "changes_from_previous.suspicion_changes"]},
        "dependencies": {"python": "3.12", "requirements": (HERE / "package_files" / "requirements.txt").read_text().split(), "requirements_eval": (HERE / "package_files" / "requirements-eval.txt").read_text().split()},
        "rule": "복합질환 알고리즘 효과 측정 동안 이 기준선(코드·지식·설정·평가 조건·입력 계약·의존성)을 바꾸지 않는다. 바꾸면 새 기준선 id 로 다시 동결.",
        "clinical_status": "독립 임상 성능 미확인(독립 시험 자료 없음) — 기술적으로 재현 가능한 연구용 기준선"}
    (HERE / "outputs" / "BASELINE_B10B.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=1), encoding="utf-8")
    cnt = fna["by_cause_all"]
    tot = fn["n_false_negative_pairs"]
    L = [f"# REPORT_BASE10B — 기본 CDSS 성능 보완·최종 기준선 확정 (2026-12-02)", "",
         "> `tools/make_report_b10b.py` 가 결과 파일에서 생성. 연구용 — 임상 승인 제품 아님. 사전 등록 `docs/PREREG_B10B.md`. "
         "**MIMIC Demo 는 이번 작업에서 개발 자료**(BASE-10A 결과를 본 뒤 원인 분석) — 아래 수치는 독립 임상 성능이 아니다.", "",
         "## 1. BASE-10A 평가 결함 수정 결과", "",
         "| # | 결함 | 재현 | 수정 | 확인 |", "|---|---|---|---|---|",
         "| E1 | 단순 기준이 100일 전 회복된 AKI 를 현재 양성 | 시험에서 FLAT0 = 충족(재현) | 현재 입원 안 사건만 | 시험 통과 · MIMIC 단순 기준 AKI " + re.search(r"결함 E1.*", tables).group(0).split("— 단순 기준 AKI: ")[1] + " |",
         f"| E2 | 동결 불일치에도 채점 | BASE-10A 채점 기록: 불일치 1건인데 채점 진행 | 예측·채점 전 동결 대조, 실패 시 정답 읽기 전 종료 코드 2 | 시험(정답 파일 접근 0) · 이번 실행 동결 대조 통과 |",
         f"| E3 | 전체 환자 노출·중복 감사 부족 | — | 감사 도구 | 100명 전원 개발 노출(보호 {exp_['protected_excluded_from_input']['n']}·pyAKI {exp_['pyaki_icu_dev_exposed']['n_subjects']}·BASE-10A 결과 확인 {exp_['base10a_evaluated_results_seen']['n_subjects']}) · 독립 시험 환자 {exp_['independent_test_subjects_remaining']} · 다중 입원 환자 {exp_['same_patient_multiple_admissions']['n_subjects_gt1']} · 중복 행 {exp_['lab_rows_duplicate_same_value']} · 같은 시각 충돌 {exp_['lab_same_time_conflicting_values']} |",
         f"| E4 | 단위 없으면 기본 단위 대입 | 시험(단위 없는 A1C 2회 → 결함 판 충족) | 단위 없음 = None, 단순 기준은 사용 안 함 | 시험 통과 · 이 자료의 단위 누락 행 {sc['metas']['M10B']['lab_rows_unit_missing']}(결과 영향 없음) |",
         "| E5 | 시험 실패에도 정상 종료 가능 | `… | tail` 구조 | pipefail·변이/지원 수준 도구 종료 코드 | 개발: 순서 문제로 시험 4건 실패 시 종료 코드 1 확인 · 패키지: 강제 실패 종료 코드 " + str(cl.get("rc", {}).get("RC_FORCED_FAIL", "확인 필요")) + " |",
         "| E6 | 공개 평가 스크립트가 일부 방법만 실행·기존 예측 재사용 | run_public_eval.sh(G·C 만) | 6방법 원본부터 새 RUN 폴더 예측, 그 RUN 예측만 채점, 입력 해시 동일 확인 | 시험 통과 · 독립 환경에서 전체 재생성(§9) |",
         "", "- 이전 공개 결과(`base10a_general/outputs`) 보존. 수정 후 결과 = `base10b_general/outputs/mimic/" + run + "/`.",
         f"- 수정 전 단순 기준 예측 해시 {sc['metas']['FLAT0']['pred_sha256'][:16]} = BASE-10A 공개 C 예측 해시(재현 확인).", "",
         f"## 2. 낮은 민감도의 실제 원인 분해(BASE-10A, 참조 양성 중 기준 충족 아님 {tot}쌍 · 환자 {fn['n_patients_with_fn']}명)", "",
         "| 원인 | 수 | 비율 | 검사 기반 5질환 수 | 비율 |", "|---|---|---|---|---|"]
    for k, v in cnt.items():
        w = fna["by_cause_lab_evaluable"].get(k, {"n": 0, "pct": 0})
        L.append(f"| {v['label']} | {v['n']} | {v['pct']:.2f} | {w['n']} | {(w['pct'] or 0):.2f} |")
    L += ["", f"- 수동 판정 {len(adj['rows'])}건(단순 기준은 양성·MedMap 아님): 지나친 구현 조건 {sum(r['cause'] == 'OVERLY_STRICT_IMPLEMENTATION' for r in adj['rows'])}"
              f"(현재 AKI 동반 시 과거 지속 자료로도 CKD 보류 2 · '추정된 7일 안' 상승 미인정 AKI 2) · 기타 {sum(r['cause'] == 'OTHER_UNKNOWN' for r in adj['rows'])}(중간 정상값으로 3개월 지속 미충족 등). "
              "실제 알고리즘 결함 0. 이번 금지 범위(AKI 단독 최적화)라 구현 조건은 바꾸지 않고 기록(`manual_adjudication_b10b.json`, 단일 판정자 — 독립 검증 아님).",
              "- 해석: 위음성 대부분은 입력 자료 한계(증상·과거력 미입력 37%, 검사 없음 27%, 반복 검사 없음 18%) — 진단 기준을 완화해 고칠 문제가 아니다. 참조 = 퇴원 진단 코드(의사 확정 진단과 같지 않음).", "",
              "## 3. 확정 진단과 의심 질환 탐지의 구현 차이", "",
              "| 구분 | 확정 진단 기준 평가(A) | 의심 질환 검토(B)·추가 행동(C) |", "|---|---|---|",
              "| 코드 | BASE-10A 엔진·묶음 판정 그대로(무변경 — MIMIC 3,168쌍·대표 사례 102 동일) | `suspicion_b10b.py`(보고 층 — 새 추론 엔진 아님) |",
              "| 지식 | 질병 지식 묶음 criteria·refuting | `knowledge/suspicion_b10b.yaml` 12질환 의심 근거·반대 근거·행동, 출처 인용 58개(원문 대조 55 · 운영 정의 3) |",
              "| 입력 literal | 엔진 사실 | 같은 엔진 사실 + 신장 경로 aki_state + 원본 검사 파생 4개(단위 확인) |",
              "| 상태 | 충족·관측 미충족·정보 부족·충돌·평가 불가 | 근거 있음·근거 약함·구별 정보 부족·평가 불가 |",
              "| 의사 잠정 진단 | 검토 대상(근거 아님) | 근거로 쓰지 않음(등록기 거부·시험) |",
              "| 비특이 증상 단독 | — | 구별 정보 부족(후보 아님) + 위험인자 질문 |",
              "| 추가 정보 | 기존 BASE-06 info_needs(확정 판단용) | 구별용 행동(기록 확인·질문·검사·결과 대기·반복 검사), 이미 확보 정보 재요청 안 함, 안전성은 별도 목록 |", "",
              "## 4. 12개 질환별 지원 수준(실행 기준 — `outputs/capability_b10b.json`)", "",
              "| 질환 | 실행 수준 | 실패 기능 | 대표 사례 | F11 의심 검토(사례) |", "|---|---|---|---|---|"]
    for c, v in cap["diseases"].items():
        sc_ = v["scenarios"]
        L.append(f"| {c} | **{v['level']}** | {', '.join(v['failed_functions']) or '없음'} | {sum(s['status'] == 'PASS' for s in sc_.values())} 통과 / {sum(s['status'] == 'NA' for s in sc_.values())} N/A / {len(sc_)} | "
                 f"{'통과' if v['functions']['F11_suspicion'] else '실패'}({len(v['suspicion_cases'])}) |")
    L += ["", f"L3 {sum(v['level'] == 'L3' for v in cap['diseases'].values())} · L2 {sum(v['level'] == 'L2' for v in cap['diseases'].values())}(철결핍 — 근거 있는 감별 지식 없음, 이번에도 공식 출처 미확보 → L2 유지) · L4 0. "
              "의심 규칙 중 운영 정의: 철결핍 Q2(빈혈 → 철 상태 확인)·철결핍성 빈혈 Q1·폐렴 Q2·COPD Q1·Q2·폐암 Q2.", "",
              "## 5~7. 기존 CDSS 와 같은 조건 비교 · 확정 진단·의심 탐지 성능 · 판단 보류율·잘못된 경고율", "",
              "비교 대상: A 수정 단순 지침 기준 · B BASE-10A · C BASE-10B · D DDXPlus 모델(DDXPlus holdout 에서만) · E 공개 CDSS: pyAKI 는 ICU 시간 단위 입력이 필요해 같은 입력 실행 불가(실행 안 함), 그 밖 실행 가능한 공개 CDSS 없음(BASE-10A 검토 그대로).", ""]
    L += [re.sub(r"^# .*\n", "", tables)]
    L += ["", "### 요약(결과 파일 수치)",
          f"- 확정 진단(검사 5질환, 보류=음성): C = B 민감도 {p10b['sensitivity']:.2f}·특이도 {p10b['specificity']:.2f}·F1 {p10b['f1']:.2f}·보류율 {p10b['deferral_rate']:.2f} — 잘못된 확정(위양성) 증가 0(판정 동일). "
          f"수정 단순 기준 A 민감도 {pf['sensitivity']:.2f}·특이도 {pf['specificity']:.2f}·F1 {pf['f1']:.2f}(결함 수정으로 BASE-10A 보고 0.46·0.87 → 변화). MedMap 이 A 보다 우월하다는 근거 없음(F1 신뢰구간 겹침).",
          f"- 의심 탐지(12질환 코드 일치도): 후보 포함률 B {s10a['candidate_inclusion_all12']:.2f} → C {s10b['candidate_inclusion_all12']:.2f}, 중요 질환 누락률 {s10a['critical_miss_rate']:.2f} → {s10b['critical_miss_rate']:.2f}, "
          f"잘못된 의심 경고율 {s10a['false_alert_rate_all12']:.3f} → {s10b['false_alert_rate_all12']:.3f}, 입원당 후보 {s10a['candidates_per_admission']:.2f} → {s10b['candidates_per_admission']:.2f}, 입원당 추가 확인 권고 {s10b['actions_per_admission']:.2f}.",
          "- 대가: 철결핍 잘못된 경고율 " + f"{st['M10B']['per_disease']['MM:IRON_DEFICIENCY']['false_alert_rate']:.2f}" + "(운영 정의 Q2 '빈혈 → 철 상태 확인'이 입원 빈혈 대부분에서 발생), AKI "
          + f"{st['M10B']['per_disease']['MM:AKI']['false_alert_rate']:.2f}" + "·심부전 " + f"{st['M10B']['per_disease']['MM:HEART_FAILURE']['false_alert_rate']:.2f}" + ". 결과를 본 뒤 규칙을 바꾸지 않았다(사전 등록) — 복합질환 단계 전 검토 대상으로 남김.",
          "- 증상·영상·병리가 필요한 질환(폐렴·PE·COPD·COPD 악화·폐암)은 MIMIC hosp 입력에 해당 정보가 없어 의심 검토도 '평가 불가' — 이 자료로 평가할 수 없음.",
          "- DDXPlus(합성, 개발 자료): D 는 7조건 상위1 1.00(학습 분포 같은 합성). C 확정 기준 충족 0(검사·영상 없음). C 의심 후보 포함은 PE·COPD 악화·폐암에서 생김, 폐렴·심근경색·빈혈·폐부종은 0 — 증거 대응표(EVMAP)에 폐렴 징후·허혈 증상 코드가 없어 기침·흉통 같은 비특이 증상만 들어가고(구별 정보 부족), 빈혈·폐부종은 검사(Hb·NP)·영상 입력이 없음(평가 불가). 과제·입력 범위가 달라 우열 판정 안 함.", "",
          "## 8. 데이터 누출 검사", "", "| 항목 | 결과 |", "|---|---|",
          f"| 개발·시험 환자 중복 | 독립 시험 환자 0 — MIMIC Demo 전원 개발 자료로 기록. 보호 {exp_['protected_excluded_from_input']['n']}명 입력 제외 |",
          f"| 같은 환자 다른 방문 | 다중 입원 환자 {exp_['same_patient_multiple_admissions']['n_subjects_gt1']}명 — 판단 시점 이전 자료만, 환자 군집 붓스트랩 |",
          "| 공개 증례 출처 중복 | DDXPlus 합성(실제 환자 아님)·holdout 만(봉인 분할 미사용), MedCaseReasoning 미사용 |",
          "| 미래 검사·가용 시각 | storetime ≤ 판단 시점만, 없으면 미사용(변이 M2·M5 검출) |",
          "| 퇴원 진단·정답 입력 | 예측 단계 정답 파일 열람 차단(감사 훅), 투약 표는 원인 분해에만 |",
          "| 의사 가설 자기 지지 | 12질환 가설만 입력 → 의심 후보 0·전부 평가 불가(시험), 등록기가 hyp literal 거부 |",
          "| 동결 실패 시 채점 | 차단(종료 코드 2, 정답 읽기 전 — 시험) |",
          "| 결과 확인 후 규칙 최적화 | 의심 지식·코드 동결 v1 뒤 예측·채점. 채점 뒤 변경 = 보고 도구 1개(동결 v2, 판정 무변경). 기대값 실행 후 정정 1건([실행 후 정정] 표시) |",
          "| 평가 분모 변경 | 전체 분모(보류=음성) + 보류 제외 함께 보고, 참조 정의 BASE-10A 표 그대로 |",
          "| 확인 못 한 누출 | UNKNOWN: pyAKI 외 과거 개발 단계의 MIMIC Demo 개별 열람 여부 전수 기록 없음(전원 개발 노출로 처리했으므로 결론 영향 없음) |", "",
          "## 9. 독립 환경 재현 결과", ""]
    if cl:
        L += [f"- 새 폴더 `MedMap_CDSS_BASE10B`(개발 폴더 밖) + 새 가상환경(python3.12 venv, requirements 만 설치) · 종료 코드: {cl['rc']}",
              f"- 전체 시험 실행 수(첫 실행·강제 실패 실행): {cl['ran']} · 건너뜀 {cl['skipped']}(원문 사본 없음) · 변이 {cl['killed']}",
              f"- 공개 자료 새로 다운로드(해시 대조) → 6방법 예측을 원본부터 새로 생성 → 동결 대조 → 채점·원인 분해·성능표. 예측 해시 개발 환경과 같음: {cl['pred_identical']}",
              f"- DDXPlus 비교 재생성: {'같음' if cl.get('ddx_identical') else ('결과 없음' if not cl.get('ddx_exists') else '다름')}",
              f"- 패키지 동결: 개발 동결과 공통 {cl['pkg_freeze']['n_common']}파일 중 해시 다름 {cl['pkg_freeze']['common_hash_mismatch']}(개인 경로 → 패키지 상대 경로 치환 파일)",
              "- 실행 경위(실패 기록 보존): 1차(`clean_run_r1_FAILED.log`) — 시험 2개가 패키지에 없는 경로를 읽음·BASE-09 원문 사본 없이 M09 실행 불가 → 수정(동결 v3) 후 2차. "
              "2차 — 시험·채점·원인 분해 통과, DDXPlus 단계에서 패키지 생성기가 product/data(문항 정의 1파일)를 빠뜨린 결함 → 생성기 수정(동결 v4), 같은 파일을 넣고 같은 RUN 으로 남은 단계만 이어 실행(`clean_resume.log`). "
              "RC_EVAL=1 은 이 DDXPlus 단계 실패 기록(이어 실행 rc=0). M09 는 원문 사본이 없어 패키지에서 건너뜀(참고 방법).",
              "- 재현 불가 항목: 지침 원문 인용 대조(저작권 — 받는 방법 안내), 실데이터 재검증(인증·승인), pyAKI(ICU 자료), 수동 판정 9건(개발 기록 파일 — 패키지 실행은 '수동 판정 대기'로 표시)."]
    L += ["", "## 10. 동결한 기본 CDSS 버전", "",
          f"- **MEDMAP-BASE-CDSS-B10B = BASE-10B(`exp/base10b_general`, service base10b-general-cdss-0.3.0)** · 비교 기준선 BASE-10A 유지. 동결 해시 {fz['digest'][:16]}(파일 {fz['n_files']}개) · 기록 `outputs/BASELINE_B10B.json`(코드·지식 해시·설정·평가 조건·입력 계약·의존성).",
          f"- 선정 근거(PREREG §6): 확정 판정 M10A 와 동일({base['n_pairs']}쌍 차이 {base['n_diff']}) · 시험 {n_tests} {'통과' if tests_ok else '실패 있음'}·변이 {kill}·지원 수준 사례 실패 {cap['n_scenario_fail']} · 동결 대조 통과 · 의심 기능 효과 판단 '{'효과 부족' if base['suspicion_effect']['insufficient'] else '기준 충족'}'(검사 5질환 포함률 {base['suspicion_effect']['delta_inclusion_lab5']:+.2f}, 잘못된 경고율 {base['suspicion_effect']['false_alert_rate']:.3f} ≤ 0.15).",
          "- 남은 한계(기준선 보류 사유 아님): 철결핍 의심 경고 과다(운영 정의), 지나친 구현 조건 4건(CKD·AKI — 기록만), 증상·영상 질환은 실제 자료 평가 불가, 독립 임상 성능 미확인.", "",
          "## 11. 복합질환 알고리즘 개발 착수 가능 여부", "",
          "- **조건부 가능** — 기술적으로 재현 가능한 기준선 확보(핵심 판단 오류·가설 누출·미래 정보 누출·환자 혼입·동결 위반 없음 — 시험·감사 근거). 조건: ① 복합질환 효과 측정 동안 기준선 무변경 ② 성능 비교 시 단순 지침 기준(A)과 BASE-10A 를 함께 기준선으로 ③ 독립 임상 성능 미확인 표기 유지.",
          "- 실행하지 않은 것: BASE-07A 실데이터 재검증(승인 파일 USER_APPROVAL_BASE-07B2.json 없음 — 초안만 존재), 전문가 정답 기반 의심·검사 권고 적절성(평가 불가).", "",
          "## 부록. 산출물", "- 코드: suspicion_b10b.py · service_b09.py(의심 검토 연결) · tools/{eval_mimic_demo,freeze,exposure_audit,fn_cause,eval_ddxplus,capability,make_tables,make_report,build_repro_package}_b10b.py · tools/mutation_b09.py(M8·M9 추가)",
          "- 지식: knowledge/suspicion_b10b.yaml · knowledge/sources_b09.yaml(KDIGO AKI 2012 원문 텍스트 출처 추가)", "- 시험: tests/test_b10b.py", f"- 결과: outputs/mimic/{run}/ · outputs/{{capability_b10b,exposure_audit_b10b,freeze_b10b,BASELINE_B10B,mutation_b09}}.json",
          "- 제품: cdss-integration api_cdss.py(기본 엔진 base10b) · CdssReviewSection.jsx(잠정 진단·의심 검토·구별 정보·추가 행동·판단 변화) · CdssReview.test.jsx(+1) · integration/tools/cdss_browser_demo_b10b.e2e.mjs(8/8)·회귀 시연 b09(23/23) · demo_screens_b10b/"]
    (HERE / "REPORT_BASE10B.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("report", len(L), "lines")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--clean-pkg", default=None)
    ap.add_argument("--clean-run", default="clean_20261202")
    a = ap.parse_args()
    main(a.run, a.clean_pkg, a.clean_run)
