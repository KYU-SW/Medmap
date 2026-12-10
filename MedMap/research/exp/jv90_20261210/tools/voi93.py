"""7차 판단 검증형 3단계 — 확인할 검사(근시적 정보가치, Heckerman 외) 개발 분할 교차검증만. 출력 outputs/voi93_cv.json(집계만).
겹마다 J1(판단 아는 검증 모델, 부스팅)을 학습. 시험 겹의 각 체류에서 응급실 퇴실까지 안 한 후보 검사 T 마다:
  VOI(T) = 평균 |p(T=v) − p0|, v = 학습 겹 같은 응급실 진단 환자의 T 값 10·30·50·70·90 백분위 (T|last=max=min=v, T|present=1).
추천 = VOI 최대 검사. 검증: 퇴실 후 48시간 안에 실제로 그 검사를 한 체류에서 실제 첫 결과를 넣은 p1 이 정답 쪽으로 움직였는가
  (달라짐이면 p1 > p0, 같음이면 p1 < p0) + 브라이어 점수 감소. 비교 = 미시행 후보 중 무작위 1개(seed 93)·가장 흔한 미시행 검사."""
import hashlib, json, random, sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingClassifier
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import train91 as T  # noqa: E402
import hybrid90 as HY  # noqa: E402

CAND = ["NTPROBNP", "TROPONIN_T_HS", "LACTATE", "PCO2", "PO2", "CK", "DDIMER"]
NAME2CODE = {"NTPROBNP": "NTPROBNP", "TROPONIN_T": "TROPONIN_T_HS", "LACTATE": "LACTATE", "PCO2": "PCO2", "PO2": "PO2", "CK": "CK", "DDIMER": "DDIMER"}
sys.path.insert(0, str(HY.H87))
from real87.extract_labs87 import ITEMS  # noqa: E402


class Vec:
    """HY.matrix 와 같은 규칙(20 체류 이상·중앙값 대치+결측 표시·진단 원-핫·추가 특징·표준화)을 고쳐 쓸 수 있게."""
    def __init__(self, rows, extra):
        from collections import Counter
        c = Counter(k for r in rows for k in r["f"])
        self.keys = sorted(k for k, n in c.items() if n >= 20)
        num = [k for k in self.keys if k.endswith(("|last", "|max", "|min", "|v2_last"))]
        self.med = {k: float(np.median([r["f"][k] for r in rows if k in r["f"]])) for k in num}
        self.extra = extra
        self.ekeys = sorted({k for r in rows for k in extra(r)})
        X = np.array([self._raw(r["f"], r) for r in rows])
        self.mu, self.sd = X.mean(0), X.std(0)
        self.sd[self.sd == 0] = 1.0

    def _raw(self, f, r):
        x = []
        for k in self.keys:
            if k in self.med:
                x += [f.get(k, self.med[k]), 0.0 if k in f else 1.0]
            else:
                x.append(f.get(k, 0.0))
        e = self.extra(r)
        x += [e.get(k, 0.0) for k in self.ekeys]
        x += [1.0 if r["ed_dz"] == d else 0.0 for d in T.DZS]
        return x

    def __call__(self, r, f=None):
        return (np.array(self._raw(r["f"] if f is None else f, r)) - self.mu) / self.sd


def with_test(f, code, v):
    g = dict(f)
    g[f"{code}|last"] = g[f"{code}|max"] = g[f"{code}|min"] = float(v)
    g[f"{code}|present"] = 1.0
    return g


