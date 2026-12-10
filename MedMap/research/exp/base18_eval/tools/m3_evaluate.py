"""BASE-18 트랙 1 — MIMIC-III 의사 경과 기록: 실제 의료진 판단 경로 집계 + 지식 경로 평가(로컬 결정적, 원문·ID 미출력, 2026-12-04).

입력: m3_stream_extract 결과(local_protected/m3_stream/part_*.parquet) — 기록별 질환 개념·표현 상태·소견·MinHash.
시간: charttime(없으면 chartdate) 순. 같은 입원(HADM) 안에서만 경로 구성. 복사 기록 = 직전 기록과 MinHash Jaccard ≥0.8.
분할: subject_id 해시(B18M3) 짝/홀 → DEV/EVAL. 자료 기반 기준선·문턱은 DEV 에서만. MIMIC-IV 와의 환자 중복은 확인 불가 → 독립 외부 검증 아님.
판단 경로(자동 추출, 사람 검증 전): 의심(SUSPECTED) · 감별 목록(같은 기록 의심 ≥2) · 확정(ASSERTED) · 배제(RULED_OUT) · 해결(RESOLVED) · 과거력(HISTORY).
평가 1 — 이후 새로 기록되는 질환의 선행 제시(기록 일치, 오진 아님):
  사건 = 기록 k 이후(j>k) 처음 ASSERTED 로 나타나는 질환 N(그 입원에서 k 까지 어떤 상태로도 언급 없음).
  기록 k 에서 각 방법이 5개 후보 제시(k 까지 정보만):
    POP   : DEV 에서 '나중에 새로 확정'이 가장 많은 질환 5(자료 기반, 환자 정보 미사용)
    COOC  : DEV 에서 '현재 판단 질환 X → 나중 새 질환 N' 빈도 상위(자료 기반)
    DM_DIFF: 현재 판단(의심·확정) 질환의 DisMech 감별진단 목록(선별 임상 지식)
    DM_PHENO: 기록 k 양성 소견 중 현재 판단으로 설명 안 되는 것을 DisMech 표현형으로 가장 많이 설명하는 질환(최소 설명 집합 탐욕 — G2 단순형)
    HSDN  : 기록 k 양성 소견과 문헌 공출현 관계가 가장 많은 질환(문헌 연관)
  지표: 사건 중 기록 k 에서 5개 후보에 N 이 있는 비율(같은 후보 수) · 사건까지 남은 기록 수.
평가 2 — 판단 변경 방향: 기록 k 에서 SUSPECTED 인 질환이 이후 ASSERTED(확정) 대 RULED_OUT(배제)로 갈 때,
  기록 k 의 DisMech 지지(표현형 일치 수)·반대(필수/매우 흔함 표현형의 음성) 로 방향을 구분하는가(AUROC) — 대조: 언급 횟수.
출력: outputs/m3/m3_summary.json · local_protected/m3_paths.parquet
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base17_eval" / "tools"))
PART = HERE / "local_protected" / "m3_stream"
OUT = HERE / "outputs" / "m3"
K = 5


def cell(n):
    return int(n) if n >= 11 else "<11"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import d4_dismech_kb as DK
    import d2_judge as J
    V = J.V()
    KB = DK.build()
    df = pd.concat([pd.read_parquet(f) for f in sorted(PART.glob("part_*.parquet"))], ignore_index=True)
    df = df.drop_duplicates("row_id")
    df["time"] = df.charttime.fillna(df.chartdate)
    df["split"] = ["EVAL" if int(hashlib.sha256(f"B18M3|{s}".encode()).hexdigest()[:8], 16) % 2 else "DEV" for s in df.subject_id]
    df = df.sort_values(["hadm_id", "time", "row_id"]).reset_index(drop=True)
    mh = np.array(df.minhash.tolist(), dtype=np.int64)
    same_h = (df.hadm_id.values[1:] == df.hadm_id.values[:-1])
    jac = (mh[1:] == mh[:-1]).mean(1)
    copied = np.zeros(len(df), bool)
    copied[1:] = same_h & (jac >= 0.8)
    df["copied"] = copied
    res = {"doc": __doc__.split("출력:")[0].strip(), "n_notes": len(df), "n_admissions": int(df.hadm_id.nunique()), "n_subjects": int(df.subject_id.nunique()),
           "notes_with_AP": float(df.has_ap.mean()), "notes_storetime_present": float(df.storetime.notna().mean()), "copied_from_previous(MinHash≥0.8)": float(df.copied.mean()),
           "split_admissions": df.drop_duplicates("hadm_id").split.value_counts().to_dict()}
    con = [json.loads(x) for x in df.concepts]
    fnd = [json.loads(x) for x in df.findings]
    # 판단 경로·전이
    st_cnt, trans, adm_flags = Counter(), Counter(), Counter()
    events = []                                     # (idx_k, N, idx_j)
    sus_out = []                                    # (idx_k, cui, outcome)
    hadm = df.hadm_id.values
    start = 0
    paths_rows = []
    while start < len(df):
        end = start
        while end < len(df) and hadm[end] == hadm[start]:
            end += 1
        seen, first_k = {}, {}
        flags = set()
        for i in range(start, end):
            c = con[i]
            if sum(1 for s in c.values() if s == "SUSPECTED") >= 2:
                flags.add("DIFFERENTIAL_LIST")
            for cui, s in c.items():
                st_cnt[s] += 1
                p = seen.get(cui)
                if p is None:
                    first_k[cui] = i
                    if i > start and s == "ASSERTED":
                        flags.add("NEW_ASSERTED_LATER")
                elif p != s:
                    trans[f"{p}->{s}"] += 1
                    if p == "SUSPECTED" and s in ("ASSERTED", "RULED_OUT"):
                        sus_out.append((first_k[cui], cui, s))
                        flags.add(f"SUSPECTED->{s}")
                    if p == "ASSERTED" and s in ("RULED_OUT", "RESOLVED"):
                        flags.add(f"ASSERTED->{s}")
                seen[cui] = s
                paths_rows.append((hadm[i], i - start, cui, s))
        # 새로 확정 사건: N 이 j 에서 처음 등장(ASSERTED), k ∈ [start, j)
        nassert = Counter(cui for i in range(start, end) for cui, st_ in con[i].items() if st_ == "ASSERTED")
        for cui, j in first_k.items():
            if j > start and con[j][cui] == "ASSERTED" and nassert[cui] >= 2:      # r2: 2회 이상 확정 기록(한 번 언급 잡음 제외)
                for k in {j - 1, start}:                 # 직전 기록(바로 앞 판단)·첫 기록(가장 이른 판단) — 메모리 절약 위해 두 시점만
                    if not df.copied.values[k]:
                        events.append((k, cui, j))
        for f in flags:
            adm_flags[f] += 1
        adm_flags["ADMISSIONS"] += 1
        if end - start >= 2:
            adm_flags["ADMISSIONS_GE2_NOTES"] += 1
        start = end
    pd.DataFrame(paths_rows, columns=["hadm", "k", "cui", "status"]).to_parquet(HERE / "local_protected" / "m3_paths.parquet", index=False)
    res["status_counts"] = dict(st_cnt)
    res["admissions_with"] = {k: cell(v) for k, v in adm_flags.items()}
    res["transitions"] = {k: cell(v) for k, v in trans.most_common(20)}
    # 평가 1 — 후보 제시
    split = df.split.values
    dev_ev = [e for e in events if split[e[0]] == "DEV"]
    pop = [c for c, _ in Counter(N for _, N, _ in dev_ev).most_common(K)]
    cooc = defaultdict(Counter)
    for k, N, j in dev_ev:
        for X, s in con[k].items():
            if s in ("ASSERTED", "SUSPECTED"):
                cooc[X][N] += 1
    hp_rel = lambda a, b: a == b or b in V["hp_anc"].get(a, ()) or a in V["hp_anc"].get(b, ())
    dm_cui2keys = KB["cui2dis"]
    c2k_get = lambda c: dm_cui2keys.get(c, ())
    key2cuis = {k: v["cuis"] for k, v in KB["kb"].items()}
    # 표현형 색인: HP → DisMech 질환 키
    hp2keys = defaultdict(set)
    for k, v in KB["kb"].items():
        for p in v["phenotypes"]:
            hp2keys[p["hp"]].add(k)

    def diff_cuis(dk):
        out = []
        for X in dk:
            for key in dm_cui2keys.get(X, ()):
                for d in KB["kb"][key]["differentials"]:
                    cs = V["lex"].get(tuple(J.D1.TOK.findall(str(d).lower()))) or ()
                    out += [c for c in cs if c in V["dis"]]
        return list(dict.fromkeys(out))

    def pheno_cover(dk, pos):
        expl_hp = set()
        for X in dk:
            for key in dm_cui2keys.get(X, ()):
                expl_hp |= {p["hp"] for p in KB["kb"][key]["phenotypes"]}
        un = [h for f in pos for h in V["cui2hp"].get(f, ()) if not any(hp_rel(h, e) for e in expl_hp)]
        sc = Counter()
        for h in un:
            for key in hp2keys.get(h, ()):
                sc[key] += 1
        out = []
        for key, _ in sc.most_common(10):
            out += [c for c in key2cuis[key]]
        return list(dict.fromkeys(out))

    def hsdn(pos):
        sc = Counter()
        for d, syms in V["hsdn"].items():
            n = len(syms & pos)
            if n:
                sc[d] = n
        return [d for d, _ in sc.most_common(K)]

    ev_eval = [e for e in events if split[e[0]] == "EVAL"]
    rng = np.random.default_rng(3)
    if len(ev_eval) > 30000:
        ev_eval = [ev_eval[i] for i in sorted(rng.choice(len(ev_eval), 30000, replace=False))]
    hits = {m: [] for m in ("POP", "COOC", "DM_DIFF", "DM_PHENO", "HSDN")}
    has = {m: [] for m in hits}
    dist = []
    cache_k = {}
    reach = [bool(c2k_get(N)) for k, N, j in ev_eval]
    for k, N, j in ev_eval:
        if k not in cache_k:
            dk = {X for X, s in con[k].items() if s in ("ASSERTED", "SUSPECTED")}
            pos = {f for f, s in fnd[k].items() if s == "POS"}
            cc = Counter()
            for X in dk:
                cc.update(cooc.get(X, Counter()))
            cache_k[k] = {"POP": pop, "COOC": [c for c, _ in cc.most_common(K)], "DM_DIFF": [c for c in diff_cuis(dk) if c not in dk][:K],
                          "DM_PHENO": [c for c in pheno_cover(dk, pos) if c not in dk][:K], "HSDN": [c for c in hsdn(pos) if c not in dk][:K]}
        for m in hits:
            lst = cache_k[k][m]
            has[m].append(bool(lst))
            hits[m].append(N in lst)
        dist.append(j - k)
    res["eval1_new_dx_anticipation"] = {"n_events_EVAL(sampled≤30000)": len(ev_eval), "n_events_DEV": len(dev_ev), "notes_ahead_median": float(np.median(dist)) if dist else None,
                                        "hit@5": {m: float(np.mean(v)) for m, v in hits.items()},
                                        "method_gave_candidates": {m: float(np.mean(v)) for m, v in has.items()},
                                        "n_events_reachable_in_DisMech": int(sum(reach)),
                                        "hit@5_reachable_events": {m: float(np.mean([h for h, r in zip(hits[m], reach) if r])) if any(reach) else None for m in hits},
                                        "event_rule": "r2: 새 질환 = 입원 중 2회 이상 확정(ASSERTED) 기록, 복사 기록 시점 제외",
                                        "hit@5_when_candidates": {m: float(np.mean([h for h, g in zip(hits[m], has[m]) if g])) if any(has[m]) else None for m in hits}}
    # 평가 2 — 의심 → 확정/배제 방향
    from sklearn.metrics import roc_auc_score
    ys, sup_s, opp_s, cnt_s = [], [], [], []
    for k, cui, outc in sus_out:
        if split[k] != "EVAL":
            continue
        keys = dm_cui2keys.get(cui, ())
        if not keys:
            continue
        ph = [p for key in keys for p in KB["kb"][key]["phenotypes"]]
        pos = {h for f, s in fnd[k].items() if s == "POS" for h in V["cui2hp"].get(f, ())}
        neg = {h for f, s in fnd[k].items() if s == "NEG" for h in V["cui2hp"].get(f, ())}
        sup_s.append(sum(any(hp_rel(p["hp"], h) for h in pos) for p in ph))
        opp_s.append(sum(any(hp_rel(p["hp"], h) for h in neg) for p in ph if p["freq"] in ("OBLIGATE", "VERY_FREQUENT")))
        cnt_s.append(len(con[k]))
        ys.append(outc == "ASSERTED")
    ys = np.array(ys)
    if len(ys) > 20 and 0 < ys.mean() < 1:
        res["eval2_suspected_outcome"] = {"n": len(ys), "confirmed_rate": float(ys.mean()),
                                          "AUROC_dismech_support": float(roc_auc_score(ys, sup_s)), "AUROC_dismech_minus_oppose": float(roc_auc_score(ys, np.array(sup_s) - np.array(opp_s))),
                                          "AUROC_control_n_concepts_in_note": float(roc_auc_score(ys, cnt_s)), "frac_with_any_support": float(np.mean(np.array(sup_s) > 0)),
                                          "frac_with_any_oppose": float(np.mean(np.array(opp_s) > 0))}
    (OUT / "m3_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "doc"}, ensure_ascii=False, default=str)[:3000])


if __name__ == "__main__":
    main()
