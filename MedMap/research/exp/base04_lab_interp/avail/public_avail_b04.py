"""봉인 v2 집계 → 공개 집계. EXP-DO-08 public_08 가림(1~9 칸·같은 묶음 차분·보완 가림) 재사용 + 기계 점검 통과 시에만 공개본 작성."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "exp_do08_diag_perf"))
import public_08 as P8  # noqa: E402

TABLES = ("counts_v2", "counts_v1_same_rows", "unit_strings", "qualitative_terms", "lab_timing_rows")


def build(sealed: dict) -> dict:
    pub = {"note": "BASE-04 신기능 가용성 v2 — Ext-PE DEV 환자 단위(용어·단위 표는 행 수), 1~9·차분·보완 가림. 가용성일 뿐 진단 가능률·CDSS 정확도 아님"}
    for t in TABLES:
        pub[t] = P8.count_table(dict(sealed.get(t, {})))
    # 변경 1: 가려진 YES 칸 중 '없음(NO)'이 1~9 라서 가려진 경우만 YES 를 범위(전체−9 ~ 전체−1)로 표시 — NO '<10' 이 이미 알려 주는 것 이상을 드러내지 않음
    n = sealed.get("counts_v2", {}).get("COHORT:subjects:ALL:N")
    near = {}
    if isinstance(n, int):
        for k, v in sealed.get("counts_v2", {}).items():
            if k.endswith(":NO") and isinstance(v, int) and 0 < v < P8.MIN:
                y = k[:-3] + ":YES"
                if pub["counts_v2"].get(y) == P8.MASK:
                    near[y] = f"{n - (P8.MIN - 1)}–{n - 1}"
    pub["near_total_ranges"] = near
    pub["sources_not_local"] = sealed.get("sources_not_local", [])
    pub["not_counted_out_of_scope"] = sealed.get("not_counted_out_of_scope", [])
    return pub


def check(pub: dict) -> list:
    bad = []
    for t in TABLES:
        tab = pub.get(t, {})
        bad += [f"{t}:{x}" for x in P8.check({"flow": tab})]
        if P8.complementary(tab) != tab:
            bad.append(f"{t}:SINGLE_MASKED_IN_FAMILY")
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
