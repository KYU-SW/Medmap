"""BASE-04 문서 생성(숫자·표는 카탈로그·결과 파일에서): docs/LAB_EVIDENCE_TABLE.md, docs/REPRO_FIX_B04.md, REPORT_BASE04.md."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
O = HERE / "outputs"
D = HERE / "docs"


def j(p):
    return json.loads((O / p).read_text(encoding="utf-8"))


def tests(p):
    t = (O / p).read_text(encoding="utf-8")
    m = re.search(r"Ran (\d+) tests", t)
    return (int(m.group(1)) if m else None), bool(re.search(r"^OK", t, re.M)) and not re.search(r"^FAILED", t, re.M)


def evidence_table():
    c = yaml.safe_load((HERE / "knowledge" / "lab_catalog_b04.yaml").read_text(encoding="utf-8"))
    L = ["# 검사별 의료 근거·출처표(BASE-04, 카탈로그에서 자동 생성)", "", "출처 id: sources_b04.yaml·BASE-03 sources_b03.yaml. B04-OPDEF = 표시·보류 경계(판정 근거 아님). 참고범위는 검사실 보고값만(LAB_ONLY).", "",
         "| 검사 | LOINC(로컬 UMLS 확인) | 검체 | 종류 | 표준 단위 | 허용 단위 → 변환(근거) | 잘못된 값 | 극단값 표시(OPDEF) | 방법 필수 | 임상 기준(출처) | 목적 | 제한 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in c["concepts"].items():
        units = []
        for u, s in (v.get("units") or {}).items():
            if not isinstance(s, dict):
                continue
            if s.get("convertible") is False:
                units.append(f"{u}: 변환 안 함({s.get('reason')})")
            elif s.get("basis_required"):
                units.append(f"{u}: 기준 체계 필요")
            else:
                units.append(f"{u}×{s.get('factor')}({s.get('source')}{' '+s['location'] if s.get('location') else ''})")
        vr = v.get("value_rules") or {}
        crit = "; ".join(f"{n} {x['op']}{x['value']} {x['unit']}({x['source']} {x['location']}, {x.get('population','')})" for n, x in (v.get("criteria") or {}).items())
        L.append(f"| {k} | {', '.join((v.get('loinc') or {}).keys()) or '-'} | {'/'.join(v.get('specimen') or []) or '-'} | {v.get('kind')} | {v.get('canonical_unit')} | {'; '.join(units) or '-'} | "
                 f"{vr.get('invalid', '-')} | {vr.get('review', '-') if isinstance(vr.get('review'), dict) else '-'} | {'예' if v.get('method_required') else '아니오'} | {crit or '-'} | "
                 f"{'; '.join(v.get('purpose', [])) or '-'} | {'; '.join(v.get('limits', [])) or (v.get('interpretation') or '-')} |")
    L += ["", "## MIMIC-IV 3.1 itemid 대응(d_labitems 사전)", "", "| itemid | 개념 | 검체(fluid) | 방법(라벨) |", "|---|---|---|---|"]
    for i, m in c["mimic_itemids"].items():
        L.append(f"| {i} | {m['concept']} | {m.get('fluid')} | {m.get('method', '-')} |")
    (D / "LAB_EVIDENCE_TABLE.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def repro_table():
    b, a = j("repro_before_fix.json"), j("repro_after_fix.json")
    where = {"G1_old_calculated_over_latest_lab_egfr": "renal_interp.select_egfr(관측 시각 기준, 계산값 자동 우선 제거, 같은 시각 범주 충돌 = UNCERTAIN)",
             "G2_uacr_units_same_threshold": "renal_interp._persist·_acr_abnormal(각 값 자기 단위 기준 30 mg/g·3 mg/mmol)",
             "G3_scr_zero_division": "renal_interp._scr_points(0·음수·NaN·무한대 제외) + 계약 INVALID_INPUT",
             "G4_hypothesis_unknown_in_engine": "bridge: 의사 가설 사건에 입력 시각(asserted_at) = 관측·가용 시각",
             "G5_cause_tests_fire_without_clue": "renal_modules_v2 A21–A23 적용 조건 cause_suspected_* (원인 의심 기록 시에만)",
             "G6_egfr_calc_mgdl_only": "egfr_b04.egfr_events(계약 정규화 후 lib_07) + bridge egfr_fn·pre_normalize 연결점"}
    L = ["# BASE-03 결함 재현·수정(BASE-04 §1, 자동 생성)", "", "수정 전 = `outputs/base03_before_fix/` 사본으로 실행(`repro/repro_base03_defects.py before`), 수정 후 = 현재 코드(`after`). 합성 입력만.", "",
         "| 결함 | 수정 전 | 수정 후 | 수정 위치 |", "|---|---|---|---|"]
    for k, w in where.items():
        L.append(f"| {k} | {b[k].get('status')} | {a[k].get('status')} | {w} |")
    L += ["", "| 가용성 집계 결함(GPT 재현 5건 + 로더) | 수정 전(v1 avail_core) | 수정 후(v2 avail_core_b04) |", "|---|---|---|"]
    for k in b["AVAIL"]:
        L.append(f"| {k} | {b['AVAIL'][k]['status']} | {a['AVAIL'][k]['status']} |")
    L += ["", "G7(가용성 집계가 미래·빈 값·단위 불명을 포함)은 위 A1~A6 과 같은 결함 — v2 단계 A~H 로 분리 집계."]
    (D / "REPRO_FIX_B04.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def report():
    b, a = j("repro_before_fix.json"), j("repro_after_fix.json")
    reg, mut, q = j("regression_b04.json"), j("mutation_b04.json"), j("quote_verification_b04.json")
    n4, ok4 = tests("test_results_base04.txt")
    n3, ok3 = tests("test_results_base03.txt")
    n2, ok2 = tests("test_results_base02.txt")
    na, oka = tests("test_results_avail_b04.txt")
    suites = (O / "existing_suites.txt").read_text(encoding="utf-8")
    srows = re.findall(r"=== (\S+) (\S+)\n-+\nRan (\d+) tests.*?\n\n(OK|FAILED[^\n]*)", suites, re.S)
    mk = [k for k in mut if k.startswith("M")]
    cat = yaml.safe_load((HERE / "knowledge" / "lab_catalog_b04.yaml").read_text(encoding="utf-8"))
    gfix = sum(a[k].get("status", "").startswith("NOT_OBSERVED") for k in a if k.startswith("G"))
    afix = sum(v["status"] == "FIXED" for v in a["AVAIL"].values())
    gobs = sum(b[k].get("status", "").startswith("OBSERVED") for k in b if k.startswith("G"))
    aobs = sum(v["status"] == "OBSERVED" for v in b["AVAIL"].values())
    r1, r2, r3 = reg["R1_existing_modules_04A_cases"], reg["R2_hypothesis_timing_effect_on_copd_pe"], reg["R3_base03_cases_b03_vs_b04"]
    flow = j("flow_case_b04.json")
    avail_state = (O / "avail_b04_gate.txt").read_text(encoding="utf-8").strip() if (O / "avail_b04_gate.txt").exists() else "확인 필요"
    L = ["# MedMap BASE-04 — 범용 검사 결과 해석 + 실제 데이터 적용 기반 최종 보고서", "",
         "작성 2026-11-29. 단일 에이전트. TRACK A(`exp/base04_lab_interp/`, 결함 수정: `exp/base03_renal_knowledge/`·`exp/base02_integration/bridge.py`). **자체 검증(독립 검증 아님).** 합성 입력만 엔진에 넣음. 커밋 없음. 제품·팀 앱·TRACK B·C 수정 없음. 새 엔진·환자 그래프 없음.", "",
         "## 0. 상태 분리", "", "| 단계 | 판정 | 근거 |", "|---|---|---|",
         f"| 합성 구현 | **완료** | BASE-04 시험 {n4}개 {'통과' if ok4 else '실패'}, 가용성 v2 시험 {na}개 {'통과' if oka else '실패'}, 변이 {sum(mut[k]['detected'] for k in mk)}/{len(mk)} 검출 |",
         f"| 실제 환자 적용 | **가용성 확인까지(진단 적용·성능 아님)** | 사용자 승인(프로젝트 기록 경로) 후 RUN_B04AVAIL_02 실행·공개 가림·역산 점검 — docs/AVAIL_RESULT_B04.md. 실환자에 진단 규칙을 적용한 결과는 없음 |",
         "| 전문가 검증 | **없음** | 임상 검수 전 |", "",
         "## 1. BASE-03 결함 재현·수정", "", f"`docs/REPRO_FIX_B04.md`: GPT 지적 6건(G1~G6) 수정 전 재현 {gobs}/6 → 수정 후 해소 {gfix}/6, 가용성 집계 6건(GPT 5 + 로더) 재현 {aobs}/6 → v2 해소 {afix}/6. G7 은 가용성 항목과 같은 결함.",
         f"BASE-03 시험 {n3}개·BASE-02 시험 {n2}개 수정 후 {'통과' if ok3 and ok2 else '실패'}(기존 시험 유지).", "",
         "## 2. 공통 검사 결과 계약", "", "`labresult_b04.py` — 기존 R1EvidenceV2·md04 Event 형식은 그대로 두고 부족한 필드(표준명·표준 단위·표준 값·검체·정성 범주·검출 한계·파생 근거·적용 제한·세부 상태)를 LabResult 로 표현, 엔진 사건 provenance 로 전달. "
         "결과 상태 12종(RESULTED·QUALITATIVE·BELOW/ABOVE_DETECTION·PENDING·NO_VALUE·UNIT_UNKNOWN·UNIT_INCOMPATIBLE·METHOD_UNKNOWN·INVALID_INPUT·CORRECTED·UNINTERPRETABLE) + 표시(REFERENCE_UNKNOWN·REFERENCE_INVALID·EXTREME_VALUE_REVIEW·CODE_NAME_MISMATCH·SPECIMEN_MISMATCH·DERIVED). "
         "검사값 없음·대기·해석 불가 → 엔진 사건 PRESENT 아님(음성·정상 아님). 검사실 참고범위(LAB_ONLY)·질병 기준(criteria, 출처)·표시 경계(OPDEF) 분리.", "",
         "## 3. 단위·값 검증", "", f"`knowledge/lab_catalog_b04.yaml`(검사 {len(cat['concepts'])}개) + `docs/LAB_EVIDENCE_TABLE.md`. 변환은 UCUM 2.2(접두어·L·eq·[lb_av]) 또는 KDIGO 수치쌍(크레아티닌 88.4)만. "
         "UACR mg/g↔mg/mmol·BUN↔요소·포도당·HbA1c·Hb 몰 단위는 변환하지 않음(근거 없음). 0·음수·NaN·무한대·숫자 아님 = INVALID_INPUT, 극단값은 표시만(삭제 안 함).", "",
         "## 4. eGFR 계산·선택", "", "`egfr_b04.py`(정규화 후 lib_07 — μmol/L 지원) + `renal_interp.select_egfr`(해석 가능 후보 중 관측 시각 최신, 계산값 자동 우선 없음, 같은 시각 범주 충돌 = UNCERTAIN, 선택 이유·후보 출력). "
         "식 우선순위(MDRD 대 CKD-EPI 2021)는 원문 근거를 못 찾아 두지 않음(KDIGO 2024 pdf 29 의 2021 식 언급은 예후 분석 설명). 18세 미만·비식별 ≥91·성별 없음 계산 안 함. eGFR ≠ CrCl.", "",
         "## 5. 반복·시간 변화(공통)", "", "`lab_trend_b04.py` — 중복(같은 원본) 병합, 같은 시각 충돌 구간, 방법 다르면 NOT_COMPARABLE, 변화량·비율·간격·방향, 지속(사이 정상이면 끊김, 중간 측정 없음 표시), 일시·반복 이상. "
         "AKI 소급 기저치(KDIGO Case F) = 지표 이후 7일 안 회복값, 판단 시점에 가용해진 뒤에만(시험 test_retrospective_baseline_only_after_available).", "",
         "## 6. 정성 요검사", "", "카탈로그 척도(요 단백·요 혈액 딥스틱, 요 RBC·WBC 구간 보존, 비중, 침사 원문 보존). 1+ 이상 양성·Trace UNCERTAIN(B04-OPDEF), 연속 수치 변환 금지, 딥스틱 ≠ UACR. "
         "규칙: 딥스틱 양성 → 정량 확인(PP 1.3.1.2, L01), 같은 날 혈뇨 → ACR 해석 제한(Table 16, L02).", "",
         "## 7. 신기능 관련 검사·확장성", "", "전해질·BUN·혈액가스 = 검사실 참고범위 해석만, 중탄산 <18 mmol/l(CKD 성인, 화학 검사만) → 산증 치료 '고려'(PP 3.10.1, L03), 칼륨 = 검체 보존(PP 3.11.1.1), 혈액가스 판정 NOT_EXECUTABLE. "
         "확장: 포도당·HbA1c·Hb·ALT·AST·트로포닌·D-dimer 는 카탈로그만으로 처리(질병 규칙 없음, 트로포닌·D-dimer 는 방법·기준 체계 없으면 METHOD_UNKNOWN·UNIT_INCOMPATIBLE). "
         "새 검사 추가 = 카탈로그 한 항목, 핵심 코드 수정 0줄(시험 test_new_concept_by_catalog_only — LACTATE). 검사별 기능(딥스틱 양성 경계·중탄산 방법·AKI 소급)은 lab_interp_b04 에 분리.", "",
         "## 8. 의사 가설 처리·MIG-R010 검토", "", "의사 가설 사건 = 입력 시각에 가용(G4), 철회·수정은 입력 시각 이후만, 미래 입력 제외. 가설 TRUE 여도 지지 결론 없음(시험). "
         f"PE 회귀: 가설 시각 처리 전후 PE 판단 변화 {sum(v['decision_changed'] for k, v in r2.items() if 'PE' in k and 'COPD' not in k)}건(사례 {sum(1 for k in r2 if 'PE' in k and 'COPD' not in k)}개). "
         "MIG-R010 검토: `state:MM:COPD_EXACERBATION` 은 가설 규칙 하나로만 만들어지는데, 소견 원인 설명 규칙 MIG-R010~R014(호흡곤란·호흡수·심박·SpO₂·흉통 → COPD 악화로 설명, expl)가 이 상태를 조건으로 씀 = 가설이 소견 원인을 확정. "
         "최소 수정(engine_b04.separate_hypothesis_states): 가설로만 생기는 상태를 진단 지지·원인 설명 규칙(expl·sup·cue·rec·weak)의 조건에서 '근거 기반 상태'로 분리 — 감별 검사 권고(CX01–05)·중증도(CX06)·위험 맥락(CX08)은 유지(검토 대상 선택). "
         f"수정 후 COPD 악화 가설 사례 새 발화 = {', '.join(r2['COPD_EXAC_WD_with_fixture']['fired_added'])}(MIG 없음), COPD 판단 변화 {r2['COPD_EXAC_WD_with_fixture']['decision_changed']}. 04A 실험 가설 사례 2개(CP02·CP04)에서 같은 설명 규칙이 빠짐(의도된 변화 — R1 차이). CX06(가설 조건부 중증도)·CX08(가설 조건부 PE 위험 맥락)은 지지 결론은 아니나 검토 필요 항목으로 남김.", "",
         "## 9. 실제 데이터 가용성·승인 체계", "", "승인 체계 정정(공식 규정 원문·과도 조건·수정·유지 조건·확인/미확인): `docs/GOVERNANCE_CORRECTION_B04.md`, 이력 `exp/project_governance/CHANGE_LOG.md`. "
         "가용성 결과(단계 A~H·ED24 대 RETRO·AKI·CKD 세부·v1 대 v2): `docs/AVAIL_RESULT_B04.md`. BASE-03-AVAIL 공개 결과는 v1 결함 포함 — 진단 가능률로 해석 금지. 추가 자료: `docs/ADDITIONAL_DATA_B04.md`.", "",
         "## 10. 전체 흐름(요구 §14)", "", f"사례(합성, `outputs/flow_case_b04.json`): 원본 검사 사건 {flow['summary'].get('n_raw_lab_events')} — 원본 보존 {flow['summary'].get('preserved')} · 표준 연결 {flow['summary'].get('standard_linked')} · 해석 가능 {flow['summary'].get('interpretable')} · "
         f"규칙 소비 {flow['summary'].get('consumed_by_rule')} · 판단 기여 {flow['summary'].get('contributed_to_decision')} · 안전성 기여 {flow['summary'].get('contributed_to_safety')}. 사건별 해석 literal·소비 규칙·기여 구분 출력.", "",
         "## 11. 회귀·변이", "", f"R1 04A 합성 {r1['n']}사례 기존 모듈 판단·발화·행동 K_B03 대 K_B04 동일 {r1['same_with_interp']}/{r1['n']}. R3 BASE-03 사례 {len(r3)}개 시점 중 판정 동일 {sum(v['same'] for v in r3.values())}, 차이 "
         f"{[k for k, v in r3.items() if not v['same']]} (μmol/L 크레아티닌 eGFR 계산 가능해짐 — G6 의도된 변화).", "", "| 폴더 | 시험 | 개수 | 결과 |", "|---|---|---|---|"]
    for d_, p_, n_, res in srows:
        L.append(f"| {d_} | {p_} | {n_} | {res} |")
    L += ["", "| 변이 | 검출 | 실패한 시험(일부) |", "|---|---|---|"]
    for k in mk:
        v = mut[k]
        L.append(f"| {k} | {'예' if v['detected'] else '**아니오**'} | {', '.join((v.get('failing_tests') or [])[:3]) or v.get('how', '')} |")
    L += ["", f"원문 인용 대조(lab_rules_b04): {q['n_quotes']}건 {q['status']}.", "", "## 12. 구현하지 않은 기능·제한", "", "`docs/LIMITS_B04.md`.", "", "## 13. BASE-05 계획", "", "`docs/BASE05_PLAN.md`."]
    (HERE / "REPORT_BASE04.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    evidence_table()
    repro_table()
    report()
    print("DOCS_WRITTEN")
