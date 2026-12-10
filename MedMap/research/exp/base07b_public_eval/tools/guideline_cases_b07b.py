"""BASE-07B 진료지침 기반 자체 시험 자료 A(시간 단위 AKI, 합성 — 실제 환자 아님). 기대값 = KDIGO AKI 2012 Rec 2.1.1·Table 2(각주 포함) 손 계산(엔진 출력 복사 아님).
기대값 두 가지: EP = 발생 이력 의미(판단 시점까지 7일 안 기준 충족 여부·최대 병기) / CUR = 그 시각 현재 상태 의미(h 에서 끝나는 창).
전문가 검수 없음 → '규칙 일치도'용(독립 전문가 정답 아님). 실행: ~/ai_env/bin/python -I -W ignore tools/guideline_cases_b07b.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b07bpaths as P  # noqa: E402
import kdigo_icu_ref_b07b as A  # noqa: E402
import medmap_icu_b07b as M  # noqa: E402

W = 70.0


def rows(n, creat=None, uo=None, weight=W, rrt=None):
    creat, uo, rrt = creat or {}, uo or {}, rrt or {}
    out, last = [], None
    for h in range(n):
        last = creat.get(h, last)
        out.append({"hour": h, "creat": last, "urineoutput": uo.get(h, 60.0) if uo is not None else None, "weight": weight, "rrt_status": rrt.get(h, 0.0)})
    return out


def uo_low(start, n, mlh):
    return {h: mlh for h in range(start, start + n)}


# (사례, 행, 판단 시각, 기대 EP 병기, 기대 CUR 병기, 근거) — None = 판정 불가
CASES = [
    ("G01_abs_rise_exactly_0_3_in_48h", rows(30, {0: 1.0, 20: 1.3}), 29, 1, 1, "Rec 2.1.1 ≥0.3 within 48h(경계 포함)"),
    ("G02_abs_rise_0_29", rows(30, {0: 1.0, 20: 1.29}), 29, 0, 0, "0.29 <0.3, 1.29 <1.5배"),
    ("G03_rise_0_3_after_49h", rows(60, {0: 1.0, 49: 1.3}), 59, None, None, "두 측정 간격 49h — 그 사이 상승 시점 불명이라 '48h 안 ≥0.3' 결정 불가(v1 기대 EP=0 정정, 1차 결과 보존)"),
    ("G04_ratio_exactly_1_5_in_7d", rows(150, {0: 1.0, 140: 1.5}), 149, 1, 1, "Rec 2.1.1 1.5배(경계 포함), 7일 안"),
    ("G05a_ratio_2_0", rows(40, {0: 1.0, 30: 2.0}), 39, 2, 2, "Table 2 2.0–2.9배 → 2단계"),
    ("G05b_ratio_3_0", rows(40, {0: 1.0, 30: 3.0}), 39, 3, 3, "Table 2 ≥3.0배 → 3단계"),
    ("G06_ge4_with_acute_rise", rows(40, {0: 3.8, 30: 4.1}), 39, 3, 3, "Table 2 SCr ≥4.0 + 급성 상승(0.3/48h)"),
    ("G07_stable_ge4_no_rise", rows(40, {0: 4.2, 30: 4.25}), 39, 0, 0, "Table 2 각주: ≥4.0 은 급성 상승 동반일 때만 — 상승 없음"),
    ("G08a_uo_lt0_5_6h", rows(20, {0: 1.0, 10: 1.0}, uo={**{h: 60.0 for h in range(20)}, **uo_low(14, 6, 28.0)}), 19, 1, 1, "UO <0.5 mL/kg/h ≥6h (70kg·28mL/h=0.4)"),
    ("G08b_uo_lt0_5_5h", rows(20, {0: 1.0, 10: 1.05}, uo={**{h: 60.0 for h in range(20)}, **uo_low(15, 5, 28.0)}), 19, 0, 0, "5h — 미충족(v1 은 크레아티닌 두 값이 같아 측정 1회 처리 → 사례 구성 정정)"),
    ("G09a_uo_lt0_3_24h", rows(30, {0: 1.0, 10: 1.0}, uo={**{h: 60.0 for h in range(30)}, **uo_low(6, 24, 14.0)}), 29, 3, 3, "UO <0.3 ≥24h → 3단계(14mL/h=0.2)"),
    ("G09b_anuria_12h", rows(20, {0: 1.0, 10: 1.0}, uo={**{h: 60.0 for h in range(20)}, **uo_low(8, 12, 0.0)}), 19, 3, 3, "무뇨 ≥12h → 3단계"),
    ("G10_uo_gap_breaks_run", rows(20, {0: 1.0, 10: 1.0}, uo={**{h: 60.0 for h in range(8)}, **uo_low(8, 5, 28.0), 14: 28.0, 15: 28.0, 16: 28.0, 17: 28.0, 18: 28.0, 19: 28.0}), 19, 1, 1,
     "13시 결측 뒤 14–19시 6시간 연속 <0.5 → 충족(결측 앞 구간과 잇지 않음)"),
    ("G11_weight_missing_low_uo", rows(20, {0: 1.0, 10: 1.0}, uo={**{h: 60.0 for h in range(20)}, **uo_low(10, 10, 20.0)}, weight=None), 19, None, None, "체중 없음 → mL/kg/h 계산 불가(크레아티닌 미충족·UO 판정 불가)"),
    ("G12_rrt_started", rows(20, {0: 1.0, 10: 1.1}, rrt={15: 1.0, 16: 1.0}), 19, "AMBIGUOUS", "AMBIGUOUS",
     "지침 해석 차이: Rec 2.1.1 정의는 SCr·UO 만, 신대체요법은 Table 2 병기에만 — 정의 미충족+RRT 단독의 AKI 여부 미정(일치 계산 제외)"),
    ("G13_single_scr_only", rows(5, {0: 2.1}, uo=None), 4, None, None, "크레아티닌 1회·소변량 없음 → 판정 불가"),
    ("G15_recovered_episode", rows(110, {0: 1.0, 10: 1.6, 60: 1.0}), 100, 1, None, "10시 1.6배 AKI → 60시 회복: 발생 이력 1단계 / 현재: 48h 안 측정 1개라 판정 불가(v1 CUR=0 정정) — 창 의미 차이 사례"),
]


def run():
    out = {}
    for name, rs, T, ep, cur, why in CASES:
        a = [x for x in A.stay_stages(rs) if x["hour"] == T][0]["stage"]
        m = M.run_hour(rs, T, "detect")
        out[name] = {"T": T, "expected_episode": ep, "expected_current": cur, "A_current_impl": a, "MedMap": m.get("stage"), "MedMap_label": m.get("label"),
                     "A_match_current": a == cur, "MedMap_match_episode": m.get("stage") == ep, "rationale": why}
    ev = {k: v for k, v in out.items() if v["expected_episode"] != "AMBIGUOUS"}
    s = {"n": len(out), "n_evaluable": len(ev), "ambiguous": sorted(set(out) - set(ev)),
         "A_vs_current_match": sum(v["A_match_current"] for v in ev.values()), "MedMap_vs_episode_match": sum(v["MedMap_match_episode"] for v in ev.values()),
         "expectation_corrections_after_v1": ["G03(EP 0→None)", "G08b(사례 구성)", "G15(CUR 0→None)", "G12(→AMBIGUOUS)"]}
    return out, s


if __name__ == "__main__":
    o, s = run()
    (P.OUT / "guideline_cases_b07b.json").write_text(json.dumps({"summary": s, "cases": o}, ensure_ascii=False, indent=1))
    for k, v in o.items():
        print(f"{k:34s} EP={v['expected_episode']} CUR={v['expected_current']} | A={v['A_current_impl']} {'OK' if v['A_match_current'] else 'XX'} | MedMap={v['MedMap']} {'OK' if v['MedMap_match_episode'] else 'XX'} {str(v['MedMap_label'])[:30]}")
    print(s)
