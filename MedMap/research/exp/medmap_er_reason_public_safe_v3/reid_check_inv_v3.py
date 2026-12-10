import sys, json, math, itertools, time, numpy as np, polars as pl
from scipy.optimize import milp, LinearConstraint, Bounds
SCEN = sys.argv[1]  # S1 = 008+006 public, S2 = + 007 public D, S3 = S2 + zero-recall-diff==0 inference
SC = [-2,-1,0,1,2]; F = range(5); N = 782
J = json.load(open(__import__("os").path.expanduser("~/medmap-worktrees/main-ai/exp/medmap_er_reason_ordinal/outputs/s1_20261113_01/s1_ordinal.json")))
D6 = json.load(open(__import__("os").path.expanduser("~/medmap-worktrees/main-ai/exp/medmap_er_reason_baselines/outputs/s1_20261112_01/s1_models_public_v2.json")))
D7 = json.load(open(__import__("os").path.expanduser("~/medmap-worktrees/main-ai/exp/medmap_er_reason_error_audit/outputs/s1_20261112_02/s1_errors.json")))
idx = {k:i for i,k in enumerate(itertools.product(F, SC, SC, SC))}; nv = len(idx)
A, lo, hi = [], [], []
def row(fn):
    a = np.zeros(nv)
    for k,i in idx.items():
        v = fn(*k)
        if v: a[i] = v
    return a
def add(fn, l, h): A.append(row(fn)); lo.append(l); hi.append(h)
def eq(fn, v): add(fn, v, v)
def rnd(r, den, nd=2):  # integer counts c with round(c/den, nd) == r (inclusive, conservative)
    h = 0.5 * 10**-nd
    return math.ceil((r - h) * den - 1e-9), math.floor((r + h) * den + 1e-9)
sg = lambda v: (v > 0) - (v < 0)
V3 = json.load(open(__import__("os").path.expanduser("~/medmap-worktrees/main-ai/exp/medmap_er_reason_public_safe_v3/safe_summary_v3.json")))
J8 = json.load(open(__import__("os").path.expanduser("~/medmap-worktrees/main-ai/exp/medmap_er_reason_ordinal/outputs/s1_20261113_01/s1_ordinal_public_v2.json")))
rpf = [int(x) for x in J8["folds"]["rows_per_fold"]]                  # 겹 크기(공개)도 공격자 지식으로 가정(보수적)
gold = {int(k): v for k, v in D6["label_distribution"].items()}        # 정답 분포(기존 공개)도 공격자 지식으로 가정(보수적)
eq(lambda f,y,b,o: 1, N)
for f in F: eq(lambda ff,y,b,o,f=f: ff==f, rpf[f])
for s_ in SC: eq(lambda f,y,b,o,s_=s_: y==s_, gold[s_])
def P(pos): return (lambda f,y,b,o: b) if pos==2 else (lambda f,y,b,o: o)
st = lambda y,p: (sg(y)==sg(p)) and y!=0 and y!=p
zc = lambda y,p: (y!=p) and (y==0 or p==0)
D = V3["EXP-MAI-006(방법별, 환자 군집 95% 구간)"]["D"]; O = V3["EXP-MAI-008(순서형 vs 재현 D)"]["ORDINAL"]
add(lambda f,y,b,o: y==b, *rnd(D["exact"], N)); add(lambda f,y,b,o: sg(y)==sg(b), *rnd(D["direction"], N)); add(lambda f,y,b,o: abs(y-b), *rnd(D["mae"], N))
add(lambda f,y,b,o: y==o, *rnd(O["exact"], N)); add(lambda f,y,b,o: sg(y)==sg(o), *rnd(O["direction"], N)); add(lambda f,y,b,o: abs(y-o), *rnd(O["mae"], N))
d = V3["EXP-MAI-008(순서형 vs 재현 D)"]["mae_diff"]
l, h = rnd(abs(d), N); add(lambda f,y,b,o: abs(y-o)-abs(y-b), *((-h, -l) if d < 0 else (l, h)))
A = np.array(A); LC = LinearConstraint(A, lo, hi)
# truth (sealed) for sanity only
Pq = pl.read_parquet(__import__("os").path.expanduser("~/medmap_er_reason_ordinal_sealed/s1_20261113_01/predictions.parquet"))
x_true = np.zeros(nv)
for f,y,b,o in zip(Pq["fold"].to_list(), Pq["y"].to_list(), Pq["pred_base"].to_list(), Pq["pred_ord"].to_list()): x_true[idx[(f,y,b,o)]] += 1
ax = A @ x_true; print(SCEN, "n_constraints", len(lo), "truth satisfies all:", bool(np.all(ax >= np.array(lo)-1e-6) and np.all(ax <= np.array(hi)+1e-6)))
targets = {}
for name, pos in (("BASE",2),("ORDINAL",3)):
    p = P(pos)
    for a in SC:
        for c in SC: targets[f"{name} 5x5[{a},{c}]"] = row(lambda f,y,b,o,a=a,c=c,p=p: y==a and p(f,y,b,o)==c)
    for a in (-1,0,1):
        for c in (-1,0,1): targets[f"{name} 3x3[{a},{c}]"] = row(lambda f,y,b,o,a=a,c=c,p=p: sg(y)==a and sg(p(f,y,b,o))==c)
    targets[f"{name} nonzero→0"] = row(lambda f,y,b,o,p=p: y!=0 and p(f,y,b,o)==0)
    targets[f"{name} zero→±2"] = row(lambda f,y,b,o,p=p: y==0 and abs(p(f,y,b,o))==2)
    targets[f"{name} errors(nerr)"] = row(lambda f,y,b,o,p=p: y!=p(f,y,b,o))
    for t, fn in (("방향 반대", lambda y,q: sg(y)*sg(q)==-1), ("변화 없음 혼동", zc), ("강도", st)):
        targets[f"{name} type_count {t}"] = row(lambda f,y,b,o,p=p,fn=fn: fn(y,p(f,y,b,o)))
    targets[f"{name} rev 감소→증가"] = row(lambda f,y,b,o,p=p: y<0 and p(f,y,b,o)>0)
    targets[f"{name} rev 증가→감소"] = row(lambda f,y,b,o,p=p: y>0 and p(f,y,b,o)<0)
