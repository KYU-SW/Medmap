"""RESULTS_SYNTHETIC.md 생성기 — 표·본문 숫자는 전부 결과 JSON 에서 계산한다(손으로 쓰지 않음)."""
from __future__ import annotations

from pathlib import Path


def _r(x):
    if isinstance(x, dict) and "num" in x:
        return f"{x['num']}/{x['den']}" + (f" ({x['value']})" if x["value"] is not None else "")
    return str(x)


def write_report(res: dict, path: Path, json_name: str) -> None:
    L = []
    a = L.append
    a("# EXP-DO-03A 합성 구조 검증 결과 (자동 생성)")
    a("")
    a(f"- 실행: {res['run_at']} · 결과 파일 `outputs/{json_name}` · 소요 {res['wall_seconds']} s · Python {res['python']}")
    a("- **데이터: 합성 시나리오만(구조 검증용, 전문가 미검증). 임상 성능 아님. 실데이터 실험 BLOCKED(승인 없음).**")
    a(f"- relations.yaml SHA {res['relations_yaml_sha256'][:16]} (FREEZE {res['relations_freeze_sha256'][:16]}) · 02B 저장소 해시 {res['store_version']}")
    a(f"- 결정론: 반복 동일 {res['determinism']['repeat_identical']} · 모듈 실행 순서 무관 {res['determinism']['module_order_independent']}")
    a(f"- 실데이터 가드: 02A 차단 시도 기록 {len(res['guards']['02A_blocked_attempts'])}건, 02B 가드 설치 {res['guards']['02B_installed']}")
    a("")
    a("## 1. M0~M3 비교표 (PE 표시 범주: REVIEW / HOLD / NOT_SHOWN / NOT_RUN)")
    a("")
    a("| 시나리오 | 설계(COPD/PE) | 모듈 상태 copd / pe | M0a | M0b | M0c | M1 | M2 | M3 | 기대 일치 |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for r in res["table"]:
        pc = r["pe_cat"]
        a(f"| {r['sid']} {r['title'][:28]} | {r['designed']['COPD']}/{r['designed']['PE']} | {r['status']['copd']} / {r['status']['pe']} | "
          f"{pc['M0a']}({r['m0']['M0a']}) | {pc['M0b']}({r['m0']['M0b']}) | {pc['M0c']}({r['m0']['M0c']}) | {pc['M1']} | {pc['M2']} | {pc['M3']} | "
          f"{r['expected_met']} |")
    a("")
    a("M2 와 M3 의 처분(RETAINED/HELD)은 정의상 같다(M3 는 처분을 바꾸지 않고 KG·근거 분류·경고 정책만 더한다).")
    a("")
    a("## 2. 지표 A 후보 유지")
    a("")
    a("| 방법 | A1 PE 검토 유지(CUE) | A2 PE 가시 유지(CUE+CONSIDER) | A3 M0a 가 놓친 후보 유지 | A4 동시 유지 | A5 PE 단서 없는데 검토 표시 | 미실행 |")
    a("|---|---|---|---|---|---|---|")
    for m, v in res["metrics"]["A"].items():
        a(f"| {m} | {_r(v['A1_pe_review_retention'])} | {_r(v['A2_pe_visible_retention'])} | {', '.join(v['A3_rescued_vs_M0a']) or '-'} | "
          f"{_r(v['A4_dual_retention'])} | {v['A5_false_review_on_PE_NONE']} | {', '.join(v['not_run']) or '-'} |")
    a("")
    a("## 3. 지표 B 경고 (12 시나리오 합계)")
    a("")
    a("| 방법/정책 | 전체 | INFORMATION | REVIEW | URGENT | DEFERRED | 중복 | 구별 정보 없는 경고 | 검토 가치 비율 |")
    a("|---|---|---|---|---|---|---|---|---|")
    B = res["metrics"]["B"]
    for k in ("M1", "M2", "M3_RAW", "M3_RULE", "M3"):
        v = B[k]
        bl = v["by_level"]
        a(f"| {k} | {v['total']} | {bl['INFORMATION']} | {bl['REVIEW_RECOMMENDED']} | {bl['URGENT_REVIEW']} | {bl['DEFERRED']} | {v['duplicate']} | "
          f"{v['nondiscriminating_info']} | {v['review_worthy_ratio']} |")
    a("")
    a(f"- B5 경고 감소율(A1 동일할 때만): M3 GROUPED vs RAW_PER_FIRING = {B['B5_reduction_M3_vs_M3_RAW']}, vs RAW_PER_RULE = {B['B5_reduction_M3_vs_M3_RULE']}")
    a("- URGENT_REVIEW 0 은 '긴급 아님'이 아니라 출처 있는 긴급도 기준이 지식에 없어 부여하지 않은 것이다.")
    a("- 의사가 판정한 '불필요 경고' 수: NOT_EVALUABLE(전문가 판정 없음). 중복·구별 정보 없는 경고는 대리 지표.")
    a("")
    a("### 시나리오별 경고 수 (M1 / M2 / M3_RULE / M3)")
    a("")
    a("| 시나리오 | M1 | M2 | M3_RULE | M3 GROUPED | M3 수준 |")
    a("|---|---|---|---|---|---|")
    for r in res["table"]:
        al = r["alerts"]
        lv = {k: n for k, n in al["M3"]["by_level"].items() if n}
        a(f"| {r['sid']} | {al['M1']['total']} | {al['M2']['total']} | {al['M3_RULE']['total']} | {al['M3']['total']} | {lv} |")
    a("")
    C, D = res["metrics"]["C"], res["metrics"]["D"]
    a("## 4. 지표 C 근거 통합 · D 환자 KG")
    a("")
    a(f"- C1 출처 보존(귀속 간선): {C['C1_provenance'][0]}/{C['C1_provenance'][1]}")
    a(f"- C2 설계 의존 묶음 탐지: {C['C2_dependency'][0]}/{C['C2_dependency'][1]} (소표본 — 비율 해석 금지)")
    a(f"- C3 시간 순서 보존·시점 이후 제외: {C['C3_timeline'][0]}/{C['C3_timeline'][1]} 사례")
    a(f"- C4 지지·반박 연결 정확도: NOT_EVALUABLE(독립 참조 없음). 대리 — 01B coexistence_audit 잔여 분류와 일치: "
      f"{C['C4_proxy_summary']['equal']}/{C['C4_proxy_summary']['pairs']} 범주쌍")
    a(f"- C5 설계 충돌 탐지: {C['C5_conflict'][0]}/{C['C5_conflict'][1]}")
    a(f"- D1 KG 생성 {D['D1_generated'][0]}/{D['D1_generated'][1]} · D2 02B 검증기 FORMAL_ERROR {D['D2_02B_validator_errors']} · "
      f"03A 판단층 문제 {D['D2_03A_problems']} · D3 환자 간 혼입 {D['D3_cross_patient_mixing']}")
    mism = {sid: [k for k, v in x.items() if not v["equal"]] for sid, x in C["C4_proxy_01B_agreement"].items()}
    mism = {k: v for k, v in mism.items() if v}
    a(f"- C4 대리 불일치 사례: {mism or '없음'}")
    a("")
    E = res["experiments"]
    a("## 5. 추가 실험")
    a("")
    a("### A 독립 실행만 vs 단순 합집합")
    a("")
    a("| 시나리오 | 독립 출력 | 합집합 항목 | 서로 다른 관측 | 여러 모듈에 중복된 관측 | 출처 보존 |")
    a("|---|---|---|---|---|---|")
    for x in E["A"]:
        a(f"| {x['sid']} | {x['independent_outputs']} | {x['union_entries']} | {x['distinct_obs']} | {x['obs_in_multiple_modules']} | {x['union_sources_preserved']} |")
    a("")
    a("### B 합집합(M1) vs 비배타 경로(M2) — PE 표시")
    a("")
    a("| 시나리오 | M1 | M2 | M2 미확인 경로 수(PE) |")
    a("|---|---|---|---|")
    for x in E["B"]:
        a(f"| {x['sid']} | {x['M1_pe']} | {x['M2_pe']} | {x['M2_pending_paths_pe']} |")
    a("")
    a("### C 비배타 경로(M2) vs + 환자 KG(M3, 같은 경고 정책 RAW)")
    a("")
    a("| 시나리오 | 처분 동일 | 경고 동일 | 공유 근거 노드 | 충돌 기록 | 비적용 규칙 기록 | 판단층 간선 |")
    a("|---|---|---|---|---|---|---|")
    for x in E["C"]:
        a(f"| {x['sid']} | {x['dispositions_equal']} | {x['alerts_equal_under_same_policy']} | {x['shared_evidence_nodes']} | {x['conflict_records'] or '-'} | "
          f"{x['rule_applicability_records']} | {x['kg_assessment_edges']} |")
    a("")
    a("### D 중복 제거·경고 그룹화 전후 (M3, 12 시나리오 합계)")
    a("")
    for k in ("M3_RAW", "M3_RULE", "M3"):
        v = E["D"][k]
        a(f"- {k}: 전체 {v['total']}, 중복 {v['duplicate']}, 구별 정보 없는 경고 {v['nondiscriminating_info']}, REVIEW {v['by_level']['REVIEW_RECOMMENDED']}, DEFERRED {v['by_level']['DEFERRED']}")
    a(f"- 정책 간 A1(PE 검토 유지) 동일: {E['D']['A1_identical_across_policies']}")
    a("")
    a("### E 새 질병 모듈 추가(데이터 파일만)")
    a("")
    EE = E["E"]
    a(f"- 엔진 코드 SHA 실행 전후 동일: {EE['engine_sha_unchanged_during_run']}")
    a(f"- COPD·PE 출력(정규 JSON) 추가 전후 동일: {sum(EE['copd_pe_output_identical'].values())}/{len(EE['copd_pe_output_identical'])} 사례")
    a(f"- COPD·PE 모듈 지식 해시(핵심 저장소 vs 확장 저장소) 동일: {EE['copd_pe_knowledge_hash_same_core_vs_full']}")
    a("")
    a("| 시나리오 | 추가 모듈 상태 (status, executable, 사유) |")
    a("|---|---|")
    for sid, v in EE["extra_status"].items():
        a(f"| {sid} | {v} |")
    a("")
    a("| 모듈 | 버전 | 파일 SHA | 지식 해시 | 단언 수 |")
    a("|---|---|---|---|---|")
    for m, v in EE["module_versions"].items():
        a(f"| {m} | {v['version']} | {v['file_sha256']} | {v['knowledge_hash']} | {v['n_assertions']} |")
    a("")
    a("E3 PE 모듈에서 R035(객혈) 제거 → COPD 출력 불변 여부와 PE 상태 변화")
    a("")
    a("| 시나리오 | COPD 동일 | PE 전 | PE 후 |")
    a("|---|---|---|---|")
    for sid, v in EE["E3_pe_minus_R035"].items():
        a(f"| {sid} | {v['copd_identical']} | {v['pe_status_before']} | {v['pe_status_after']} |")
    a("")
    a("### F 비적용 규칙 제외 시 후보 삭제 여부 (+ 조건 무시 비교 — 정답 아님)")
    a("")
    a("| 사례 | PE 상태 | 처분 | 적용 조건 미충족 관계 | 조건 무시 시 PE 상태 |")
    a("|---|---|---|---|---|")
    for sid, v in E["F"].items():
        a(f"| {sid} | {v['pe_status']} | {v['pe_disposition']} | {', '.join(v['inactive_applicability']) or '-'} | {v['ablation_ignore_conditions_status']} |")
    a("")
    P = res["perf"]
    a("## 6. 성능 (CPU, 합성 입력, 반복 5회 중앙값)")
    a("")
    a("| 시나리오 | KG 생성 ms | 모듈 실행 ms | M3 통합 ms | 최대 메모리 KiB |")
    a("|---|---|---|---|---|")
    for sid, v in P["per_scenario"].items():
        a(f"| {sid} | {v['kg_ms']} | {v['modules_ms']} | {v['m3_integration_ms']} | {v['peak_kib']} |")
    a("")
    a("모듈 수 증가(S03, PE 모듈 데이터 복제 = 합성 부하): " + ", ".join(f"k={k}: {v} ms" for k, v in P["module_scaling"].items()))
    a("")
    a("근거 수 증가(합성 중복 근거): " + ", ".join(f"n={k}: KG {v['kg_ms']} ms / 모듈 {v['modules_ms']} ms" for k, v in P["kg_scaling"].items()))
    a("")
    a("## 7. M0 코드 SHA")
    a("")
    for k, v in res["code_shas_m0"].items():
        a(f"- {k}: `{v[:16]}`")
    a("")
    a("제품 DiagnosisEngine 판정: " + res["product_check"]["decision"])
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
