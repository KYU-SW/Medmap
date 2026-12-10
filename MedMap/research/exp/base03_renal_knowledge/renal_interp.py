"""BASE-03 검사 해석 확장(신기능) — 04A labs.py 와 같은 위치·같은 출력 형식(해석 literal 사건)의 최소 확장. 새 추론 엔진 아님.

왜 확장이 필요한가(기존 구조 감사, mdtemp/timecond.py 머리말): md04 규칙 조건에는 시간·수치 연산이 없고, 04A 해석 계층은 THRESHOLD·LAB_REF·
PERSISTENCE·K_OF_N 만 지원한다. KDIGO AKI 정의의 '48시간 안 변화량', '7일 안 기저치 대비 비율', '체중당 시간당 소변량의 지속'은 기존 종류로 표현할 수 없다.
→ 수치·시간 계산만 여기서 하고, 판단(정의 충족·병기·적용 조건·권고)은 질병 모듈 v2 규칙을 기존 엔진(04B-B0)이 실행한다.

입력: P2.interpret(시간 정책 R2) 결과 기록의 '판단 시점 T 에 유효한' 사건만(record.usable()) — 정정·철회·미래 결과는 이미 걸러져 있다.
출력: (해석 literal 사건 목록, 감사 보고 dict). 사건 상태: PRESENT(충족) / ABSENT(관측 자료로 미충족) / UNCERTAIN(판단 불가, 사유) / UNINTERPRETABLE.
원칙: 기저치를 만들지 않는다(측정값만). 소변량 미확인 ≠ 정상. 단위 불명 값은 쓰지 않고, 그 값 때문에 결론이 바뀔 수 있으면 미충족 대신 UNCERTAIN.
같은 시각 다른 값(충돌)은 구간 [최소, 최대] 로 두고 '모든 선택에서 충족 → PRESENT, 일부에서만 → UNCERTAIN'.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
KNOW = HERE / "knowledge"
EPS = 1e-9
INTERP_VERSION = "renal_interp_b03@0.1.0"
SCR_UNITS = {"mg/dL": 1.0, "mg/dl": 1.0}
UMOL = ("umol/L", "µmol/L", "μmol/L", "umol/l", "µmol/l", "μmol/l")
EGFR_UNITS = ("mL/min/{1.73_m2}", "mL/min/1.73m2", "mL/min/1.73 m2", "ml/min/1.73m2")
ACR_UNITS = ("mg/g", "mg/mmol")


def params() -> dict:
    d = yaml.safe_load((KNOW / "renal_modules_v2.yaml").read_text(encoding="utf-8"))
    aki = next(m for m in d["modules"] if m["module_id"] == "aki_b03")["parameters"]
    ckd = next(e for e in d["extends"] if e["target_module"] == "ckd04a")["parameters"]
    p = {k: v["value"] for k, v in aki.items()}
    p.update({k: v["value"] for k, v in ckd.items()})
    p["assessment_window_d"] = 7          # B03-OPDEF: 판단 시점 기준 최근 7일 안 지표 측정만 '현재 AKI' 평가(정의의 7일 창과 같은 길이)
    p["steady_lookback_d"] = 365          # B03-OPDEF: 비정상 상태 판정 시 비교할 이전 측정 범위
    return p


@dataclass
class Pt:
    t: datetime
    lo: float
    hi: float
    ids: tuple
    avail: datetime | None


@dataclass
class Audit:
    literals: dict = field(default_factory=dict)       # literal → (status, why, parents)
    issues: list = field(default_factory=list)
    baseline: dict = field(default_factory=dict)
    series: dict = field(default_factory=dict)


def _p(e) -> dict:
    return dict(e.provenance or ())


def _avail(e):
    return e.available_at or e.observed_at


def _scr_points(evs, p, audit):
    """크레아티닌 측정 → 시각별 구간(같은 시각 다른 값 = 충돌 구간). 단위 불명·불일치 값은 제외하고 기록."""
    by_t, bad = {}, []
    for e in evs:
        if e.status != "PRESENT" or not isinstance(e.value, (int, float)) or isinstance(e.value, bool) or e.observed_at is None:
            continue
        if e.unit in SCR_UNITS:
            v = float(e.value)
        elif e.unit in UMOL:
            v = float(e.value) / p["umol_per_mg_dl"]
        else:
            bad.append((e.event_id, f"UNIT:{e.unit}"))
            continue
        if not math.isfinite(v) or v <= 0:            # BASE-04 G3 수정: 0·음수·NaN·무한대는 잘못된 값(0 으로 나누기 방지) — 쓰지 않고 기록
            bad.append((e.event_id, f"INVALID_VALUE:{e.value}"))
            continue
        by_t.setdefault(e.observed_at, []).append((v, e))
    pts = []
    for t, xs in sorted(by_t.items()):
        vs = [v for v, _ in xs]
        if max(vs) - min(vs) > EPS:
            audit.issues.append(("SCR_SAME_TIME_CONFLICT", t.isoformat(), [e.event_id for _, e in xs]))
        av = [_avail(e) for _, e in xs if _avail(e)]
        pts.append(Pt(t, min(vs), max(vs), tuple(e.event_id for _, e in xs), max(av) if av else None))
    if bad:
        audit.issues += [("SCR_UNIT_UNUSABLE",) + b for b in bad]
    return pts, bad


def _st(pess, opt):
    return "PRESENT" if pess else ("UNCERTAIN" if opt else "ABSENT")


def scr_criteria(pts, T, p, bad, audit):
    """AKI 크레아티닌 기준(정의·병기). 반환 {literal: (status, why, parents)}."""
    out = {}
    win = T - timedelta(days=p["assessment_window_d"])
    idx = [b for b in pts if b.t >= win]
    if not pts:
        return out
    if len(pts) < 2 or not idx:
        why = "SINGLE_SCR_NO_COMPARISON" if len(pts) < 2 else "NO_SCR_IN_ASSESSMENT_WINDOW"
        for lit in ("aki_scr_rise_ge_0_3_48h", "aki_scr_ge_1_5x_baseline_7d", "aki_scr_stage_ge_2", "aki_scr_stage_ge_3", "aki_scr_ge_4_0"):
            out[lit] = ("UNCERTAIN", why, tuple(i for x in pts for i in x.ids))
        return out
    H, D7 = timedelta(hours=p["scr_abs_rise_window_h"]), timedelta(days=p["scr_ratio_window_d"])
    d_pess = d_opt = False
    d_par = ()
    r_best = {"pess": 0.0, "opt": 0.0}
    r_par, r_old_opt, r_old_par = (), 0.0, ()
    met_idx_pess, met_idx_opt = set(), set()
    has_7d_base = False
    for b in idx:
        prev48 = [a for a in pts if timedelta(0) < b.t - a.t <= H]
        for a in prev48:
            if b.lo - a.hi >= p["scr_abs_rise_mg_dl"] - EPS:
                d_pess, d_par = True, a.ids + b.ids
                met_idx_pess.add(b.t)
            if b.hi - a.lo >= p["scr_abs_rise_mg_dl"] - EPS:
                d_opt = True
                met_idx_opt.add(b.t)
                d_par = d_par or a.ids + b.ids
        prev7 = [a for a in pts if timedelta(0) < b.t - a.t <= D7]
        older = [a for a in pts if b.t - a.t > D7]
        if prev7:
            has_7d_base = True
            base_p, base_o = min(a.hi for a in prev7), min(a.lo for a in prev7)
            rp, ro = b.lo / base_p, b.hi / base_o
            ref = min(prev7, key=lambda a: a.lo)
            audit.baseline[b.t.isoformat()] = {"baseline_event_ids": list(ref.ids), "baseline_mg_dl": [ref.lo, ref.hi], "rule": "LOWEST_MEASURED_WITHIN_7D_BEFORE_INDEX"}
            if rp >= p["scr_ratio_definition"] - EPS:
                met_idx_pess.add(b.t)
            if ro >= p["scr_ratio_definition"] - EPS:
                met_idx_opt.add(b.t)
            if rp > r_best["pess"]:
                r_best["pess"], r_par = rp, ref.ids + b.ids
            r_best["opt"] = max(r_best["opt"], ro)
        if older:
            ro = b.hi / min(a.lo for a in older)
            if ro > r_old_opt:
                r_old_opt, r_old_par = ro, min(older, key=lambda a: a.lo).ids + b.ids
    nb_note = ";UNIT_UNUSABLE_VALUES_PRESENT" if bad else ""
    # 정의 1: 48시간 0.3 상승
    s = _st(d_pess, d_opt)
    if s == "ABSENT" and bad:
        s = "UNCERTAIN"
    if s == "ABSENT" and not any(timedelta(0) < b.t - a.t <= H for b in idx for a in pts):
        s, why = "UNCERTAIN", "NO_PAIR_WITHIN_48H"
    else:
        why = {"PRESENT": "RISE_GE_0_3_WITHIN_48H", "UNCERTAIN": "SAME_TIME_CONFLICT_OR_UNIT", "ABSENT": "OBSERVED_PAIRS_RISE_LT_0_3"}[s] + nb_note
    out["aki_scr_rise_ge_0_3_48h"] = (s, why, d_par or tuple(i for x in idx for i in x.ids))
    # 정의 2: 7일 안 기저치 1.5배
    if has_7d_base:
        s = _st(r_best["pess"] >= p["scr_ratio_definition"] - EPS, r_best["opt"] >= p["scr_ratio_definition"] - EPS)
        why = f"RATIO_PESS={r_best['pess']:.3f}"
        if s == "ABSENT" and r_old_opt >= p["scr_ratio_definition"] - EPS:
            s, why = "UNCERTAIN", why + f";OLDER_BASELINE_RATIO={r_old_opt:.3f}:RISE_TIMING_UNKNOWN"
        if s == "ABSENT" and bad:
            s = "UNCERTAIN"
        out["aki_scr_ge_1_5x_baseline_7d"] = (s, why + nb_note, r_par or r_old_par)
    elif r_old_par:
        s = "UNCERTAIN"
        out["aki_scr_ge_1_5x_baseline_7d"] = (s, f"BASELINE_OLDER_THAN_7D:RATIO={r_old_opt:.3f}:PRESUMPTION_REQUIRED", r_old_par)
    else:
        out["aki_scr_ge_1_5x_baseline_7d"] = ("UNCERTAIN", "NO_MEASURED_BASELINE", tuple(i for x in idx for i in x.ids))
    # 병기(크레아티닌)
    for lit, thr in (("aki_scr_stage_ge_2", p["scr_ratio_stage2"]), ("aki_scr_stage_ge_3", p["scr_ratio_stage3"])):
        if has_7d_base:
            s = _st(r_best["pess"] >= thr - EPS, r_best["opt"] >= thr - EPS)
            if s == "ABSENT" and r_old_opt >= thr - EPS:
                s = "UNCERTAIN"
            out[lit] = (s, f"MAX_RATIO_PESS={r_best['pess']:.3f}", r_par or r_old_par)
        else:
            out[lit] = ("UNCERTAIN" if (r_old_opt >= thr - EPS or not r_old_par) else "ABSENT", "NO_7D_BASELINE", r_old_par)
    g4p = any(b.lo >= p["scr_abs_stage3_mg_dl"] - EPS and b.t in met_idx_pess for b in idx)
    g4o = any(b.hi >= p["scr_abs_stage3_mg_dl"] - EPS and b.t in met_idx_opt for b in idx)
    out["aki_scr_ge_4_0"] = (_st(g4p, g4o), "INDEX_VALUE_GE_4_0_WITH_RISE", tuple(i for b in idx if b.hi >= p["scr_abs_stage3_mg_dl"] - EPS for i in b.ids))
    return out


def steady_state(pts, T, p, crit):
    """scr_not_steady_state: AKI 크레아티닌 기준 충족(PRESENT) → PRESENT. 측정 2개 이상이고 1년 안 이전 값 대비 변화가 정의 수준 미만 → ABSENT. 그 밖 UNCERTAIN."""
    a, r = crit.get("aki_scr_rise_ge_0_3_48h", ("",))[0], crit.get("aki_scr_ge_1_5x_baseline_7d", ("",))[0]
    ids = tuple(i for x in pts for i in x.ids)
    if "PRESENT" in (a, r):
        return ("PRESENT", "AKI_SCR_CRITERION_MET", ids)
    if len(pts) < 2:
        return ("UNCERTAIN", "SINGLE_SCR", ids)
    win = T - timedelta(days=p["assessment_window_d"])
    for b in [x for x in pts if x.t >= win] or pts[-1:]:
        prev = [x for x in pts if timedelta(0) < b.t - x.t <= timedelta(days=p["steady_lookback_d"])]
        if not prev:
            return ("UNCERTAIN", "NO_PRIOR_SCR_WITHIN_LOOKBACK", ids)
        if b.hi / min(x.lo for x in prev) >= p["scr_ratio_definition"] - EPS:
            return ("UNCERTAIN", "RISE_VS_PRIOR_AT_DEFINITION_LEVEL_TIMING_UNKNOWN", ids)
        H = timedelta(hours=p["scr_abs_rise_window_h"])
        if any(b.hi - x.lo >= p["scr_abs_rise_mg_dl"] - EPS for x in prev if b.t - x.t <= H):
            return ("UNCERTAIN", "POSSIBLE_RISE_WITHIN_48H", ids)
    return ("ABSENT", "NO_DEFINITION_LEVEL_CHANGE", ids)


def uo_criteria(uo_evs, wt_evs, T, p, audit):
    """소변량 기준. 사건: RAW:URINE_OUTPUT(value mL, provenance interval_start·interval_end ISO), RAW:BODY_WEIGHT(kg). 자료 없음 → 사건 만들지 않음(보고만)."""
    out = {}
    if not uo_evs:
        audit.issues.append(("UO_NOT_AVAILABLE",))
        return out
    wts = [w for w in wt_evs if w.status == "PRESENT" and isinstance(w.value, (int, float)) and w.unit in ("kg",) and w.value > 0]
    ids = tuple(e.event_id for e in uo_evs)
    lits = ("aki_uo_lt_0_5_6h", "aki_uo_lt_0_5_12h", "aki_uo_lt_0_3_24h", "aki_uo_anuria_12h")
    if not wts:
        audit.issues.append(("WEIGHT_MISSING_UO_NOT_INTERPRETABLE",))
        return {lit: ("UNCERTAIN", "WEIGHT_MISSING", ids) for lit in lits}
    w = max(wts, key=lambda x: (x.observed_at or datetime.min.replace(tzinfo=timezone.utc)))
    kg = float(w.value)
    iv = []
    for e in uo_evs:
        pr = _p(e)
        try:
            s, t = datetime.fromisoformat(pr["interval_start"]), datetime.fromisoformat(pr["interval_end"])
        except (KeyError, ValueError, TypeError):
            audit.issues.append(("UO_INTERVAL_INVALID", e.event_id))
            continue
        if e.status != "PRESENT" or not isinstance(e.value, (int, float)) or e.unit != "mL" or t <= s or t > T or s.tzinfo is None:
            audit.issues.append(("UO_EVENT_UNUSABLE", e.event_id))
            continue
        h = (t - s).total_seconds() / 3600
        iv.append((s, t, float(e.value), float(e.value) / kg / h, e.event_id))
    iv.sort()
    win = T - timedelta(days=p["assessment_window_d"])
    iv = [x for x in iv if x[1] >= win]
    audit.series["urine_output_intervals"] = [(s.isoformat(), t.isoformat(), v, round(r, 4)) for s, t, v, r, _ in iv]
    audit.series["weight_kg"] = (kg, w.event_id)

    def longest(pred):
        best, cur, cur_s, last_t, par, cur_par = 0.0, 0.0, None, None, (), []
        for s, t, v, r, eid in iv:
            if pred(v, r) and (last_t == s or cur_s is None):
                cur_s = cur_s or s
                cur_par.append(eid)
                cur = (t - cur_s).total_seconds() / 3600
            elif pred(v, r):
                cur_s, cur_par = s, [eid]
                cur = (t - s).total_seconds() / 3600
            else:
                cur_s, cur, cur_par = None, 0.0, []
            if cur > best:
                best, par = cur, tuple(cur_par)
            last_t = t
        return best, par

    cov, _ = longest(lambda v, r: True)
    for lit, rate, hours, anuria in (("aki_uo_lt_0_5_6h", p["uo_rate_ml_kg_h"], p["uo_hours_stage1"], False),
                                     ("aki_uo_lt_0_5_12h", p["uo_rate_ml_kg_h"], p["uo_hours_stage2"], False),
                                     ("aki_uo_lt_0_3_24h", p["uo_rate_stage3_ml_kg_h"], p["uo_hours_stage3"], False),
                                     ("aki_uo_anuria_12h", None, p["anuria_hours_stage3"], True)):
        d, par = longest((lambda v, r: v <= EPS) if anuria else (lambda v, r, rate=rate: r < rate - EPS))
        if d >= hours - EPS:
            out[lit] = ("PRESENT", f"SPAN_H={d:.2f};WEIGHT_KG={kg}", par + (w.event_id,))
        elif cov >= hours - EPS:
            out[lit] = ("ABSENT", f"COVERED_H={cov:.2f};LONGEST_QUALIFYING_H={d:.2f}", ids + (w.event_id,))
        else:
            out[lit] = ("UNCERTAIN", f"CONTIGUOUS_RECORD_H={cov:.2f}<{hours}", ids + (w.event_id,))
    return out


def _latest(evs):
    xs = [e for e in evs if e.status == "PRESENT" and isinstance(e.value, (int, float)) and e.observed_at]
    return max(xs, key=lambda e: (e.observed_at, e.event_id)) if xs else None


def _cat(v, cats):
    for k, (lo, hi) in cats.items():
        if (lo is None or v >= lo - EPS) and (hi is None or v < hi - EPS):
            return k
    return None


def _persist(evs, test, days):
    """test(e) 는 사건 전체를 받는다(BASE-04 G2 수정: 이전에는 값만 받아 UACR mg/g·mg/mmol 을 최신 단위 하나의 숫자 기준으로 비교).
    test 가 None 을 돌려주면(단위 불명 등) 그 지점에서 연속이 끊긴다(지속을 가정하지 않음)."""
    xs = sorted([e for e in evs if e.status == "PRESENT" and isinstance(e.value, (int, float)) and e.observed_at], key=lambda e: e.observed_at)
    if not xs or not test(xs[-1]):
        return None
    i = len(xs) - 1
    while i - 1 >= 0 and test(xs[i - 1]):
        i -= 1
    return (xs[-1].observed_at - xs[i].observed_at).days >= days


def _acr_abnormal(e):
    """ACR ≥30 mg/g 또는 ≥3 mg/mmol(KDIGO 2024 pdf 11·PP 1.3.1.2) — 각 값의 자기 단위 기준. 다른 단위 → None."""
    if e.unit in ("mg/g", "mg/g{creat}"):
        return e.value >= 30 - EPS
    if e.unit == "mg/mmol":
        return e.value >= 3 - EPS
    return None


def select_egfr(egfr_evs, audit=None):
    """BASE-04 G1 수정: eGFR 후보(검사실 보고·계산) 중 해석 가능한 값의 관측 시각(계산값 = 원 크레아티닌 채취 시각)이 가장 최근인 것.
    계산값이라는 이유로 우선하지 않고, 최신이라도 해석 불가(단위 불일치)면 쓰지 않는다. 같은 시각 후보가 여럿이면 범주가 같을 때만 선택, 다르면 충돌(None).
    반환 (선택 사건 | None, 사유, 후보 목록)."""
    ok = [e for e in egfr_evs if e.status == "PRESENT" and isinstance(e.value, (int, float)) and not isinstance(e.value, bool) and e.observed_at
          and e.unit in EGFR_UNITS and math.isfinite(e.value) and e.value >= 0]
    cand = [(e.event_id, "CALCULATED" if _p(e).get("derived") else "REPORTED", e.value, e.observed_at.isoformat(), _p(e).get("method") or _p(e).get("derived")) for e in ok]
    bad = [e.event_id for e in egfr_evs if e not in ok]
    if not ok:
        return None, ("NO_INTERPRETABLE_EGFR" + (f":UNUSABLE={len(bad)}" if bad else "")), cand
    t = max(e.observed_at for e in ok)
    top = sorted([e for e in ok if e.observed_at == t], key=lambda e: e.event_id)
    if len(top) == 1:
        e = top[0]
        return e, f"LATEST_INTERPRETABLE:{'CALCULATED' if _p(e).get('derived') else 'REPORTED'}", cand
    cats = {_cat(e.value, PARAMS_CACHE["gfr_categories"]) for e in top}
    if len(cats) == 1:
        return top[0], f"SAME_TIME_{len(top)}_SOURCES_SAME_CATEGORY", cand
    if audit is not None:
        audit.issues.append(("EGFR_SAME_TIME_CATEGORY_CONFLICT", sorted(cats), [e.event_id for e in top]))
    return None, f"SAME_TIME_CATEGORY_CONFLICT:{sorted(cats)}", cand


PARAMS_CACHE = {}


def ckd_literals(egfr_evs, acr_evs, p, audit, newest_scr_t=None):
    """newest_scr_t: 판단 시점에 가용한 가장 최근 크레아티닌 측정 시각. 그보다 오래된 eGFR 만 있으면(예: μmol/L 결과는 기존 계산기가 eGFR 을 만들지 않음)
    eGFR 범주를 최신 값으로 쓰지 않고 UNCERTAIN(NEWER_SCR_WITHOUT_EGFR)."""
    out = {}
    calc = [e for e in egfr_evs if _p(e).get("derived")]
    rep = [e for e in egfr_evs if not _p(e).get("derived")]
    lc, lr = _latest(calc), _latest(rep)
    PARAMS_CACHE.setdefault("gfr_categories", p["gfr_categories"])
    use, sel_why, cands = select_egfr(egfr_evs, audit)           # BASE-04 G1(이전: use = lc or lr — 계산값 무조건 우선)
    audit.series["egfr_selection"] = {"selected": use.event_id if use else None, "reason": sel_why, "candidates": cands}
    conflict = use is None and sel_why.startswith("SAME_TIME_CATEGORY_CONFLICT")
    if conflict:
        for g in p["gfr_categories"]:
            out[f"egfr_cat_{g}"] = ("UNCERTAIN", sel_why, tuple(c[0] for c in cands))
        out["egfr_latest_lt_60"] = ("UNCERTAIN", sel_why, tuple(c[0] for c in cands))
    if lc and lr:
        cc, cr = _cat(lc.value, p["gfr_categories"]), _cat(lr.value, p["gfr_categories"])
        audit.series["egfr_reported_vs_calculated"] = {"calculated": [lc.value, cc, lc.event_id], "reported": [lr.value, cr, lr.event_id, _p(lr).get("method")]}
        if cc != cr:
            audit.issues.append(("EGFR_CATEGORY_REPORTED_VS_CALCULATED_DIFFER", cc, cr))
    stale = use is not None and newest_scr_t is not None and use.observed_at < newest_scr_t
    if stale:
        audit.issues.append(("NEWER_SCR_WITHOUT_EGFR", use.observed_at.isoformat(), newest_scr_t.isoformat()))
        for g in p["gfr_categories"]:
            out[f"egfr_cat_{g}"] = ("UNCERTAIN", "NEWER_SCR_WITHOUT_EGFR", (use.event_id,))
        out["egfr_latest_lt_60"] = ("UNCERTAIN", "NEWER_SCR_WITHOUT_EGFR", (use.event_id,))
    elif use is not None:
        if use.unit not in EGFR_UNITS:
            for g in p["gfr_categories"]:
                out[f"egfr_cat_{g}"] = ("UNINTERPRETABLE", f"UNIT:{use.unit}", (use.event_id,))
            out["egfr_latest_lt_60"] = ("UNINTERPRETABLE", f"UNIT:{use.unit}", (use.event_id,))
        else:
            c = _cat(use.value, p["gfr_categories"])
            src = ("CALCULATED_CKD_EPI_2021" if use in calc else "REPORTED") + f":{sel_why}"
            for g in p["gfr_categories"]:
                out[f"egfr_cat_{g}"] = ("PRESENT" if g == c else "ABSENT", f"LATEST={use.value}:{src}", (use.event_id,))
            out["egfr_latest_lt_60"] = ("PRESENT" if use.value < 60 - EPS else "ABSENT", f"LATEST={use.value}:{src}", (use.event_id,))
    la = _latest(acr_evs)
    acr_bad = False
    if la is not None:
        if la.unit == "mg/g":
            cats = p["acr_categories_mg_g"]
        elif la.unit == "mg/mmol":
            cats = p["acr_categories_mg_mmol"]
        else:
            cats, acr_bad = None, True
        for a in ("A1", "A2", "A3"):
            if cats is None:
                out[f"acr_cat_{a}"] = ("UNINTERPRETABLE", f"UNIT:{la.unit}", (la.event_id,))
            else:
                c = _cat_acr(la.value, cats)
                out[f"acr_cat_{a}"] = ("PRESENT" if a == c else "ABSENT", f"LATEST={la.value}{la.unit}", (la.event_id,))
    # 만성성 미입증 이상(PP 1.1.3.2)
    eg_ab = use is not None and not stale and use.unit in EGFR_UNITS and use.value < 60 - EPS
    eg_chronic = _persist([e for e in egfr_evs if e.unit in EGFR_UNITS], lambda e: e.value < 60 - EPS, p["chronicity_days"]) if eg_ab else None
    ac_ab = la is not None and not acr_bad and bool(_acr_abnormal(la))      # BASE-04 G2: 단위별 기준(이전: 최신 단위 하나의 숫자 기준)
    ac_chronic = _persist(acr_evs, _acr_abnormal, p["chronicity_days"]) if ac_ab else None
    if eg_ab or ac_ab:
        unproven = (eg_ab and not eg_chronic) or (ac_ab and not ac_chronic)
        proven = (eg_ab and eg_chronic) or (ac_ab and ac_chronic)
        out["kidney_marker_abnormal_chronicity_unproven"] = ("PRESENT" if unproven and not proven else "ABSENT",
                                                             f"EGFR_ABN={eg_ab}:CHRONIC={eg_chronic};ACR_ABN={ac_ab}:CHRONIC={ac_chronic}",
                                                             tuple(e.event_id for e in (use, la) if e is not None))
    elif stale:
        out["kidney_marker_abnormal_chronicity_unproven"] = ("UNCERTAIN", "NEWER_SCR_WITHOUT_EGFR", (use.event_id,))
    elif use is not None or la is not None:
        out["kidney_marker_abnormal_chronicity_unproven"] = ("ABSENT", "NO_ABNORMAL_LATEST_MARKER", tuple(e.event_id for e in (use, la) if e is not None))
    return out


def _cat_acr(v, cats):
    """알부민뇨: A1 < 하한, A2 [30, 300] 포함(표 '30–300'), A3 > 300(표 '>300')."""
    a2lo, a2hi = cats["A2"]
    if v < a2lo - EPS:
        return "A1"
    if v <= a2hi + EPS:
        return "A2"
    return "A3"


def interpret(rv, T, p: dict | None = None):
    """rv: P2.interpret 결과(TemporalRecord). 반환 (추가 사건 목록, 감사 dict)."""
    from md04.patient import Event
    p = p or params()
    audit = Audit()
    usable = [e for e in rv.usable() if e.kind in ("LAB", "VITAL")]
    by = {}
    for e in usable:
        by.setdefault(e.concept, []).append(e)
    scr = by.get("RAW:CREATININE", [])
    pts, bad = _scr_points(scr, p, audit)
    audit.series["scr_points"] = [(x.t.isoformat(), x.lo, x.hi, list(x.ids)) for x in pts]
    lit = {}
    lit.update(scr_criteria(pts, T, p, bad, audit))
    if pts:
        lit["scr_not_steady_state"] = steady_state(pts, T, p, lit)
    lit["scr_result_available"] = ("PRESENT" if pts else "ABSENT", f"N_SCR={len(pts)}", tuple(i for x in pts for i in x.ids))
    lit.update(uo_criteria(by.get("RAW:URINE_OUTPUT", []), by.get("RAW:BODY_WEIGHT", []), T, p, audit))
    acr = by.get("RAW:UACR", [])
    lit.update(ckd_literals(by.get("RAW:EGFR", []), acr, p, audit, newest_scr_t=pts[-1].t if pts else None))
    lit["uacr_result_available"] = ("PRESENT" if any(e.status == "PRESENT" for e in acr) else "ABSENT", f"N_UACR={len(acr)}", tuple(e.event_id for e in acr))
    src_av = {e.event_id: _avail(e) for e in rv.events}
    out = []
    for name, (st, why, par) in sorted(lit.items()):
        av = [src_av.get(i) for i in par if src_av.get(i) is not None]
        av = max(av) if av else T
        if av > T:
            av = T
        out.append(Event(f"B03:{name}", rv.patient_id, name, st, kind="LAB", observed_at=None, available_at=av,
                         provenance=(("b03_interp", INTERP_VERSION), ("parents", ",".join(par)), ("why", why))))
        audit.literals[name] = (st, why, list(par))
    return out, audit