eb = lambda y,b: abs(y-b)
targets["chg closer"] = row(lambda f,y,b,o: b!=o and abs(y-o)<abs(y-b))
targets["chg farther"] = row(lambda f,y,b,o: b!=o and abs(y-o)>abs(y-b))
targets["chg same_dist"] = row(lambda f,y,b,o: b!=o and abs(y-o)==abs(y-b))
targets["chg toward0"] = row(lambda f,y,b,o: b!=o and abs(o)<abs(b))
targets["chg away0"] = row(lambda f,y,b,o: b!=o and abs(o)>abs(b))
targets["chg same_abs"] = row(lambda f,y,b,o: b!=o and abs(o)==abs(b))
res = {}
integ = np.ones(nv); bnd = Bounds(0, np.inf)
t0 = time.time()
for name, c in targets.items():
    tv = int(c @ x_true)
    out = []
    for sgn in (1, -1):
        r = milp(sgn*c, constraints=LC, integrality=integ, bounds=bnd, options={"time_limit": 60, "disp": False})
        out.append(None if r.x is None or r.status not in (0,) else round(sgn*r.fun))
    mn, mx = out[0], out[1]
    ok = mn is not None and mx is not None
    res[name] = {"recovered": ok and mn == mx, "width": (mx - mn) if ok else None, "solved": ok,
                 "truth_in_range": ok and mn <= tv <= mx, "true_is_1to9": 0 < tv < 10}
print("elapsed", round(time.time()-t0,1))
pass  # 결과 파일 저장 안 함(봉인 파생)
print("all solved", all(v["solved"] for v in res.values()), "truth in range all", all(v["truth_in_range"] for v in res.values() if v["solved"]))
rec = [k for k,v in res.items() if v["recovered"]]
print("RECOVERED (1~9 cells):", [k for k in rec if res[k]["true_is_1to9"]])
print("RECOVERED (>=10 or 0 cells):", [k for k in rec if not res[k]["true_is_1to9"]])
print("unsolved:", [k for k,v in res.items() if not v["solved"]])
print("narrow width<=2 1~9 cells:", [(k, v["width"]) for k,v in res.items() if v["solved"] and v["true_is_1to9"] and not v["recovered"] and v["width"]<=2])
