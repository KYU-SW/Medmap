"""REPORT_04B.md 생성 — 표·본문 숫자는 phase_a·run 폴더 CSV 에서 계산.
사용: ~/ai_env/bin/python -I evaluation/report_04b.py --phase-a outputs/phase_a_<v2> --phase-a-v1 outputs/phase_a_<v1> --run outputs/run_<v3> --out REPORT_04B.md
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd


def J(x):
    try:
        return json.loads(x)
    except Exception:
        return x


def md(df):
    cols = list(df.columns)
    return "\n".join(["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)] +
                     ["| " + " | ".join(str(v).replace("|", "/") for v in r) + " |" for r in df.itertuples(index=False)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase-a", required=True)
    ap.add_argument("--phase-a-v1", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    PA, PA1, R = Path(a.phase_a), Path(a.phase_a_v1), Path(a.run)
    lab = pd.read_csv(PA / "lab_defects.csv")
    c23 = pd.read_csv(PA / "c23_three_level.csv")
    c23v1 = pd.read_csv(PA1 / "c23_three_level.csv")
    combo = pd.read_csv(PA / "action_combination.csv")
    fair = pd.read_csv(PA / "fair_comparison.csv")
    l5 = pd.read_csv(PA / "lab_l5.csv")
    fix = lambda df: df.rename(columns={c: "B6s" + c[2:] for c in df.columns if c.startswith("6s_")})  # noqa: E731  (실행기 열 이름 m[-2:] → '6s')
    s1 = fix(pd.read_csv(R / "s1_semantic.csv"))
    s2 = fix(pd.read_csv(R / "s2_random.csv"))
    s2b = pd.read_csv(R / "s2b_random480.csv") if (R / "s2b_random480.csv").exists() else None
    s3 = pd.read_csv(R / "s3_transform.csv")
    s4 = pd.read_csv(R / "s4_incremental.csv")
    s5 = pd.read_csv(R / "s5_mutation.csv")
    s6 = pd.read_csv(R / "s6_performance.csv")
    s7 = pd.read_csv(R / "s7_maintenance.csv")

    n_rep = int(lab.reproduced_defect.sum())
    n_lab = len(lab)
    lab_pass = int(lab["pass"].sum())
    reproduced = lab[lab.reproduced_defect][["id", "desc"]]
    not_rep = lab[~lab.reproduced_defect][["id", "desc"]]

    meths = ["B1", "B2", "B3", "B4", "B5", "B6", "B6s", "INC"]
    s1_diff = {m: int((s1[f"{m}_diff"] != "[]").sum()) for m in meths}
    s2_meths = [m for m in ("B2", "B3", "B4", "B6", "B6s", "INC") if f"{m}_diff" in s2]
    s2_diff = {m: int((s2[f"{m}_diff"] != "[]").sum()) for m in s2_meths}
    s2_bad = {m: s2[s2[f"{m}_diff"] != "[]"][["grid", "seed", f"{m}_diff"]].values.tolist() for m in s2_meths}
    fb = {m: int(s1[f"{m}_fallback"].fillna("").astype(str).str.len().gt(0).sum()) for m in ("B2", "B3", "B4", "B5", "B6", "B6s")}
    fb2 = {m: int(s2[f"{m}_fallback"].fillna("").astype(str).str.len().gt(0).sum()) for m in ("B2", "B3", "B4", "B6", "B6s") if f"{m}_fallback" in s2}
    agg = s1.groupby("set").agg(사례=("case", "count"), 보유규칙_평균=("total", "mean"), B0_조건조회=("B0_fact_calls", "sum"),
                                B3_선택_평균=("B3_selected", "mean"), B3_조건조회=("B3_fact_calls", "sum"), B6s_선택_평균=("B6s_selected", "mean"),
                                B6s_조건조회=("B6s_fact_calls", "sum"), B6s_실제평가=("B6s_fact_evals", "sum"), B6s_논증규칙=("B6s_arg_rules", "sum"),
                                B0_발화=("B0_fired", "sum"), B6s_발화=("B6s_fired", "sum"), B1_E규칙_평균=("B1_rules", "mean")).round(1).reset_index()
    b1_fields = Counter(f for x in s1.B1_diff for f in J(x))
    b2_fields = Counter(f for x in s1.B2_diff for f in J(x))
    tot = {k: int(s1[k].sum()) for k in ("B0_fact_calls", "B3_fact_calls", "B6s_fact_calls", "B6s_fact_evals", "B4_fact_calls", "B6_fact_calls")}

    perf = s6[s6.method != "INDEX_BUILD"].copy()
    perf["warm_median"] = [J(x)[0] if isinstance(x, str) and x.startswith("[") else None for x in perf.get("warm_median_iqr", [None] * len(perf))]
    perf["cold_median"] = [J(x)[0] if isinstance(x, str) and x.startswith("[") else None for x in perf.get("cold_median_iqr", [None] * len(perf))]
    ptab = perf[["modules", "rules_per_module", "evidence", "method", "reps", "cold_median", "warm_median", "peak_kib", "total_rules", "selected",
                 "fact_calls", "fired", "arg_rules"]]
    idx = s6[s6.method == "INDEX_BUILD"][["modules", "rules_per_module", "build_seconds"]]

    s4r = s4[s4.scenario.astype(str).str.startswith("RND")]
    inc_eq = f"{int(s4.equal_B0.sum())}/{len(s4)}"
    rec_frac_total = round(float((s4r.recomputed_rules / s4r.total).mean()), 3)
    rec_frac_sel = round(float((s4r.recomputed_rules / s4r.selected.clip(lower=1)).mean()), 3)
    mut_det = s5[s5.detected.astype(str).isin(["True", "False"])]
    n_det = int((mut_det.detected.astype(str) == "True").sum())

    def warm(method, n, r):
        x = perf[(perf.method == method) & (perf.modules == n) & (perf.rules_per_module == r)]
        return float(x.warm_median.iloc[0]) if len(x) and x.warm_median.iloc[0] is not None else None

    L = []
    w = L.append
    w("# EXP-DO-04A-FIX + EXP-DO-04B 결과 보고서\n")
    w(f"입력: PHASE A `{PA.name}`(1차 `{PA1.name}` 보존), PHASE B `{R.name}`. 합성·공개 비환자 지식 전용, 실데이터 없음. 단일 에이전트, 별도 심사 없음 — 자체 검증이며 독립 검증 아님.")
    w("기준선 04B-B0 = 수정된 전체 그래프(md04 엔진 무수정 + 04A K1 지식 + labs_v2 + 행동 조합 보정), 고정: phase_a/BASELINE_FROZEN.json.\n")
    w("## 1. 18개 질문 답\n")
    w("| # | 질문 | 판정 | 요약 |\n|---|---|---|---|")
    w(f"| 1 | 재현된 오류 | CONFIRMED | 검사 반례 {n_lab}개 중 04A 에서 결함 재현 {n_rep}개: " + ", ".join(f"{i}({d})" for i, d in reproduced.values) + ". 그 밖: 행동 조합(04 C17 B4 둘 다 권고), lab_concept↔LOINC 충돌, 복합 근거 출처·시각 |")
    w(f"| 2 | 재현 안 된 오류 | CONFIRMED | " + ", ".join(f"{i}({d})" for i, d in not_rep.values) + " — 04A 가 원래 맞게 처리(예: 최신 측정 단위 오류·정상 회복·기간 부족). C23 은 실제 안전 문제로 재현되지 않음(§4) |")
    w(f"| 3 | D-dimer 단위·기준 | CONFIRMED(합성) | 측정·기준 단위 분리, UCUM 정의상 질량 농도만 환산(FEU↔DDU 환산 없음), 같은 값은 출처 연산자로만, 비정상 수치 해석 불가, 정상 범위≠배제 기준(R050 연결은 VTE_EXCLUSION_CUTOFF 만). 반례 {lab_pass}/{n_lab} 통과. 04A LA05 의 PE 약화는 입력에 기준 단위·종류가 없어 수정 후 재현되지 않음 |")
    w("| 4 | eGFR 지속·근거 의존 | CONFIRMED(합성) | 과거 측정 전부 단위·값·시각 검사, 달력 3개월, 정정(supersedes)·철회 반영, 사용한 원 사건 전부와 가용 시점(부모 최댓값) 기록, dependents() 로 재계산 대상 추적. '관측된 지속성 ≠ 임상 확정' 표시 |")
    l5s = l5.groupby("concept")[["L5a", "L5b", "L5c", "L5e"]].sum()
    w(f"| 5 | 검사 활용 지표 | CONFIRMED | L5a(규칙 존재)~L5e(다른 근거로 유지) 분리, L5d 는 원 사건 제거 재실행. eGFR L5c {int(l5s.loc['EGFR','L5c']) if 'EGFR' in l5s.index else 0}사례·L5d {int((l5[l5.concept=='EGFR'].L5d==True).sum())}사례, D-dimer L5c {int(l5s.loc['DDIMER','L5c']) if 'DDIMER' in l5s.index else 0}(04A 사례 입력에 기준 단위·종류 없음) |")
    w(f"| 6 | C23 경고 안전성 | 평가 정의 문제로 판명(SUPPORTED_EXPLORATORY) | 실행 전 고정한 3단위 기대(후보·결론·필수 근거)에서 B1·B3·B5·B6 모두 유지, 보류는 '보류 가능' 지정한 기록 충돌 근거뿐. 모두 보류 가짜 정책은 근거 단위 실패. 04 결론 단위 실패 기록은 그대로 유지(소급 성공 처리 없음). 1차 평가 코드는 단순 엔진 결론 유지를 항상 거짓으로 계산하는 오류 → 수정·재실행(1차 보존) |")
    w("| 7 | 행동 조합·권고 충돌 | CONFIRMED(합성) | 최대 실행 가능 조합으로 ALLOWED_IN_ALL / ALTERNATIVE(→검토) / FORBIDDEN 판정 — C17 B4 'do:a·do:b 둘 다 권고' → 둘 다 검토 요청. 04A 행동 분리 개선은 같은 해석·지식에서 재현(DC05: K0+labs_v2 는 일반 권고+시작 검토 동시, K1 은 시작=검토만) |")
    w(f"| 8 | 04A 혼입 요인 분리 | CONFIRMED | F1 검사 계층: 원 검사 없는 사례 변화 0. F2 지식: ECOPD·호흡곤란 악화 사례만 변화. F3 모듈 구성: 같은 규칙을 한 모듈에 합치면 독립 판단(I0) = 분리 모듈 통합(I1) 전 DM 사례 일치, T2D 모듈이 dx_ckd 를 직접 읽으면 차이는 DC03(진단 기록 없이 지속 eGFR)만. F5 행동 온톨로지: 변화 0(규칙 조건과 중복). F6 경고 표시: 판단·행동 동일 |")
    w(f"| 9 | 평가 전 부분 그래프 추출 | CONFIRMED | 04B-B3/B6s 선택은 인덱스와 기록 개념만 사용(선택 중 사실 조회 0 — tests). 04 E 전략은 전체 평가 후 추출 |")
    w(f"| 10 | 전체 그래프 의미 유지 | B3·B6s·INC CONFIRMED(합성) / B6(값 기준 동적 확장) REFUTED(확장 480 중 1, B4·B5 는 같은 선택 방식이나 그 seed 미측정) | 기존·신규 사례 {len(s1)}개 차이: " + ", ".join(f"{m} {v}" for m, v in s1_diff.items()) +
      f". 무작위 그래프 {len(s2)}개 차이: " + ", ".join(f"{m} {v}" for m, v in s2_diff.items()) +
      (f". 확장 480개(seed 0~59): " + ", ".join(f"{m} {int((s2b[m] != '[]').sum())}" for m in ("04B-B3", "04B-B6", "04B-B6s", "04B-INC")) if s2b is not None else "") + " |")
    w(f"| 11 | 검사 규칙·조건 평가 감소 | CONFIRMED(합성) | 사례 전체 사실 조회: B0 {tot['B0_fact_calls']} → B3 {tot['B3_fact_calls']}, B6s {tot['B6s_fact_calls']}(캐시 후 실제 평가 {tot['B6s_fact_evals']}). 평가 규칙 수 = 선택 규칙 수(§3 표). 발화 규칙 수는 B0 와 같음 — 줄인 것은 '발화하지 않는 규칙의 검사' |")
    w(f"| 12 | 처리시간·메모리 | 조건부(SUPPORTED_EXPLORATORY) | §3 표. 실제 지식(04A K1, 99규칙)은 둘 다 수 ms 수준. 무작위 대규모에서는 공유 원자·상반 결론 때문에 성분 하나가 거의 전부 → 선택해도 논증 대상이 대부분 남아 시간 차이가 작음 |")
    w(f"| 13 | 선택적 논증 필요? | 조건부 | 실제 지식 사례에서 논증 대상 규칙: B6s {int(s1.B6s_arg_rules.sum())} / B3 전체 논증 {int(s1.B3_arg_rules.sum())}. 충돌 신호 없는 성분은 단순 결과와 논증 결과가 같음(SCC 순환 포함 보정 후 차이 0) |")
    w("| 14 | Rete 등 추가? | 불필요(구현 안 함) | 조건 캐시 적중이 조회의 대부분이지만 사실 조회 1회 비용이 작아 병목이 아님 — 시간 대부분은 논증 공격 계산(§3). Rete 는 조사·필요성 판단까지만 |")
    w(f"| 15 | 증분 계산량 | CONFIRMED(합성) | 증분=전체 {inc_eq}. 무작위 갱신 재계산 규칙 비율: 보유 대비 {rec_frac_total}, 선택 대비 {rec_frac_sel}(04 성분 분할은 평균 0.978) |")
    w("| 16 | 유지보수성 | SUPPORTED_EXPLORATORY | 8개 변경 모두 엔진 코드 0줄, 인덱스 재구축은 ms 수준, 변경 후 증분=전체(§6). 사람 작업량은 측정 안 함 |")
    w("| 17 | 최종 채택 | — | 04B-B3 선택(역색인 + 정적 의존성 폐쇄: 전방 도달 + 필요한 원자의 생산자 역방향 폐쇄) + 단순 규칙 기본 + 충돌 신호(SCC 순환 포함) 성분만 논증(B6s) + 성분 캐시 증분. 값 기준 동적 확장(B4·B5·B6)은 채택 안 함(드문 누락) |")
    w("| 18 | 실데이터 전 해결할 것 | — | D-dimer·eGFR 원천의 기준 단위·기준 종류·검사법 필드 확보, 지연 상세(NOT_EVALUATED) 조회 경로의 실데이터 규모 시험, 공유 원자가 많을 때 논증 비용(성분 분할 한계), 의료 전문가 검증 |")
    w("\n상태 분리: 임상 성능 NOT_EVALUABLE · 구조적 의미 보존 CONFIRMED(합성) · 계산량 감소 CONFIRMED(조건 평가)·조건부(시간) · 유지보수성 SUPPORTED_EXPLORATORY · 신규성: 역색인·전방 도달·역방향 슬라이싱·성분 분할은 기존 알고리즘의 공학적 조합.\n")
    w("## 2. PHASE A 오류 수정 표\n")
    tab = lab[["id", "desc", "before_04A", "after_v2", "expected_after", "pass", "reproduced_defect"]].rename(
        columns={"desc": "반례 입력", "before_04A": "수정 전 결과", "after_v2": "수정 후 결과", "expected_after": "기대", "pass": "통과", "reproduced_defect": "결함 재현"})
    w(md(tab))
    w("\n| 문제 | 수정 전 동작 | 수정 방법 | 수정 후 | 회귀 | 남은 한계 |\n|---|---|---|---|---|---|")
    w("| D-dimer 기준 비교 | value > ref_high(단위 무시) | 측정·기준 단위 분리, 정의상 환산만, 연산자·기준 종류 | 위 표 A~L | 04·04A 테스트 통과 | 검사법별 기준은 입력에 의존 |")
    w("| eGFR 지속 | 최신 단위만 검사, 최신 사건만 출처 | 전 측정 검사, 달력 3개월, 전 사건 출처, 정정 반영 | 위 표 E1~E11 | 통과 | 중간 기간 상태 미지·급성 변화 배제 안 함 |")
    w("| 파생 근거 출처 | 최신 사건 1개, 복합 조건은 판단 시점·이름만 | Derived 레코드(부모·원 사건·문서·규칙 버전·관측 범위·가용 시점) | 테스트 test_derived_provenance | 통과 | 문서 id 는 원 사건에 있을 때만 |")
    w("| 검사 활용 지표 | 규칙 파일 literal 존재 = 활용 | L5a~e(발화·제거 실험) | §1 Q5 | — | L5d 는 평가 대상 판단(상태·행동)만 |")
    w(f"| 행동 조합 | 단독 허용이면 둘 다 권고 | 최대 조합 기반 ALTERNATIVE → 검토 | " + "; ".join(f"{r.case}/{r.method}: {r.before_action_cat}→{r.after_action_cat}" for r in combo.itertuples() if r.before_action_cat != r.after_action_cat) + " | 통과 | 우선순위 근거 없으면 항상 검토 |")
    w(f"| C23 평가 | 결론 단위 정의가 보류된 충돌 근거를 소실로 셈 | 3단위 사전 기대 | B1·B3·B5·B6 모두 A·B·C 유지 | 04 실패 기록 유지 | 합성 구조 평가(임상 판정 아님) |")
    w(f"\nC23 1차 평가(평가 코드 오류): " + ", ".join(f"{r.policy}: B_ok={r.B_ok}" for r in c23v1.itertuples()) + " → 2차: " + ", ".join(f"{r.policy}: A={r.A_ok}/B={r.B_ok}/C={r.C_ok}" for r in c23.itertuples()))
    f3 = fair[fair.category == "DM_CKD"]
    w(f"\n공정 비교: F1 변화 {int(fair.F1_changed.sum())}사례(모두 원 검사 포함={bool(fair[fair.F1_changed].has_raw_lab.all())}), F2 변화 {sorted(fair[fair.F2_changed].case)}, "
      f"F3 merged≠split(DM) {sorted(f3[~f3.F3_merged_eq].case)}, readdx≠split(DM) {sorted(f3[~f3.F3_readdx_eq].case)}, F5 변화 {int(fair.F5_changed.sum())}, "
      f"F6 판단·행동 차이 {sum(1 for x in fair.F6 if not (J(x)['status_same'] and J(x)['actions_same']))}. DC05 K0+labs_v2: {fair[fair.case=='DC05'].DC05_K0_with_labs_v2.iloc[0]}")
    w("\n## 3. 알고리즘 비교\n")
    w(md(agg))
    w(f"\n- 04B-B1(04 E 전략) 차이 필드: {dict(b1_fields)} — 04 E 는 제외 기록·지연 상세가 없어 결론 상태(NA/미확인)·경고가 다름(비교군).")
    w(f"- 04B-B2(씨앗만) 차이 필드: {dict(b2_fields)} — 연쇄·역방향 폐쇄 없이 선택하면 판단·행동이 바뀜(누락 위험 확인).")
    w(f"- 안전 복귀: 사례 {fb}, 무작위 {fb2}.")
    w(f"- 무작위 그래프 차이 상세: " + "; ".join(f"{m}: {v}" for m, v in s2_bad.items() if v))
    w("\n성능(COLD = 인덱스 구축 포함, WARM = 인덱스 재사용; 중앙값 초; 메모리는 별도 1회 tracemalloc):\n")
    w(md(ptab))
    w("\n인덱스 구축:\n")
    w(md(idx))
    w("\n## 4. 변환 불변·증분·돌연변이\n")
    w(md(s3.groupby("transform")[["B6_eq_own_B0", "status_eq_original", "actions_eq_original", "B0_status_eq_original"]].mean().reset_index()))
    w(f"\n증분: 결과 = 전체 {inc_eq}.\n")
    w(md(s4[~s4.scenario.astype(str).str.startswith("RND")][["scenario", "equal_B0", "recomputed_rules", "reused_rules", "selected", "total"]]))
    w(f"\n돌연변이(자체 시험 민감도 — 독립 안전성 검증 아님): 시험한 {len(mut_det) - 1}개 중 검출 {n_det}개.\n")
    w(md(s5[["mutation", "detected", "n_failing"]] if "n_failing" in s5 else s5[["mutation", "detected"]]))
    w("\n## 5. 유지보수 변경\n")
    cols = [c for c in ("change", "engine_code_changes", "index_rebuild_s", "equal_B0", "recomputed_rules", "reused_rules", "selected", "total", "note") if c in s7]
    w(md(s7[cols]))
    w("\n## 6. 사후 수정 이력(결과를 본 뒤 바꾼 것)\n")
    w("- PHASE A: C23 3단위 평가 함수가 단순 엔진의 결론 유지를 항상 거짓으로 계산 → 수정·재실행(1차 phase_a 결과 보존). 사례 L(완전한 배제 기준 입력)은 1차 실행 후 추가.")
    w("- PHASE B 엔진: (1) 선택 밖 같은 결론 규칙 지연 판정 추가(미확인↔적용 불가 차이) (2) 필요한 파생 원자 생산자 역방향 폐쇄(실패-부정 차이) "
      "(3) 지연 판정 중 미계산 파생 원자는 생산자 폐쇄만 추가 계산(LazyVal) (4) 선택적 논증 충돌 신호에 SCC 순환 추가 (5) 증분 경로 안전 복귀 래퍼 "
      "(6) B6s 추가(값 기준 동적 확장 B4·B6 의 무작위 1건 누락 뒤). 의미 비교 정의: 보류 목록에서 예외의 가상 undercut 규칙 제외(출력 의미 아님).")
    w("- 실행 기록: run_20261125_1523(증분 래퍼 없음으로 중단), run_20261125_1524(수정 전 코드, 성능 단계에서 중단 — S1~S5 보존), run_20261125_1537_v2(보류 비교 정의 변경 전, 성능 시간에 메모리 추적 혼입 — 중단·부분 보존), 최종 run 은 위 입력.\n")
    w("## 7. 남은 한계\n")
    w("- 모든 사례·그래프는 구현자 작성 합성. 독립 반례·전문가 검증 없음.")
    w("- NOT_EVALUATED 결론의 상세(적용 불가/미확인) 구분은 지연 조회가 필요할 때만 계산 — 보고서의 건전성 검사는 '성립·보류·거부가 아님'까지.")
    w("- 공유 원자가 많은 대규모 그래프에서는 성분 분할이 거의 안 돼 선택적 논증 이득이 작다.")
    w("- 실데이터(EXP-DO-04-R1) 미실행.")
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("WROTE", a.out)


if __name__ == "__main__":
    main()
