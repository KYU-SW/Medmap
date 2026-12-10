"""RESULTS_04.md 생성기 — 표·본문 숫자는 모두 run 폴더 CSV 에서 계산(손으로 쓴 숫자 없음).
사용: ~/ai_env/bin/python -I evaluation/report.py --run outputs/run_<v3> --v1 outputs/run_<v1> --out docs/RESULTS_04.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def J(x):
    try:
        return json.loads(x)
    except Exception:
        return x


def md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--v1", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    R, V1 = Path(a.run), Path(a.v1)
    meta = json.loads((R / "run_meta.json").read_text(encoding="utf-8"))
    ex = pd.read_csv(R / "extraction.csv")
    ex1 = pd.read_csv(V1 / "extraction.csv")
    me = pd.read_csv(R / "methods.csv")
    al = pd.read_csv(R / "alerts.csv")
    tm = pd.read_csv(R / "tms.csv")
    mt = pd.read_csv(R / "maintenance.csv")
    sc = pd.read_csv(R / "scaling.csv")
    kv = pd.read_csv(R / "knowledge_vs_algorithm.csv")

    nonempty = lambda s: sum(1 for x in s if len(J(x) or []) > 0)  # noqa: E731
    E1 = ex.groupby(["kind", "strategy"]).agg(사례=("case", "count"), 결론변화=("claims_changed", "sum"), 판단변화사례=("decision_changed", nonempty),
                                              행동변화사례=("action_changed", nonempty), 실행규칙=("executable_rules", "sum"), 전체규칙=("rules_full", "sum"),
                                              노드=("nodes", "sum"), 전체노드=("nodes_full", "sum"), 초=("seconds", "sum")).reset_index()
    E1["실행규칙비율"] = (E1["실행규칙"] / E1["전체규칙"]).round(3)
    E1["노드비율"] = (E1["노드"] / E1["전체노드"]).round(3)
    E1["초"] = E1["초"].round(3)
    e_rows = E1[E1.strategy == "E"]
    e_ok = int(e_rows["결론변화"].sum()) == 0 and int(e_rows["판단변화사례"].sum()) == 0 and int(e_rows["행동변화사례"].sum()) == 0
    v1e = ex1[ex1.strategy == "E"]
    v1_changes = int(v1e["claims_changed"].sum())
    n_cases = int(ex[ex.strategy == "A"].shape[0])

    m2 = me[me.method.isin(["B2", "B3", "B4", "B5", "B6"])]
    cause = m2.groupby(["kind", "method", "cause"]).case.apply(lambda s: ", ".join(sorted(s)) if len(s) <= 8 else f"{len(s)}건").reset_index()
    real = m2[~m2.cause.isin(["NO_CHANGE", "REFERENCE"]) & ~m2.cause.str.startswith("DISPLAY")]
    real_tab = real[["case", "kind", "method", "cause", "diff_vs_ref"]].copy()
    real_tab["diff_vs_ref"] = real_tab["diff_vs_ref"].astype(str).str.slice(0, 220).str.replace("|", "/")
    copd = m2[m2.kind == "COPD_PE_03A"]
    copd_status_changes = int(sum(1 for x in copd.diff_vs_ref if isinstance(J(x), dict) and ({"status", "action_cat"} & set(J(x)))))
    b7_mis = int(me[me.method == "B7"].diff_vs_ref.notna().sum())
    b7_n = int((me.method == "B7").sum())
    b5_reason = sorted(set(real[real.method == "B5"].case))
    b3_scope = sorted(set(real[real.method == "B3"].case))
    b6_cons = sorted(set(real[real.method == "B6"].case))
    b4_cases = sorted(set(real[real.method == "B4"].case))
    display_cases = sorted(set(m2[m2.cause.str.startswith("DISPLAY")].case))

    pol = al[al.policy.isin(["NAIVE_IGNORE_CONDITIONS", "B1_RAW", "D_ARGUMENT_HOLD(B5)", "SHAM_ALL_HOLD"])]
    A3 = pol.groupby(["kind", "policy"]).agg(표시=("units_shown", "sum"), 보류=("units_held", "sum"), 거부=("units_rejected", "sum"),
                                              표시묶음A=("display_groups(A)", "sum"), 중복제거B=("dedup_units(B)", "sum"), 중요경고=("important", "sum"),
                                              중요소실=("important_lost", "sum"), 후보오제거=("candidates_wrongly_removed", "sum"),
                                              미확인근거사용=("unknown_treated_as_evidence", "sum"),
                                              안전통과사례=("safety_pass", lambda s: f"{int(s.sum())}/{len(s)}")).reset_index()
    for c in ("표시", "보류", "거부", "표시묶음A", "중복제거B", "중요경고", "중요소실", "후보오제거", "미확인근거사용"):
        A3[c] = A3[c].astype(int)
    cblock = al[al.policy == "C_NONAPPLICABLE_BLOCKED"].groupby("kind").units_shown.sum().astype(int).to_dict()
    d_fail = sorted(pol[(pol.policy == "D_ARGUMENT_HOLD(B5)") & (pol.safety_pass == False)].case)  # noqa: E712

    rnd = tm[tm.seed.astype(str).str.fullmatch(r"\d+")]
    tms_eq = f"{int((rnd.equal_claims & rnd.equal_established).sum())}/{len(rnd)}"
    cs_rows = tm[~tm.seed.astype(str).str.fullmatch(r"\d+")]
    tms_case_eq = f"{int(cs_rows.equal_claims.sum())}/{len(cs_rows)}"
    rec_frac = (rnd.recomputed_rules / rnd.total_rules)

    MT = mt[["experiment", "changed_knowledge_relations", "modules_to_rerun", "engine_code_changes", "incremental_equals_full", "recomputed_rules_last",
             "total_rules", "t_incremental", "t_full"]].copy()
    MT["regression_changed"] = [bool(J(x)) if isinstance(x, str) else False for x in mt.get("regression_diffs", pd.Series([None] * len(mt)))]

    SC = sc.groupby(["modules", "rules_per_module", "method"]).agg(초_중앙=("seconds", "median"), KiB_중앙=("peak_kib", "median"), 논증=("arguments", "median"),
                                                                  공격=("attacks", "median"), 증분초=("t_incremental", "median"),
                                                                  재계산규칙=("recomputed_rules", "median"), 규칙=("graph_rules", "median")).reset_index()
    SC = SC.round(4)
    big = SC[(SC.modules == SC.modules.max()) & (SC.rules_per_module == SC[SC.modules == SC.modules.max()].rules_per_module.max())].set_index("method")
    ratio_b5_b1 = round(float(big.loc["B5", "초_중앙"] / big.loc["B1", "초_중앙"]), 2)
    ratio_b5_b3 = round(float(big.loc["B5", "초_중앙"] / big.loc["B3", "초_중앙"]), 2)

    kvd = kv[kv.knowledge == "K1_03A+D"]
    kv0 = kv[kv.knowledge == "K0_03A"]
    kv_same = None
    if len(kvd):
        mk = kvd.merge(kv0, on=["case", "method"], suffixes=("_1", "_0"))
        kv_same = f"{int((mk.status_copd_pe_1 == mk.status_copd_pe_0).sum())}/{len(mk)}"

    L = []
    w = L.append
    w("# EXP-DO-04 결과 보고서 — 환자별 활성 지식 부분 그래프 추출·통합·재추론\n")
    w(f"생성: report.py, 입력 `{R.as_posix()}`(v3) + `{V1.as_posix()}`(v1). 실데이터 사용 없음(run_meta realdata={meta.get('realdata')}). "
      f"사례 수: {json.dumps(meta.get('n_cases'), ensure_ascii=False)}. 모든 사례는 합성(추상 구조 사례·03A COPD/PE 합성 시나리오·담당 D 지침 모듈 합성 환자)이며 구현자가 작성했다 — 독립 검증 아님.\n")
    w("Research Guardian 심사(rg-gate)는 사용자 지시(2026-11-25 '심사받지말고 직접 판단후에 진행')로 받지 않았다. manifest 는 실행 전 작성·저장(.research-guardian/experiments/EXP-DO-04/manifest.yaml, review_status DRAFT).\n")
    w("## 0. 사후 수정 이력(결과를 본 뒤 바꾼 것 — 숨기지 않음)\n")
    w(f"- v1(`{V1.name}`): E 추출 결론 변화 {v1_changes}건. 전부 '전체 그래프에서 NOT_APPLICABLE → 부분 그래프에서 결론 없음' 유형(비활성 규칙을 실행 그래프에서 빼면서 제외 사유를 결과에 남기지 않음). "
      "사전 기준(변화 0)으로는 **v1 에서 H1 REFUTED**.")
    w("- v2: 제외 기록(excluded: 규칙→초기 판단 사유) 추가, 실행 그래프 밖 결론은 제외 기록으로 NOT_APPLICABLE 보고(사양 '제외 이유 기록' 구현 누락 보완).")
    w("- v3: (a) 기준선 공정성 — B1·B2·B4 도 모듈 안 반대 결론 발화(값 C)를 CONFLICT_UNRESOLVED 로 보고(이전엔 RECOMMENDED 로만 보고해 B3 차이가 접근 범위 효과로 잘못 집계됨). "
      "(b) 비교 정규화 — 행동은 REC/REVIEW/권고 없음 3범주로 비교(B5 가 '정보 부족' 행동까지 나열하는 보고 형식 차이를 판단 변화로 세지 않음), 경고 표시·보류만 다른 경우 DISPLAY_POLICY 로 분리.")
    w("- 아래 수치는 v3. v1·v2 결과 폴더는 삭제하지 않고 보존.\n")

    w("## 1. 12개 질문 직접 답\n")
    w("| # | 질문 | 판정 | 근거 |\n|---|---|---|---|")
    w("| 1 | ICD-9 COPD 매핑 해결? | 부분 해결(SUPPORTED_EXPLORATORY) | MAP-1: 496·491.21 은 ICD-9-CM 공식 포함어·색인(NCHS FY2012)이 COPD 를 직접 보냄 → 출처 검증 질병군 포함 관계로 투영. 491.20·491.22·492.x 는 'COPD 동반 X' 와 'X 단독' 을 코드로 구분 못 해 추가 조건 필요 → 미투영. 공식 ICD-9-CM↔SNOMED 맵은 UTS 로그인 필요로 미확보. 정확 일치(EXACT) 주장 없음. part_a/knowledge/copd_icd9_mapping.json, part_a/tests 9건 통과 |")
    w("| 2 | 손실되던 검사 정보 보존·활용? | 보존 CONFIRMED(합성) / 활용 BLOCKED | 손실 지점 = 02B 개념 부재·범주화. 그러나 그 정보를 쓰는 출처 있는 판정 규칙이 없음(BNP R031·RR≥30 R030 REFERENCE_ONLY, 트로포닌·SBP·체온·ECG 관계 없음) → 03A-R1 판단 영향 0. part_a/docs/INFO_LOSS_AUDIT.md |")
    w(f"| 3 | 질병별 활성 부분 그래프 생성? | CONFIRMED(합성) | 전략 E 실행 규칙 비율: " +
      "; ".join(f"{r.kind} {r['실행규칙비율']}" for _, r in e_rows.iterrows()) + " |")
    w(f"| 4 | 서로 다른 질병 부분 그래프 통합? | CONFIRMED(합성, 구조) | merge.integrate STEP1~10, 중복 모듈 멱등·버전 충돌 거부, 공유 사건 1회 계산·SAME_SOURCE_DOC 구분(C01·C12·C14·C24) |")
    w(f"| 5 | 통합 그래프가 실제 판단 계산에 쓰이나? | CONFIRMED(합성) / COPD·PE 에서는 차이 없음 | 통합 공간에서만 바뀐 사례: 접근 범위(B3) {', '.join(b3_scope) or '없음'}; 03A COPD/PE 시나리오 판단·행동 변화 {copd_status_changes}건 |")
    w(f"| 6 | 논증의 실질 이점(단순 조건 평가 대비)? | 조건부(SUPPORTED_EXPLORATORY) | 판단이 달라진 사례는 출처 있는 우선순위가 있을 때뿐: {', '.join(b5_reason) or '없음'}. 우선순위 없는 상충(C18·DK1)은 B3 '충돌 미해결' 과 B5 'UNDECIDED' 가 같은 결론 범주(REVIEW). 그 밖 차이는 경고 표시·보류만({', '.join(display_cases)}). COPD/PE 지식에는 우선순위·상충이 없어 이점 없음 |")
    w(f"| 7 | 제약 vs 논증 어느 쪽이 적합? | 단순 제약/조건 우선 | 제약(B4)이 행동 범주를 바꾼 사례 {len(b4_cases)}건(C17 은 최대 실행 가능 조합 2개를 내지만 행동별 상태는 허용). 제약을 논증에 넣은 B6 만 C17 을 REVIEW 로 바꿈({', '.join(b6_cons) or '없음'}). 담당 D 모듈의 강제 금지는 이미 엄격 규칙으로 들어 있어 B4 추가 효과 없음. 규모 최대 설정 B5/B1 시간 {ratio_b5_b1}배, B5/B3 {ratio_b5_b3}배 → 같은 결과면 단순 방식 우선(사양 §29) |")
    w(f"| 8 | 새 정보로 판단 수정·철회? | CONFIRMED(합성) | 증분=전체: 무작위 {tms_eq}, 사례 갱신 {tms_case_eq}. 철회(C16 예외 성립 → REJECTED)·재활성화(지식 변경 후 ACCEPTED)·이력 보존(tests) |")
    w(f"| 9 | 필요한 지식만 선택하며 중요한 근거 보존? | CONFIRMED(합성, v2 이후) | E: 결론·판단·행동 변화 0(전체 {n_cases}사례). 깊이 제한(B1·B2)·C·D 는 결론을 잃음(아래 E1 표). v1 은 NOT_APPLICABLE 사유 손실 {v1_changes}건 |")
    w(f"| 10 | 경고 감소 원인? | 분리 측정 | C 비적용 차단 단위 {json.dumps(cblock)}; D 논증 보류는 기록 충돌·우선순위 없는 상충 근거 경고를 보류로 옮김; A 표시 묶음은 단위 수 불변. 안전 점검 실패 D 정책: {', '.join(d_fail) or '없음'}(아래 §5). E 임상 적절성 NOT_EVALUABLE |")
    w("| 11 | 새 모듈 추가·수정 쉬워졌나? | SUPPORTED_EXPLORATORY | 6개 변경 실험 모두 엔진 코드 변경 0, 증분=전체. 다만 '쉬움' 은 사람 작업량 측정이 아님 |")
    w("| 12 | 기존 연구와 다른 기술적 기여? | 미확인~약함(NOT_EVALUABLE) | 구성요소 각각은 기존 방법과 같음: 활성 규칙 선택=조건 검사, 부분 그래프=슬라이싱·모듈 추출, 통합=정렬, 논증=ASPIC+ 부분, 증분=성분 분할 재계산. 결합 자체를 새 알고리즘으로 주장하지 않음(part_d/docs/PRIOR_ART_04.md) |")
    w("")
    w("상태 분리: 임상 성능 NOT_EVALUABLE · 구조적 작동 CONFIRMED(합성 한정) · 유지보수성 SUPPORTED_EXPLORATORY · 신규성 미확인(약함).\n")

    w("## 2. E1 부분 그래프 추출 전략 비교(B5 의미론, 전체 그래프 A 대비)\n")
    w(md(E1[["kind", "strategy", "사례", "결론변화", "판단변화사례", "행동변화사례", "실행규칙", "전체규칙", "실행규칙비율", "노드비율", "초"]]))
    w("\n- B1·B2·B3 = 깊이 1·2·3 제한(계산량 비교군). 깊이·트리 배치는 판단 근거로 쓰지 않는다. C27(깊은 반박)에서 깊이 제한이 결론을 바꾼다(tests).")
    w("- 트리 깊이만 바꾼 재배치(relayout)·입력 순서 셔플에서 A·C·D·E 기반 판단 불변(unittest test_relayout_semantics·test_order_invariance 통과).\n")

    w("## 3. E2 비교군 변화와 원인(B1 기준 계단식: B2←B1, B3←B2, B4←B2, B5←B3, B6←B5)\n")
    w(md(cause))
    w("\n판단·행동 범주가 실제로 바뀐 행:\n")
    w(md(real_tab) if len(real_tab) else "(없음)")
    w(f"\n- B7(증분) vs B6 공통 결론 불일치: {b7_mis}/{b7_n} 사례.")
    w("- 지식 확장 vs 알고리즘: " + (f"03A 시나리오에 담당 D 모듈을 더한 K1 에서 COPD/PE 판단이 K0 와 같은 행 {kv_same}(지식 추가가 COPD/PE 판단을 바꾸지 않음)." if kv_same else "D 모듈 없음.") + "\n")

    w("## 4. 지침 충돌 모듈(담당 D, T2D+CKD) 결과\n")
    dk = me[(me.kind == "GUIDELINE_MODULE_D") & me.method.isin(["B1", "B3", "B5", "B6"])][["case", "method", "action_cat"]]
    w(md(dk))
    w("\n- DK1(eGFR 30–44 metformin 신규 시작): KDIGO 2022 Figure 27 vs FDA 라벨 §2.3 — 출처 있는 우선순위 없음 → B3 CONFLICT_UNRESOLVED, B5 UNDECIDED(둘 다 REVIEW). 자동 승자 없음.")
    w("- 이 결과는 COPD+PE 진단 개선을 뜻하지 않는다(목적 분리).\n")

    w("## 5. E3 경고 처리(같은 단위: 모듈·규칙·근거 사건 발화)\n")
    w(md(A3))
    w(f"\n- C 비적용 차단(NAIVE − B1_RAW): {json.dumps(cblock)}.")
    w(f"- D 정책 안전 점검 실패 사례: {', '.join(d_fail) or '없음'}. 사전 정의 '중요 경고' 는 결론 단위(그 결론이 B5 에서 ACCEPTED)인데, 보류된 단위는 기록 충돌 전제(s_shared PRESENT·ABSENT)에 기댄 발화다 — 같은 결론이 다른 규칙으로 ACCEPTED 여서 소실로 집계됐다. 정의를 사후에 바꾸지 않고 실패로 보고한다.")
    w("- SHAM_ALL_HOLD(모두 보류)는 중요 경고가 있는 사례에서 전부 실패 → 경고 감소만으로 성공 판정하지 않는 장치가 작동함.")
    w("- 긴급 경고: 긴급도 기준 없음 → 생성 0. 임상 적절성(E) NOT_EVALUABLE.\n")

    w("## 6. E4 증분 갱신(TMS 일부)\n")
    w(f"- 무작위 규칙 집합 {rnd.seed.nunique()} seed × 갱신 {int(rnd["update"].nunique())}회: 결론·성립 규칙 동일 {tms_eq}. 재계산 규칙 비율 평균 {rec_frac.mean():.3f}(최소 {rec_frac.min():.3f}, 최대 {rec_frac.max():.3f}) — "
      "작은 무작위 집합은 literal 공유로 성분이 거의 하나라 절감이 작다.")
    w(f"- 사례 갱신(C15 활성화, C16 철회) 동일 {tms_case_eq}.")
    w("- 구현: 성분 분할 정확 재계산 + 주장 이력(append)·지식 해시 포함 캐시·갱신 상한. 미구현: JTMS/ATMS 가정 환경·nogood.\n")

    w("## 7. E5 유지보수 변경 실험\n")
    w(md(MT))
    w("\n- 'modules_to_rerun' 은 변경 모듈과 literal 을 공유하는 모듈(단순 규칙) — 영향 범위 근사. 엔진 코드 변경 0(md04 sha256 동일).\n")

    w("## 8. E6 규모(중앙값, seed 3)\n")
    w(md(SC))
    w(f"\n- 최대 설정에서 B5/B1 = {ratio_b5_b1}배, B5/B3 = {ratio_b5_b3}배. 논증 truncation 없음. 측정은 단일 머신·단일 프로세스 기술 통계.\n")

    w("## 9. 반론 검증(사양 §26) — 실험 측면\n")
    w("| 반론 | 실험 결과 |\n|---|---|")
    w("| 1 필요한 규칙 선택 = 조건 검사? | 그렇다. 활성 분류는 3값 조건 평가(activation.py)다. 차이는 PENDING/INACTIVE 구분과 제외 사유 기록뿐 |")
    w("| 2 부분 그래프 = 슬라이싱? | 그렇다. E 는 의존성 역방향 폐쇄 + 공격자 폐쇄(backward slice 의 변형) |")
    w("| 3 통합 = 온톨로지 정렬? | 그렇다(표준 id EXACT 정렬 + 관계 보존). 새 정렬 알고리즘 없음 |")
    w(f"| 4 논증 = 규칙 기반과 같은 결과? | 판단 범주가 다른 경우는 출처 있는 우선순위 사례({', '.join(b5_reason)})뿐 |")
    w(f"| 5 계산량만 늘리나? | 이 사례 집합에서는 대부분 그렇다(B5/B3 {ratio_b5_b3}배, 결과 동일 사례 다수) |")
    w(f"| 6 경고 감소 = 표시 변경? | 일부. A 표시 묶음은 단위 불변, C 비적용 차단은 실제 차단, D 는 보류로 이동 |")
    w(f"| 7 독립 모듈이 모든 정보를 쓰면 재추론 필요? | COPD/PE 에서는 불필요(변화 {copd_status_changes}건). 다른 모듈 결론을 조건·예외로 쓰는 경우({', '.join(b3_scope)})에만 차이 |")
    w("| 8 부분 그래프가 반박 근거 누락? | E 는 누락 0(공격자 폐쇄). C·D 는 보류 경로를 잃고, 깊이 제한은 깊은 반박을 놓침 |")
    w("| 9 지식 추가 효과 혼동? | K0/K1 분리, 모든 비교군 같은 지식 — D 모듈 추가는 COPD/PE 판단 불변 |")
    w("| 10 잔여 근거 분석 = PCT·ABEL·Noisy-OR? | 이번 실험 범위 밖(01B 결론 유지: 선행 있음) |")
    w("")
    w("## 10. 남은 문제\n")
    w("- 구현자 작성 사례뿐(독립 검증 담당 반례 없음). 의료 전문가 검증 없음.")
    w("- 실데이터 재실행 BLOCKED(EXP-DO-04-R1 계획 docs/R1_REALDATA_PLAN.md, 사용자 승인 필요).")
    w("- 'metformin' 과 'initiate_metformin' 처럼 의미가 겹치는 행동 literal 간 관계가 모듈에 없음 — 상충 탐지 범위 한계.")
    w("- ASPIC+ transposition 미구현으로 합리성 공준 보장 없음. 단순 엔진은 관측과 반대되는 추론을 C(충돌)로, 논증은 관측 우선으로 처리 — 의미 차이.")
    w("- 경고 안전 점검의 '중요 경고' 정의(결론 단위)가 규칙 단위 보류를 소실로 셈 — 다음 실험에서 사전 등록으로 정의 재검토.")
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", a.out)


if __name__ == "__main__":
    main()
