"""87회차: sufficient(vector) == sufficient(reference) — 모든 지식 묶음 · 무작위 상태 · 무작위 부분 배정. 그리고 analyze() 전체 결과 동일."""
import os, random, sys, time
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore import mds


def packs():
    import glob, yaml
    for f in sorted(glob.glob(str(H / "knowledge/diseases/*.yaml"))):
        yield yaml.safe_load(open(f))


def run(n_status=60, n_p=40, seed=87):
    rng = random.Random(seed)
    n_cmp = n_an = 0
    mism = []
    for pk in packs():
        for which in ("criteria", "refuting"):
            if not pk.get(which):
                continue
            root, leaves = mds.build_tree(pk, which)
            names = sorted(mds.leaf_names(root))
            for _ in range(n_status):
                st = {x: rng.choice("TFUUUC") for x in names}
                os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "reference"
                lr = mds.Logic(root, leaves, st)
                os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "vector"
                lv = mds.Logic(root, leaves, st)
                U = lr.unknowns()
                for _ in range(n_p):
                    p = {u: rng.choice("TF") for u in U if rng.random() < 0.4}
                    for want in ("T", "F"):
                        os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "reference"
                        a = lr.sufficient(p, want)
                        os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "vector"
                        b = lv.sufficient(p, want)
                        n_cmp += 1
                        if a != b:
                            mism.append((pk["disease"], which, st, p, want, a, b))
                if len(U) <= 9:   # analyze 전체 비교(reference 가 감당 가능한 크기)
                    os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "reference"
                    ar = mds.Logic(root, leaves, st).analyze()
                    os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "vector"
                    av = mds.Logic(root, leaves, st).analyze()
                    n_an += 1
                    if repr(ar) != repr(av):
                        mism.append((pk["disease"], which, st, "ANALYZE"))
    return n_cmp, n_an, mism


def run_cache(n_status=40, seed=88):
    """MEDMAP_LOGIC_CACHE=1 결과 == 캐시 없음 결과(analyze 전체·플래그). 같은 상태를 두 번 넣어 적중 경로도 확인."""
    rng = random.Random(seed)
    mism, n = [], 0
    os.environ["MEDMAP_SUFFICIENT_BACKEND"] = "vector"
    for pk in packs():
        for which in ("criteria", "refuting"):
            if not pk.get(which):
                continue
            root, leaves = mds.build_tree(pk, which)
            names = sorted(mds.leaf_names(root))
            for _ in range(n_status):
                st = {x: rng.choice("TFUUUC") for x in names}
                os.environ["MEDMAP_LOGIC_CACHE"] = "0"
                l0 = mds.Logic(root, leaves, st); a0 = l0.analyze()
                os.environ["MEDMAP_LOGIC_CACHE"] = "1"
                for _rep in range(2):
                    l1 = mds.Logic(*mds.build_tree(pk, which), st); a1 = l1.analyze()
                    n += 1
                    if repr(a0) != repr(a1) or (l0.truncated, l0.semantic_exact) != (l1.truncated, l1.semantic_exact):
                        mism.append((pk["disease"], which, st))
    os.environ["MEDMAP_LOGIC_CACHE"] = "0"
    return n, mism


if __name__ == "__main__":
    t = time.time()
    n, na, mism = run()
    print(f"sufficient 비교 {n} · analyze 비교 {na} · 불일치 {len(mism)} · {time.time()-t:.1f}s")
    for m in mism[:5]:
        print(m)
    bad = bool(mism)
    n2, mism2 = run_cache()
    print(f"캐시 analyze 비교 {n2} · 불일치 {len(mism2)}")
    sys.exit(1 if (bad or mism2) else 0)
