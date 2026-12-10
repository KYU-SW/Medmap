"""BASE-15 트랙 B — 의사 판단 검토 + 의사 판단 중심 감별 질문(DDXPlus 합성 개발 자료, 2026-12-04).

모의 의사 판단(실제 의사 판단 아님): 환자마다 하나 — CORRECT(생성 정답) / WRONG(생성기 감별 목록 DIFFERENTIAL_DIAGNOSIS 에서
정답 아닌 가장 높은 확률 질환 = 그럴듯한 다른 질환). 배정 = 환자 키 해시 짝/홀(MedMap 점수 미사용).
시작 정보 = 나이·성별·첫 증상(BASD 와 같음). 질문 = 예/아니오(B형) 문항, 답 = 환자 증거에 있으면 예, 없으면 아니오(DDXPlus 관례 — BASD 시뮬레이터와 같음).
진단 모델 = 제품 DiagnosisEngine(k10) 사후확률(모든 질문 방식 공통). 우도 = 제품 AnswerLikelihoodTable(STEP16B 학습 80%).
판단 규칙(모든 방식 공통): s = log P(최선 대안) − log P(H); s > κ 이면 '재검토 경고', 제안 = 최선 대안.
  κ 는 DEV 에서 CORRECT 사례 경고율(불필요한 개입) = 10% 가 되도록 질문 방식·질문 수마다 정함 → EVAL 에 그대로 적용, 실제 경고율 보고.
질문 방식:
  Q0 RANDOM · Q2 IG_ALL(49질환 정보이득) · Q3 IG_HALT(H + 상위 대안 3개로 제한한 정보이득)
  Q4 DISC(H 와 최선 대안 1개의 예 확률 차 |P(예|H) − P(예|대안)| 최대)
  Q5 MEDMAP(근거 검토): 관측 양성 근거 중 H 로 설명 안 되는 것(P(e|H) < 0.05 이고 어떤 대안 ≥ 0.3)을 찾고, 그 근거를 설명하는
     대안들(없으면 상위 대안 3)을 H 와 가르는 질문 — 기대 |log 우도비| 를 대안 사후확률로 가중, 최대.
시스템 비교: DOCTOR(의사 단독, 경고 없음) · BASD(의사 판단 없음, 같은 질문 수로 공식 실행; 경고 = BASD 1위 ≠ H)
  · SIMPLE(질문 0개 + 공통 판단 규칙 = 일반 CDSS 와 의사 판단 단순 비교).
"""
from __future__ import annotations

import ast
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
EXT = Path.home() / "medmap_b11_external"
PRODUCT = Path.home() / "medmap"
OUTD = HERE / "outputs" / "f1"
BUDGETS = [0, 1, 3, 5]
POLICIES = ["RANDOM", "IG_ALL", "IG_HALT", "DISC", "MEDMAP", "MEDMAP_K", "MEDMAP_KONLY", "MEDMAP_NOUNEXPL"]
TARGET_FA = 0.10
SEED = 20261204


