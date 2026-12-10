"""87회차: LEAN 실행기 = FULL 실행기 (JV 가 읽는 필드 기준). 입력 = 요청 JSON 목록 파일(합성 사례에서 기록)."""
import json, os, subprocess, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
W = H / "vcore/b09_worker85.py"
B10 = H.parent / "base11_combo"


def proj(out):
    return {"input_dropped": out.get("input_dropped"), "finding_literals": out.get("finding_literals"), "evidence_index": out.get("evidence_index"),
            "hypothesis_leaks": out.get("hypothesis_leaks"), "self_support_violations": out.get("self_support_violations"), "status": out.get("status"),
            "reviews": [{k: rv.get(k) for k in ("label", "concept", "existence", "support_level", "contradicting_rules", "applicability_exclusions", "pending_information")}
                        | {k: (rv.get("certainty") or {}).get(k) for k in ("criteria_paths", "criteria_met", "criteria_unconfirmed")} for rv in out.get("reviews", [])]}


def run(reqs, lean, lean2=False):
    env = dict(os.environ, MEDMAP_WORKER_LEAN="1" if lean else "0", MEDMAP_WORKER_LEAN2="1" if lean2 else "0")
    inp = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in reqs)
    p = subprocess.run([sys.executable, "-I", str(W)], input=inp, capture_output=True, text=True, cwd=str(B10), env=env)
    return [json.loads(l) for l in p.stdout.splitlines()]


if __name__ == "__main__":
    reqs = json.load(open(sys.argv[1]))
    assert reqs, "요청 0건 — 시험 불가"
    a = run(reqs, False)
    fail = False
    for name, b in (("LEAN", run(reqs, True)), ("LEAN+LEAN2", run(reqs, True, True))):
        bad = [i for i, (x, y) in enumerate(zip(a, b)) if not x.get("ok") or not y.get("ok") or json.dumps(proj(x["out"]), sort_keys=True, default=str) != json.dumps(proj(y["out"]), sort_keys=True, default=str)]
        # 87회차 심사: 실행기가 둘 다 죽어 출력 0줄이면 불일치 0 으로 헛통과 → 출력 수 = 요청 수, 전원 ok 를 요구
        complete = len(a) == len(b) == len(reqs) and all(x.get("ok") for x in a) and all(y.get("ok") for y in b)
        print(f"{name}: 요청 {len(reqs)} · FULL 응답 {len(a)}(ok {sum(x.get('ok', False) for x in a)}) · {name} 응답 {len(b)}(ok {sum(y.get('ok', False) for y in b)}) · 불일치 {len(bad)} {bad[:10]} · 완전 {complete}")
        fail |= bool(bad) or not complete
    sys.exit(1 if fail else 0)
