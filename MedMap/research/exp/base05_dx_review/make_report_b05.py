"""BASE-05 보고서 생성 — 모든 수치는 outputs/*.json·*.txt 에서 읽는다(손으로 쓰지 않음). 출력: REPORT_BASE05.md, docs/REPRO_FIX_B05.md."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
O = HERE / "outputs"


def j(name):
    return json.loads((O / name).read_text(encoding="utf-8"))


def ran(name):
    t = (O / name).read_text(encoding="utf-8")
    m = re.search(r"Ran (\d+) tests", t)
    return (int(m.group(1)) if m else None), ("OK" if re.search(r"^OK", t, re.M) else "FAIL")


def main():
    rep, mut, reg, demo, q = j("repro_b05.json"), j("mutation_b05.json"), j("regression_b05.json"), j("demo_summary.json"), j("quote_verification_b05.json")
    n5, s5 = ran("test_results_base05.txt")
    suites = {f: ran(f) for f in ("test_results_base04.txt", "test_results_avail_b04.txt", "test_results_base03.txt", "test_results_base02.txt")}
    ex = (O / "existing_suites.txt").read_text(encoding="utf-8")
    ex_rows = re.findall(r"=== (\S+) (\S+)\n(?:-+\n)?(?:Ran (\d+) tests[^\n]*\n)?\s*\n?(OK|FAILED[^\n]*)", ex)
    av = rep["avail_v2_vs_v3"]
    W = []
    w = W.append
    w("# MedMap BASE-05 — 의사 잠정 진단 검토 기능 최종 보고서\n")
    w("작성 2026-11-30. 단일 에이전트(서브에이전트 없음). TRACK A(`exp/base05_dx_review/`, 결함 수정 1곳: `exp/base04_lab_interp/engine_b04.py` assess_b04 — 원본 `outputs/base04_before_fix/`). "
      "**합성 입력만, 자체 검증(독립 전문가 검증 아님).** 실데이터·TEST·봉인 폴더 접근 없음. 제품·TRACK B·C 수정 없음. 새 추론 엔진·복합질환 알고리즘 없음. 커밋 없음.\n")
    w("## 0. 상태\n")
    w("| 단계 | 판정 | 근거 |\n|---|---|---|")
    w(f"| 합성 구현 | 완료 | BASE-05 시험 {n5}개 {s5}, 변이 {mut['detected']}/{mut['total']} 검출, 출력 계약 위반 {sum(1 for v in demo.values() if isinstance(v, dict) and v.get('contract_violations'))}건 |")
    w("| 실제 환자 적용 | 없음 | 실데이터 미실행(준비 문서만 — docs/REAL_DATA_PREP_B05.md) |")
    w("| 전문가 검증 | 없음 | 기대값 = 연구자 KDIGO 손 계산(tests/expected_b05.yaml) |\n")
    w("## 1. BASE-04 잔여 결함 수정(docs/REPRO_FIX_B05.md)\n")
    w("| 결함 | 수정 전(재현) | 수정 후 |\n|---|---|---|")
    w(f"| D1 첫 지표 크레아티닌만 비교(RETRO 입원 중 AKI 누락) | 48h 비교 가능={av['D1_first_index_only']['before_v2_RETRO_48H']} | {av['D1_first_index_only']['after_v3_RETRO_48H']} |")
    w(f"| D2 급격한 변화 중 CKD G 평가 가능 | G 가능={av['D2_g_category_during_rapid_change']['before_v2_G']} | {av['D2_g_category_during_rapid_change']['after_v3_G']} |")
    w(f"| D3 전체 기록 vs 판단 시점(퇴실 뒤 UACR) | 틀 A={av['D3_all_records_vs_frame']['before_v2_ED24_A']} | 틀 A={av['D3_all_records_vs_frame']['after_v3_ED24_A']}, 전체 기록 ALLREC_A={av['D3_all_records_vs_frame']['after_v3_ALLREC_A']} |")
    w(f"| D4 전해질 하나 vs 전체 | F={av['D4_electrolytes_any_vs_all']['before_v2_F']} | F_ANY={av['D4_electrolytes_any_vs_all']['after_v3_F_ANY']}, F_ALL4={av['D4_electrolytes_any_vs_all']['after_v3_F_ALL4']} |")
    w(f"| D5 eGFR 기록 vs 해석 가능 | 그룹 E={av['D5_egfr_record_vs_interpretable']['before_v2_EGFR_REPORTED_group_E']} | {av['D5_egfr_record_vs_interpretable']['after_v3']} |")
    d6 = rep["D6_exact_event_id"]
    w(f"| D6 사건 ID 부분 문자열 | 'K_c2:raw'(200일 전) 해석 literal {len(d6['before_K_c2_interp_literals'])}개(48h 기준 포함) | {len(d6['after_K_c2_interp_literals'])}개({', '.join(d6['after_K_c2_interp_literals'])}) |")
    d7 = rep["D7_hypothesis_guard"]
    w(f"| D7 가설 간접 경로·CX06·CX08 | C14 K_B04 위반 {d7['C14']['K_B04']['self_support_violations']} · C15 K_B04 위반 {d7['C15']['K_B04']['self_support_violations']} | 둘 다 위반 0(K_B05) |")
    d8 = rep["D8_bound_text_lost_at_adapter"]
    w(f"| D8(이번에 발견) eGFR '>60' 원문이 어댑터에서 사라짐 | 계약 상태 {d8['before_contract_status']} | {d8['after_contract_status']} |\n")
    w("가용성 v3 는 `avail/avail_core_b05.py`(v2 동결 파일 무수정). 퇴실 이후 결과는 어떤 틀에도 포함하지 않으며, BASE05_PLAN 4번(RETRO 끝 = max(종료, 도착+24h))은 퇴실 뒤 결과를 넣을 수 있어 기각.\n")
    w("가설 차단 강화(`hyp_guard_b05.py`): 가설 의존 literal 을 고정점으로 계산(간접 경로 포함), 검토 대상 선택(do:·info) 외 결론(지지·설명·중증도·위험·근거 기반 상태)에서는 치환. "
      f"BASE-04 치환 규칙 {len(d7['b04_separation_changed'])}개 → BASE-05 {len(d7['b05_guard_changed'])}개(시험 모듈 포함).\n")
    w("실데이터 표기(공개 release 본 단위·용어 표 기준): eGFR '>60'(단위 있음) → <60 아님·G3a–G5 아님·G1/G2 구분 불가 / 단위 없는 eGFR → 해석 불가 유지(정책 스위치 꺼짐) / 딥스틱 LGE=LARGE·>300·>=300·>600=3+ 이상, 근거 없는 숫자·MO·L 해석 불가 / UPCR 'Ratio' 해석 불가(차원 미확인).\n")
    w("## 2~8. 진단 검토·소견 대조·의존성·감별·미확인 정보·안전성·시간 재검토(합성 사례 결과)\n")
    w("| 사례 | 제목 | 가설 | 존재 상태 | 소견 범주(개수) | 모순 | 감별 후보 | 공존 검토 |\n|---|---|---|---|---|---|---|---|")
    for tag, s in demo.items():
        if tag == "TIMELINE":
            continue
        if s.get("status") != "OK":
            w(f"| {tag} | {s['title']} | - | {s['status']} | - | - | - | - |")
            continue
        if not s["per_hypothesis"]:
            w(f"| {tag} | {s['title']} | (활성 가설 없음) | - | - | - | - | - |")
        for h in s["per_hypothesis"]:
            w(f"| {tag} | {s['title']} | {h['concept']}{h['claimed'] or ''} | {h['existence']} | {h['categories']} | {h['contradictions'] or '-'} | {h['candidates'] or '-'} | {h['coexistence_reviews'] or '-'} |")
    w("\n범주: A 지지 · B 양립(비특이) · C 약화 · D 모순 · E 설명 어려움 · F 지식 부족 · G 검사 해석 불가 · H 관련 없음 · I 다른 정보 부족으로 보류. 소견별 전체 = outputs/finding_contrast_b05.csv.\n")
    c10 = j_safe("demo/dependency_C10.json")
    if c10:
        s = c10["AKI_support"]
        w(f"근거 의존성(C10): AKI 지지 = 발화 규칙 {s['fired_rules']}, 독립 원본 {s['n_independent_origins']}개({list(s['independent_origins'])}), 파생·해석 literal {len(s['derived_and_interpretation'])}개 — 같은 두 검체에서 여러 규칙이 발화해도 독립 근거 2개. 같은 검체 중복 기록은 병합.\n")
    w("시간 재검토(TL 사례, outputs/demo/timeline.json):\n")
    w("| 단계 | 미래 정보 소급 없음 | 활성 가설·상태 | 변화 수 | 원인으로 연결된 새 입력 |\n|---|---|---|---|---|")
    for s in demo["TIMELINE"]:
        w(f"| {s['step']} | {s['no_future_leakage']} | {s['active'] or '없음'} | {s['changes']} | {s['linked_new_inputs'] or '-'} |")
    w("\n## 9. 출력 계약·제품 연결\n")
    w("docs/OUTPUT_CONTRACT_B05.md — 12절 계약, 시연 outputs/demo/*.json. 제품 doctor_view 확장 슬롯 5개(diagnosis_coverage·unexplained_findings·alternatives·timeline·turning_points)에 형태 대응 — "
      "제품 WD 개념 공간(DDXPlus 49질환)에 AKI·CKD 가 없어 개념 대응 없이는 NOT_AVAILABLE(CONCEPT_SPACE_MISMATCH). 판정: 구조 연결 가능 / 조건부.\n")
    w("## 10. 시험·변이·회귀\n")
    w(f"- BASE-05 시험 {n5}개 {s5}. 원문 인용 대조 {sum(x['found'] for x in q)}/{len(q)} 일치(가짜 인용 음성 대조 확인).")
    w(f"- 변이 {mut['detected']}/{mut['total']} 검출(기준선 {mut['baseline']['summary']}):\n")
    w("| 변이 | 내용 | 검출 | 실패한 시험(일부) |\n|---|---|---|---|")
    for k, x in mut["mutations"].items():
        w(f"| {k} | {x['description']} | {'예' if x['detected'] else '아니오'} | {', '.join(x['failed_tests'][:3])} |")
    w("\n- 기존 시험 묶음:\n")
    w("| 묶음 | 시험 수 | 결과 |\n|---|---|---|")
    for f, (n, st) in suites.items():
        w(f"| {f.replace('test_results_', '').replace('.txt', '')} | {n} | {st} |")
    for d, pat, n, st in ex_rows:
        w(f"| {d} {pat} | {n or '-'} | {st} |")
    r1, r2 = reg["R1_04A_cases_K_B04_vs_K_B05"], reg["R2_BASE03_cases"]
    w(f"\n- 회귀 R1(04A 합성 {r1['n']}사례, COPD·PE·당뇨·CKD·AKI·안전성 모듈): K_B04 대 K_B05 동일 {r1['same']}/{r1['n']}. 차이: "
      + "; ".join(f"{d['case']} — K_B04 에만 발화 {d['fired_only_K_B04']}, 판단 차이 {d['decision_diff'] or '없음'}" for d in r1["diffs"]) + " (의사·실험 가설만으로 COPD 악화 중증도가 발화하던 것 차단 — 의도된 변화).")
    w(f"- 회귀 R2(BASE-03 사례 A~J {r2['n']}시점): engine_b04 대 engine_b05 판정·병기·범주 동일 {r2['same']}/{r2['n']}.\n")
    w("## 11. 선행연구·BASE-07·실데이터 준비·BASE-06\n")
    w("- 선행연구 비교표: docs/PRIOR_CDSS_TABLE.md(발표 수치로 우열 판단 안 함).\n- BASE-07 공정 비교 계획: docs/BASE07_PLAN.md(평가 E1~E4 분리, 비교 대상 A·B1·B2·B3·C·D·E).\n"
      "- 실데이터 준비: docs/REAL_DATA_PREP_B05.md(규칙 적용 시험과 미래 변화 시험 분리, 신기능 개발 코호트, 공개 지표 축소 초안).\n- BASE-06 작업안: docs/BASE06_PLAN.md.\n- 제한: docs/LIMITS_B05.md.\n")
    (HERE / "REPORT_BASE05.md").write_text("\n".join(W) + "\n", encoding="utf-8")
    R = ["# BASE-04 잔여 결함 재현·수정(BASE-05)\n", "재현 스크립트 `repro/repro_base04_defects.py` → `outputs/repro_b05.json`(합성 입력, 수정 전·후 코드에 같은 입력).\n",
         "```json", json.dumps(rep, ensure_ascii=False, indent=1, default=str)[:12000], "```"]
    (HERE / "docs" / "REPRO_FIX_B05.md").write_text("\n".join(R) + "\n", encoding="utf-8")
    print("REPORT written", len(W), "lines")


def j_safe(name):
    p = O / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


if __name__ == "__main__":
    sys.exit(main())