def later_results(dev):
    """퇴실 후 48시간 안 첫 결과(후보 검사만)."""
    import polars as pl
    co = pl.read_parquet(HY.H87 / "local_protected/cohort87.parquet").select(["stay_id", "subject_id", "outtime"])
    out_t = {str(r["stay_id"]): (str(r["subject_id"]), r["outtime"]) for r in co.iter_rows(named=True)}
    want = {i for i, n in ITEMS.items() if n in NAME2CODE}
    lb = pl.read_parquet(HY.H87 / "local_protected/labs87.parquet").filter(pl.col("itemid").is_in(list(want)))
    lb = lb.with_columns([pl.col("subject_id").cast(pl.Utf8), pl.col("charttime").cast(pl.Utf8).str.to_datetime(strict=False),
                          pl.col("valuenum").cast(pl.Float64, strict=False)]).filter(pl.col("valuenum").is_not_null()).sort("charttime")
    by = defaultdict(list)
    for r in lb.iter_rows(named=True):
        by[r["subject_id"]].append(r)
    res = {}
    for r in dev:
        sid = str(r["stay_id"])
        subj, ot = out_t[sid]
        ot = ot if not isinstance(ot, str) else None
        if ot is None:
            from datetime import datetime
            ot = datetime.fromisoformat(str(out_t[sid][1]).replace("T", " "))
        got = {}
        for x in by.get(subj, []):
            if ot < x["charttime"] <= ot + timedelta(hours=48):
                code = NAME2CODE[ITEMS[int(x["itemid"])]]
                got.setdefault(code, x["valuenum"])
        res[sid] = got
    return res


def main():
    dev, _, mm, ex, demo = T.load()
    later = later_results(dev)
    rng = random.Random(93)
    stats = {k: {"n": 0, "toward": 0, "brier_gain": 0.0} for k in ("VOI", "RANDOM", "COMMON")}
    rec_count = defaultdict(int)
    n_alert_with_missing = 0
    for f in range(5):
        tr = [r for r in dev if T.fold(r["subject_id"]) != f]
        te = [r for r in dev if T.fold(r["subject_id"]) == f]
        ext = T.min_count_extra(tr, T.make_extra(mm, ex, demo, True))
        V = Vec(tr, ext)
        m = HistGradientBoostingClassifier(**T.GB).fit(np.array([V(r) for r in tr]), T.y(tr))
        qs = {(d, c): np.percentile([r["f"][f"{c}|last"] for r in tr if r["ed_dz"] == d and f"{c}|last" in r["f"]] or [np.nan], [10, 30, 50, 70, 90])
              for d in T.DZS for c in CAND}
        common = sorted(CAND, key=lambda c: -sum(1 for r in tr if f"{c}|last" in r["f"]))
        for r in te:
            missing = [c for c in CAND if f"{c}|last" not in r["f"] and not np.isnan(qs[(r["ed_dz"], c)]).any()]
            if not missing:
                continue
            p0 = m.predict_proba(V(r)[None])[0, 1]
            voi = {c: float(np.mean([abs(m.predict_proba(V(r, with_test(r["f"], c, v))[None])[0, 1] - p0) for v in qs[(r["ed_dz"], c)]])) for c in missing}
            n_alert_with_missing += 1
            pick = {"VOI": max(missing, key=lambda c: voi[c]), "RANDOM": rng.choice(missing), "COMMON": next(c for c in common if c in missing)}
            rec_count[pick["VOI"]] += 1
            yv = 1 if r["label"] == "NOT_AT_DISCHARGE" else 0
            for k, c in pick.items():
                v = later.get(str(r["stay_id"]), {}).get(c)
                if v is None:
                    continue
                p1 = m.predict_proba(V(r, with_test(r["f"], c, v))[None])[0, 1]
                s = stats[k]
                s["n"] += 1
                s["toward"] += int((p1 > p0) if yv else (p1 < p0))
                s["brier_gain"] += (p0 - yv) ** 2 - (p1 - yv) ** 2
    for s in stats.values():
        s["toward_rate"] = round(s["toward"] / s["n"], 3) if s["n"] else None
        s["brier_gain_mean"] = round(s["brier_gain"] / s["n"], 5) if s["n"] else None
        s["brier_gain"] = round(s["brier_gain"], 3)
    out = {"protocol": "voi93 docstring", "stays_with_missing_candidate": n_alert_with_missing, "recommended_test_counts": dict(rec_count), "validation": stats}
    (H90 / "outputs/voi93_cv.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("VOI93_DONE")


if __name__ == "__main__":
    main()
