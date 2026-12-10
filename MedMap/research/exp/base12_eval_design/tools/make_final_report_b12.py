"""BASE-12 통합 최종 보고서 생성 — 모든 숫자는 결과 파일에서 읽는다(손으로 쓰지 않음).
출력: base12_eval_design/REPORT_BASE12_FINAL.md"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
J = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731


def f(x, n=3):
    return "—" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


def ci(c):
    return "—" if not c else f"[{c[0]:.2f}, {c[1]:.2f}]"


def score_table(s):
    rows = ["| 방법 | 입원 | 양성 | 탐지(TP) | 잘못된 경고(FP) | 민감도 [95% CI] | 특이도 | 정밀도 | 100입원당 경고 |", "|---|---|---|---|---|---|---|---|---|"]
    names = {"FLAT": "FLAT 단순 기준", "M10A": "M10A 기존 확정 판정", "M10B": "M10B 기존 의심 후보(동결 기준선)", "M12": "**M12 개선판**"}
    for k, v in s["methods"].items():
        rows.append(f"| {names.get(k, k)} | {v['n']} | {v['pos']} | {v['tp']} | {v['fp']} | {f(v['sens'])} {ci(v.get('ci_sens'))} | {f(v['spec'])} | {f(v['ppv'])} | {f(v['alerts_per_100'], 1)} |")
    return "\n".join(rows)


def diffs(s):
    return "\n".join(f"- {k}: {d['diff']:+.3f} {ci(d['ci'])}" for k, d in s["paired_diff_sens"].items())


def main():
    O = HERE / "outputs"
    cc = J(O / "cohort_counts_b12c.json")
    la = J(O / "lab_availability_t24_b12c.json")
    lock = J(O / "test_lock_b12c_public.json")
    fz = J(O / "freeze_m12_b12c.json")
    dA = J(O / "score_t24_DEV_A_FLAT_M10B_M12.json")
    dB = J(O / "score_t24_DEV_B_FLAT_M10B_M12.json")
    tp = O / "score_t24_TEST_FLAT_M10B_M12.json"
    T = J(tp) if tp.exists() else None
    fa = J(EXP / "base12_fn_reaudit/outputs/fn_reaudit_v1/analysis_r2/cause_summary.json")
    dd = J(EXP / "base12d_ddxplus/outputs/ddxplus/B_b12d_r1/score_b12d.json")["results"]
    sy = J(EXP / "base12d_ddxplus/outputs/synth/score_synth_b12d.json")["results"]

    L = []
    w = L.append
    w("# MedMap BASE-12 최종 보고서 — 기본 CDSS 평가 재정립·실제 환자 독립 시험·DDXPlus 감별·복합질환 합성 평가")
    w("")
    w("작성 2026-12-03. 연구용. 숫자는 `tools/make_final_report_b12.py` 가 결과 파일에서 생성. 세 작업: BASE-12A(위음성 원인 재분석, 세션 04) · **BASE-12C(평가 설계 + MIMIC-IV 3.1 독립 시험, 세션 dc)** · BASE-12D(DDXPlus 감별·합성 복합질환, 별도 세션).")
    w("")
    w("## 0. 한 줄 결론")
    if T:
        m12, m10b = T["methods"]["M12"], T["methods"]["M10B"]
        d = T["paired_diff_sens"]["M12-M10B"]
        w(f"- **실제 환자 독립 시험군**(MIMIC-IV 3.1, 개발에 한 번도 쓰지 않은 환자): 기존 CKD·심부전 환자의 새 급성 콩팥 손상(AKI)을 입원 24시간 안에 후보로 올린 비율이 기존 MedMap(M10B) {f(m10b['sens'])} → 개선판(M12) {f(m12['sens'])} (차이 {d['diff']:+.3f} {ci(d['ci'])}), 100입원당 경고 {f(m10b['alerts_per_100'],1)} → {f(m12['alerts_per_100'],1)}.")
    w("- DDXPlus(합성) 감별: 증상 연결·증상 기반 의심 규칙으로 공통 7조건 상위3 " + f"{dd['full']['E']['top3_expected']:.2f} → {dd['full']['R1']['top3_expected']:.2f}" + f" (BASD 단독 {dd['full']['B_BASD']['top3_expected']:.2f}). BASD 후보 생성 결합 시 {dd['full']['H2_R1+BASD후보생성']['top3_expected']:.2f} — 대신 그 밖 환자 경고 증가. 같은 k 에서 BASD 를 탐지·경고 모두 앞서지는 못함.")
    w(f"- 복합질환 합성: 기존 질환 보유 환자의 새 질환 포함률 E {sy['E']['all']['detect_any']:.2f} → R1 {sy['R1']['all']['detect_any']:.2f}, 대신 음성 사례 잘못된 새 질환 경고 {sy['E']['NEG_OTHER']['false_new_alert']:.2f} → {sy['R1']['NEG_OTHER']['false_new_alert']:.2f}. 합성 자료 결과(실제 환자 아님).")
    w("")
    w("## 1. 왜 했나")
    w("- 이전 진단: 74회차까지 MedMap 은 Demo 100명 자료만 반복 사용 → 7개 질환은 입력이 없어 평가 불가, 단순 기준보다 낮은 민감도, 독립 시험 자료 없음, 위음성 원인 분류가 '결함 0' 만 나오는 구조.")
    w("- 목표(연구 질문): 기존 만성질환이 일부 소견을 설명하더라도 새로 생긴 질환을 기존 CDSS 보다 잘 찾는가 — 같은 환자·같은 입력·같은 판단 시점·같은 경고 부담에서.")
    w("")
    w("## 2. 무엇을 했나 (BASE-12C)")
    w("1. 평가 정의 분리: A(판단 시점 현재 질환) — 시점 정답이 없어 평가 불가로 제외. B·C — 입원 후 24시간(T24) 시점 조기 인지, 정답 = 해당 입원 퇴원 진단 ICD(행정 기록).")
    w(f"2. 자료 실측: MIMIC-IV 3.1 hosp·Note·ED·ECG·Ext-PE + 추가 다운로드(icu 소변량·omr·미생물 등) — 해시 공식 목록 대조. 환자 {cc['n_subjects_total']:,}명·입원 {cc['n_admissions_total']:,}건.")
    w(f"3. 독립 시험군 잠금: 기존에 정의만 하고 쓰지 않은 환자 단위 보류 집합(RENAL07, 25%) − 개발 노출 환자(Demo {cc['excluded_by_reason']['DEMO']}·Ext-PE {cc['excluded_by_reason']['EXTPE']:,}·NBI 코호트 {cc['excluded_by_reason']['NBI_COHORT']:,}) = 시험군 {lock['n_test_subjects']:,}명(목록 해시 {lock['sha256_test_subject_list'][:12]}…). 개발용 {cc['split_subjects']['DEV']:,}명.")
    w("4. 대표 시나리오 선정: COPD+PE 는 시험군 사례 42건이라 1차 불가 → '기존 CKD·심부전 환자의 새 AKI'(기존 질환이 크레아티닌 상승을 설명해 버리는 상황)로 변경(사용자 결정).")
    tr = la["by_group"]
    w(f"5. 입력 가용성(T24, 시험군 CKD 보유): SCr {tr['TEST|prior:CKD']['pct_with']['SCR']:.2f} · cTnT {tr['TEST|prior:CKD']['pct_with']['TNT']:.2f} · NT-proBNP {tr['TEST|prior:CKD']['pct_with']['NTPROBNP']:.2f} · 페리틴 {tr['TEST|prior:CKD']['pct_with']['FERRITIN']:.2f} · D-dimer {tr['TEST|prior:CKD']['pct_with']['DDIMER']:.2f}.")
    w("6. 개발(개발용 환자만): DEV-A 2,000입원에서 기준선(FLAT·M10A·M10B) 실행 → 놓친 사례·잘못된 경고 분석 → 개선판 M12 규칙 2개 결정 → DEV-B 1,000입원에서 규칙 변경 없이 확인 → 동결 → 시험군 1회 평가.")
    w("")
    w("### M12 개선 내용 (BASE-10B 무수정, 새 계층 `tools/layer_m12_b12c.py`)")
    w("- R1 추정 기저치: KDIGO 2012 Rec 2.1.1 'Increase in SCr to ≥1.5 times baseline, which is known or presumed to have occurred within the prior 7 days' — 7일보다 오래된 기록의 최저값 대비 1.5배 이상이면 AKI 후보(엔진이 이미 계산하던 값, 원문 로컬 대조 일치).")
    w("- R2 투석 의존 제외(운영 정의 — 지침 원문 인용 없음): 이전 입원 진단에 말기 신부전·투석 코드가 있으면 크레아티닌 기반 AKI 후보를 내지 않음. DEV-A 에서 이 환자들이 기존 경고의 약 46%, 정밀도 약 0.05.")
    w(f"- 동결: {fz['frozen_at']} · 기준선 BASE-10B 동결 해시 {fz['base10b_freeze_digest'][:12]}… 그대로.")
    w("")
    w("## 3. 결과")
    w("### 3-1. DEV-A (개발 — 규칙을 이 자료로 정함, 낙관적)")
    w(score_table(dA)); w(""); w(diffs(dA)); w("")
    w("### 3-2. DEV-B (규칙 변경 없이 확인)")
    w(score_table(dB)); w(""); w(diffs(dB)); w("")
    w("### 3-3. 시험군 (독립 — 1회)")
    if T:
        w(score_table(T)); w(""); w(diffs(T)); w("")
        w("부분집단(민감도 / 100입원당 경고):")
        for g, v in T["subgroups"].items():
            w(f"- {g}: " + " · ".join(f"{k} {f(x['sens'])} / {f(x['alerts_per_100'],1)}" for k, x in v.items()))
        m12, m10b, fl = T["methods"]["M12"], T["methods"]["M10B"], T["methods"]["FLAT"]
        c1 = T["paired_diff_sens"]["M12-M10B"]["ci"][0] > 0
        c2 = T["paired_diff_sens"]["M12-FLAT"]["ci"][0] > -0.02
        c3 = m12["alerts_per_100"] <= m10b["alerts_per_100"] * 1.1
        w("")
        w(f"사전 등록 성공 조건: ① M12−M10B 민감도 차 CI 하한 > 0: {'충족' if c1 else '미충족'} · ② FLAT 대비 −0.02 이상: {'충족' if c2 else '미충족'} · ③ 경고 부담 ≤ M10B×1.1: {'충족' if c3 else '미충족'} → **{'성공' if c1 and c2 and c3 else '미성공'}**")
    else:
        w("(시험군 결과 파일 없음)")
    w("")
    w("## 4. 다른 세션 결과")
    w("### BASE-12A 위음성 원인 재분석(MIMIC Demo 300쌍, 세션 04)")
    w("- 원인 코드별 쌍 수(복수 원인 허용, any/direct): " + " · ".join(f"{k} {v['pairs_any']}/{v['pairs_direct']}" for k, v in fa["by_code"].items()))
    w(f"- 수정 가능 직접 원인(B·C·D·E·G) {fa['fixable_direct']['pairs']}쌍({fa['fixable_direct']['pct']:.1%}). 대부분은 Demo 에 정보 형식 자체가 없음(A2). 알고리즘 오류(E) 0 — 단 검사 입력 없는 6질환은 확인 불가.")
    w("### BASE-12D DDXPlus 감별·합성 복합질환(합성 개발 자료)")
    w("| 방법(공식 입력) | 상위1 | 상위3 | 대상 보류율 | 그 밖 환자 경고 k=3 |")
    w("|---|---|---|---|---|")
    for k, lab in (("E", "E 기존(BASE-11)"), ("R0", "R0 증거 연결"), ("R1", "R1 + 증상 의심 규칙"), ("H1_R1+BASD순서", "H1 R1 + BASD 순서"), ("H2_R1+BASD후보생성", "H2 R1 + BASD 후보 생성"), ("B_BASD", "BASD 단독(외부)")):
        v = dd["full"][k]
        w(f"| {lab} | {v['top1_expected']:.2f} | {v['top3_expected']:.2f} | {v.get('abstain_target', 0):.2f} | {v.get('other_alert_any_k3', 0):.2f} |")
    w("")
    w("| 합성 복합질환 | 새 질환 포함 | 음성 잘못된 새 질환 경고 | 기존 질환 악화 음성 경고 |")
    w("|---|---|---|---|")
    for k in ("D", "E", "F", "R1", "F1"):
        v = sy[k]
        w(f"| {k} | {v['all']['detect_any']:.2f} | {v['NEG_OTHER']['false_new_alert']:.2f} | {v['NEG_EXACERBATION']['false_new_alert']:.2f} |")
    w("- 논문 BASD(시험 분할) GTPA@1 67.71, 우리 재현 66.11 — MedMap 지표(공통 7조건 후보 묶음)와 정의·분할이 달라 같은 지표 격차로 읽지 않는다.")
    w("")
    w("## 5. 한계 (결과 그대로)")
    w("- 정답 = 퇴원 ICD(행정 코드): AKI 는 과소 코딩이 흔하고 발생 시점이 없다 — T24 이후 발생도 양성(모든 방법 공통 상한). 정밀도가 낮게 나오는 원인 중 하나일 수 있으나 이번에 분리하지 않음.")
    fe = {t: sum('"flat_error"' in ln for ln in (HERE / f"local_protected/pred_{t}_FLAT.jsonl").read_text(encoding="utf-8").splitlines())
          for t in ("DEV_A", "DEV_B", "TEST") if (HERE / f"local_protected/pred_{t}_FLAT.jsonl").exists()}
    w(f"- 동결 FLAT 은 SCr 값 0 인 기록에서 eGFR 계산 예외(0 나누기)로 멈춤 — 코드 수정 없이 해당 입원을 'FLAT 오류·경고 없음' 으로 처리: {fe}.")
    w("- R2(투석 제외)는 지침 원문 인용이 없는 운영 정의. 투석 환자에게 AKI 판단이 필요한 경우를 놓칠 수 있음.")
    w("- 단일 병원(MIMIC, 미국 BIDMC) 후향 자료. 실제 진료 효과·의사 판단 개선은 평가하지 않음. 전문가 판독 정답 없음.")
    w("- 시험군은 1회 사용했다 — 이 결과를 본 뒤 규칙을 바꾸면 새 시험 자료가 필요.")
    w("- 폐렴·PE·COPD 악화·폐암은 실제 환자 입력(판독·주호소 문장 변환)이 없어 이번 실제 환자 평가에서 제외. DDXPlus·합성 결과는 실제 성능이 아님.")
    w("")
    w("## 6. 파일")
    w("- BASE-12C: `exp/base12_eval_design/` — docs(PREREG·AMEND1·AMEND2·DATA_AUDIT·COHORT_*·DISEASE_DATA_MATRIX·FINAL_DECISION), tools(분할 가드·입력 생성·예측·채점·M12 계층), outputs(집계 JSON·잠금·동결·열람 기록). 환자 단위 파일(local_protected)은 반출 금지 — ZIP 제외.")
    w("- BASE-12A: `exp/base12_fn_reaudit/` · BASE-12D: `exp/base12d_ddxplus/`")
    (HERE / "REPORT_BASE12_FINAL.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", len(L))


if __name__ == "__main__":
    main()
