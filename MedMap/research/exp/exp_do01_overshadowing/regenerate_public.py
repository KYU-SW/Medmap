"""EXP-DO-01A 공개 파일 재생성(deviation 2026-11-24, 검증 FAILED_VERIFICATION 의 공개 가림 1건 대응).
- 입력: 봉인 pilot_sealed.json 의 cases·flow 만 읽는다(실데이터 원본 재접근·재실행 없음).
- 출력: outputs/<RUN_ID>/pilot_public_v2.json (권한 600). 원 pilot_public.json 은 읽기만 하고 수정·삭제하지 않는다.
- 자동 대조:
  (1) 재생성 판정·태그 정확값 = 봉인 aggregate 정확값
  (2) 원 공개 파일에서 가리지 않은 칸 = v2 의 같은 칸(v2 가 추가로 가린 칸은 별도 집계)
  (3) v2 의 1~9 직접 노출 0(사건 단위 audit 포함 전수)
  (4) 교차 경로 점검기 역산 0
- 표준출력에는 개수·판정만 쓰고 1~9 정확값은 쓰지 않는다.
사용: ~/ai_env/bin/python -B regenerate_public.py <RUN_ID>
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_dev_pilot as P  # noqa: E402


def flat(o, prefix=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, f"{prefix}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from flat(v, f"{prefix}/{i}")
    else:
        yield prefix, o


def small_exposed(o) -> list:
    return [k for k, v in flat(o) if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 10]


def main(run_id: str) -> int:
    sealed_p = P.SEALED / run_id / "pilot_sealed.json"
    pub_dir = HERE / "outputs" / run_id
    orig_p = pub_dir / "pilot_public.json"
    out_p = pub_dir / "pilot_public_v2.json"
    if out_p.exists():
        sys.exit("BLOCKED: pilot_public_v2.json 이미 존재(덮어쓰기 금지)")
    sealed = json.loads(sealed_p.read_text(encoding="utf-8"))
    orig = json.loads(orig_p.read_text(encoding="utf-8"))
    evals = sealed["cases"]
    agg = P.public_aggregate(evals)
    v2 = {"run_id": run_id, "version": "v2", "regenerated_from": "pilot_sealed.json cases·flow (deviation 2026-11-24, field=metric_unit)",
          "flow": P.public_flow(sealed["flow"]), "aggregate": agg}
    report = {}
    # (1) 봉인 정확값 대조: 재계산 판정·태그 = 봉인 aggregate
    sa = P.sealed_aggregate(evals)
    mism = 0
    for sec in ("decisions_observed", "decisions_structural", "tags_observed", "tags_structural"):
        for tp in ("T0", "T1"):
            for k, v in sa[sec][tp].items():
                if sealed["aggregate"][sec][tp].get(k) != v:
                    mism += 1
    report["sealed_recompute_mismatch"] = mism
    # (2) 원 공개 비가림 칸 vs v2
    o_flat = dict(flat(orig))
    v_flat = dict(flat(v2))
    same = diff = newly_masked = 0
    for k, v in o_flat.items():
        if not isinstance(v, int) or isinstance(v, bool) or k not in v_flat:
            continue
        w = v_flat[k]
        if w == P.MASK:
            newly_masked += 1
        elif w == v:
            same += 1
        else:
            diff += 1
    report["orig_unmasked_cells_equal_in_v2"] = same
    report["orig_unmasked_cells_different_in_v2"] = diff
    report["orig_unmasked_cells_newly_masked_in_v2"] = newly_masked
    # (3) 1~9 노출, (4) 교차 경로
    report["v2_small_number_exposures"] = len(small_exposed(v2))
    report["v2_cross_leaks"] = len(P.find_cross_leaks(evals, agg))
    report["v2_cross_masked_rows"] = agg["cross_suppression"]["masked_rows"]
    ok = mism == 0 and diff == 0 and report["v2_small_number_exposures"] == 0 and report["v2_cross_leaks"] == 0
    report["result"] = "PASS" if ok else "FAIL"
    v2["regeneration_check"] = {"result": report["result"], "note": "상세 대조 수치는 실행 표준출력/로그에만(공개 파일에 메타 개수를 넣지 않음)"}
    fd = os.open(out_p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(v2, f, ensure_ascii=False, indent=1, default=str)
    os.chmod(out_p, 0o600)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
