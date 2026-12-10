"""85회차 누적 회귀 시험 실행기(지시 3·21절). 모든 시험 묶음(기존 + 85회차) 실행 → 시험별 PASS/FAIL 추출 → 결함 등록부(tests/defect_registry85.yaml) 대조.
등록부의 시험 참조가 로그에 없으면 MISSING(실패). 실패한 시험을 지우거나 기대값을 바꾸지 않는다 — 기존 시험의 '설명된 실패'는 KNOWN_STALE 목록에 근거와 함께 남긴다.
실행: ~/ai_env/bin/python -I tests/run_regression85.py <태그>  → logs/<태그>/*.log · outputs/regression85_<태그>.json · docs/REGRESSION85_<태그>.md
종료 코드 = (등록부 결함 중 실패·누락 수) + (설명되지 않은 시험 실패 수)."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

H = Path(__file__).resolve().parents[1]
PY = str(Path.home() / "ai_env/bin/python")
SUITES = ["test_p0_defects", "test_followup_v2", "test_followup", "test_roles", "test_argumentation", "test_evaluator", "test_catalog",
          "test_integration", "test_acquire84", "test_mds", "test_v02", "test_v03", "test_r85", "test_scoring85", "test_contract85", "test_e2e85", "test_properties"]
# 기존 시험 중 실패 원인이 기능이 아니라 시험 자체(고장 주입 위치 등)로 확인된 것 — 시험은 수정하지 않고 실패를 그대로 기록, 대체 시험을 등록부에 연결.
KNOWN_STALE = {("test_v03", "X4"): "고장 주입 위치(criteria_b09_bridge._review)가 85회차 호출 경로(b10_adapter._review85)와 다름 — 현재 경로 주입 시 3조건 모두 참(대체 시험 test_r85::D85-09)"}
LINE = re.compile(r"^\[?(PASS|FAIL)\]?\s+(\S+)")


def run(tag):
    L = H / "logs" / tag
    L.mkdir(parents=True, exist_ok=True)
    meta = {}
    for s in SUITES:
        args = [PY, "-I", f"tests/{s}.py"] + (["40"] if s == "test_properties" else [])
        t = time.time()
        with open(L / f"{s}.log", "w") as fh:
            rc = subprocess.call(args, cwd=H, stdout=fh, stderr=subprocess.STDOUT, timeout=5400)
        meta[s] = {"rc": rc, "sec": round(time.time() - t, 1)}
        print(s, meta[s], flush=True)
    return meta


def parse(tag):
    out = {}
    for s in SUITES:
        p = H / "logs" / tag / f"{s}.log"
        rows = []
        for ln in (p.read_text(encoding="utf-8", errors="replace").splitlines() if p.exists() else []):
            m = LINE.match(ln.strip())
            if m:
                rows.append((m.group(1), m.group(2)))
        out[s] = rows
    return out


def main(tag):
    meta = run(tag) if "--parse-only" not in sys.argv else {}
    P = parse(tag)
    reg = yaml.safe_load((H / "tests" / "defect_registry85.yaml").read_text(encoding="utf-8"))["defects"]
    res = []
    for d in reg:
        refs = []
        for ref in d["tests"]:
            f, pre = ref.split("::", 1)
            hits = [r for r in P.get(f, []) if r[1].startswith(pre)] if pre else P.get(f, [])
            st = "MISSING" if not hits else ("FAIL" if any(r[0] == "FAIL" for r in hits) else "PASS")
            stale = [r for r in hits if r[0] == "FAIL" and (f, r[1]) in KNOWN_STALE]
            refs.append({"ref": ref, "status": st, "n": len(hits), "stale_fail": [r[1] for r in stale]})
        ok = all(r["status"] == "PASS" for r in refs if not r["stale_fail"])
        res.append({"id": d["id"], "wrong": d.get("wrong"), "function": d.get("function"), "fixed": d.get("fixed"), "refs": refs, "pass": ok})
    all_fail = [(s, r[1]) for s, rows in P.items() for r in rows if r[0] == "FAIL"]
    unexplained = [x for x in all_fail if x not in KNOWN_STALE]
    summ = {"tag": tag, "suites": meta, "n_checks": sum(len(v) for v in P.values()), "n_fail": len(all_fail), "unexplained_fail": unexplained,
            "known_stale_fail": [{"test": f"{a}::{b}", "why": KNOWN_STALE[(a, b)]} for a, b in all_fail if (a, b) in KNOWN_STALE],
            "registry_n": len(res), "registry_pass": sum(r["pass"] for r in res), "registry": res}
    (H / "outputs").mkdir(exist_ok=True)
    (H / "outputs" / f"regression85_{tag}.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# 85회차 누적 회귀 시험 — {tag}", "", f"시험 수 {summ['n_checks']} · 실패 {summ['n_fail']} · 설명되지 않은 실패 {len(unexplained)} · 결함 등록부 {summ['registry_pass']}/{summ['registry_n']} 통과", "",
          "| 결함 | 잘못된 동작 | 담당 함수 | 시험(상태) | 판정 |", "|---|---|---|---|---|"]
    for r in res:
        md.append(f"| {r['id']} | {str(r['wrong'])[:70]} | {str(r['function'])[:50]} | " + "<br>".join(f"{x['ref']}({x['status']}{',stale' if x['stale_fail'] else ''})" for x in r["refs"]) + f" | {'PASS' if r['pass'] else 'FAIL'} |")
    md += ["", "## 설명된(기능 아닌) 기존 시험 실패", ""] + [f"- {x['test']}: {x['why']}" for x in summ["known_stale_fail"]]
    md += ["", "## 설명되지 않은 실패", ""] + ([f"- {a}::{b}" for a, b in unexplained] or ["- 없음"])
    md += ["", "## 묶음별 실행", "", "| 묶음 | 종료 코드 | 초 |", "|---|---|---|"] + [f"| {k} | {v['rc']} | {v['sec']} |" for k, v in meta.items()]
    (H / "docs" / f"REGRESSION85_{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    bad = sum(1 for r in res if not r["pass"]) + len(unexplained)
    print(f"REGISTRY {summ['registry_pass']}/{summ['registry_n']} · checks {summ['n_checks']} · fail {summ['n_fail']} · unexplained {len(unexplained)}")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
