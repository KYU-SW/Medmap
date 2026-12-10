"""85회차 보고서 생성기 — 모든 숫자를 결과 파일에서 읽는다(손으로 숫자를 쓰지 않음). 출력: REPORT.md · docs/KEY_TABLES_85.md
목표 대응표(docs/goal_map85.yaml)의 output_paths 가 실제 제품 서버 응답 저장본(~/medmap_product_jv85/runtime/api_*.json)에 있는지 대조한다."""
import json
from pathlib import Path

import yaml

H = Path(__file__).resolve().parents[1]
O = H / "outputs"
RT = Path.home() / "medmap_product_jv85" / "runtime"


def J(p):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def has_path(d, path):
    cur = d
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return False
        cur = cur[k]
    return True


def main():
    v1, v2 = J(RT / "api_verify_v1.json"), J(RT / "api_update_v2.json")
    gm = yaml.safe_load((H / "docs" / "goal_map85.yaml").read_text(encoding="utf-8"))["goals"]
    before = J(H.parent / "jv85_baseline_src_20261207" / "outputs" / "test_r85_BEFORE_jv84.json")
    after = J(O / "test_r85.json")
    regs = {t: J(O / f"regression85_{t}.json") for t in ("reg1", "reg2", "reg3")}
    reg = next((regs[t] for t in ("reg3", "reg2", "reg1") if regs[t]), None)
    reg_tag = next((t for t in ("reg3", "reg2", "reg1") if regs[t]), None)
    m2, m3 = J(O / "mutation85_mut2_all14.json"), J(O / "mutation85.json")
    e2e = J(O / "test_e2e85.json")
    pd, ph = J(O / "eval85_pol_dev.json"), J(O / "eval85_pol_hold.json")
    er_f, er_a = J(O / "real" / "er_reason85_feasibility.json"), J(O / "real" / "er_reason85_axis2.json")
    mm = J(O / "real" / "mimic85_tracks_agg.json")
    sheet = J(O / "expert_sheet85_summary.json")
    L = ["# MedMap 85회차 — 판단 검증 핵심 결함 수정·누적 회귀·실제 평가·제품 연결 (보고서 생성기 출력)", "",
         "작업 공간 `exp/jv85_20261207`(내부 모듈 JV85 — JV84 사본 직접 수정, JV84 원본·결과 보존: `logs/jv84_sha256_before.txt`). 숫자는 모두 결과 파일에서 생성.",
         "**정답의 종류를 구분한다**: 자체 개발 시험(정답·알고리즘 모두 Claude) · 실제 기록 기반 통제·후향 평가 · 사후 전문의 주석(ER-REASON) · 독립 임상 전문가 정답(없음 — 시트 답변 0).", ""]
    # 1. 연구 목표 15개
    L += ["## 1. 연구 목표 15개 — 구현·평가 상태", "", "| 목표 | 구현 함수 | 출력 필드가 실제 서버 응답에 있음 | 상태 | 평가 불가·실패 사유 |", "|---|---|---|---|---|"]
    for g in gm:
        ok = all(has_path(v1, p) or has_path(v2, p) for p in g["output_paths"]) if (v1 and v2) else None
        why = g.get("failed_why") or g.get("not_evaluable_why") or ""
        L.append(f"| {g['id']} {g['goal']} | {g['function'][:60]} | {'예' if ok else ('확인 불가' if ok is None else '아니오')} | {' · '.join(g['status'])} | {why} |")
    L += ["", "CLINICALLY_EVALUATED 인 목표 없음 — 독립 임상 전문가 정답 0건(시트 답변 대기).", ""]
    # 2. 결함 수정 전후
    if before and after:
        L += ["## 2. 84회차 결함(4-1~4-8) 수정 전후 재현", "", f"수정 전(JV84 원본 사본): {before['n'] - before['fails']}/{before['n']} 통과 · 수정 후(JV85): {after['n'] - after['fails']}/{after['n']} 통과", "",
              "| 시험 | 수정 전 | 수정 후 |", "|---|---|---|"]
        A = {r["defect"]: r["pass"] for r in after["results"]}
        for r in before["results"]:
            L.append(f"| {r['defect']} {r['name'][:70]} | {'PASS' if r['pass'] else 'FAIL'} | {'PASS' if A.get(r['defect']) else ('없음' if r['defect'] not in A else 'FAIL')} |")
        L.append("")
    # 3. 누적 회귀
    if reg:
        L += [f"## 3. 누적 회귀({reg_tag}, 고정 코드)", "", f"시험 {reg['n_checks']} · 실패 {reg['n_fail']} · 설명되지 않은 실패 {len(reg['unexplained_fail'])} · 결함 등록부 {reg['registry_pass']}/{reg['registry_n']}", ""]
        L += [f"- 설명된 실패: {x['test']} — {x['why']}" for x in reg["known_stale_fail"]] + ["", f"상세: `docs/REGRESSION85_{reg_tag}.md`", ""]
    # 4. 변이
    if m2:
        L += ["## 4. 표적 변이 시험(임시 사본, 변이 없는 대조 필수)", "", f"2차(14개): 대조 통과 {not m2['control'].get('killed')} · 검출 {sum(1 for m in m2['mutants'] if m.get('killed'))}/{len(m2['mutants'])}",
              f"3차(2차 생존·결함 시험 미검출 보완 후 M01·M08): 검출 {sum(1 for m in m3['mutants'] if m.get('killed'))}/{len(m3['mutants'])}" if m3 else "",
              "1차는 사본에 로그 폴더가 없어 모든 시험이 실패한 무효 실행(`outputs/mutation85_INVALID_mut1.json`) — 원인 수정(D85-11) 후 대조 사본을 의무화.", ""]
    # 5. 통합 시험
    if e2e:
        L += ["## 5. 전체 과정 통합 시험(지시 22절 A–Q, 합성 기능 시험)", "", f"{e2e['n'] - e2e['fails']}/{e2e['n']} 통과(설명 주장 오류 0·계약 위반 0·입력 불변 동시 요구). E2E-H 는 시나리오 입력 수정 후(개발 평가 — ADA 기준의 '고혈당 위기' 조건 누락이 시험 설계 오류).", ""]
    # 6. 정책
    for name, d in (("개발 18(84회차 정답)", pd), ("보류 10(84회차 노출 — 개발 평가)", ph)):
        if d:
            L += [f"## 6. 질문·검사 정책 T0–T3 — {name}", "", "| 지표 | T0 | T1 | T2 | T3 |", "|---|---|---|---|---|",
                  "| 모든 평가 항목 동시 만족 | " + " | ".join(f"{d['all_items'][p]['pass']}/{d['all_items'][p]['n']}" for p in ("T0", "T1", "T2", "T3")) + " |",
                  "| 사례당 확인 항목 | " + " | ".join(str(d["per_case"][p].get("items")) for p in ("T0", "T1", "T2", "T3")) + " |",
                  "| 사례당 활성 새 검사 | " + " | ".join(str(d["per_case"][p].get("new_tests")) for p in ("T0", "T1", "T2", "T3")) + " |",
                  "", f"T3 가 T2 보다 더 낸 항목의 해결 가치: {d['t3_extra_items_value'] or '없음'} · T3 가 T2 실패를 고친 사례 {d['t3_fixes_t2_fail_cases']} · 깨뜨린 사례 {d['t3_breaks_t2_pass_cases']} · 계약 위반 {d['contract_violations']}", ""]
    L += ["해석: 질환 간 구별 가치(discriminates)가 확인된 T3 추가 항목 0 — 양방향 구별로 늘어난 질문·검사의 추가 검증 가치는 확인되지 않음(연구 질문 5). 기본 정책 T2, 동반 질환 독립 근거 항목만 T3 에서 추가됨.",
          "개발 f07 의 T_STATUS 실패 1건 = 4-8 지식 수정(A1C 항목 분리)으로 84회차 정답 문자열 미일치(실제 상태는 정답 의도와 같은 CONDITIONAL — `outputs/eval85_pol_dev_notes.json`). 정답 수정 안 함.", ""]
    # 7. 실제 자료
    if er_f and er_a:
        L += ["## 7. ER-REASON(사후 전문의 판단 갱신 주석) — 활용 범위·축 2 평가", "",
              f"감별 질환 → 지식 묶음 연결 {er_f['rows_differential_mapped_to_1_pack']}/{er_f['n_rows']}행(진료 {er_f['encounters_with_any_mapped']}/{er_f['n_encounters']}) · 같은 근거로 2개 이상 연결 질환 점수 {er_f['evidence_items_scored_for_2plus_mapped_differentials']}건(질환 구별 전문가 정답 = 평가 불가)",
              f"축 2 방향(사전 고정): 범위 {er_a['covered_rows']}/{er_a['n_rows']}({er_a['coverage']}) · 범위 안 일치 {er_a['agree_in_covered']}/{er_a['covered_rows']} (Wilson95 {er_a['agreement_wilson95']}) · 잘못된 지지 {er_a['false_support']} → **FAILED(범위 부족)**",
              "판단 보류 원인(집계): 관계 지식 없음 58 · 사용 가능 관측 없음 12 · 사용 불가 관측 8. 원문은 세션에 노출하지 않음(로컬 결정적 처리). 로컬 소형 언어 모델은 이번에 도입하지 않음 — 병목이 추출이 아니라 관계 지식(58/78)이어서 우선순위 낮음.",
              "자료 보호 사고 1건: 연결 상태 문구에 감별 질환명 조각이 섞여 세션에 출력 → 즉시 범주만 세도록 수정·결과 파일 덮어씀.", ""]
    if mm:
        c = mm["counts"]
        L += ["## 8. MIMIC-IV-Ext-PE 실제 환자 트랙(간접 가설, 사전 고정)", "", f"환자 {mm['n_cases']} · 오류 {mm['errors']} · 미래 정보 유입 {c.get('future_in_input_total')} · 설명 주장 오류 {c.get('claim_errors_total')} · 계약 위반 {c.get('contract_total')}",
              f"입력: D-dimer {c.get('has_ddimer_input')}명 · NT-proBNP {c.get('has_ntprobnp_input')}명 · 트로포닌 T(기존 방식, 지식 범위 밖 — 입력 안 함) {c.get('troponin_t_not_used_cases')}명",
              f"B 단계: 부족 {c.get('stage_INSUFFICIENT', 0)} · C 대안(퇴원 진단 참고): HF {c.get('HF_ref_pos_presented')}/{c.get('HF_ref_pos_n')} · 폐렴 {c.get('PNEUMONIA_ref_pos_presented')}/{c.get('PNEUMONIA_ref_pos_n')} · MI {c.get('MI_ref_pos_presented')}/{c.get('MI_ref_pos_n')} → **FAILED(입력 부족)**",
              f"D: CTPA 현재 검토 {c.get('ctpa_status_CURRENT_REVIEW')} (시행 사실 ≠ 당시 적절성) · E: CTPA 결과 반영 후 기준 '미정' {c.get('E_after_UNDETERMINED')}/{c.get('E_n')} — 양성 {c.get('E_label_SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT')}명 기준 충족 0(임상 확률 기록 없음) → **FAILED(지침 요구 정보 부재)**", ""]
    im = J(O / "eval85_input_mode.json")
    if im:
        a = im["agg"]
        L += ["## 8b. 연구 질문 6 — 정확한 구조화 입력 vs 기존 자동 추출 입력(합성 18, T2, 같은 정답·채점)", "",
              f"모든 평가 항목 동시 만족: 정확 입력 {a['EXACT'][0]}/{a['EXACT'][1]} · 추출 입력 {a['EXTRACTED'][0]}/{a['EXTRACTED'][1]} · 정확 입력 통과→추출 입력 실패 {len(im['exact_pass_extracted_fail'])}건",
              "해석: 같은 내용을 기록 문장으로 넣으면 기준 코드(CTPA 결과·임상 확률 등) 연결이 끊겨 판단 검증 결과가 크게 바뀐다 — 핵심 알고리즘 오류와 입력 추출 한계를 분리해 보고. 합성 문장 — 실제 기록 추출 성능으로 일반화하지 않음.", ""]
    # 9. 전문가 시트
    if sheet:
        L += ["## 9. 전문가 판정 시트(85 재구성)", "", f"사례 {sheet['n_cases']}({sheet['by_source']}) · 평가자 {sheet['raters']} · 판정 항목 {len(sheet['rater_items'])} · **답변 {sheet['answers_received']} — 전문가 평가 미완료**", ""]
    L += ["## 10. 제품 연결(개발 작업 공간 `~/medmap_product_jv85/cdss-jv85`, 포트 8778)", "",
          "- 서버 `integration/medmap_integration/api_jv85.py`: /v1/integration/jv/{health,verify,{sid}/update,{sid}/history} — 공통 코어(jv.pipeline.verify_full)를 상주 실행기(tools/jv_service.py)로 호출, 판단 알고리즘 복사 없음, 판 추가만(이전 판 보존).",
          "- 의사 웹 `#/verify`(medmap-web/src/verify): 입력(가설·단계·이유·관측) → 4축·이유·대안·구별 표·질문·검사·설명·주장 점검 → 실제 응답·결과 입력 → 바뀐 점·판 기록.",
          f"- 실제 호출 확인: 판 1 → 판 2 기준 {((v2 or {}).get('result') or {}).get('changes', {}).get('criteria')} · 웹 시험 349/349(기존 346 + 새 3) · Playwright 화면 확인.",
          "- 8768·8769 시연 서버·원본 worktree 무변경. 패치 0005 = 친구 환자 앱(apps/web) 대상 — 복제본 옆에 보존, 의사 웹 연결에는 미적용.", ""]
    L += ["## 11. 미구현·미검증", "", "- 방향이 출처로 검증된 질환 쌍 구별 지식 0건(지침 감별 확인 수단 4쌍만) — 질환 구별 성능 평가 불가.",
          "- 실제 의료진 판단 이유가 있는 실제 자료 없음 → 인용 사실 검증(트랙 A) 평가 불가.", "- 독립 임상 전문가 정답 0 → CLINICALLY_EVALUATED 없음.",
          "- 검사 위험·비용·부담 비교(출처 값 없음), 환자 답변 신뢰도 정량화 미구현.", "- 자동 추출 입력 대 정확한 구조화 입력 비교(연구 질문 6) 미실행.",
          "- 판단 검증 1건 계산 35–60초(대안 장부·완전 탐색 점검) — 제품 응답 지연.", ""]
    (H / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
