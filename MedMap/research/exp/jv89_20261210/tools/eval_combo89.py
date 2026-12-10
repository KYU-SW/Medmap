"""89회차 2번: 복합질환 최소 설명(파시모니 피복, 정확 계산) vs 단일 질환 순위·제품 엔진 순위·BASE-11 복합질환 검토.

기여 대상(연구 규칙 §2): 1번 판단 검증 — '기존·주 질환에 가려진 추가 질환 발견율'.
자료: DDXPlus release_validate_patients(합성, 개발 자료 — 공식 test 봉인 유지). 질환 지식: release_conditions(같은 생성기 지식 → 피복은 상한 확인 성격).
사례: 서로 다른 두 질환 환자 a·b 의 증거 합집합(나이·성별·첫 증거는 a). 정답 = {a 질환, b 질환}. 단일 사례(혼합 없음)는 '동반 질환 오경고' 측정용.
입력 조건: full = 모든 증거 · vocab = 89회차 통합 어휘로 표현 가능한 증거만 · common = 판단 엔진 대응 증거(EVMAP 12개 — BASE-10A 에서 실행 전 고정된 표)만.
방법(같은 사례·같은 입력):
  COVER    관찰 증상 전부를 설명하는 가장 작은 질환 집합(질환 지식 symptoms 만, 위험 요인은 설명 대상 아님). 크기 1→2 순서로 전수 — 최소 피복 전부 나열. 확률·가중치 없음.
  SINGLE   같은 지식으로 '설명하는 관찰 증상 수' 순위(동률 = 이름순, 비관 판정도 함께)
  MODEL    제품 감별 모델(MODEL_k10, 49질환 순위)
  B11F     BASE-11 복합질환 검토(F) 후보(단계 순) — 판단 엔진 10질환 범위만 알아봄, common 입력에서만
지표: 정답 쌍이 최소 피복 중 하나(any) · 최소 피복이 하나뿐이고 정답 쌍(unique) · 순위 방법은 상위 2/3/5 에 두 질환 모두 · 최소 피복 크기 분포 · 단일 사례 오경고율(최소 피복 크기 ≥2).
"""
from __future__ import annotations

import argparse
import ast
import json
import random
import sys
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
DDX = Path.home() / "medmap/data/ddxplus/en"
TARGET = {"Pulmonary embolism": "MM:PE", "Pneumonia": "MM:PNEUMONIA", "Acute COPD exacerbation / infection": "MM:COPD_EXACERBATION",
          "Possible NSTEMI / STEMI": "MM:MYOCARDIAL_INFARCTION", "Pulmonary neoplasm": "MM:LUNG_CANCER", "Anemia": "MM:IRON_DEFICIENCY_ANEMIA",
          "Acute pulmonary edema": "MM:HEART_FAILURE"}
SEED = 20261210


def base(t: str) -> str:
    return t.split("_@_")[0]


def min_covers(obs: set[str], sym: dict[str, set[str]], max_k: int = 3):
    """obs 를 덮는 가장 작은 질환 집합 전부(크기 ≤ max_k). obs 비면 크기 0."""
    if not obs:
        return 0, []
    rel = {c: s & obs for c, s in sym.items() if s & obs}
    names = sorted(rel)
    for k in range(1, max_k + 1):
        out = [set(comb) for comb in combinations(names, k) if set().union(*(rel[c] for c in comb)) >= obs]
        if out:
            return k, out
    return None, []


def single_rank(obs: set[str], sym: dict[str, set[str]]):
    sc = {c: len(s & obs) for c, s in sym.items()}
    return sorted(sc, key=lambda c: (-sc[c], c)), sc


def topk_both(rank, truth, k, scores=None):
    """정답 둘 다 상위 k. scores 가 있으면 동률 비관 판정도: k 번째 점수와 같은 점수의 다른 질환이 앞설 수 있으면 실패."""
    opt = set(truth) <= set(rank[:k])
    if scores is None:
        return opt, opt
    if not opt:
        return False, False
    kth = scores[rank[k - 1]]
    tied_out = [c for c in rank[k:] if scores[c] == kth]
    tied_in_truth = [c for c in rank[:k] if scores[c] == kth and c in truth]
    pess = not (tied_out and tied_in_truth)
    return opt, pess


