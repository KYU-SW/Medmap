"""EXP-MAI-010: CT 정정 후 D 점수 불변 원인 조사(읽기 전용 분석 + 합성 문장 기술 민감도). 재학습·모델 수정 없음. (1차 심사 반영 v2)

- 모델: EXP-MAI-008 봉인 fold0(시연 모델) + fold1~4(보조) — EXP-MAI-009 DModel 어댑터의 sha256 대조 절차 그대로.
- 저장 확률: EXP-MAI-009 demo_results.json 을 직접 읽고 sha256 기록.
- H4 기준선만 ER-REASON 근거 문장을 로컬에서 읽어(EXP-MAI-006 load·fold0 시험 행) 집계한다(원문 미출력).
- 판정 규칙: rc_rules.py(사전 고정, 단위 테스트). '증가 쪽'은 언어적 참조 방향 — 임상 정답 아님.
공개(outputs/rc1_<RUN>/rc1_public.json): 합성 문장·확률·방향 합·Δ·판정·부호/구간. 학습 어휘 파생 세부(특징별 기여·OOV 정확값·로짓 정확값)는 봉인.
사용: python rc1_analyze.py <RUN_ID>
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP = ROOT.parent
for d in (EXP / "medmap_final_demo", HERE, EXP / "medmap_er_reason_baselines" / "src", EXP / "medmap_er_reason_pilot" / "src"):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
from medmap_demo.assess import assess  # noqa: E402
from medmap_demo.events import EventStore  # noqa: E402
from medmap_demo.model_adapter import PINNED_SHA256, SEALED_RUN, DModel  # noqa: E402
from medmap_demo.replay import replay  # noqa: E402
from medmap_demo.scenarios import demo_case  # noqa: E402
import rc_rules as RU  # noqa: E402
import rc_sentences as SS  # noqa: E402

SC = (-2, -1, 0, 1, 2)
DEMO = EXP / "medmap_final_demo" / "outputs" / "demo_20261116_01" / "demo_results.json"
SEALED = Path.home() / "medmap_model_root_cause_sealed"
OUT = ROOT / "outputs"
K_MARGIN = "margin_top_vs_runner_up"
K_C = "contrast_C(증가−감소 로짓 대비, 부호·크기 구간)"
H2_NAME = "H2 R2 고유 비질병명 특징 합의 참조 방향 기여"
H5_NAME = "H5 절편+후보 사전 기울기"
H3A_NAME = "H3a argmax 의 근거 문장 둔감성(사전 우세)"
LABEL = "연구용 점수 — ER-REASON 전문가 점수 예측 모델(EXP-MAI-006 D, 정확 일치 약 0.41) 출력, 임상 판단 아님. 합성 문장에 정답 없음"


def bucket(v, cuts=(0.1, 0.5)):
    if v is None:
        return None
    a = abs(v)
    size = "작음" if a < cuts[0] else "중간" if a < cuts[1] else "큼"
    return ("+" if v > 0 else "−" if v < 0 else "0") + size


def qbin(v):
    return None if v is None else "<0.25" if v < 0.25 else "0.25~0.5" if v < 0.5 else "0.5~0.75" if v < 0.75 else "≥0.75"


def fold_hashes() -> dict:
    u = json.loads((SEALED_RUN / "s1_unmasked.json").read_text(encoding="utf-8"))["reload"]["folds"]
    return {int(f["fold"]): f["sha256"] for f in u}


def softmax(z):
    z = z - z.max()
    e = np.exp(z)
    return e / e.sum()


def summarize(p) -> dict:
    p = np.asarray(p, float)
    cum = np.cumsum(p)
    srt = np.sort(p)
    return {"probs": {str(s): round(float(v), 4) for s, v in zip(SC, p)}, "argmax": SC[int(p.argmax())],
            "top1_minus_top2_prob": round(float(srt[-1] - srt[-2]), 4),
            "p_increase": round(float(p[3] + p[4]), 4), "p_decrease": round(float(p[0] + p[1]), 4), "p_no_change": round(float(p[2]), 4),
            "expected_score(탐색, 선택 근거 아님)": round(float(np.dot(SC, p)), 3), "median_score(탐색, 선택 근거 아님)": SC[int(np.searchsorted(cum, 0.5))]}


class Explainer:
    """저장 파이프라인의 실제 변환기·계수로 로짓 분해(읽기 전용)."""

    def __init__(self, pipe):
        import pandas as pd
        self.pd = pd
        self.pipe, self.feat, self.clf = pipe, pipe.named_steps["feat"], pipe.named_steps["clf"]
        self.names = np.array(self.feat.get_feature_names_out())
        self.index = {n: i for i, n in enumerate(self.names)}
        self.is_cand = np.array([n.startswith("candidate__") for n in self.names])
        self.ev_vec = self.feat.named_transformers_["evidence"]
        self.ev_vocab = self.ev_vec.vocabulary_
        self.analyzer = self.ev_vec.build_analyzer()
        assert self.clf.coef_.shape == (5, len(self.names)) and list(self.clf.classes_) == list(SC)

    def df(self, ev):
        return self.pd.DataFrame({"candidate": [SS.CANDIDATE], "evidence": [ev]})

    def decompose(self, ev: str) -> dict:
        x = self.feat.transform(self.df(ev))
        x = x.toarray()[0] if hasattr(x, "toarray") else np.asarray(x)[0]
        W, b = self.clf.coef_, self.clf.intercept_
        cand, evid = W[:, self.is_cand] @ x[self.is_cand], W[:, ~self.is_cand] @ x[~self.is_cand]
        logit = b + cand + evid
        p_pipe = self.pipe.predict_proba(self.df(ev))[0]
        return {"x": x, "intercept": b, "cand": cand, "evid": evid, "logit": logit, "p_manual": softmax(logit), "p_pipe": p_pipe,
                "pred_pipe": int(self.pipe.predict(self.df(ev))[0])}

    @staticmethod
    def contrast(v):
        """증가 대 감소 로짓 대비 C = mean(+1,+2) − mean(−2,−1) (해석용 요약)."""
        v = np.asarray(v)
        return float(v[3:5].mean() - v[0:2].mean())

    def representable(self, expr: str) -> bool:
        """엄격 정의: 2단어 이하는 그 n-gram 자체가 어휘에 있음, 3단어 이상은 구성 bigram 이 모두 어휘에 있음."""
        w = expr.lower().split()
        if len(w) <= 2:
            return " ".join(w) in self.ev_vocab
        return all(" ".join(w[i:i + 2]) in self.ev_vocab for i in range(len(w) - 1))

    def feature_contrast(self, j, x):
        return self.contrast(self.clf.coef_[:, j] * x[j])

    def oov_share(self, ev: str):
        toks = self.analyzer(ev)
        return None if not toks else float(np.mean([t not in self.ev_vocab for t in toks]))


def r2_only_features(E, x1, x2) -> list:
    """R2 에서 활성이고 R1 에서 비활성인 근거 특징 중 질병명 토큰(pulmonary·embolism)을 포함하지 않는 것(H2 집합)."""
    return [j for j in np.where((x2 > 0) & (x1 == 0) & (~E.is_cand))[0]
            if not any(tok in SS.DISEASE_TOKENS for tok in str(E.names[j]).split("__", 1)[1].split())]


def feature_group_sums(E, x1, x2) -> dict:
    """R1→R2 증가−감소 대비 변화의 특징군별 합(R2 고유 / R1 고유 / 공유 재가중 / 후보) — 공개는 구간만."""
    W = E.clf.coef_
    c = np.array([E.contrast(W[:, j]) for j in range(len(E.names))])
    d = c * (x2 - x1)
    ev = ~E.is_cand
    return {"R2_only": float(d[ev & (x2 > 0) & (x1 == 0)].sum()), "R1_only": float(d[ev & (x1 > 0) & (x2 == 0)].sum()),
            "shared_reweight": float(d[ev & (x1 > 0) & (x2 > 0)].sum()), "candidate": float(d[E.is_cand].sum())}


def apply_mask(dec_pub: dict, H: dict, mask: bool):
    """후보 'pulmonary embolism' 훈련 환자 1~9명이면 후보 몫·근거 없음 예측 일치 문구를 공개에서 가림(2차 심사 반영)."""
    if not mask:
        return dec_pub, H
    import copy
    dec_pub, H = copy.deepcopy({k: v for k, v in dec_pub.items() if k != "EMPTY"}), dict(H)
    for v in dec_pub.values():
        v[K_MARGIN]["candidate"] = "가림"
        v[K_C]["candidate"] = "가림"
    for name in (H5_NAME, H3A_NAME):
        if name in H:
            H[name] = {**H[name], "note": "가림(후보 훈련 환자 1~9명 — 후보 몫·근거 없음 예측 관련 문구 비공개; 판정만 공개)"}
    return dec_pub, H


def main(run: str):
    out, sealed = OUT / f"rc1_{run}", SEALED / f"rc1_{run}"
    if out.exists() or sealed.exists():
        raise SystemExit("이미 있는 실행 식별자 — 덮어쓰지 않음")
    t0 = time.time()
    hashes = fold_hashes()
    m0 = DModel(fold=0).load()
    assert m0.status == "LOADED", m0.error
    E = Explainer(m0.pipe)
    S = {r[0]: r[4] for r in SS.SENTENCES}
    meta = {r[0]: r for r in SS.SENTENCES}

    # ---- 1. 재현(저장 결과 파일 직접 대조) ----
    demo = json.loads(DEMO.read_text(encoding="utf-8"))
    stored = {}
    for st in demo["steps"]:
        for r in st["assessment"]["rows"]:
            if r["lineage_id"] == "L-CTPA" and r["assessment"]["status"] == "SCORED":
                stored.setdefault(r["used_event_id"], (r["used_content"], r["assessment"]["probs"], r["assessment"]["score"]))
    rep = {}
    for eid, key in (("CT-R1", "R1"), ("CT-R2", "R2")):
        content, probs, score = stored[eid]
        now = m0.predict(SS.CANDIDATE, S[key])
        rep[key] = {"stored_content_equals_sentence": content == S[key], "max_abs_diff": max(abs(probs[s] - now["probs"][s]) for s in probs),
                    "stored_score": score, "score_now": now["score"]}
    reproduced = all(v["max_abs_diff"] <= 5e-5 and v["stored_content_equals_sentence"] for v in rep.values())

    # ---- 2. 입력 경로: 실제 시연 호출부(assess(replay(...), model))를 그대로 실행해 저장 결과와 대조 ----
    case, raws, steps = demo_case()
    store = EventStore().extend(raws)
    path_rows = {}
    for name, t in steps:
        a = assess(replay(store, case, datetime.fromisoformat(t)), m0)
        r = next((x for x in a["rows"] if x["lineage_id"] == "L-CTPA"), None)
        if r and r["assessment"]["status"] == "SCORED":
            path_rows[name] = (r["used_event_id"], r["used_content"], r["assessment"]["probs"], r["assessment"]["score"])
    demo_ct = {st["step"]: next((x for x in st["assessment"]["rows"] if x["lineage_id"] == "L-CTPA"), None) for st in demo["steps"]}
    path_match = all(path_rows[k] == (demo_ct[k]["used_event_id"], demo_ct[k]["used_content"], demo_ct[k]["assessment"]["probs"], demo_ct[k]["assessment"]["score"])
                     for k in path_rows)
    dR1, dR2 = E.decompose(S["R1"]), E.decompose(S["R2"])
    rep2 = m0.predict(SS.CANDIDATE, S["R2"])
    checks = {"stored_probs_reproduced(|Δ|≤5e-5)": reproduced,
              "demo_call_path(assess∘replay)_equals_stored": path_match and len(path_rows) >= 2,
              "replay_used_content_R1_R2_distinct": len({v[1] for v in path_rows.values()}) == 2,
              "candidate_text_same": case.hypothesis_text == SS.CANDIDATE,
              "class_order_-2..2": list(map(int, m0.pipe.classes_)) == list(SC),
              "manual_softmax_equals_predict_proba": bool(np.allclose(dR1["p_manual"], dR1["p_pipe"], atol=1e-9) and np.allclose(dR2["p_manual"], dR2["p_pipe"], atol=1e-9)),
              "argmax_equals_pipe_predict": SC[int(dR1["p_pipe"].argmax())] == dR1["pred_pipe"] and SC[int(dR2["p_pipe"].argmax())] == dR2["pred_pipe"],
              "evidence_feature_vectors_differ": not np.allclose(dR1["x"][~E.is_cand], dR2["x"][~E.is_cand]),
              "candidate_block_identical": bool(np.allclose(dR1["x"][E.is_cand], dR2["x"][E.is_cand])),
              "adapter_repeat_identical": rep2 == m0.predict(SS.CANDIDATE, S["R2"]),
              "fold0_hash_two_sources_equal": PINNED_SHA256.get(0) is not None and PINNED_SHA256.get(0) == hashes.get(0)}
    code_note = "DModel.predict 는 입력마다 새 DataFrame 을 만들고 상태를 저장하지 않음(코드 검토 메모, 판정 항목 아님)"

    # ---- 3. 로짓 분해(R1·R2·EMPTY) ----
    dE = E.decompose("")

    def margin(d):
        p = d["p_pipe"]
        a, b = int(np.argsort(p)[-1]), int(np.argsort(p)[-2])
        return {"top": SC[a], "runner_up": SC[b], "intercept": float(d["intercept"][a] - d["intercept"][b]), "candidate": float(d["cand"][a] - d["cand"][b]),
                "evidence": float(d["evid"][a] - d["evid"][b]), "total": float(d["logit"][a] - d["logit"][b])}
    dec_sealed, dec_pub = {}, {}
    for k, d in (("R1", dR1), ("R2", dR2), ("EMPTY", dE)):
        mg = margin(d)
        cc = {"intercept": E.contrast(d["intercept"]), "candidate": E.contrast(d["cand"]), "evidence": E.contrast(d["evid"])}
        dec_sealed[k] = {"logit": d["logit"].tolist(), "intercept": d["intercept"].tolist(), "candidate": d["cand"].tolist(), "evidence": d["evid"].tolist(),
                         "contrast_C": cc, "margin": mg}
        dec_pub[k] = {K_MARGIN: {"top": mg["top"], "runner_up": mg["runner_up"], **{p: bucket(mg[p]) for p in ("intercept", "candidate", "evidence", "total")}},
                      K_C: {p: bucket(v) for p, v in cc.items()}}
    # R1→R2 대비 변화 상위 특징(봉인)
    dx = dR2["x"] - dR1["x"]
    eff = np.array([E.contrast(E.clf.coef_[:, j]) * dx[j] for j in range(len(E.names))])
    order = np.argsort(-np.abs(eff))[:25]
    top_changes = [{"feature": str(E.names[j]), "dx": float(dx[j]), "contrast_effect": float(eff[j])} for j in order if eff[j] != 0]

    # ---- H2: R2 에만 있고 R1 에 없는 비질병명 특징의 대비 기여 ----
    x1, x2 = dR1["x"], dR2["x"]
    r2_only = r2_only_features(E, x1, x2)
    groups = feature_group_sums(E, x1, x2)
    h2_sum = float(sum(E.feature_contrast(j, x2) for j in r2_only)) if r2_only else None
    h2_sealed = [{"feature": str(E.names[j]), "contrast": E.feature_contrast(j, x2)} for j in r2_only]
    designated = {e: {"host": h, "representable(엄격)": E.representable(e),
                      "direction_bucket_in_host": bucket(sum(E.feature_contrast(E.index["evidence__" + t], (dR1 if h == "R1" else dR2)["x"])
                                                             for t in E.analyzer(e) if ("evidence__" + t) in E.index and t in E.analyzer(S[h])) or 0.0)}
                  for e, h in SS.DESIGNATED.items()}

    # ---- 4. 민감도(겹 0 주, 겹 1~4 보조) ----
    models = {0: m0}
    for f in range(1, 5):
        models[f] = DModel(fold=f, expected_sha256=hashes.get(f, "")).load()
    rows, dec_cache = [], {}
    for sid, grp, role, ref, txt, desc in SS.SENTENCES:
        d = E.decompose(txt)
        dec_cache[sid] = d
        s = summarize(d["p_pipe"])
        row = {"id": sid, "group": grp, "role": role, "ref": ref, "sentence": txt, "change": desc, **s, "oov_bin": qbin(E.oov_share(txt)) if txt else None}
        if ref:
            rs = summarize(dec_cache[ref]["p_pipe"])
            nr, nd = np.linalg.norm(dec_cache[ref]["x"][~E.is_cand]), np.linalg.norm(d["x"][~E.is_cand])
            row["delta_vs_ref"] = {"p_increase": round(s["p_increase"] - rs["p_increase"], 4), "p_decrease": round(s["p_decrease"] - rs["p_decrease"], 4),
                                   "p_minus2": round(s["probs"]["-2"] - rs["probs"]["-2"], 4), "p_no_change": round(s["p_no_change"] - rs["p_no_change"], 4),
                                   "inc_minus_dec": round((s["p_increase"] - s["p_decrease"]) - (rs["p_increase"] - rs["p_decrease"]), 4),
                                   "argmax_changed": s["argmax"] != rs["argmax"],
                                   "evidence_cosine_to_ref_bin": None if not (nr and nd) else
                                   round(round(float(np.dot(d["x"][~E.is_cand], dec_cache[ref]["x"][~E.is_cand]) / (nr * nd)) * 10) / 10, 1)}
        aux = {}
        for f in range(1, 5):
            mf = models[f]
            if mf.pipe is None:
                aux[str(f)] = {"status": mf.status}
                continue
            sf = summarize(mf.pipe.predict_proba(E.df(txt))[0])
            aux[str(f)] = ({"probs": sf["probs"], "argmax": sf["argmax"]} if sid in ("R1", "R2") else {"argmax": sf["argmax"], "p_increase": sf["p_increase"],
                                                                                                          "p_decrease": sf["p_decrease"]})
        row["other_folds(보조, 선택·교체 없음, 학습 자료 80% 공유 — 독립 반복 아님)"] = aux
        rows.append(row)
    by = {r["id"]: r for r in rows}

    def dpair(a, b, key="inc_minus_dec"):
        sa, sb = by[a], by[b]
        return (sb["p_increase"] - sb["p_decrease"]) - (sa["p_increase"] - sa["p_decrease"])

    jitter = [abs(by[i]["delta_vs_ref"]["p_increase"]) for i in SS.JITTER_SET] + [abs(by[i]["delta_vs_ref"]["p_minus2"]) for i in SS.JITTER_SET]
    fold_delta = {}
    for f in range(0, 5):
        if f == 0:
            p1, p2 = by["R1"]["probs"], by["R2"]["probs"]
        else:
            a1, a2 = by["R1"]["other_folds(보조, 선택·교체 없음, 학습 자료 80% 공유 — 독립 반복 아님)"][str(f)], by["R2"]["other_folds(보조, 선택·교체 없음, 학습 자료 80% 공유 — 독립 반복 아님)"][str(f)]
            if "probs" not in a1:
                continue
            p1, p2 = a1["probs"], a2["probs"]
        fold_delta[str(f)] = {"d_p_increase": round((p2["1"] + p2["2"]) - (p1["1"] + p1["2"]), 4), "d_p_minus2": round(p2["-2"] - p1["-2"], 4),
                              "argmax_R1": SC[int(np.argmax([p1[str(s)] for s in SC]))], "argmax_R2": SC[int(np.argmax([p2[str(s)] for s in SC]))]}

    # ---- H4 기준선(ER-REASON fold0 시험 행, 집계만) ----
    import bl1_models as BL
    Rr = BL.with_folds(BL.load(), BL.SALT)
    import polars as pl
    tr_cand = Rr.filter((pl.col("fold") != 0) & (pl.col("cand_n") == SS.CANDIDATE))   # 실행 1회차 오류 수정(체인 필터가 원본 길이 Series 참조)
    n_pat_cand = int(tr_cand["patientdurablekey"].n_unique())
    te_rows = [t for t in Rr.filter(Rr["fold"] == 0)["evidence"].to_list() if t]
    te_unique = sorted(set(te_rows))
    del Rr, tr_cand
    base_stats = []
    for t in te_rows:
        toks = E.analyzer(t)
        if toks:
            base_stats.append((len(toks), float(np.mean([x not in E.ev_vocab for x in toks]))))
    uniq_oov = [float(np.mean([x not in E.ev_vocab for x in E.analyzer(t)])) for t in te_unique if E.analyzer(t)]
    del te_rows, te_unique
    ntok = np.array([b[0] for b in base_stats])
    oovb = np.array([b[1] for b in base_stats])

    def matched(sid):
        n = len(E.analyzer(S[sid]))
        msk = (ntok >= 0.5 * n) & (ntok <= 2 * n)
        v = oovb[msk]
        o = E.oov_share(S[sid])
        return {"n_tokens": n, "oov": o, "n_matched_rows": int(msk.sum()), "median": float(np.median(v)) if len(v) else None,
                "p90": float(np.percentile(v, 90)) if len(v) else None, "ecdf_rank": float(np.mean(v < o)) if len(v) else None}
    m1, m2 = matched("R1"), matched("R2")
    h4_base_pub = {"n_rows": int(len(oovb)), "token_count_median": int(np.median(ntok)), "token_count_IQR": [int(np.percentile(ntok, 25)), int(np.percentile(ntok, 75))],
                   "oov_median_all_rows": round(float(np.median(oovb)), 2), "oov_median_unique_texts": round(float(np.median(uniq_oov)), 2),
                   "R1_length_matched": {"n_matched_rows": m1["n_matched_rows"], "ecdf_rank(0.05 단위)": None if m1["ecdf_rank"] is None else round(m1["ecdf_rank"] * 20) / 20,
                                         "oov_bin": qbin(m1["oov"])},
                   "R2_length_matched": {"n_matched_rows": m2["n_matched_rows"], "ecdf_rank(0.05 단위)": None if m2["ecdf_rank"] is None else round(m2["ecdf_rank"] * 20) / 20,
                                         "oov_bin": qbin(m2["oov"])}}

    # ---- 5·6. 판정(rc_rules) ----
    H, Hs = {}, {}
    v, note = RU.h7_implementation(checks)
    H["H7 실제 입력·특징 변환 구현 오류"] = {"verdict": v, "category": "계산상 확인", "note": note + f"; {code_note}"}
    d_inc = by["R2"]["p_increase"] - by["R1"]["p_increase"]
    d_m2 = by["R2"]["probs"]["-2"] - by["R1"]["probs"]["-2"]
    H["H6 최대 확률 단일 점수 선택이 확률 변화를 가림"] = {
        "verdict": RU.h6_argmax_masking(by["R1"]["argmax"], by["R2"]["argmax"], d_inc, d_m2), "category": "기지 결과의 기술(사후, 검정 아님)",
        "note": f"ΔP(증가)={d_inc:+.4f}, ΔP(−2)={d_m2:+.4f}, argmax {by['R1']['argmax']}→{by['R2']['argmax']}; R2 1·2위 확률 차 {by['R2']['top1_minus_top2_prob']}; "
                f"R2 에서도 P(감소) {by['R2']['p_decrease']} vs P(증가) {by['R2']['p_increase']} — '점수가 바뀌었어야 한다'는 뜻 아님. "
                f"의미·표면 보존 변형 흔들림 |ΔP| 최대 {max(jitter):.4f}, 중앙값 {float(np.median(jitter)):.4f}. 겹 0~4 ΔP(증가) 범위 "
                f"{min(v['d_p_increase'] for v in fold_delta.values()):+.4f}~{max(v['d_p_increase'] for v in fold_delta.values()):+.4f}"}
    mg = dec_sealed["R2"]["margin"]
    v5 = RU.h5_prior_tilt(mg["intercept"], mg["candidate"], mg["evidence"], by["EMPTY"]["argmax"] == by["R2"]["argmax"])
    H[H5_NAME] = {"verdict": v5, "category": "계산상 확인된 기여(분해)",
                                "note": f"R2 1위({mg['top']}) 대 2위({mg['runner_up']}) 로짓 차 구성: 절편 {bucket(mg['intercept'])}, 후보 {bucket(mg['candidate'])}, "
                                        f"근거 {bucket(mg['evidence'])}; 근거 없음 예측이 R2 와 같음 {by['EMPTY']['argmax'] == by['R2']['argmax']}"}
    flags = [by[i]["argmax"] == by["EMPTY"]["argmax"] for i in SS.H3A_DENOM]
    v3, r3 = RU.h3a_insensitivity(flags)
    loo = sorted({RU.h3a_insensitivity(flags[:i] + flags[i + 1:])[0] for i in range(len(flags))})
    H[H3A_NAME] = {"verdict": v3, "category": "합성 문장 관찰 반응(설명 후보)",
                                              "note": f"사전 한정 분모 {len(flags)}개 중 근거 없음과 같은 argmax {sum(flags)}개(비율 {r3:.2f}); 문장 1개 제외 시 판정 집합 {loo}; "
                                                      "H5 와 같은 현상의 다른 측면일 수 있어 독립 증거 아님"}
    name_d = {f"{a}→{b}": round(dpair(a, b), 4) for a, b in SS.NAME_PAIRS}
    H["H3b 질병명 표현 의존"] = {"verdict": "NOT_EVALUATED", "category": "기술 보고(판정 규칙 없음)",
                             "note": f"질병명 유무 교체 짝의 Δ(P증가−P감소): {name_d} — N1→N2·N3→N4 는 질병명 추가, A1→B2 는 질병명을 소견 표현으로 교체(제거); 'pulmonary' 토큰은 일부 남음"}
    neg = [abs(dpair(a, b)) for a, b in SS.NEG_PAIRS]
    ctl = [abs(dpair(a, b)) for a, b in SS.CONTROL_PAIRS]
    H["H1 부정 표현 편집에 대한 반응 크기"] = {"verdict": RU.h1_negation_response(neg, ctl), "category": "합성 문장 관찰 반응(설명 후보)",
                                       "note": f"부정 편집 |Δ(P증가−P감소)| {[round(x, 4) for x in neg]} 평균 {np.mean(neg):.4f} vs 비부정 대조 {[round(x, 4) for x in ctl]} 평균 {np.mean(ctl):.4f} "
                                               "(방향 기대 없음, 크기만 비교; 대조 편집은 1~3단어로 크기가 부정 편집과 같지 않음)"}
    H[H2_NAME] = {
        "verdict": RU.h2_designated_expression(h2_sum), "category": "계산상 확인된 기여(분해)",
        "note": f"R2 에만 있고 R1 에 없는 비질병명 특징(일반어·문서 유형어 포함, 지정 8개 표현과 다른 집합) {len(r2_only)}개의 증가−감소 로짓 대비 기여 합 {bucket(h2_sum)}(≤0 이면 '참조 방향으로 작동 안 함' — 미인식이 아니라 감소 쪽으로 학습됐을 수 있음); "
                f"지정 표현 엄격 표현 가능: { {e: v['representable(엄격)'] for e, v in designated.items() if v['host'] == 'R2'} }. 일부 분해 — R1→R2 전체 변화의 특징군별 합(구간): { {k: bucket(v) for k, v in groups.items()} }"}
    H["H4 학습·시연 문장 어휘 포함률 차이"] = {"verdict": RU.h4_vocab_shift(m1["oov"], m2["oov"], m1["p90"], m2["p90"], m1["median"], m2["median"], m1["n_matched_rows"], m2["n_matched_rows"]),
                                      "category": "합성 문장 관찰 반응(설명 후보)",
                                      "note": f"길이 맞춘 기준선(토큰 수 0.5~2배) 대비 R1 순위 {h4_base_pub['R1_length_matched']['ecdf_rank(0.05 단위)']}, R2 순위 {h4_base_pub['R2_length_matched']['ecdf_rank(0.05 단위)']} "
                                              "— CONTRADICTED 여도 '어휘 포함률이 분포 범위 안'까지만, 표현 분포 동일 아님"}

    mask_empty = 0 < n_pat_cand < 10
    dec_pub, H = apply_mask(dec_pub, H, mask_empty)
    pub_rows = []
    for r in rows:
        r2 = dict(r)
        if r["id"] == "EMPTY" and mask_empty:
            r2 = {k: r[k] for k in ("id", "group", "role", "sentence", "change")}
            r2["masked"] = "후보 훈련 환자 1~9명 — 사전 확률 가림"
        pub_rows.append(r2)
    pub = {"run_id": run, "experiment": "EXP-MAI-010", "label": LABEL,
           "design": "사후 설계 읽기 전용 분석 + 합성 문장 기술 민감도. 재학습 없음. '증가 쪽'은 언어적 참조 방향 — ER-REASON 점수 정의·임상 정답 아님",
           "stored_results_file_sha256": hashlib.sha256(DEMO.read_bytes()).hexdigest(),
           "model": {"fold0": m0.model_id, "other_folds_status": {str(f): models[f].status for f in range(1, 5)}},
           "reproduction": {k: {"max_abs_diff": v["max_abs_diff"], "stored_score": v["stored_score"], "score_now": v["score_now"]} for k, v in rep.items()},
           "implementation_checks": checks, "logit_decomposition(부호·구간)": dec_pub,
           "designated_expressions(정책 예외: 8개 일반 표현의 엄격 표현 가능 여부·기여 방향 구간만 공개)": designated,
           "sensitivity": pub_rows, "jitter_scale(의미·표면 보존 변형 |ΔP|)": {"max": round(max(jitter), 4), "median": round(float(np.median(jitter)), 4), "n": len(jitter)},
           "fold_R1_to_R2(보조)": fold_delta, "h4_baseline(집계)": h4_base_pub,
           "hypotheses": H,
           "reporting_rule": "판정은 비배타 — 여러 가설이 함께 지지될 수 있고 순위·'N개 지지' 집계를 하지 않음. '계산상 확인'과 '관찰 반응(설명 후보)'을 구분",
           "thresholds(관습적 값, 이론적 근거 없음; H6 0.10·H1 0.15 는 R1/R2 저장 확률을 본 뒤 정함)": RU.THR,
           "code_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (HERE / "rc1_analyze.py", HERE / "rc_sentences.py", HERE / "rc_rules.py")}}
    pub["elapsed_sec"] = round(time.time() - t0, 1)
    SEALED.mkdir(mode=0o700, exist_ok=True)
    os.chmod(SEALED, 0o700)
    sealed.mkdir(mode=0o700)
    out.mkdir(parents=True)
    (out / "rc1_public.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    f = sealed / "rc1_sealed.json"
    f.write_text(json.dumps({"decomposition": dec_sealed, "R1_to_R2_top_contrast_changes": top_changes, "h2_r2_only_features": h2_sealed, "h2_sum": h2_sum, "feature_group_sums": groups,
                             "h4_matched": {"R1": m1, "R2": m2}, "n_train_patients_candidate": n_pat_cand,
                             "sentence_oov_exact": {r[0]: (E.oov_share(r[4]) if r[4] else None) for r in SS.SENTENCES}}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(f, 0o600)
    print(json.dumps({k: v["verdict"] for k, v in H.items()}, ensure_ascii=False), "reproduced", reproduced, "->", out)


if __name__ == "__main__":
    main(sys.argv[1])
