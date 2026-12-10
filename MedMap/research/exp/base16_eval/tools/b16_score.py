"""BASE-16 트랙 B·F 채점 — 판단 검증(같은 오경고율·같은 경고량) · 정답 질환 제시 · 질문 효율(같은 질문 수·같은 성능까지 질문 수)
· 자동 종료 · 실시간 단계 분석 · BASD 공정 비교(실제 추가 질문 재집계 · 공통 경고 규칙) · 지식 지원 하위집합 (2026-12-04, 77회차).
문턱·종료 기준·목표 성능은 모두 DEV 에서만 정한다. EVAL16 은 적용만.
출력: outputs/b16/score_b16.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
OUTD = HERE / "outputs" / "b16"
EXT = Path.home() / "medmap_b11_external"
QS = list(range(11))
TARGET_FA = 0.10
BUDGETS = [5, 10, 15, 20, 25, 30, 40, 45, 50, 60]
BASD_L = [1, 2, 3, 5, 7, 10, 30]
SEED = 7


def load(name):
    rows = {}
    for ph in ("1", "2"):
        f = OUTD / f"pred_{name}_P{ph}.jsonl"
        if not f.exists():
            continue
        for x in f.read_text().splitlines():
            o = json.loads(x)
            rows.setdefault(o["i"], {}).update(o)
    return [rows[k] for k in sorted(rows)]


def step(r, pol, q):
    st = r[pol]
    return st[min(q, len(st) - 1)]


def policies(rows):
    skip = {"i", "type", "H", "Hi", "truth", "ti"}
    return [k for k in rows[0] if k not in skip]


def kappas(dev, pol):
    return {q: float(np.quantile([step(r, pol, q)["s"] for r in dev if r["type"] == "CORRECT"], 1 - TARGET_FA)) for q in QS}


def judge(rows, pol, q, k):
    cor = [r for r in rows if r["type"] == "CORRECT"]
    wr = [r for r in rows if r["type"] == "WRONG"]
    al = lambda r: step(r, pol, q)["s"] > k
    n_al = sum(al(r) for r in rows)
    tp = sum(al(r) for r in wr)
    return {"detect_wrong": tp / len(wr), "unnecessary_alert_on_correct": sum(al(r) for r in cor) / len(cor),
            "alerts_per_100": 100 * n_al / len(rows), "alert_precision": (tp / n_al) if n_al else None,
            "correct_to_truth": sum(al(r) and step(r, pol, q)["alt"] == r["ti"] for r in wr) / len(wr),
            "truth_in_top3_on_wrong": sum(r["ti"] in step(r, pol, q)["top5"][:3] for r in wr) / len(wr)}


def auroc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    allv = np.concatenate([pos, neg])
    ranks = allv.argsort().argsort() + 1.0
    # 동점 평균 순위
    from scipy.stats import rankdata
    ranks = rankdata(allv)
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def budget_curve(rows, pol, q):
    """같은 경고량: 점수 s 순위 상위 b% 에 경고(정답 미사용) → 잘못된 판단 탐지율·정답 제시율."""
    s = np.array([step(r, pol, q)["s"] for r in rows])
    wr = np.array([r["type"] == "WRONG" for r in rows])
    fix = np.array([step(r, pol, q)["alt"] == r["ti"] for r in rows])
    order = np.argsort(-s, kind="stable")
    out = {}
    for b in BUDGETS:
        m = np.zeros(len(rows), bool)
        m[order[:int(round(len(rows) * b / 100))]] = True
        out[b] = {"detect_wrong": float((m & wr).sum() / wr.sum()), "unnecessary_alert_on_correct": float((m & ~wr).sum() / (~wr).sum()),
                  "correct_to_truth": float((m & wr & fix).sum() / wr.sum())}
    return out


def dx_acc(rows, pol, q):
    """진단 성능: 모델 1위·상위 3 정답률 + MedMap 시스템 답(경고면 대안, 아니면 의사 판단) 정답률은 judge 와 별도(sys_acc)."""
    return {"model_top1": float(np.mean([step(r, pol, q)["top5"][0] == r["ti"] for r in rows])),
            "model_top3": float(np.mean([r["ti"] in step(r, pol, q)["top5"][:3] for r in rows]))}


def sys_acc(rows, pol, q, k):
    return float(np.mean([(step(r, pol, q)["alt"] if step(r, pol, q)["s"] > k else r["Hi"]) == r["ti"] for r in rows]))


def basd(name, L, rows):
    f = EXT / f"basd_capture_b16_{name}_L{L}.npz"
    if not f.exists():
        return None
    z = np.load(f)
    pk = [str(x) for x in z["patho_keys"]]
    final, true, inq = np.array(z["final"]), np.array(z["true"]), np.array(z["inquired"])
    added = inq.sum(1) - 1                                      # 첫 증상(초기 정보)은 문의 항목에 포함돼 있음 → 실제 추가 질문 = 합 − 1
    return {"pk": pk, "final": final, "true": true, "added": added}


def basd_metrics(b, rows, kap=None):
    pk = b["pk"]
    idx = [r["i"] for r in rows]
    assert all(pk[int(b["true"][i])] == r["truth"] for i, r in zip(idx, rows)), "BASD 정답 순서 불일치"
    P = b["final"][idx]
    top = np.argsort(-P, 1)
    top1 = [pk[t[0]] for t in top]
    top3 = [[pk[x] for x in t[:3]] for t in top]
    Hn = [r["H"] for r in rows]
    hi = [pk.index(h) for h in Hn]
    eps = 1e-12
    alt = [max((j for j in range(len(pk)) if j != h), key=lambda j: P[n, j]) for n, h in enumerate(hi)]
    s = np.array([np.log(P[n, a] + eps) - np.log(P[n, h] + eps) for n, (a, h) in enumerate(zip(alt, hi))])
    wr = np.array([r["type"] == "WRONG" for r in rows])
    out = {"top1_acc": float(np.mean([t == r["truth"] for t, r in zip(top1, rows)])),
           "top3_acc": float(np.mean([r["truth"] in t for t, r in zip(top3, rows)])),
           "added_q_mean": float(b["added"][idx].mean()), "added_q_median": float(np.median(b["added"][idx])),
           "added_q_dist": {int(k): int(v) for k, v in zip(*np.unique(b["added"][idx], return_counts=True))},
           "orig_rule_unnecessary_alert": float(np.mean([t != h for t, h, w in zip(top1, Hn, wr) if not w])),
           "orig_rule_detect_wrong": float(np.mean([t != h for t, h, w in zip(top1, Hn, wr) if w]))}
    out["_s"] = s
    out["_alt"] = [pk[a] for a in alt]
    if kap is not None:
        al = s > kap
        out["common_rule"] = {"kappa_DEV": kap, "detect_wrong": float(al[wr].mean()), "unnecessary_alert_on_correct": float(al[~wr].mean()),
                              "alerts_per_100": float(100 * al.mean()),
                              "correct_to_truth": float(np.mean([a and alt_ == r["truth"] for a, alt_, r, w in zip(al, out["_alt"], rows, wr) if w]))}
    return out


def boot(a, b, rng, n=2000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ii = rng.integers(0, len(a), (n, len(a)))
    d = (a[ii] - b[ii]).mean(1)
    return {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}


def main():
    dev, ev = load("DEV"), load("EVAL16")
    pols = [p for p in policies(dev) if p in ev[0]]
    rng = np.random.default_rng(SEED)
    res = {"data": "DDXPlus 합성 — DEV(holdout A 1,500, 문턱·기준 결정) / EVAL16(holdout B 새 표본 2,000, 적용만). 의사 판단 = 모의 판단(실제 의사 아님).",
           "n": {"DEV": len(dev), "EVAL16": len(ev)}, "type_counts_EVAL16": {t: sum(r["type"] == t for r in ev) for t in ("CORRECT", "WRONG")},
           "policies": {}, "kappa": {}}
    K = {}
    for pol in pols:
        K[pol] = kappas(dev, pol)
        res["kappa"][pol] = K[pol]
        cor_ev = [r for r in ev if r["type"] == "CORRECT"]
        wr_ev = [r for r in ev if r["type"] == "WRONG"]
        res["policies"][pol] = {q: {"EVAL": {**judge(ev, pol, q, K[pol][q]), **dx_acc(ev, pol, q), "sys_acc": sys_acc(ev, pol, q, K[pol][q]),
                                             "auroc_wrong_vs_correct": auroc([step(r, pol, q)["s"] for r in wr_ev], [step(r, pol, q)["s"] for r in cor_ev])},
                                    "DEV": judge(dev, pol, q, K[pol][q])} for q in QS}
        res["policies"][pol]["budget_curve_q3"] = budget_curve(ev, pol, 3)
        res["policies"][pol]["budget_curve_q5"] = budget_curve(ev, pol, 5)
    # 대응 붓스트랩(EVAL16, WRONG: 탐지·정답 제시)
    wr = [r for r in ev if r["type"] == "WRONG"]
    res["paired"] = {}
    for a, b in [("M16", "MEDMAP"), ("SW_ADAPT", "MEDMAP"), ("SW_FIX2", "MEDMAP"), ("SW_SOFT", "MEDMAP"), ("MEDMAP_KQ", "MEDMAP"), ("M16", "SW_ADAPT"),
                 ("MEDMAP", "IG_ALL"), ("M16", "IG_ALL"), ("MEDMAP", "IG_HALT"), ("MEDMAP", "MEDMAP_NOHYP"), ("DISC_K", "DISC"), ("M16", "IG_ALT")]:
        if a not in K or b not in K:
            continue
        for q in (1, 3, 5, 10):
            da = [step(r, a, q)["s"] > K[a][q] for r in wr]
            db = [step(r, b, q)["s"] > K[b][q] for r in wr]
            fa = [step(r, a, q)["s"] > K[a][q] and step(r, a, q)["alt"] == r["ti"] for r in wr]
            fb = [step(r, b, q)["s"] > K[b][q] and step(r, b, q)["alt"] == r["ti"] for r in wr]
            res["paired"][f"{a}-{b}_q{q}"] = {"detect": boot(da, db, rng), "correct_to_truth": boot(fa, fb, rng)}
    # 지식 지원 하위집합: 의사 판단 질환과 (DEV 기준이 아닌) 사례의 진짜 대안 모두 지식 보유 — 정답 미사용 정의: H 와 q0 최선 대안이 모두 지식 보유
    kt = json.loads((HERE / "outputs" / "k16" / "k16_table.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(HERE / "tools"))
    cls = None
    try:
        import pandas  # noqa: F401
        sys.path.insert(0, str(Path.home() / "medmap"))
        from medmap.diagnosis import DiagnosisEngine
        from medmap.evidence import EvidenceCatalog
        cls = list(DiagnosisEngine(EvidenceCatalog(), "k10").classes)
    except Exception as ex:  # noqa: BLE001
        res["kn_subset_error"] = str(ex)
    if cls:
        known = {cls.index(d) for d, v in kt.items() if v and d in cls}
        sub_ev = [r for r in ev if r["Hi"] in known and step(r, "MEDMAP", 0)["alt"] in known]
        sub_dev = [r for r in dev if r["Hi"] in known and step(r, "MEDMAP", 0)["alt"] in known]
        res["kn_subset"] = {"n_EVAL16": len(sub_ev), "n_DEV": len(sub_dev), "def": "의사 판단 질환과 질문 전 최선 대안이 모두 지식 관계 보유(정답 미사용)", "policies": {}}
        for pol in ("MEDMAP", "MEDMAP_KQ", "M16", "SW_ADAPT", "DISC", "DISC_K", "IG_ALL", "IG_HALT"):
            if pol in K and sub_ev:
                res["kn_subset"]["policies"][pol] = {q: judge(sub_ev, pol, q, K[pol][q]) for q in (1, 3, 5, 10)}
    # BASD
    res["basd"] = {}
    for L in BASD_L:
        bd, be = basd("DEV", L, dev), basd("EVAL16", L, ev)
        if bd is None or be is None:
            continue
        md = basd_metrics(bd, dev)
        kap = float(np.quantile(md["_s"][[r["type"] == "CORRECT" for r in dev]], 1 - TARGET_FA))
        me = basd_metrics(be, ev, kap)
        res["basd"][L] = {k: v for k, v in me.items() if not k.startswith("_")}
        # 같은 경고량(점수 순위 상위 b%) — BASD 점수 s_basd
        wr_e = np.array([r["type"] == "WRONG" for r in ev])
        fix_e = np.array([a == r["truth"] for a, r in zip(me["_alt"], ev)])
        od = np.argsort(-me["_s"], kind="stable")
        bc = {}
        for b in BUDGETS:
            mk = np.zeros(len(ev), bool)
            mk[od[:int(round(len(ev) * b / 100))]] = True
            bc[b] = {"detect_wrong": float((mk & wr_e).sum() / wr_e.sum()), "correct_to_truth": float((mk & wr_e & fix_e).sum() / wr_e.sum())}
        res["basd"][L]["budget_curve"] = bc
        res["basd"][L]["DEV_top1_acc"] = md["top1_acc"]
        res["basd"][L]["DEV_top3_acc"] = md["top3_acc"]
        res["basd"][L]["DEV_added_q_mean"] = md["added_q_mean"]
    # 같은 성능까지 필요한 질문 수: 목표 = BASD 의 DEV 정확도(각 L) — 결과 보고 고르지 않음. 방법별 EVAL16 곡선에서 첫 도달 질문 수.
    eq = {}
    for L, b in res["basd"].items():
        for metric, mkey in (("top1", "model_top1"), ("top3", "model_top3")):
            tgt = b[f"DEV_{metric}_acc"]
            row = {"target_from_BASD_DEV": tgt, "BASD_L": L, "BASD_DEV_added_q_mean": b["DEV_added_q_mean"], "BASD_EVAL16_acc": b[f"{metric}_acc"],
                   "BASD_EVAL16_added_q_mean": b["added_q_mean"]}
            for pol in pols:
                qn = next((q for q in QS if res["policies"][pol][q]["EVAL"][mkey] >= tgt), None)
                row[pol] = qn if qn is not None else "미도달(≤10)"
            # MedMap 시스템 답(의사 판단 + 경고 대안) top1 기준
            if metric == "top1":
                for pol in ("MEDMAP", "M16", "SW_ADAPT", "IG_ALL", "MEDMAP_NOHYP"):
                    if pol in pols:
                        qn = next((q for q in QS if res["policies"][pol][q]["EVAL"]["sys_acc"] >= tgt), None)
                        row[f"SYS_{pol}"] = qn if qn is not None else "미도달(≤10)"
            eq[f"{metric}_L{L}"] = row
    res["equal_performance_questions"] = eq
    # 환자 단위: 모델 1위가 정답이 되는 첫 질문 수(미도달 = 검열) — 방법별 분포
    pp = {}
    for pol in pols:
        qn = []
        for r in ev:
            v = next((q for q in QS if step(r, pol, q)["top5"][0] == r["ti"]), None)
            qn.append(v)
        reached = [x for x in qn if x is not None]
        pp[pol] = {"reach_rate_le10": len(reached) / len(qn), "median_q_among_all(censored=11)": float(np.median([x if x is not None else 11 for x in qn])),
                   "reach_le": {b: float(np.mean([x is not None and x <= b for x in qn])) for b in (0, 1, 3, 5, 10)}}
    res["per_patient_q_to_top1"] = pp
    # 자동 종료: 다음 질문 점수 qs < θ 이면 멈춤. θ = DEV 에서 'q10 대비 탐지 손실 ≤ 0.01' 중 평균 질문 최소(정답은 DEV 에서만)
    res["auto_stop"] = {}
    for pol in ("MEDMAP", "M16", "SW_ADAPT", "IG_ALL", "IG_HALT", "DISC"):
        if pol not in pols:
            continue

        def stopq(r, th):
            for q in range(10):
                if step(r, pol, q).get("qs", 0.0) < th:
                    return q
            return 10

        def at_stop(rows, th):
            qs_ = [stopq(r, th) for r in rows]
            cor = [r for r in rows if r["type"] == "CORRECT"]
            wr_ = [r for r in rows if r["type"] == "WRONG"]
            qi = {id(r): q for r, q in zip(rows, qs_)}
            al = lambda r: step(r, pol, qi[id(r)])["s"] > K[pol][qi[id(r)]]
            return {"mean_q": float(np.mean(qs_)), "median_q": float(np.median(qs_)), "detect_wrong": float(np.mean([al(r) for r in wr_])),
                    "unnecessary_alert_on_correct": float(np.mean([al(r) for r in cor])),
                    "correct_to_truth": float(np.mean([al(r) and step(r, pol, qi[id(r)])["alt"] == r["ti"] for r in wr_])),
                    "model_top1": float(np.mean([step(r, pol, qi[id(r)])["top5"][0] == r["ti"] for r in rows]))}
        allqs = np.array([step(r, pol, q).get("qs", 0.0) for r in dev for q in range(10)])
        grid = sorted(set(np.quantile(allqs, np.linspace(0, 0.9, 19)).tolist()))
        ref = res["policies"][pol][10]["DEV"]["detect_wrong"]
        best = None
        for th in grid:
            m = at_stop(dev, th)
            if m["detect_wrong"] >= ref - 0.01 and (best is None or m["mean_q"] < best[1]["mean_q"]):
                best = (th, m)
        if best:
            res["auto_stop"][pol] = {"theta_DEV": best[0], "DEV": best[1], "EVAL16": at_stop(ev, best[0]),
                                     "rule": "다음 질문 기대 점수 < θ 이면 종료(θ: DEV 에서 질문 10개 대비 탐지 손실 ≤0.01 중 평균 질문 최소)"}

        # 종료 규칙 2(MARGIN): 판단 점수가 문턱에서 충분히 멀어지면(|s − κ_q| ≥ m) 종료 — 근거 충분. m 도 DEV 에서 같은 조건으로.
        def stopm(r, m):
            for q in range(10):
                if abs(step(r, pol, q)["s"] - K[pol][q]) >= m:
                    return q
            return 10

        def at_stop_m(rows, m):
            qs_ = [stopm(r, m) for r in rows]
            cor = [r for r in rows if r["type"] == "CORRECT"]
            wr_ = [r for r in rows if r["type"] == "WRONG"]
            qi = {id(r): q for r, q in zip(rows, qs_)}
            al = lambda r: step(r, pol, qi[id(r)])["s"] > K[pol][qi[id(r)]]
            return {"mean_q": float(np.mean(qs_)), "median_q": float(np.median(qs_)), "detect_wrong": float(np.mean([al(r) for r in wr_])),
                    "unnecessary_alert_on_correct": float(np.mean([al(r) for r in cor])),
                    "correct_to_truth": float(np.mean([al(r) and step(r, pol, qi[id(r)])["alt"] == r["ti"] for r in wr_])),
                    "model_top1": float(np.mean([step(r, pol, qi[id(r)])["top5"][0] == r["ti"] for r in rows]))}
        bestm = None
        for m in np.linspace(0.5, 12, 47):
            mm = at_stop_m(dev, m)
            if mm["detect_wrong"] >= ref - 0.01 and mm["unnecessary_alert_on_correct"] <= TARGET_FA + 0.02 and (bestm is None or mm["mean_q"] < bestm[1]["mean_q"]):
                bestm = (float(m), mm)
        if bestm:
            res["auto_stop"][pol + "|MARGIN"] = {"margin_DEV": bestm[0], "DEV": bestm[1], "EVAL16": at_stop_m(ev, bestm[0]),
                                                 "rule": "|s − κ_q| ≥ m 이면 종료(m: DEV 에서 탐지 손실 ≤0.01·반박 ≤12% 중 평균 질문 최소)"}
    # 실시간 단계 분석(질문 1~10 을 정보 공개 단계로): 매 단계 다시 실행해 경고(무상태) vs 상태 변화 때만 경고(상태 보존)
    rt = {}
    for pol in ("MEDMAP", "M16", "IG_ALL", "SW_ADAPT"):
        if pol not in pols:
            continue
        emit_stateless, emit_state, first_alert, cor_any, no_new = [], [], [], [], []
        for r in ev:
            prev, prev_alt, es, est, fa, nn = False, None, 0, 0, None, 0
            for q in range(1, 11):
                st = step(r, pol, q)
                a = st["s"] > K[pol][q]
                es += a
                newpos = step(r, pol, q - 1).get("y", 0) == 1
                if a and (not prev or st["alt"] != prev_alt):
                    est += 1
                    if not newpos:
                        nn += 1
                if a and fa is None:
                    fa = q
                prev, prev_alt = a, (st["alt"] if a else None)
            emit_stateless.append(es)
            emit_state.append(est)
            no_new.append(nn)
            if r["type"] == "WRONG":
                first_alert.append(fa)
            else:
                cor_any.append(fa is not None)
        rt[pol] = {"alerts_per_case_rerun_every_step": float(np.mean(emit_stateless)), "alerts_per_case_on_state_change": float(np.mean(emit_state)),
                   "state_change_alerts_without_new_positive_answer_per_case": float(np.mean(no_new)),
                   "WRONG_first_alert_step_median(미탐지=11)": float(np.median([x if x is not None else 11 for x in first_alert])),
                   "WRONG_detected_by_step10": float(np.mean([x is not None for x in first_alert])),
                   "CORRECT_ever_alerted_steps1to10": float(np.mean(cor_any)),
                   "note": "단계별 문턱 κ_q(DEV). 상태 보존 = 같은 대안·같은 경고 상태면 재경고 안 함. DDXPlus 질문 단계 = 정보 공개 단계(실제 시간 아님)."}
    res["realtime_steps"] = rt
    (OUTD / "score_b16.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for pol in pols:
        print(f"{pol:14s}", " ".join(f"q{q}:{res['policies'][pol][q]['EVAL']['detect_wrong']:.3f}/{res['policies'][pol][q]['EVAL']['correct_to_truth']:.3f}/{res['policies'][pol][q]['EVAL']['model_top1']:.3f}" for q in (1, 3, 5, 10)))
    for L, b in res["basd"].items():
        print("BASD", L, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in b.items() if k != "added_q_dist"})


if __name__ == "__main__":
    main()