def load(n_pair_target: int, n_pair_any: int, n_single: int, split: str = "validate", seed: int = SEED):
    import pandas as pd
    df = pd.read_csv(DDX / f"release_{split}_patients", usecols=["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"])
    by = defaultdict(list)
    for i, p in enumerate(df.PATHOLOGY):
        by[p].append(i)
    rng = random.Random(seed)
    conds = sorted(by)
    cases = []
    def mk(kind, a, b):
        ra = df.iloc[a]
        toks = ast.literal_eval(ra.EVIDENCES)
        truth = [ra.PATHOLOGY]
        if b is not None:
            rb = df.iloc[b]
            toks = sorted(set(toks) | set(ast.literal_eval(rb.EVIDENCES)))
            truth.append(rb.PATHOLOGY)
        cases.append({"kind": kind, "rows": [int(a)] + ([int(b)] if b is not None else []), "truth": truth, "AGE": int(ra.AGE), "SEX": ra.SEX,
                      "INITIAL_EVIDENCE": ra.INITIAL_EVIDENCE, "toks": toks})
    tp = sorted(combinations(sorted(TARGET), 2))
    for i in range(n_pair_target):
        x, y = tp[i % len(tp)]
        mk("PAIR_TARGET", rng.choice(by[x]), rng.choice(by[y]))
    for _ in range(n_pair_any):
        x, y = rng.sample(conds, 2)
        mk("PAIR_ANY", rng.choice(by[x]), rng.choice(by[y]))
    for i in range(n_single):
        x = conds[i % len(conds)]
        mk("SINGLE_ANY", rng.choice(by[x]), None)
    for i in range(n_single // 2):
        x = sorted(TARGET)[i % len(TARGET)]
        mk("SINGLE_TARGET", rng.choice(by[x]), None)
    return cases


def run(a):
    conds = json.loads((DDX / "release_conditions.json").read_text(encoding="utf-8"))
    evid = json.loads((DDX / "release_evidences.json").read_text(encoding="utf-8"))
    sym = {c: set(v["symptoms"]) for c, v in conds.items()}
    symptom_codes = {e for e, v in evid.items() if not v["is_antecedent"]}
    sys.path.insert(0, str(EXP / "base10a_general" / "tools"))
    sys.path.insert(0, str(HERE / "tools"))
    import eval_ddxplus_b10a as E10
    evmap = E10.EVMAP
    # vocab = 89회차 통합 어휘(환자 앱·문진 한국어 이름)로 표현 가능한 DDXPlus 증거(개념의 ddx 코드). 위험 요인 개념도 포함.
    vocab = json.loads((HERE / "outputs/vocab89.json").read_text(encoding="utf-8"))
    vocab_ev = {e for c in vocab["concepts"].values() if not c.get("auto") for e in c["ddx"]}
    # 제품(웹 explain89.js)과 같은 계산: 단위 = 개념, 판단 지식 질환은 DDXPlus 증상 + 지침 기준 안의 관찰(CRITERION_FINDING)
    relj = json.loads((HERE / "outputs/relations89.json").read_text(encoding="utf-8"))
    crit = defaultdict(set)
    for r_ in relj["relations"]:
        if r_["role"] in ("CRITERION_FINDING", "GUIDELINE_COMPATIBLE") and r_["mm"]:   # 지침 근거 관계(진단 기준 관찰 + 지침상 나타날 수 있는 소견)
            crit[r_["mm"]].add(r_["concept"])
    import build_vocab89 as BV  # noqa: F401  (DDX_TO_MM 공유)
    ev2c = defaultdict(set)
    for cid, c in vocab["concepts"].items():
        for e in c["ddx"]:
            ev2c[e].add(cid)
    def explains_c(cond, cid):
        if set(vocab["concepts"][cid]["ddx"]) & sym[cond]:
            return True
        mm, match = BV.DDX_TO_MM.get(cond, (None, None))
        return bool(mm and match != "BROADER" and cid in crit[mm])
    hit_c = {cond: {cid for cid in vocab["concepts"] if explains_c(cond, cid)} for cond in sym}
    any_c = set().union(*hit_c.values())
    cases = load(a.n_pair_target, a.n_pair_any, a.n_single, a.split, a.seed)
    model = b11 = None
    if not a.no_model:
        from medmap.diagnosis import DiagnosisEngine
        from medmap.evidence import EvidenceCatalog
        cat = EvidenceCatalog()
        model = DiagnosisEngine(cat, "k10")
    if not a.no_b11:
        sys.path.insert(0, str(EXP / "base11_combo"))
        import b11paths  # noqa: F401
        import service_b11 as S11
        b11 = S11
    out = []
    t0 = time.time()
    for i, c in enumerate(cases):
        r = {k: c[k] for k in ("kind", "rows", "truth")}
        for cond in ("full", "vocab", "common"):
            toks = c["toks"] if cond == "full" else [t for t in c["toks"] if base(t) in (evmap if cond == "common" else vocab_ev)]
            obs = {base(t) for t in toks} & symptom_codes
            k, covers = min_covers(obs, sym)
            # 좁힌 최소 설명(COVER7): 후보 = 판단 지식이 있는 7질환만. 그 질환들로 설명 안 되는 증상은 '범위 밖'으로 빼고 센다.
            # COVER7C(제품 동일): 관찰 개념 → 7질환 범위 최소 피복, 어떤 지식에도 없는 개념 제외, 지식은 있으나 범위 밖 = out
            oc = {cid for t in toks for cid in ev2c.get(base(t), ())}
            oc = {cid for cid in oc if cid in any_c and vocab["concepts"][cid]["kind"] == "SYMPTOM"}   # 위험 요인은 설명 대상 아님
            h7 = {c: hit_c[c] & oc for c in TARGET}
            in7c = oc & set().union(*h7.values())
            k7c, covers7c = min_covers(in7c, {c: hit_c[c] for c in TARGET})
            sym7 = {c: sym[c] for c in TARGET}
            in7 = obs & set().union(*sym7.values())
            k7, covers7 = min_covers(in7, sym7)
            rank, sc = single_rank(obs, sym)
            d = {"n_obs": len(obs), "cover_k": k, "n_covers": len(covers),
                 "n_obs7": len(in7), "cover7_k": k7, "n_covers7": len(covers7), "covers7": [sorted(x) for x in covers7[:50]],
                 "cover7_union": sorted(set().union(*covers7)) if covers7 else [],
                 "n_obs_c": len(oc), "n_obs7c": len(in7c), "cover7c_k": k7c, "n_covers7c": len(covers7c), "covers7c": [sorted(x) for x in covers7c[:50]],
                 "cover7c_union": sorted(set().union(*covers7c)) if covers7c else [], "obs_concepts": sorted(oc),
                 "covers": [sorted(x) for x in covers[:50]], "cover_union": sorted(set().union(*covers)) if covers else [],
                 "single_top": rank[:5], "single_scores_top": [sc[x] for x in rank[:5]]}
            for kk in (1, 2, 3, 5):
                d[f"single_top{kk}"], d[f"single_top{kk}_pess"] = topk_both(rank, c["truth"], kk, sc) if kk > 1 else ((rank[0] in c["truth"]), None)
            if model is not None:
                init = c["INITIAL_EVIDENCE"] if cond == "full" or c["INITIAL_EVIDENCE"] in {base(t) for t in toks} else (sorted({base(t) for t in toks})[0] if toks else None)
                row2 = type("R", (), {"AGE": c["AGE"], "SEX": c["SEX"], "EVIDENCES": str(toks).replace('"', "'"), "INITIAL_EVIDENCE": init})
                try:
                    st, _ = E10.to_state(row2, cat)
                    mr = [x for x, _ in model.diagnose(st).ranking]
                except Exception as ex:  # noqa: BLE001
                    mr = [f"ERROR:{type(ex).__name__}"]
                d["model_top"] = mr[:15]
                d["model_top7"] = [x for x in mr if x in TARGET]   # 같은 범위로 좁힌 모델 순위
            if b11 is not None and cond == "common":
                obs_mm = sorted({evmap[base(t)] for t in toks})
                req = {"patient_id": "DDX", "as_of": "2150-03-10T10:00:00+00:00", "demographics": {"age": c["AGE"], "sex": c["SEX"]},
                       "observations": [{"code": x, "at": "2150-03-10T09:00:00+00:00"} for x in obs_mm], "labs": [], "working_diagnoses": []}
                try:
                    req = b11.eval_request(req)
                    case = b11.S.to_case(req)
                    v, rr, _ = b11.S._run(case)
                    _, cf = b11.analyze(v, rr, case, req, fix=True, info=False)
                    d["b11f"] = [[z["concept"], z["tier"]] for z in cf["candidates"]]
                except Exception as ex:  # noqa: BLE001
                    d["b11f"] = [[f"ERROR:{type(ex).__name__}", None]]
            r[cond] = d
        out.append(r)
        if i % 100 == 0:
            print("case", i, len(cases), f"{time.time() - t0:.1f}s", flush=True)
    od = Path(a.out)
    od.mkdir(parents=True, exist_ok=True)
    (od / "pred_combo89.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print("written", len(out), f"{time.time() - t0:.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-pair-target", type=int, default=315)
    ap.add_argument("--n-pair-any", type=int, default=300)
    ap.add_argument("--n-single", type=int, default=294)
    ap.add_argument("--no-model", action="store_true")
    ap.add_argument("--no-b11", action="store_true")
    ap.add_argument("--split", default="validate", choices=["validate", "train"])   # test 는 봉인(연구 규칙 §6)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", default=str(HERE / "outputs/combo89"))
    run(ap.parse_args())


if __name__ == "__main__":
    main()
