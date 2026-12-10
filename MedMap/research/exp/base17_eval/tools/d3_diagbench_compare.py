"""BASE-17 트랙 D — DiagBench 공개 사례: DiagAgent-7B 대 MedMap 검토 층 대 지식 단독 대 단계 기준선(같은 단계·같은 관측, 2026-12-04).

단계 t 의 기록된 중간 판단 D_t(재구성 경로의 'Current diagnosis')를 '의사 판단'으로 본다(실제 실시간 의사 기록 아님).
자동 정답(검증 안 됨, d2 채점기 정확도 추정 87.5%): D_t 가 최종 진단과 일치하는가 — 불일치 = '이후 바뀐 판단'(오진 아님).
DiagAgent 입력(공식 단일 단계 대화) = 사례 요약 + t 이전 단계(이전 D 와 검사·결과) — D_t 자체는 조건 A 에 없음, 조건 B 에 추가.
비교(재검토 필요 표시):
  STEP     : 단계 번호만(이른 단계일수록 불일치) — 순위 점수 −t
  KNOW     : BASE-16 d1 지식 설명 비율(낮을수록 표시) — 순위 점수
  DA_A     : DiagAgent(조건 A)의 현재 진단이 D_t 와 다르면 표시(이진)
  DA_B     : DiagAgent(조건 B: D_t 를 알려 주고 검토 요청)의 현재 진단이 D_t 와 다르면 표시
  MEDMAP_DB: 사전 고정 규칙 — DA_A 불일치 그리고 (지식 상태 NEEDS_CHECK/OPPOSE 또는 직전 단계 이후 새 이상 검사 결과 있음) — 검토 층(의사 판단 + 독립 후보 + 지식 + 새 근거)
진단 성능: 단계별 DiagAgent 현재 진단 = 최종(자동) vs 기록 D_t = 최종 · DiagAgent 최종 진단 정확도(FINAL) · 공식 그대로(정답 메시지 포함) 소표본.
검사 선택: DiagAgent 다음 검사 = 기록된 다음 검사(d2 exam_match, 공식 GPT 판정 대체) 적중률.
출력: outputs/d3/d3_summary.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import d2_judge as J  # noqa: E402
import d4_dismech_kb as DK  # noqa: E402

D1 = J.D1
DA = HERE / "outputs" / "diagagent"
OUT = HERE / "outputs" / "d3"  # v3 판정


def load(task, split):
    f = DA / f"diagagent_{task}_{split}.jsonl"
    if not f.exists():
        return {}
    out = {}
    for x in f.read_text().splitlines():
        o = json.loads(x)
        out[(o["note_id"], o.get("step"))] = o
    return out


def auroc(score, y):
    from scipy.stats import rankdata
    score, y = np.asarray(score, float), np.asarray(y, bool)
    if y.all() or (~y).all():
        return None
    r = rankdata(score)
    return float((r[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum()))


def binm(flag, y):
    flag, y = np.asarray(flag, bool), np.asarray(y, bool)
    return {"sensitivity": float(flag[y].mean()) if y.any() else None, "flag_on_consistent": float(flag[~y].mean()) if (~y).any() else None,
            "precision": float(y[flag].mean()) if flag.any() else None, "flag_rate": float(flag.mean())}


STRONG = {"OBLIGATE", "VERY_FREQUENT"}


def hp_rel(V, a, b):
    return a == b or b in V["hp_anc"].get(a, ()) or a in V["hp_anc"].get(b, ())


def kdm_review(V, K, Dt_cuis, pos, neg):
    """DisMech 선별 지식으로 D_t 검토: 지지(표현형 있음)·반대(필수/매우 흔함 표현형이 없음으로 확인)·설명 안 됨(D_t 의 DisMech 감별 질환 표현형엔 있고 D_t 엔 없음)."""
    keys = {k for c in Dt_cuis for k in K["cui2dis"].get(c, ())}
    if not keys:
        return "INSUFFICIENT", 0, 0, 0, [], []
    ph = [p for k in keys for p in K["kb"][k]["phenotypes"]]
    hp_pos = {h for f in pos for h in V["cui2hp"].get(f, ())}
    hp_neg = {h for f in neg for h in V["cui2hp"].get(f, ())}
    sup = sum(any(hp_rel(V, p["hp"], h) for h in hp_pos) for p in ph)
    opp = sum(any(hp_rel(V, p["hp"], h) for h in hp_neg) for p in ph if p["freq"] in STRONG)
    diffs = [d for k in keys for d in K["kb"][k]["differentials"] if d]
    dkeys = {kk for d in diffs for c in (V["lex"].get(tuple(J.D1.TOK.findall(str(d).lower()))) or ()) for kk in K["cui2dis"].get(c, ())}
    dph = {p["hp"] for k in dkeys for p in K["kb"][k]["phenotypes"]}
    unex = sum(1 for h in hp_pos if any(hp_rel(V, h, x) for x in dph) and not any(hp_rel(V, h, p["hp"]) for p in ph))
    tests = [t for k in keys for t in K["kb"][k]["tests"]]
    stt = "OPPOSE" if opp else ("NEEDS_CHECK" if unex else ("SUPPORTED" if sup else "INSUFFICIENT"))
    return stt, sup, opp, unex, tests, diffs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    V = J.V()
    K = DK.build()
    res = {"doc": __doc__.split("출력:")[0].strip(), "splits": {}}
    for split in ("DEV", "EVAL"):
        EX, RB, FI, FA = load("EXAM", split), load("REVIEW_B", split), load("FINAL", split), load("FINAL_OFFICIAL_ASIS", split)
        if not EX:
            continue
        rows = []
        for src in ("PMCOA", "MTSamples"):
            d = json.loads((D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8"))
            for k, c in d.items():
                if ("EVAL" if int(hashlib.sha256(f"B16D|{k}".encode()).hexdigest()[:8], 16) % 2 else "DEV") != split:
                    continue
                gt = c.get("diagnosis_results", "")
                steps = D1.steps_of(c)
                base = D1.extract(c.get("case_summary", ""), V)
                cum = list(base)
                new_abn_prev = False
                for t, st in enumerate(steps[:-1]):
                    e = EX.get((k, t))
                    if e is None or e.get("skip"):
                        cum += D1.extract(st["result"], V) + D1.lab_findings(st["result"], V)
                        continue
                    Dt = st["dx"]
                    cons = J.dx_match_v3(Dt, gt)
                    da = (e["parsed"] or {}).get("current_dx") or (e["parsed"] or {}).get("final_dx") or ""
                    rb = RB.get((k, t))
                    rbd = ((rb or {}).get("parsed") or {}).get("current_dx") or ((rb or {}).get("parsed") or {}).get("final_dx") or "" if rb else None
                    # 지식 상태(d1 방식 재사용)
                    Dc = {cc for cs, n, u in D1.extract(Dt, V) for cc in cs if cc in V["dis"] and not n}
                    Dk = [x for x in Dc if D1.has_k(V, x)]
                    pos = {f for cs, n, u in cum for f in cs if f in V["find"] and not n and not u}
                    voc = {f for f in pos if any(f in V["hsdn"].get(x, ()) or V["cui2hp"].get(f) for x in Dk)} if Dk else set()
                    rel = {f for f in pos if any(D1.related(V, x, f) for x in Dk)}
                    expl = len(rel) / len(voc) if voc else None
                    kstate = "INSUFFICIENT" if (not Dk or expl is None) else ("NEEDS_CHECK" if expl < 0.5 else "SUPPORTED")
                    negf = {f for cs, n, u in cum for f in cs if f in V["find"] and n}
                    dstt, dsup, dopp, dunex, dtests, ddiffs = kdm_review(V, K, Dc, pos, negf)
                    nxt_exam = re.sub(r"^Based on the .*?:", "", e.get("gt_exam", ""))
                    rows.append({"case": k, "src": src, "t": t, "consistent": cons, "da_dx": da, "da_match_final": J.dx_match_v3(da, gt),
                                 "da_disagree_Dt": not J.dx_match_v3(da, Dt) and not J.dx_match_v3(Dt, da), "rb_dx": rbd,
                                 "rb_disagree_Dt": (not J.dx_match_v3(rbd, Dt) and not J.dx_match_v3(Dt, rbd)) if rbd is not None else None,
                                 "expl": expl, "kstate": kstate, "new_abn": new_abn_prev,
                                 "dm_state": dstt, "dm_sup": dsup, "dm_opp": dopp, "dm_unex": dunex, "dm_has": bool(dtests or dsup or dopp or dunex or ddiffs) or dstt != "INSUFFICIENT",
                                 "dm_test_hit1": J.exam_match(dtests[0], [nxt_exam]) if dtests else None,
                                 "dm_test_hit_any": any(J.exam_match(t, [nxt_exam]) for t in dtests[:3]) if dtests else None,
                                 "dm_diff_contains_final": any(J.dx_match_v3(str(d), gt) for d in ddiffs) if ddiffs else None,
                                 "exam_hit": J.exam_match((e["parsed"] or {}).get("exam") or "", [re.sub(r"^Based on the .*?:", "", x) for x in [e.get("gt_exam", "")]]),
                                 "da_gave_final_early": bool((e["parsed"] or {}).get("is_final")), "da_failed": e.get("failed"), "da_truncated": e.get("truncated"), "sec": e.get("sec")})
                    labs = D1.lab_findings(st["result"], V)
                    new_abn_prev = len(labs) > 0
                    cum += D1.extract(st["result"], V) + labs
        R = rows
        y = np.array([not r["consistent"] for r in R])
        sp = {"n_cases": len({r["case"] for r in R}), "n_steps": len(R), "inconsistent_rate(auto)": float(y.mean()),
              "doctor_path_Dt_match_final": float(np.mean([r["consistent"] for r in R])),
              "DiagAgent_current_dx_match_final(A)": float(np.mean([r["da_match_final"] for r in R])),
              "judge": "v3 엄격(급성·만성·좌우 상충 불일치, 상위명 불인정) — FINAL 에 v2 완화 병기",
              "DiagAgent_gave_final_instead_of_exam": float(np.mean([r["da_gave_final_early"] for r in R])),
              "DiagAgent_exam_hit_vs_recorded_next(local)": float(np.mean([r["exam_hit"] for r in R])),
              "DiagAgent_failed": float(np.mean([bool(r["da_failed"]) for r in R])), "DiagAgent_truncated": float(np.mean([bool(r["da_truncated"]) for r in R])),
              "DiagAgent_sec_per_step_mean": float(np.mean([r["sec"] for r in R if r["sec"]]))}
        sp["review"] = {"STEP_auroc": auroc([-r["t"] for r in R], y)}
        kk = [r for r in R if r["expl"] is not None]
        sp["review"]["KNOW_auroc(subset with knowledge)"] = auroc([-r["expl"] for r in kk], [not r["consistent"] for r in kk])
        sp["review"]["KNOW_n"] = len(kk)
        sp["review"]["DA_A"] = binm([r["da_disagree_Dt"] for r in R], y)
        rbr = [r for r in R if r["rb_disagree_Dt"] is not None]
        if rbr:
            sp["review"]["DA_B"] = {**binm([r["rb_disagree_Dt"] for r in rbr], [not r["consistent"] for r in rbr]), "n": len(rbr)}
            sp["review"]["DA_A_same_steps_as_B"] = binm([r["da_disagree_Dt"] for r in rbr], [not r["consistent"] for r in rbr])
        dmr = [r for r in R if r["dm_state"] != "INSUFFICIENT"]
        sp["review"]["DISMECH_state"] = {"n_with_dismech_Dt": len(dmr), **{st_: {"inconsistent": float(np.mean([r["dm_state"] == st_ for r in dmr if not r["consistent"]])) if dmr else None,
                                                                              "consistent": float(np.mean([r["dm_state"] == st_ for r in dmr if r["consistent"]])) if dmr else None}
                                                                        for st_ in ("OPPOSE", "NEEDS_CHECK", "SUPPORTED")}}
        if dmr:
            sp["review"]["DISMECH_flag(OPPOSE|NEEDS_CHECK)"] = binm([r["dm_state"] in ("OPPOSE", "NEEDS_CHECK") for r in dmr], [not r["consistent"] for r in dmr])
            sp["review"]["DA_A_same_dismech_steps"] = binm([r["da_disagree_Dt"] for r in dmr], [not r["consistent"] for r in dmr])
        th = [r for r in R if r["dm_test_hit1"] is not None]
        sp["exam_knowledge"] = {"n_steps_Dt_has_dismech_tests": len(th), "DISMECH_first_test_hit": float(np.mean([r["dm_test_hit1"] for r in th])) if th else None,
                                "DISMECH_any_of_top3_tests_hit": float(np.mean([r["dm_test_hit_any"] for r in th])) if th else None,
                                "DiagAgent_exam_hit_same_steps": float(np.mean([r["exam_hit"] for r in th])) if th else None}
        dd = [r for r in R if r["dm_diff_contains_final"] is not None and not r["consistent"]]
        sp["alternative_knowledge"] = {"n_inconsistent_steps_with_dismech_differentials": len(dd),
                                       "DISMECH_differential_list_contains_final": float(np.mean([r["dm_diff_contains_final"] for r in dd])) if dd else None,
                                       "DiagAgent_current_dx_is_final_same_steps": float(np.mean([r["da_match_final"] for r in dd])) if dd else None}
        mm = [r["da_disagree_Dt"] and (r["kstate"] in ("NEEDS_CHECK", "OPPOSE") or r["new_abn"]) for r in R]
        sp["review"]["MEDMAP_DB"] = binm(mm, y)
        # 같은 표시 비율에서 단계 기준선(이른 단계부터 같은 비율 표시)
        for name, fl in (("DA_A", [r["da_disagree_Dt"] for r in R]), ("MEDMAP_DB", mm)):
            rate = float(np.mean(fl))
            order = np.argsort([r["t"] for r in R], kind="stable")
            m = np.zeros(len(R), bool)
            m[order[:int(round(rate * len(R)))]] = True
            sp["review"][f"STEP_at_same_flag_rate_as_{name}"] = binm(m, y)
        # 단계별
        byt = defaultdict(list)
        for r in R:
            byt[r["t"]].append(r)
        sp["by_step"] = {t: {"n": len(v), "doctor_Dt_match_final": float(np.mean([r["consistent"] for r in v])), "DA_match_final": float(np.mean([r["da_match_final"] for r in v]))}
                         for t, v in sorted(byt.items()) if len(v) >= 20}
        # 최종 진단
        for nm, F in (("FINAL", FI), ("FINAL_OFFICIAL_ASIS(gold message in input)", FA)):
            if F:
                v = [o for o in F.values() if not o.get("skip")]
                sp[nm] = {"n": len(v), "accuracy_v2_lenient": float(np.mean([J.dx_match((o["parsed"] or {}).get("final_dx") or o["raw_output"], o.get("gt_final") or "") for o in v])),
                          "accuracy(local judge)": float(np.mean([J.dx_match_v3((o["parsed"] or {}).get("final_dx") or o["raw_output"], o.get("gt_final") or "") for o in v])),
                          "gave_final_format": float(np.mean([bool((o["parsed"] or {}).get("is_final")) for o in v])), "failed": float(np.mean([bool(o.get("failed")) for o in v]))}
        res["splits"][split] = sp
    (OUT / "d3_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps({s: {k: v for k, v in d.items() if k not in ("by_step",)} for s, d in res["splits"].items()}, ensure_ascii=False, indent=1, default=float)[:4000])


if __name__ == "__main__":
    main()
