"""BASE-07B-2 채점(추론과 분리). 정답 열람 전 검사 → 지표(PREREG_B07B2_AKI §6). 사용: ~/ai_env/bin/python -I score_b07b2.py <RUN_ID>

열람 전 검사(하나라도 실패하면 정답을 열지 않고 종료):
 V1 PREFREEZE 코드 해시 = 현재 · V2 PREDFREEZE 의 PREFREEZE 해시 일치 · V3 방법별 예측 해시 = runrecord 기록 = PREDFREEZE 기록
 V4 예측 파일 안 method 열 = 파일 방법 · nonce = runrecord nonce · nonce 서로 다름(복사 검출) · V5 실행 중 코드 변경 없음
 V6 분모: 방법별 (case_key, hour) 집합 = 입력 집합 · V7 보호 키 없음."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07b2spaths as P  # noqa: E402

CR = ("abs", "rel", "uo", "rrt", "stage")


class Refused(RuntimeError):
    pass


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def verify(sb: Path):
    pre = json.loads((sb / "PREFREEZE.json").read_text())
    pf = json.loads((sb / "PREDFREEZE.json").read_text())
    bad = [f for f, h in pre["code_sha256"].items() if not Path(f).exists() or sha(f) != h]
    if bad:
        raise Refused(f"V1_CODE_CHANGED:{[Path(b).name for b in bad][:5]}")
    if pf["prefreeze_sha256"] != sha(sb / "PREFREEZE.json"):
        raise Refused("V2_PREFREEZE_CHANGED")
    nonces = {}
    preds = {}
    for m in pre["methods"]:
        rec = json.loads((sb / "out" / f"runrecord_{m}.json").read_text())
        pfile = sb / "out" / f"pred_{m}.csv"
        h = sha(pfile)
        if not (h == rec["prediction_sha256"] == pf["methods"][m]["prediction_sha256_recorded"]) or sha(sb / "out" / f"runrecord_{m}.json") != pf["methods"][m]["runrecord_sha256"]:
            raise Refused(f"V3_PREDICTION_HASH:{m}")
        if rec["code_changed_during_run"]:
            raise Refused(f"V5_CODE_CHANGED_DURING_RUN:{m}")
        if rec.get("opens_blocked", 0):
            raise Refused(f"V8_GUARD_TRIPPED:{m}:{rec['opens_blocked']}")          # 실행 중 차단 = 방법 결과 무효(오류 행으로 삼켜졌을 수 있음)
        rows = list(csv.DictReader(open(pfile)))
        if {r["method"] for r in rows} != {m} or {r["nonce"] for r in rows} != {rec["nonce"]}:
            raise Refused(f"V4_PREDICTION_PROVENANCE:{m}")
        if rec["nonce"] in nonces:
            raise Refused(f"V4_NONCE_REUSED:{m}={nonces[rec['nonce']]}")
        nonces[rec["nonce"]] = m
        preds[m] = {(r["case_key"], int(r["hour_index"])): r for r in rows}
    exp = {(r["case_key"], int(r["hour_index"])) for r in csv.DictReader(open(sb / "input" / "inputs.csv"))}
    for m, d in preds.items():
        if set(d) != exp:
            raise Refused(f"V6_DENOMINATOR:{m}:missing={len(exp - set(d))}:extra={len(set(d) - exp)}")
    if {k for k, _ in exp} & set(pre["protected_case_keys"]):
        raise Refused("V7_PROTECTED_KEY")
    return pre, preds, sorted(exp)


def num(x):
    if x in ("", None, "None", "nan"):
        return None
    v = float(x)
    return None if v != v else int(round(v))


def refs():
    import score_b07b as S0
    R1, R2, B1 = {}, {}, {}
    for r in csv.DictReader(open(P.LABELS / "labels.csv")):
        k = (r["case_key"], int(r["hour_index"]))
        for c in CR:
            h, m, v = num(r[S0.HUMAN[c]]), num(r[S0.MACH[c]]), num(r[S0.VOTE[c]])
            R1.setdefault(c, {})[k] = h
            B1.setdefault(c, {})[k] = m
            R2.setdefault(c, {})[k] = v if v is not None else (h if (h is not None and h == m) else None)
    return R1, R2, B1


def reversal_times(series):
    """시간 순 [(h, stage)] → 최초 ≥1 뒤 처음 0 이 된 시각(None = 반전 없음/미확인)."""
    on = None
    for h, s in series:
        if s is not None and s >= 1 and on is None:
            on = h
        elif on is not None and s == 0:
            return on, h
    return on, None


def main(run):
    import score_b07b as S0
    sb = P.SANDBOX / run
    try:
        pre, preds, keys = verify(sb)
    except Refused as e:
        print("SCORE_REFUSED", e)
        return 2
    R1, R2, B1 = refs()
    by_stay = {}
    for k in keys:
        by_stay.setdefault(k[0], []).append(k)
    systems = {m: {c: {k: num(v[c]) for k, v in preds[m].items()} for c in CR} for m in preds}
    systems["B1"] = B1
    common = {c: [k for k in keys if all(systems[m][c].get(k) is not None for m in systems) and R1[c].get(k) is not None] for c in CR}
    res = {"run": run, "n_stays": len(by_stay), "n_hours": len(keys), "results": {}, "common_n": {c: len(common[c]) for c in CR}}
    for rn, ref in (("R1_human_initial", R1), ("R2_adjudicated", R2)):
        for sn, sv in systems.items():
            for c in CR:
                m_all, _ = S0.hourly(sv[c], ref[c], keys)
                m_all["applicability_rate_all_hours"] = sum(1 for k in keys if sv[c].get(k) is not None) / len(keys)
                for met in ("f1", "sensitivity", "specificity", "exact_stage_agreement"):
                    m_all[f"ci95_cluster_{met}"] = S0.cluster_ci(sv[c], ref[c], by_stay, met)
                m_com, _ = S0.hourly(sv[c], ref[c], common[c])
                res["results"].setdefault(rn, {}).setdefault(sn, {})[c] = {"own": m_all, "common": m_com, "stay": S0.stay_level(sv[c], ref[c], by_stay)}
    rec = {}
    for sn, sv in systems.items():
        d = []
        for s, ks in by_stay.items():
            ks = sorted(ks, key=lambda k: k[1])
            ro, rr = reversal_times([(k[1], R1["stage"].get(k)) for k in ks])
            so, sr = reversal_times([(k[1], sv["stage"].get(k)) for k in ks])
            d.append({"stay": s, "ref_onset": ro, "ref_reversal": rr, "sys_onset": so, "sys_reversal": sr,
                      "reversal_diff_h": (sr - rr) if (sr is not None and rr is not None) else None})
        rec[sn] = d
    res["reversal_vs_R1"] = rec
    err = {}
    for sn in systems:
        for s, ks in by_stay.items():
            err.setdefault(sn, {})[s] = {c: sum(1 for k in ks if R1[c].get(k) is not None and systems[sn][c].get(k) is not None and systems[sn][c][k] != R1[c][k]) for c in CR}
    res["per_stay_mismatch_vs_R1"] = err
    for m in [x for x in ("D", "D2") if x in preds]:
        ds = {}
        for v in preds[m].values():
            ds[v["status"]] = ds.get(v["status"], 0) + 1
        res[f"{m}_status_hours"] = ds
    res["errors"] = {m: sum(1 for v in preds[m].values() if v["error"]) for m in preds}
    if "E" in preds:
        res["E_evidence_rows_with_ids"] = sum(1 for v in preds["E"].values() if (num(v["evidence_n"]) or 0) > 0)
    res["identical_stage_hours"] = {f"{a}={b}": sum(1 for k in keys if systems[a]["stage"].get(k) == systems[b]["stage"].get(k))
                                    for a, b in (("C", "D"), ("D", "D2"), ("B2", "E"), ("C", "D2")) if a in systems and b in systems}
    (P.OUT / f"score_{run}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print("SCORE_OK", run, res["n_stays"], res["n_hours"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
