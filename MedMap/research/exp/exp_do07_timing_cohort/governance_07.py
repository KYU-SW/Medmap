"""EXP-DO-07 실데이터 관문 — governance_v5(USER_AUTHORIZED_AUTOMATED_VALIDATION, 개정 2)를 그대로 쓰고 실험 ID·파일 경로·고정 대상 실행기만 바꾼다(재설계 아님).
사용: import governance_07 as G7; G7.G.gate_v5(...) — 모듈 상수를 이 실험 값으로 바꾼 뒤 같은 함수를 호출한다."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
S3 = HERE.parent / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
import governance_v5 as G  # noqa: E402

G.GOV = HERE / "governance"
G.APPROVAL = G.GOV / "USER_APPROVAL_EXP-DO-07.json"
G.FROZEN = G.GOV / "FROZEN_07.json"
G.SAFETY = G.GOV / "SAFETY_TESTS_07.json"
G.PREREG = HERE / "PREREG_07.md"
G.DUC = S3 / "governance" / "DATA_USE_CONDITIONS_V5.md"
G.EXPERIMENT = "EXP-DO-07"
G.STATEMENT = "나는 EXP-DO-07 실데이터 실행을 위 범위로 직접 승인한다"
G.REQUESTED = {**G.REQUESTED, "cohort": "EXTPE_DEV_ALL_ED_CTPA_VISITS",
              "datasets": G.REQUESTED["datasets"] + ["MIMIC-IV 3.1 hosp poe·poe_detail (영상 주문 식별)", "MIMIC-IV 3.1 hosp patients (나이·성별 — eGFR 계산)",
                                                     "MIMIC-IV-ED 2.2 diagnosis (이전 방문 만성질환 정의)"]}
RUNNERS = ("audit_07a",)


def code_files() -> list[str]:
    code = ("import sys,json,os;sys.path.insert(0,%r);os.environ['MEDMAP_UNITTEST_NEVER_REALDATA']='1';"
            "import audit_07a, governance_07, run_07, lib_07, public_07; import run_04r1_v5 as V5; V5.V4.CtxV4();"
            "import src.extract_v3, src.merge_v3, src.availability_v3, src.loader_real, src.loader_real_v3, src.build, src.context_cc, src.lab_concepts_v3, run_dev_pilot;"
            "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m,'__file__',None)})))") % str(HERE)
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=900, cwd=str(HERE))
    if out.returncode:
        raise G.Refused(f"C07 코드 목록 측정 실패 rc={out.returncode}")
    root = G.EXP.resolve()
    files = [Path(f).resolve() for f in json.loads(out.stdout.strip().splitlines()[-1])]
    return sorted(str(f.relative_to(root)) for f in files if root in f.parents and f.suffix == ".py" and "__pycache__" not in f.parts)


G.code_files = code_files
G.SAFETY_TESTS = ["test_07.py"]


def run_safety_tests() -> dict:
    env = dict(os.environ, MEDMAP_UNITTEST_NEVER_REALDATA="1")
    res = {}
    for d, t in ((HERE, "test_07.py"), (S3, "test_governance_v5.py")):
        r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", t], capture_output=True, text=True, timeout=3000, cwd=str(d), env=env)
        res[f"{d.name}/{t}"] = {"returncode": r.returncode, "summary": r.stderr.strip().splitlines()[-3:]}
    ok = all(v["returncode"] == 0 and any(x.startswith("OK") for x in v["summary"]) for v in res.values())
    from datetime import datetime, timezone
    d = {"ran_at": datetime.now(timezone.utc).isoformat(), "tests": res, "passed": ok, "frozen_sha256": G.sha(G.FROZEN) if G.FROZEN.is_file() else None}
    G.SAFETY.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


G.run_safety_tests = run_safety_tests

if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--freeze"]:
        d = G.freeze()
        print(json.dumps({"code": len(d["code"]), "knowledge": len(d["knowledge"]), "frozen_sha256": G.sha(G.FROZEN)}))
    elif a == ["--safety-tests"]:
        print(json.dumps(run_safety_tests(), ensure_ascii=False)[:1500])
    elif len(a) == 2 and a[0] == "--check":
        try:
            G.gate_v5(a[1], True, Path.home() / "medmap_exp_do07_sealed", approval=G.APPROVAL, isolated_output=True)   # 기본 인자는 v5 경로에 묶여 있어 명시
            print("GATE_PASS (판정만, 출력 격리는 실행기가 실제로 다시 검증)")
        except G.Refused as e:
            print(f"GATE_BLOCKED {e}")
            sys.exit(2)
    else:
        print("사용: --freeze | --safety-tests | --check RUN_ID")
        sys.exit(1)
