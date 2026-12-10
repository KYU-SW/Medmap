"""MC-MED 벤치 v2(82회차 결함 수정 재실행). v1(mcmed_bench.py)·결과 보존.
수정: (3-1) 판정 불가 결과(NOREF: 수치만·참고범위 없음)는 정상 아님 → 갱신 안 함, 확률표는 판정 가능 결과(L/N/H/A)만
      (3-2) 정답: 모의 판단 CORRECT 여부를 전체 ED 진단 코드(앞 3자리) 기준으로 재정의(NEW) — 첫 코드 기준(OLD)도 함께 보고
      (3-3) 평가 A(실제 시점 후향): 모든 방문에 같은 검사 후보 40개(시행 여부·결과 존재를 미리 모름), 고른 검사가 미시행이면 '결과 없음'(갱신 없음)
            평가 B(관측 숨김 통제 시험): 판정 가능 결과가 있는 검사만 후보, 사례 = 그런 검사 ≥4(미래 정보로 사례·후보를 고름 — 통제 시험 표시)
학습 모델(LEARN_GBM)은 응답 범주·확률표가 바뀌었으므로 재학습(LTRAIN).
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mcmed_bench as MB  # noqa: E402

HERE, LP, OUT = MB.HERE, MB.LP, MB.OUT
POLS = ["RANDOM", "ORDER_REAL", "IG_ALL", "IG_HALT", "MEDMAP_R", "HBIN", "LEARN_GBM", "ORACLE1"]


def load2():
    cases = pl.read_parquet(LP / "cases_v2.parquet")
    ans = pl.read_parquet(LP / "lab_answers_v2.parquet")
    vocab = json.loads((LP / "vocab_v2.json").read_text())
    return cases, ans, vocab


def labs_all(E, ans, csns):
    out = {}
    a = ans.filter(pl.col("CSN").is_in(list(csns)))
    for csn, lab, an, ro in a.select(["CSN", "Component_name", "ans", "rorder"]).iter_rows():
        out.setdefault(csn, {})[E.li[lab]] = (MB.ANS.index(an) if an in MB.ANS else -1, ro)   # -1 = 판정 불가(NOREF)
    return out


def hyp2(E, row, lp0):
    allset = {E.di[d] for d in (row["dx3_all"] or "").split("|") if d in E.di}
    t = E.di[row["dx3"]]
    if MB.hk(row["CSN"], "MCMED_HYP") % 2 == 0:
        h = t
    else:
        p = E.norm(lp0)
        p[list(allset | {t})] = -1     # v2: 다른 ED 진단 코드에 있는 질환을 '틀린 가설'로 고르지 않음
        h = int(np.argmax(p))
    kind_new = "CORRECT" if h in allset or h == t else "WRONG"
    kind_old = "CORRECT" if h == t else "WRONG"
    return kind_new, kind_old, h


def run_case(E, row, labs, pol, model, mode):
    lp = E.init_logp(row)
    kind, kind_old, h = hyp2(E, row, lp)
    truth = E.di[row["dx3"]]
    tdir = 1.0 if kind == "WRONG" else -1.0
    rnd = random.Random(MB.SEED + MB.hk(row["CSN"], "RND"))
    if mode == "A":
        left = list(range(len(E.lab)))
    else:
        left = sorted(l for l, (a, _) in labs.items() if a >= 0)
    s_tr, alt_tr, got = [], [], []
    for q in range(MB.QMAX + 1):
        p = E.norm(lp)
        s, alt = E.s_of(p, h)
        s_tr.append(round(s, 6))
        alt_tr.append(alt)
        if q == MB.QMAX or not left:
            break
        tie = lambda d: max(d, key=lambda x: (round(d[x], 12), -x))
        if pol == "RANDOM":
            l = rnd.choice(left)
        elif pol == "ORDER_REAL":   # 실제 결과 순서(미래 정보 사용 — 참고 비교군), 미시행 검사는 뒤
            l = min(left, key=lambda x: (labs[x][1] if x in labs else 10 ** 9, E.lab[x]))
        elif pol == "IG_ALL":
            l = tie(E.ig(p, left))
        elif pol == "IG_HALT":
            order = [i for i in np.argsort(-p) if i != h][:3]
            l = tie(E.ig(p, left, restrict=[h] + order))
        elif pol == "MEDMAP_R":
            l = tie(E.medmap(p, left, h))
        elif pol == "HBIN":
            l = tie(E.hbin(p, left, h))
        elif pol == "LEARN_GBM":
            sc = model.predict(E.lfeat(p, left, h, q))
            l = tie(dict(zip(left, [float(v) for v in sc])))
        elif pol == "ORACLE1":
            def gain(x):
                if x not in labs or labs[x][0] < 0:
                    return 0.0
                return tdir * (E.s_of(E.norm(E.update(lp, x, labs[x][0])), h)[0] - s)
            l = tie({x: gain(x) for x in left})
        a = labs.get(l, (None,))[0]
        if a is not None and a >= 0:
            lp = E.update(lp, l, a)
            got.append(1)
        else:
            got.append(0)     # 미시행·판정 불가 → 갱신 없음(음성·정상으로 두지 않음)
        left.remove(l)
    return {"kind": kind, "kind_old": kind_old, "s": s_tr, "alt_is_truth": [int(x == truth) for x in alt_tr], "answered": got}


def main():
    t0 = time.time()
    cases, ans, vocab = load2()
    ans_inf = ans.filter(pl.col("ans").is_in(MB.ANS))
    E = MB.Engine(cases, ans_inf, vocab)
    rep = {"answer_dist": {r["ans"]: r["len"] for r in ans.group_by("ans").len().to_dicts()}}
    # 학습(재학습): MB.gen_learn 은 판정 가능 결과만 넣은 answers 로
    models = MB.train_models(E, cases, ans_inf, rep)
    model = models["LEARN_GBM"]
    res = {}
    for mode in ("A", "B"):
        res[mode] = {}
        for split in ("DEV_R", "EVAL_R"):
            cs = cases.filter(pl.col("split") == split)
            lb = labs_all(E, ans, set(cs["CSN"].to_list()))
            rows = [r for r in cs.iter_rows(named=True)]
            if mode == "B":
                rows = [r for r in rows if sum(1 for a, _ in lb.get(r["CSN"], {}).values() if a >= 0) >= 4]
            rep[f"n_{mode}_{split}"] = len(rows)
            res[mode][split] = {}
            for pol in POLS:
                out = []
                for r in rows:
                    o = run_case(E, r, lb.get(r["CSN"], {}), pol, model, mode)
                    o["pid"] = r["pid"]
                    out.append(o)
                res[mode][split][pol] = out
    rng = np.random.default_rng(MB.SEED)
    score = {}
    for mode in ("A", "B"):
        score[mode] = {}
        for lab_key in ("kind", "kind_old"):
            sc = {}
            for pol in POLS:
                sc[pol] = {}
                for q in range(MB.QMAX + 1):
                    g = lambda Lr: (np.array([o["s"][min(q, len(o["s"]) - 1)] for o in Lr]), np.array([o[lab_key] == "WRONG" for o in Lr]))
                    sd, wd = g(res[mode]["DEV_R"][pol])
                    kap = float(np.quantile(sd[~wd], 0.9))
                    s, w = g(res[mode]["EVAL_R"][pol])
                    al = s > kap
                    ans_rate = float(np.mean([np.mean(o["answered"][:q]) if q and o["answered"][:q] else np.nan for o in res[mode]["EVAL_R"][pol]])) if q else None
                    sc[pol][q] = {"det": float(al[w].mean()), "fa": float(al[~w].mean()), "auc": MB.auc(s, w), "answered_rate": ans_rate}
            score[mode][lab_key] = sc
        # 대응 비교(NEW 정답, q3, 기준 MEDMAP_R, 환자 부트스트랩)
        ev = res[mode]["EVAL_R"]
        pids = np.array([o["pid"] for o in ev["RANDOM"]])
        up = np.unique(pids)
        idx_by = {p: np.where(pids == p)[0] for p in up}
        cmp = {}
        for pol in POLS:
            if pol == "MEDMAP_R":
                continue
            s1 = np.array([o["s"][min(3, len(o["s"]) - 1)] for o in ev[pol]])
            s0 = np.array([o["s"][min(3, len(o["s"]) - 1)] for o in ev["MEDMAP_R"]])
            w = np.array([o["kind"] == "WRONG" for o in ev[pol]])
            da = []
            for _ in range(500):
                ii = np.concatenate([idx_by[p] for p in rng.choice(up, len(up))])
                da.append(MB.auc(s1[ii], w[ii]) - MB.auc(s0[ii], w[ii]))
            cmp[pol] = {"d_auc_q3": MB.auc(s1, w) - MB.auc(s0, w), "ci": [float(np.quantile(da, .025)), float(np.quantile(da, .975))]}
        score[mode]["paired_auc_q3_vs_MEDMAP_R"] = cmp
    rep["sec"] = round(time.time() - t0, 1)
    (OUT / "score_v2.json").write_text(json.dumps({"report": rep, "score": score}, indent=1))
    md = ["# MC-MED v2(결함 수정) — EVAL_R · 모의 판단 · 문턱 DEV_R 반박 10%", "",
          f"A = 실제 시점 후향(모든 방문 {rep['n_A_EVAL_R']}, 후보 40 동일, 미시행·판정 불가 = 갱신 없음) · B = 관측 숨김 통제 시험(판정 가능 결과 ≥4 방문 {rep['n_B_EVAL_R']})",
          f"응답 분포(전체): {rep['answer_dist']}", ""]
    for mode in ("A", "B"):
        md += [f"## 평가 {mode} — 정답 NEW(전체 진단 코드) / OLD(첫 코드)", "", "| 방법 | AUROC q0 | q1 | q3 (NEW) | AUROC q3 (OLD) | 탐지 q3 | 반박 q3 | 질문 3개 중 결과 확보율 | ΔAUROC q3 vs MEDMAP_R [95%] |",
               "|---|---|---|---|---|---|---|---|---|"]
        for pol in POLS:
            n, o = score[mode]["kind"][pol], score[mode]["kind_old"][pol]
            c = score[mode]["paired_auc_q3_vs_MEDMAP_R"].get(pol)
            md.append(f"| {pol} | {n[0]['auc']:.3f} | {n[1]['auc']:.3f} | {n[3]['auc']:.3f} | {o[3]['auc']:.3f} | {n[3]['det']:.3f} | {n[3]['fa']:.3f} | {n[3]['answered_rate']:.3f} | "
                      + (f"{c['d_auc_q3']:+.3f} [{c['ci'][0]:+.3f}, {c['ci'][1]:+.3f}] |" if c else "기준 |"))
        md.append("")
    md += ["ORDER_REAL = 실제 결과 순서(미래 정보 사용, 참고) · ORACLE1 = 실제 답 사용 상한(참고). B 는 통제 시험 — 실제 진료 질문 선택 성공으로 해석하지 않음."]
    (HERE / "docs" / "MCMED_V2_TABLES.md").write_text("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
