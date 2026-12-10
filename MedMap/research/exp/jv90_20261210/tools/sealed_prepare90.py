"""봉인 TEST 준비(docs/UNSEAL_TEST_90.md): 코호트 → 검사·영상·심전도 추출 → 특징 → 추가 특징 → MedMap 실행. 모두 local_protected/sealedT90/ 에.
사용: python tools/sealed_prepare90.py <단계: cohort|extract|feat|extra|medmap> — 화면 = 개수만."""
import sys
from pathlib import Path
import polars as pl
H90 = Path(__file__).resolve().parents[1]
H87 = H90.parent / "jv87_20261209"
ROOT = H90 / "local_protected/sealedT90"
LP = ROOT / "local_protected"
sys.path.insert(0, str(H87))
sys.path.insert(0, str(H90 / "tools"))
(ROOT / "outputs/real87").mkdir(parents=True, exist_ok=True)
LP.mkdir(parents=True, exist_ok=True)


def cohort():
    import real87.cohort87 as C
    C.allowed87 = lambda s: C.label_wo_nbi(s) == "TEST"
    C.H = ROOT
    C.main.__globals__["H"] = ROOT
    # main 은 eval87 을 해시로 만들고 v1 비교를 하지만 ROOT 엔 v1 파일이 없어 건너뜀 → 전부 평가로 표시
    C.main()
    c = pl.read_parquet(LP / "cohort87.parquet").with_columns(pl.lit(True).alias("eval87"))
    assert c.filter(pl.col("label_wo_nbi") != "TEST").height == 0
    c.write_parquet(LP / "cohort87.parquet")
    print("COHORT", c.height, "stays", c["subject_id"].n_unique(), "patients")


def extract():
    import real87.extract_labs87 as L, real87.extract_rad87 as R, real87.extract_ecg87 as E
    L.H, L.OUT = ROOT, LP / "labs87.parquet"
    R.H = ROOT
    E.H = ROOT
    L.main(); R.main(); E.main()
    print("EXTRACT_OK")


def feat():
    import real87.build_cases87 as B
    import same_budget90 as SB
    B.LP = LP
    SB.FEAT = LP / "feat90.jsonl"
    SB.featurize()


def extra():
    import feat_extra90 as X
    X.H87 = ROOT
    X.OUT = LP / "feat_extra90.jsonl"
    X.main()


def medmap(k, K):
    import real87.build_cases87 as B
    import real87.run_real87 as RR
    B.LP = LP
    RR.H = ROOT
    sys.argv = ["run_real87.py", "eval", "FULL", "0", str(k), str(K), "t90"]
    RR.main()


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "medmap":
        medmap(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {"cohort": cohort, "extract": extract, "feat": feat, "extra": extra}[step]()
