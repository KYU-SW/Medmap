"""BASE-06 보고서 생성 — 수치는 outputs/*.json·*.txt 에서 읽는다. 출력: REPORT_BASE06.md, docs/REPRO_FIX_B06.md."""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
O = HERE / "outputs"


def j(n):
    return json.loads((O / n).read_text(encoding="utf-8"))


def ran(n):
    t = (O / n).read_text(encoding="utf-8")
    m = re.search(r"Ran (\d+) tests", t)
    return (int(m.group(1)) if m else None), ("OK" if re.search(r"^OK", t, re.M) else "FAIL")


def main():
    rep, mut, mut1, reg, demo, cmp_, ff, q = (j("repro_b06.json"), j("mutation_b06.json"), j("mutation_b06_run1_12of15.json"), j("regression_b06.json"),
                                              j("demo_summary_b06.json"), j("compare_methods_b06.json"), j("full_flow_b06.json"), j("quote_verification_b06.json"))
    n6, s6 = ran("test_results_base06.txt")
    W = []
    w = W.append
    w("# MedMap BASE-06 — 추가 질문·검사 선택 및 기본 CDSS 핵심 기능 완성 최종 보고서\n")
    w("작성 2026-11-30. 단일 에이전트(서브에이전트 없음). TRACK A(`exp/base06_info_select/`; 결함 수정: `base04_lab_interp/engine_b04.py`·`base05_dx_review/{evidence_deps_b05,dx_review_b05}.py` 한 줄씩 — 원본 `outputs/base04_before_fix/`). "
      "**합성 입력만, 자체 검증.** 실데이터·TEST·봉인 접근 없음. 제품·TRACK B·C 수정 없음(제품 IG 코드는 읽기만). 새 추론 엔진·복합질환 알고리즘·속도 최적화 없음. 커밋 없음.\n")
    w("## 0. 상태\n\n| 단계 | 판정 | 근거 |\n|---|---|---|")
    w(f"| 합성 구현 | 완료 | BASE-06 시험 {n6}개 {s6}, 변이 {mut['detected']}/{mut['total']}(1차 {mut1['detected']}/{mut1['total']} → 시험 강화 후), 전체 흐름 연결 실행 성공 |")
    w("| 실제 환자 적용 | 없음 | BASE-07 사전 계획만(docs/BASE07_PREREG_DRAFT.md) |\n| 전문가 검증 | 없음 | — |\n")
    w("## 1. BASE-05 잔여 결함(재현 → 최소 수정 → 검증, outputs/repro_b06.json)\n")
    a, b = rep["R1_R3_크레아티닌 없음"], rep["R1_R3_크레아티닌 있음"]
    w("| 결함 | 수정 전 | 수정 후 |\n|---|---|---|")
    w(f"| R1 직접 자기 지지(hyp→sup) · R2 근거·가설 혼합 상태 · R3 검토 권고 경유 (크레아티닌 없음) | 발화 {a['before_K_B05_fired']}, 가설 누출 {len(a['before_leaks'])}개 | 발화 {a['after_K_B06_fired']}(P1 은 차단 literal), 누출 {len(a['after_leaks'])}개, 가설 선택 권고 {a['after_hypothesis_selected_reviews']} |")
    w(f"| 같은 사례 + 실제 크레아티닌 | 누출 {len(b['before_leaks'])}개 | 근거 경로 P2E→P2S 유지(발화 {b['after_K_B06_fired']}), 누출 {len(b['after_leaks'])}개 |")
    w(f"| R4 미설명 소견 → 감별 | 후보 {rep['R4_unexplained_to_differential']['before']} | {rep['R4_unexplained_to_differential']['after']} |")
    r5 = rep["R5_metformin_without_record"]
    w(f"| R5 복용 기록 없이 메트포르민 권고 | 표시 {r5['before_shown']} | 표시 {r5['after_shown']}, 맥락 확인 보류 {[x[0] for x in r5['after_held']]} |")
    r6 = rep["R6_repeat_dropped"]
    w(f"| R6 기존 기록 때문에 반복 검사 누락 | 엔진 행동 {r6['engine_actions']} 인데 확인 목록에 반복 없음 | 후보(반복 필요 표시) {[(x[0], x[1]) for x in r6['after_candidates'] if x[1]]}, 계획 {r6['after_planned']} |")
    d9 = rep["D9_constraint_rule_keyerror"]
    w(f"| D9(이번 발견) 행동 온톨로지 제약 규칙 발화 시 출력 함수 중단 | {d9['before_evidence_deps_b05']} | {d9['after']} |")
    w("| (이번 발견) 결과 대기 검사를 '해석 불가(G)'로 분류 | BASE-05 G | 소견 목록에서 분리 → '아직 확인되지 않은 정보'·결과 도착 확인 |\n")
    w("가설 경로 분리(`hyp_guard_b06.py`): 상태 이름이 아니라 생성 경로로 나눔 — 가설 경로 literal 은 `<literal>@HYP`, 원 이름은 실제 근거로만. 검토 권고·상태 사슬만 @HYP 로 이어지고 지지·설명·중증도·위험은 가설로 만들 수 없음. "
      "검증기 `engine_b06.hypothesis_leaks`(원 이름 결론까지 가설 사건 경로 추적). 실제 충족 규칙(FIRED)과 잠재 충족 가능 규칙(전제 미확인)은 검토 출력에서 분리(potential_rules).\n")
    w("## 2~5. 추가 확인 정보 생성·상태 구분·조건부 판단 변화·우선순위(합성 사례, outputs/demo/*.json)\n")
    w("| 사례 | 제목 | 핵심(항목, 등급, 정보 상태, 판단 변화) | 안전성(별도) | 결과 대기 | 계획(3개월 뒤) | 제외(사유) |\n|---|---|---|---|---|---|---|")
    for cid, s in demo.items():
        if cid == "S16":
            continue
        ex = "; ".join(f"{k}: {v[:24]}" for k, v in s["excluded"].items()) or "-"
        w(f"| {cid} | {s['title']} | {s['top'] or '없음(추가 확인 필요 항목 없음 — 등록 지식 범위)'} | {s['safety'] or '-'} | {s['pending'] or '-'} | {s['planned'] or '-'} | {ex} |")
    w("\n등급: S 안전성(개수 제한 없음) · 1 진단 기준 해결(판단 변화 가능) · 2 병기·감별·지침상 감시 · 3 원인·합병증·해석 · 4 판단 변화 없음·평가 불가(목록에만). 같은 등급 안은 기존 정보 재사용(기존 결과·기록·약물 기록 → 질문 → 신체검사 → 새 검사) 순, 새 검사끼리는 비용 출처가 없어 동순위. 확률·비용 수치 없음.\n")
    s16 = demo["S16"]
    w(f"## 9. 새 정보에 따른 재평가(S16)\n\n- 새 정보(크레아티닌 1.6 + 소변량·체중): 판단 변화 {s16['new_info']['judgment_changes']}, 더 이상 필요 없음 {s16['new_info']['resolved_or_no_longer_needed']}, 새로 필요 {s16['new_info']['newly_needed']}, 핵심 {s16['new_info']['top_before']} → {s16['new_info']['top_after']}")
    w(f"- 정정(1.6 → 1.1): 판단 변화 {s16['correction']['judgment_changes']}, 더 이상 필요 없음 {s16['correction']['resolved_or_no_longer_needed']}, 핵심 {s16['correction']['top_before']} → {s16['correction']['top_after']}")
    w("- 미래 정보 소급 없음: 시험 test_no_future_leakage_in_selection(정정 가용 이전 시점의 선택 = 정정 입력을 지운 사례의 선택).\n")
    w("## 6. 기존 정보이득 알고리즘 재사용·방식 비교(docs/METHOD_COMPARISON_B06.md, outputs/compare_methods_b06.json)\n")
    w("A(제품 DDXPlus IG): 신기능 영역 적용 불가 — " + " / ".join(cmp_["A"]["reasons"]) + ". 재사용: " + " / ".join(cmp_["A"]["reused"]) + ".\n")
    w("| 방식 | 핵심 누락 | 금지 항목 권고 | 안전성 누락 |\n|---|---|---|---|")
    for m, t in cmp_["totals"].items():
        w(f"| {m} | {t['miss']} | {t['forbidden']} | {t['safety_missing']} |")
    w("\n(합성 13사례, 연구자가 지침으로 사전 정의한 기준 — C·D 설계와 같은 기준이라 유리할 수 있음. **우월성 주장 아님**.)\n")
    w("## 11. 전체 CDSS 연결 시험(outputs/full_flow_b06.json)\n")
    bf, af = ff["before"], ff["after"]
    w("| 단계 | 정보 입력 전 | 새 정보 입력 후 |\n|---|---|---|")
    for k in ("1_input_events", "3_standardized_labs", "4_interpretation_literals", "5_disease_criteria", "6_support_rules", "6_weakening", "7_findings_by_category", "8_differential", "9_info_top", "9_info_safety", "safety_actions", "hypothesis_leaks", "contract_violations"):
        w(f"| {k} | {bf[k]} | {af[k]} |")
    w(f"\n재평가: {ff['reevaluation']['judgment_changes']} · 더 이상 필요 없음 {ff['reevaluation']['resolved_or_no_longer_needed']} · 새로 필요 {ff['reevaluation']['newly_needed']}\n")
    w("기능별 최종 상태: docs/FEATURE_STATUS_B06.md. 의료 근거 출처표: docs/SOURCE_TABLE_B06.md(인용 대조 " + f"{sum(1 for x in q if x['status'] == 'FOUND')}개 일치·{sum(1 for x in q if x['status'] == 'NOT_FOUND')}개 불일치·{sum(1 for x in q if x['status'].startswith('NO_QUOTE'))}개 위치만).\n")
    w("## 10. 시험·변이·회귀\n")
    w(f"- 변이 {mut['detected']}/{mut['total']}. 1차 실행 {mut1['detected']}/{mut1['total']}(미검출 {[k for k, x in mut1['mutations'].items() if not x['detected']]}) → 시험 강화(후보 목록 제외 확인·판단 변화 확인·가설 경로 근거 결론 금지 확인, 기대 판단은 그대로) 후 재실행.\n")
    w("| 변이 | 내용 | 검출 | 실패한 시험(일부) |\n|---|---|---|---|")
    for k, x in mut["mutations"].items():
        w(f"| {k} | {x['description']} | {'예' if x['detected'] else '아니오'} | {', '.join(x['failed_tests'][:3])} |")
    w("\n| 묶음 | 시험 수 | 결과 |\n|---|---|---|")
    for f in ("test_results_base06.txt", "test_results_base05.txt", "test_results_base04.txt", "test_results_avail_b04.txt", "test_results_base03.txt", "test_results_base02.txt"):
        n, st = ran(f)
        w(f"| {f[13:-4]} | {n} | {st} |")
    ex = (O / "existing_suites.txt").read_text(encoding="utf-8")
    for d, pat, n, st in re.findall(r"=== (\S+) (\S+)\n(?:-+\n)?(?:Ran (\d+) tests[^\n]*\n)?\s*\n?(OK|FAILED[^\n]*)", ex):
        w(f"| {d} {pat} | {n or '-'} | {st} |")
    r1, r2 = reg["R1_04A_cases_K_B05_vs_K_B06"], reg["R2_BASE05_cases_review"]
    w(f"\n- 회귀 R1(04A 합성 {r1['n']}사례, COPD·PE·당뇨·CKD·AKI·안전성): 객관 근거 동일 {r1['same']}/{r1['n']}. 차이 {len(r1['diffs'])}건 = {[d['case'] for d in r1['diffs']]} — 모두 실험·의사 가설로 고른 COPD 감별 검토 권고 CX01–05 가 '가설 선택 권고(@HYP)'로 표시 변경(권고 자체는 남음, 모듈 결정 차이 {[d['decision_diff'] for d in r1['diffs'] if d['decision_diff']] or '없음'}).")
    w(f"- 회귀 R2(BASE-05 사례 {r2['n']}시점): 검토 요약 동일 {r2['same']}/{r2['n']}. 차이 {[d['case'] for d in r2['diffs']]} — C06·C07 메트포르민 맥락 보류(R5 의도), C17 감별 PE 추가(R4 의도).\n")
    w("## 12. BASE-07 준비\n\ndocs/BASE07_PREREG_DRAFT.md — 기준선 재현 가능성(단순 KDIGO 가능 · NHS 부분(기저치 원 사양 미확인) · Ehmann 3종 가능 · Chen 부분 · mimic-code ICU 부분집합 가능), 평가 A~D 분리, 후향 순차 공개 대 최적 검사 선택 구분, 코호트(가용성 v3), ICU 소변량·체중 필요 이유와 영향, 남은 데이터·전문가 요구사항.\n")
    w("## 13. 제한\n\ndocs/LIMITS_B06.md.\n")
    (HERE / "REPORT_BASE06.md").write_text("\n".join(W) + "\n", encoding="utf-8")
    (HERE / "docs" / "REPRO_FIX_B06.md").write_text("# BASE-05 잔여 결함 재현·수정(BASE-06)\n\n재현: `repro/repro_base05_defects.py` → `outputs/repro_b06.json`\n\n```json\n" + json.dumps(rep, ensure_ascii=False, indent=1, default=str)[:15000] + "\n```\n", encoding="utf-8")
    print("REPORT", len(W))


if __name__ == "__main__":
    main()