def make_sets(n_eval=2000, n_dev=1500):
    import pandas as pd
    pool = pd.read_csv(EXT / "data" / "compare_pool_holdoutB.csv")
    used = set(pd.read_csv(EXT / "data" / "compare_sample.csv").ROW)
    for s in ("S7", "SN"):
        used |= set(pd.read_csv(EXP / "base14_eval" / "outputs" / "e1" / f"set_{s}.csv").ROW)
    for s in ("DEV", "EVAL"):
        used |= set(pd.read_csv(EXP / "base14_eval" / "outputs" / "e2" / f"cases_{s}.csv").query("kind==kind")["src"]) if s == "EVAL" else set()
    pool = pool[~pool.ROW.isin(used)]
    rnd = random.Random(SEED)
    ev = pool.loc[rnd.sample(sorted(pool.index), n_eval)].reset_index(drop=True)
    dv = pd.read_csv(EXP / "base14_eval" / "outputs" / "e1" / "set_DEVN.csv").head(n_dev)
    OUTD.mkdir(parents=True, exist_ok=True)
    cols = ["AGE", "DIFFERENTIAL_DIAGNOSIS", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"]
    ev.to_csv(OUTD / "set_EVAL.csv", index=False)
    ev[cols].to_csv(EXT / "data" / "b15_f1_EVAL.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
    a = pd.read_csv(EXT / "data" / "basd_val_holdoutA.zip").loc[dv.IDX]
    a = a.reset_index(drop=True)
    a.to_csv(OUTD / "set_DEV.csv", index=False)
    a[cols].to_csv(EXT / "data" / "b15_f1_DEV.zip", index=False, compression={"method": "zip", "archive_name": "release_test_patients.csv"})
    print("EVAL", len(ev), "DEV", len(a))


def hyp_for(row):
    """모의 의사 판단: 키 해시로 CORRECT/WRONG 배정. WRONG = 생성기 감별 목록에서 정답 아닌 최고 확률 질환."""
    key = hashlib.sha256(f"B15H|{row.AGE}|{row.SEX}|{row.PATHOLOGY}|{row.EVIDENCES}".encode()).hexdigest()
    want_wrong = int(key[:8], 16) % 2 == 1
    if not want_wrong:
        return "CORRECT", row.PATHOLOGY
    dd = ast.literal_eval(row.DIFFERENTIAL_DIAGNOSIS)
    alts = [d for d, p in sorted(dd, key=lambda x: -x[1]) if d != row.PATHOLOGY]
    return ("WRONG", alts[0]) if alts else ("CORRECT", row.PATHOLOGY)


class Sim:
    def __init__(self):
        sys.path.insert(0, str(PRODUCT))
        from medmap.diagnosis import DiagnosisEngine
        from medmap.evidence import EvidenceCatalog
        from medmap.next_information import AnswerLikelihoodTable
        from medmap.patient_state import PatientState, negative, positive
        self.PS, self.neg, self.pos = PatientState, negative, positive
        self.cat = EvidenceCatalog()
        self.eng = DiagnosisEngine(self.cat, "k10")
        self.lik = AnswerLikelihoodTable(self.cat)
        evd = json.loads((EXT / "data" / "release_evidences.json").read_text())
        self.binq = sorted([e for e, v in evd.items() if v.get("data_type") == "B" and e in self.lik.index], key=lambda e: int(e[2:]))
        self.cls = list(self.eng.classes)
        assert self.cls == self.lik.classes, "모델·우도 질환 순서 불일치"
        self.ci = {c: i for i, c in enumerate(self.cls)}
        # 트랙 A 지식 연결표(HSDN 문헌 공출현·DisMech 표현형) — 질환 → 증거 집합. 없음 = 지식 없음(반대 근거 아님)
        km = json.loads((HERE / "outputs" / "k0" / "kmap.json").read_text(encoding="utf-8"))
        self.klink = {self.ci[d]: set(v) for d, v in km.items() if d in self.ci}
        self.khas = {i for i, v in self.klink.items() if v}
        self.kuse = {"K_cases_target_changed": 0, "K_calls": 0}
        # 예/아니오 문항: P(예|질환) 벡터
        self.pyes = {}
        for e in self.binq:
            cols = np.where(self.lik.group == self.lik.index[e])[0]
            sp = self.cat.answer_space[e]
            self.pyes[e] = self.lik.matrix[:, cols[sp.index("POS")]]

    def post(self, st):
        dx = self.eng.diagnose(st)
        return np.array([dx.probabilities[c] for c in self.cls], dtype=np.float64)

    def ig(self, p, cand, restrict=None):
        q = p.copy()
        if restrict is not None:
            m = np.zeros_like(q)
            m[restrict] = 1
            q = q * m
        q = q / q.sum() if q.sum() > 0 else q
        out = {}
        for e in cand:
            py = self.pyes[e]
            a = (q * py).sum()
            b = 1 - a
            h = 0.0
            for pa, lik in ((a, py), (b, 1 - py)):
                if pa <= 0:
                    continue
                c = q * lik / pa
                c = c[c > 0]
                h += pa * float(-(c * np.log2(c)).sum())
            q0 = q[q > 0]
            out[e] = float(-(q0 * np.log2(q0)).sum()) - h
        return out

    def pick(self, policy, st, p, H, observed_pos, rnd):
        cand = [e for e in self.binq if not st.is_asked(e)]
        if not cand:
            return None
        h = self.ci[H]
        order = np.argsort(-p)
        alts = [i for i in order if i != h][:3]
        tie = lambda d: max(d, key=lambda e: (round(d[e], 12), -int(e[2:])))
        if policy == "RANDOM":
            return rnd.choice(cand)
        if policy == "IG_ALL":
            return tie(self.ig(p, cand))
        if policy == "IG_HALT":
            return tie(self.ig(p, cand, restrict=[h] + alts))
        if policy == "DISC":
            a1 = alts[0]
            return tie({e: abs(self.pyes[e][h] - self.pyes[e][a1]) for e in cand})
        if policy in ("MEDMAP", "MEDMAP_K", "MEDMAP_KONLY", "MEDMAP_NOUNEXPL"):
            tgt = set()
            if policy not in ("MEDMAP_KONLY", "MEDMAP_NOUNEXPL"):       # 제거 실험 NOUNEXPL = 설명 안 되는 근거 단계 없음(대안 = 상위 3) · 모델 우도로 '설명 안 되는 근거'
                unexpl = [e for e in observed_pos if e in self.pyes and self.pyes[e][h] < 0.05]
                for e in unexpl:
                    tgt |= {i for i in range(len(self.cls)) if i != h and self.pyes[e][i] >= 0.3}
            if policy in ("MEDMAP_K", "MEDMAP_KONLY") and h in self.khas:   # 의료 지식으로 '설명 안 되는 근거'(H 는 지식 있고 그 근거 연결 없음, 다른 질환은 연결)
                base_t = set(tgt)
                for e in observed_pos:
                    if e not in self.klink[h]:
                        tgt |= {i for i, v in self.klink.items() if i != h and e in v}
                self.kuse["K_calls"] += 1
                self.kuse["K_cases_target_changed"] += int(tgt != base_t)
            tgt = sorted(tgt, key=lambda i: -p[i])[:5] or alts
            w = np.array([p[i] for i in tgt])
            w = w / w.sum() if w.sum() > 0 else np.ones(len(tgt)) / len(tgt)
            eps = 1e-4

            def score(e):
                ph = np.clip(self.pyes[e][h], eps, 1 - eps)
                s = 0.0
                for wi, i in zip(w, tgt):
                    pa = np.clip(self.pyes[e][i], eps, 1 - eps)
                    # H 가 참일 때와 대안이 참일 때의 기대 |log 우도비|(양쪽 평균)
                    llr_y, llr_n = abs(np.log(ph / pa)), abs(np.log((1 - ph) / (1 - pa)))
                    s += wi * 0.5 * ((ph + pa) * llr_y + ((1 - ph) + (1 - pa)) * llr_n)
                return s
            return tie({e: score(e) for e in cand})
        raise ValueError(policy)

    def run_case(self, r, H, policy, seed):
        toks = ast.literal_eval(r.EVIDENCES)
        codes = {t.split("_@_")[0] for t in toks}
        init = r.INITIAL_EVIDENCE
        st = self.PS.new(int(r.AGE), r.SEX, initial_evidence=init)
        rnd = random.Random(seed)
        obs = [init]
        res = {}
        for q in range(max(BUDGETS) + 1):
            p = self.post(st)
            if q in BUDGETS:
                h = self.ci[H]
                alt = max((i for i in range(len(self.cls)) if i != h), key=lambda i: p[i])
                res[q] = {"s": float(np.log(max(p[alt], 1e-12)) - np.log(max(p[h], 1e-12))), "alt": self.cls[alt],
                          "top1": self.cls[int(np.argmax(p))], "p_truth_rank": int((p > p[self.ci[r.PATHOLOGY]]).sum()) + 1}
            if q == max(BUDGETS):
                break
            e = self.pick(policy, st, p, H, obs, rnd)
            if e is None:
                break
            yes = e in codes
            st = st.with_answer(e, self.pos() if yes else self.neg())
            if yes:
                obs.append(e)
        return res


def predict(name):
    import pandas as pd
    sim = Sim()
    df = pd.read_csv(OUTD / f"set_{name}.csv")
    out = []
    t0 = time.time()
    for i, r in enumerate(df.itertuples()):
        typ, H = hyp_for(r)
        if H not in sim.ci:
            continue
        o = {"i": i, "type": typ, "H": H, "truth": r.PATHOLOGY}
        for pol in POLICIES:
            o[pol] = sim.run_case(r, H, pol, SEED + i)
        out.append(o)
        if i % 100 == 0:
            print(name, i, len(df), round(time.time() - t0), flush=True)
    (OUTD / f"kuse_{name}.json").write_text(json.dumps(sim.kuse), encoding="utf-8")
    (OUTD / f"pred_{name}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print("written", len(out))


def basd_load(name, budget):
    z = np.load(EXT / f"basd_capture_b15_f1_{name}_L{budget}.npz")
    pk = [str(x) for x in z["patho_keys"]]
    final, true = z["final"], z["true"]
    return pk, final, true, z["inquired"].sum(1)


def score():
    import pandas as pd
    dev = [json.loads(x) for x in (OUTD / "pred_DEV.jsonl").read_text().splitlines()]
    ev = [json.loads(x) for x in (OUTD / "pred_EVAL.jsonl").read_text().splitlines()]
    res = {"data": "DDXPlus 합성(holdout B 새 표본 EVAL / holdout A DEV) — 모의 의사 판단, 내부 개발 평가", "target_unnecessary_alert_DEV": TARGET_FA,
           "n_EVAL": len(ev), "type_counts_EVAL": {t: sum(r["type"] == t for r in ev) for t in ("CORRECT", "WRONG")}, "policies": {}, "system": {}}

    def evaluate(rows, pol, q, kappa):
        cor = [r for r in rows if r["type"] == "CORRECT"]
        wr = [r for r in rows if r["type"] == "WRONG"]
        fa = np.mean([r[pol][str(q)]["s"] > kappa for r in cor])
        det = np.mean([r[pol][str(q)]["s"] > kappa for r in wr])
        fix = np.mean([(r[pol][str(q)]["s"] > kappa) and r[pol][str(q)]["alt"] == r["truth"] for r in wr])
        return {"unnecessary_alert_on_correct": float(fa), "keep_correct": float(1 - fa), "detect_wrong": float(det), "correct_to_truth": float(fix),
                "alerts_per_100": float(100 * (sum(r[pol][str(q)]["s"] > kappa for r in rows) / len(rows)))}

    rng = np.random.default_rng(SEED)
    for pol in POLICIES:
        res["policies"][pol] = {}
        for q in BUDGETS:
            cor = np.array([r[pol][str(q)]["s"] for r in dev if r["type"] == "CORRECT"])
            kappa = float(np.quantile(cor, 1 - TARGET_FA))
            res["policies"][pol][q] = {"kappa_DEV": kappa, "DEV": evaluate(dev, pol, q, kappa), "EVAL": evaluate(ev, pol, q, kappa)}
    # 대응 붓스트랩: MEDMAP vs 각 방식(EVAL WRONG 탐지, 같은 질문 수)
    wr_idx = [k for k, r in enumerate(ev) if r["type"] == "WRONG"]
    res["paired_MEDMAP_minus"] = {}
    for q in (1, 3, 5):
        km = res["policies"]["MEDMAP"][q]["kappa_DEV"]
        a = np.array([ev[k]["MEDMAP"][str(q)]["s"] > km for k in wr_idx], float)
        for pol in POLICIES:
            if pol == "MEDMAP":
                continue
            kb = res["policies"][pol][q]["kappa_DEV"]
            b = np.array([ev[k][pol][str(q)]["s"] > kb for k in wr_idx], float)
            ii = rng.integers(0, len(a), (2000, len(a)))
            d = (a[ii] - b[ii]).mean(1)
            res["paired_MEDMAP_minus"][f"{pol}_q{q}"] = {"diff": float(a.mean() - b.mean()), "ci95": [float(np.quantile(d, .025)), float(np.quantile(d, .975))]}
    # 시스템 비교
    df = pd.read_csv(OUTD / "set_EVAL.csv")
    res["system"]["DOCTOR"] = {"final_correct": float(np.mean([r["H"] == r["truth"] for r in ev])), "alerts_per_100": 0.0}
    for q in BUDGETS:
        f = EXT / f"basd_capture_b15_f1_EVAL_L{max(q, 1)}.npz"
        if q == 0 or not f.exists():
            continue
        pk, final, true, ninq = basd_load("EVAL", q)
        top1 = [pk[int(np.argmax(final[r["i"]]))] for r in ev]
        assert all(pk[int(true[r["i"]])] == r["truth"] for r in ev)
        cor = [k for k, r in enumerate(ev) if r["type"] == "CORRECT"]
        res["system"][f"BASD_L{q}"] = {"top1_acc": float(np.mean([top1[k] == ev[k]["truth"] for k in range(len(ev))])),
                                       "unnecessary_alert_on_correct": float(np.mean([top1[k] != ev[k]["H"] for k in cor])),
                                       "detect_wrong": float(np.mean([top1[k] != ev[k]["H"] for k in wr_idx])),
                                       "correct_to_truth": float(np.mean([top1[k] == ev[k]["truth"] for k in wr_idx])),
                                       "mean_inquired": float(np.mean([ninq[r["i"]] for r in ev]))}
    res["system"]["SIMPLE_model_vs_doctor_q0"] = res["policies"]["IG_ALL"][0]["EVAL"]
    res["system"]["MEDMAP_q5"] = res["policies"]["MEDMAP"][5]["EVAL"]
    (OUTD / "score_f1.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for pol in POLICIES:
        print(pol, {q: {k: round(v, 3) for k, v in res["policies"][pol][q]["EVAL"].items()} for q in BUDGETS})
    for k, v in res["paired_MEDMAP_minus"].items():
        print("  MEDMAP −", k, round(v["diff"], 3), [round(x, 3) for x in v["ci95"]])
    for k, v in res["system"].items():
        print("SYS", k, {a: round(b, 3) for a, b in v.items()})


if __name__ == "__main__":
    m = sys.argv[1]
    if m == "make-sets":
        make_sets()
    elif m == "predict":
        predict(sys.argv[2])
    else:
        score()
