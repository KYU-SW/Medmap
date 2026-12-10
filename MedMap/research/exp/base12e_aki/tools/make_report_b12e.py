"""BASE-12E E1~E7 통합 실행 보고서 — 숫자는 outputs/*.json 에서 생성."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
J = lambda p: json.loads((HERE / p).read_text(encoding="utf-8"))  # noqa: E731
e12, e6, e7 = J("outputs/e1_e2_log.json"), J("outputs/e6_operating_points.json"), J("outputs/e7_devB_check.json")
sel, sc, vd = e6["selection"], e7["success"], e7["verdict"]
NAMES = {"FLAT|x|1.5": "FLAT(θ1.5)", "M10B|confirm": "M10B(확정 단계 — 동작점 규칙 선택)", "R1|iii_min|3.0": "R1만(M10B 의심∪R1 최저값 θ3.0)", "R1R2x|iii_min|1.5": "R1+R2제외(θ1.5)",
         "M12E|iii_min|3.0": "**M12E**(B11F∪R1 θ3.0, 투석 표시)", "M10A": "M10A 확정", "R2x": "R2 제외만(M10B 의심 − 투석)", "R2show": "R2 표시(= M10B 의심 단계)",
         "B11F": "B11F(BASE-11 + 기존 질환 입력)", "R1R2x|iv_engine|1.5": "BASE-12C M12 재현(엔진 비율 θ1.5 + 투석 제외)"}
L = []
w = L.append


def row(lab, t):
    a, i, b, u, d = t["kdigo_a"], t["icd"], t["kdigo_b"], t["uo_a_icu"], t["dialysis"]
    f = lambda x: "—" if x is None else f"{x:.3f}"  # noqa: E731
    return f"| {NAMES.get(lab, lab)} | {f(a['sens'])} | {f(a['ppv'])} | {a['alerts_per_100']:.1f} | {f(i['sens'])} / {f(i['ppv'])} | {f(b['sens'])} | {f(u['sens'])} | {f(d['sens'])} |"


w("# BASE-12E E1~E7 통합 실행 보고서 (DEV2 만 — TEST2 미개봉)")
w("")
w(f"작성 {datetime.now().astimezone():%Y-%m-%d %H:%M}. 사전 등록 PREREG_B12E(동결 17:26) + AMEND1(E1 전, 해시 기록). 숫자는 `outputs/e1_e2_log.json`·`e6_operating_points.json`·`e7_devB_check.json` 에서 생성.")
w("")
w(f"## 판정: **TEST2 진행 불가** — DEV2-B 사전 등록 성공 조건 ① {'충족' if vd['c1'] else '미충족'} · ② {'충족' if vd['c2'] else '미충족'} · ③ {'충족' if vd['c3'] else '**미충족**'} · ④ {'충족' if vd['c4'] else '미충족'}")
w("")
w("## 1. 단계별 기록")
w("| 단계 | 실행 | 이유 | 입력 → 출력 | 검증 | 발견한 오류 | 다음 진행 |")
w("|---|---|---|---|---|---|---|")
E1 = e12["E1"]
w(f"| 사전 점검 | 사전 등록 해시 대조 · 빠진 기준 AMEND1 기록 | 결과 전 판정 기준 고정 | PREREG 4개 파일 해시 → 전부 일치 · AMEND1 해시 c14c4d9a… | 일치 | ④ 기준 정답·동점·단계·가용 시각 미정 → AMEND1 | 가능 |")
w(f"| E1 | 환자 단위 DEV2-A/B 분할(해시 'B12E-DEV') + 표본 상한(A 6,000·B 3,000, 해시 순) | BASE-12C 입원 단위 분할 문제 수정 | DEV2 적격 {E1['dev2_eligible_admissions']:,}입원·{E1['dev2_eligible_subjects']:,}명 → A {E1['selected']['A']['admissions']:,}입원/{E1['selected']['A']['subjects']:,}명 · B {E1['selected']['B']['admissions']:,}/{E1['selected']['B']['subjects']:,} | A∩B 환자 {E1['subject_overlap_A_B']} · TEST2 {E1['test2_overlap']} · TEST {E1['test_overlap']} | 없음 | 가능 |")
E2 = e12["E2"]
w(f"| E2 | T 시점 입력(검사 SCr 2항목 포함·값 ≤0 제외) + known_conditions(이전 퇴원 진단) + 투석 표지(이전 진단·poe 투석 주문 ≤T) | 기존 질환 직접 입력 | A: SCr 입력 {E2['A']['with_scr_input']:,} · CKD {E2['A']['known_ckd']:,} · HF {E2['A']['known_hf']:,} · 투석 {E2['A']['dialysis_flag']:,}(주문만 {E2['A']['dialysis_order_le_T_only']}) | 입력 파일엔 T 이후 자료 없음(저장 시각·채취 시각 ≤T 필터) | 1차 실행: 소변량 표 숫자 형식 오류로 중단(파일 미생성) → 형식 지정 후 재실행 | 가능 |")
w("| E3 | 정답 생성(R-ICD · R-KDIGO-SCr 입원 전체 · R-KDIGO-UO ICU) — 입력과 다른 파일 | 정답 분리 | `ref_kdigo_{A,B}` · 원문 인용 `kdigo_quotes_b12e.json` | 예측 실행기는 정답 파일 열람 시 차단(감사 훅) | **소변량 시각 오류**(polars 열 순서 가정 → 시각에 itemid, UO 양성 0) → 오류판 `_bugUO` 보존, 소변량만 열 이름으로 재생성. SCr 정답·입력 영향 없음 | 가능 |")
w("| E4 | 엔진 1회 실행으로 M10A·M10B·B11E·B11F(known_conditions)·엔진 비율 기록 | 같은 입력·같은 판단 시점 | A 6,000 · B 3,000 예측 | BASE-10B·11 동결 대조 통과 후 실행 · 시험 실행 40건 별도 파일 | 없음 | 가능 |")
w(f"| E5·E6 | 방법별 단계·R1 기저치 4정의 비교, 동작점 고정(DEV2-A) | 사전 규칙 적용 | 선택: R1 정의 **{sel['r1_def']}** · FLAT {sel['FLAT']} · M10B {sel['M10B']} · M12E {sel['M12E']} | 선택 파일 재작성 금지(존재 시 중단) | **설계 문제**: M10B 의심 단계가 28.1건 > 25 → 규칙상 '확정' 단계(16.3건) 선택, M12E 는 모든 단계 25 초과 → 최소 31.9건 — ③ 이 구조적으로 불리 | 규칙대로 E7 |")
w(f"| E7 | DEV2-B 에 고정값 적용·성공 조건 | 동결 전 확인 | ① {sc['c1_M12E_minus_M10B']['diff']:+.3f} {sc['c1_M12E_minus_M10B']['ci']} · ② {sc['c2_M12E_minus_FLAT']['diff']:+.3f} {sc['c2_M12E_minus_FLAT']['ci']} · ③ 경고 비 {sc['c3_burden_ratio']:.2f} · ④ 투석 양성 {sc['c4_dialysis']['pos']} 차 {sc['c4_dialysis']['diff']:+.3f} {sc['c4_dialysis']['ci']} | 환자 군집 붓스트랩 2,000 | ③ 미충족 | **TEST2 불가** |")
w("")
w("## 2. 방법별 성능 비교 (DEV2-B, 고정 동작점)")
w("| 방법 | KDIGO-SCr(a) 민감도 | 정밀도 | 100입원당 경고 | ICD 민감도/정밀도 | KDIGO(b) T 이후 발생 | UO(a) ICU | 투석 부분집단 (a) |")
w("|---|---|---|---|---|---|---|---|")
for lab, t in e7["table"].items():
    w(row(lab, t))
w("")
w("DEV2-A 표(선택에 쓴 자료)는 `outputs/e6_operating_points.json` devA_table.")
w("")
w("## 3. R1·R2 개별 기여 (DEV2-B, 같은 R1 정의·θ — 사후 분해, KDIGO-SCr(a))")
w("| 구성 | 민감도 | 100입원당 경고 | 정밀도 |")
w("|---|---|---|---|")
for k, v in e7["decomposition_same_theta"].items():
    w(f"| {k} | {v['sens']:.3f} | {v['alerts_per_100']:.1f} | {v['ppv']:.3f} |")
d = e7["decomposition_same_theta"]
w("")
w(f"- R1(최저값 기저, θ3.0): M10B 의심 대비 {d['R1only']['sens']-d['M10B']['sens']:+.3f}, 경고 {d['R1only']['alerts_per_100']-d['M10B']['alerts_per_100']:+.1f}.")
w(f"- 기존 질환 입력 + BASE-11 수정 계층(B11F): {d['B11F']['sens']-d['M10B']['sens']:+.3f}, 경고 {d['B11F']['alerts_per_100']-d['M10B']['alerts_per_100']:+.1f}.")
w(f"- R2 제외: {d['R2x_only']['sens']-d['M10B']['sens']:+.3f}(경고 {d['R2x_only']['alerts_per_100']-d['M10B']['alerts_per_100']:+.1f}) — KDIGO-SCr 정답에서는 투석 환자 다수가 '양성'(SCr 변동)이라 제외 시 크게 손해. 다만 투석 환자의 SCr 기반 정답 자체가 신뢰하기 어렵다(§4).")
w("- R2 표시: 경고·탐지가 M10B 와 같고 투석 칸만 별도 표시.")
w("")
w("## 4. KDIGO 정답 구성 검증")
w("- 원문 대조(`outputs/kdigo_quotes_b12e.json`): Rec 2.1.1 세 기준 · 'lowest SCr obtained during a hospitalization … should be used'. 기저 = min(입원 전 7–365일 중앙값, 입원 전체 최저값).")
w("- 정답(a)·(b) 발생 시각 분리 — (b) 는 T 이후 자료만 반영되어 입력과 독립.")
w(f"- **순환 확인**: (a) 정답에서 FLAT 정밀도 {e7['table']['FLAT|x|1.5']['kdigo_a']['ppv']:.2f}·M10A {e7['table']['M10A']['kdigo_a']['ppv']:.2f} — T 이전 SCr 로 같은 기준을 계산하는 방법이 정답과 거의 같다(사전 등록에서 예고한 위험). (a) 민감도의 우열은 '정답 계산을 얼마나 닮았나'를 많이 반영한다.")
w("- 투석 환자: SCr 변동이 커서 KDIGO-SCr 양성이 흔함 — 이 부분집단의 정답 신뢰도는 낮다(④ 해석 주의).")
w("- 소변량 정답: ICU·체중 있는 입원만(DEV2-B 321) · 체중은 외래 기록이라 시점 불일치 — 보조.")
w("")
w("## 5. 기존 질환 정보 입력 검증")
w(f"- 요청에 `known_conditions`(이전 퇴원 진단에서 CKD·HF·T2D·COPD) 포함 — DEV2-A CKD {E2['A']['known_ckd']:,}·HF {E2['A']['known_hf']:,}. BASE-11 combo 출력의 기존 질환 목록에 반영됨(E4 기록 b11f_existing). 현재 입원 진단은 쓰지 않음.")
w("- BASE-10B 경로(M10A·M10B)는 known_conditions 를 받지 않는 계약이라 같은 요청에서 그 키를 빼고 실행 — 같은 검사 입력, 기존 질환 정보만 차이.")
w("")
w("## 6. DEV2-A/B 독립성")
w(f"- 환자 단위 해시 분할, A∩B 환자 {E1['subject_overlap_A_B']}. TEST2·TEST 겹침 0. (BASE-12C 의 191명 중복 문제 해소)")
w("")
w("## 7. M12E 동결 기록")
w("- 상태: **TEST2 비적격** — DEV2-B 성공 조건 ③ 미충족. 선택값은 `outputs/e6_operating_points.json`(재선택 금지), 판정은 `e7_devB_check.json`, 해시 `outputs/freeze_m12e_b12e.json`.")
w("")
w("## 8. TEST2 실행 가능 여부")
w("- **불가.** 사전 규칙에서 M10B 동작점이 '확정' 단계(16 건/100)로 선택되어 M12E(31 건/100)와 경고량 비가 1.9 — ③(≤1.1) 미충족.")
w("- 원인은 성능보다 **동작점 규칙 설계**(AMEND1 §4: 기반 방법 단계가 25 를 넘으면 낮은 단계로 내려감, M12E 는 기반 후보를 줄일 수 없음)다. 이 결과를 본 뒤 규칙을 바꾸면 사후 조정이므로, 바꾸려면 새 변경(AMEND2)으로 기록하고 DEV2 에서 다시 확인한 뒤에만 TEST2 를 고려해야 한다.")
w(f"- 참고(사후, 판정에 쓰지 않음): 같은 의심 단계끼리(M10B 의심 {d['M10B']['alerts_per_100']:.1f}건 vs M12E {d['M12E']['alerts_per_100']:.1f}건, 경고 비 {d['M12E']['alerts_per_100']/d['M10B']['alerts_per_100']:.2f}) 민감도 {d['M10B']['sens']:.3f} → {d['M12E']['sens']:.3f}.")
(HERE / "docs/EXEC_REPORT_B12E.md").write_text("\n".join(L) + "\n", encoding="utf-8")
fz = {"created_at": datetime.now().astimezone().isoformat(), "status": "NOT_ELIGIBLE_FOR_TEST2", "reason": "DEV2-B 성공 조건 ③ 미충족", "verdict": vd,
      "files": {p: hashlib.sha256((HERE / p).read_bytes()).hexdigest() for p in ("tools/e123_build_b12e.py", "tools/e3_kdigo_ref_b12e.py", "tools/e3_fix_uo_b12e.py", "tools/e4_predict_b12e.py",
                                                                              "tools/e567_eval_b12e.py", "outputs/e6_operating_points.json", "outputs/e7_devB_check.json", "docs/PREREG_B12E_AMEND1.md")},
      "test2_opened": False}
p = HERE / "outputs/freeze_m12e_b12e.json"
if not p.exists():
    p.write_text(json.dumps(fz, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok")
