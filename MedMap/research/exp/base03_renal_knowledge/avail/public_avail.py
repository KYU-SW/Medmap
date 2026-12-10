"""봉인 집계 → 공개 집계. EXP-DO-08 public_08 의 가림 함수(1~9 칸·차분·보완 가림 complementary)를 그대로 재사용 + 기계 점검 check.
공개 전 기계 점검이 실패하면 공개본을 쓰지 않는다(읽기 전 점검)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "exp_do08_diag_perf"))
import public_08 as P8  # noqa: E402


def build(sealed: dict) -> dict:
    counts = {k: v for k, v in sealed["counts"].items()}
    pub = {"note": "BASE-03 신기능 가용성 — Ext-PE DEV, 환자 단위, 1~9 칸·차분·보완 가림", "availability": P8.count_table(counts),
           "sources_not_local": sealed.get("sources_not_local", []), "not_counted_out_of_scope": sealed.get("not_counted_out_of_scope", [])}
    return pub


def check(pub: dict) -> list:
    bad = P8.check({"flow": pub["availability"]})
    t = pub["availability"]
    if P8.complementary(t) != t:
        bad.append("availability:SINGLE_MASKED_IN_FAMILY")
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    pub = build(json.loads(Path(a.sealed).read_text(encoding="utf-8")))
    bad = check(pub)
    if bad:
        print("PUBLIC_CHECK_FAILED", len(bad))
        sys.exit(2)
    Path(a.out).write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PUBLIC_WRITTEN")


if __name__ == "__main__":
    main()
