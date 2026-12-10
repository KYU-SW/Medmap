"""BASE-07B-2 격리 실행기. 사용: ~/ai_env/bin/python -I launch_b07b2.py <RUN_ID> [METHODS...]  (기본 A B2 C D E)

1. 샌드박스 ~/medmap_b07b2_sandbox/<RUN>/input/inputs.csv = 허용 입력 사본(링크 아님, 해시·링크 수 확인). 보호 키·허용 키 목록은 확보 manifest 에서.
2. PREFREEZE.json(추론 전): 코드(이 폴더 + import 되는 BASE-02~07B 모듈 + 지식 yaml) · pyAKI 패키지 · 의존성 버전(두 환경) · 설정(PREREG 해시·방법 목록·평가 조건) · 입력 해시.
3. 방법마다 `unshare -Urm` 네임스페이스에서 숨김 경로(원자료·정답·/mnt/c·대화 기록·봉인·이전 출력) 위에 tmpfs 를 덮고 infer_method_b07b2 실행(방법별 독립 프로세스).
4. 끝난 뒤 코드 해시 재검사 + 방법별 runrecord·예측 해시 → PREDFREEZE.json(이 뒤에만 채점 가능)."""
from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07b2spaths as P  # noqa: E402

METHODS = ("A", "B2", "C", "D", "E", "D2")
PREREG = P.HERE / "PREREG_B07B2_AKI.md"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_files():
    """방법 5종을 합성 입력으로 끝까지 실행하는 탐침(infer_method --probe)이 실제로 연 파일 전부 — exp 밖(TRACK B 읽기 전용 모듈 등) 포함.
    파이썬 표준·site-packages 는 버전으로 고정(dep_versions). RUN_B07B2_AKI_01 결함: exp 아래 import 모듈만 동결·허용 → TRACK B lab_results 차단."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = subprocess.run([sys.executable, "-I", "-B", "-W", "ignore", str(P.HERE / "infer_method_b07b2.py"), "--probe", td], capture_output=True, text=True, timeout=1800,
                             cwd=str(P.HERE))
    if out.returncode:
        raise SystemExit("PROBE_FAILED " + out.stderr[-400:])
    opened = json.loads(out.stdout.strip().splitlines()[-1])
    skip = tuple(str(Path(x).resolve()) for x in (sys.prefix, sys.base_prefix, P.ENV / "venv_pyaki", "/usr", "/proc", "/dev", "/sys", "/etc", "/tmp"))
    fs = {f for f in opened if Path(f).is_file() and not f.startswith(skip) and "__pycache__" not in f}
    for f in opened:                                                     # 캐시(.pyc)만 열린 모듈 → 원본 .py 로 대응(RUN_B07B2_AKI_03 결함: TRACK B lab_results 원본 누락)
        q = Path(f)
        if "__pycache__" in q.parts and not f.startswith(skip):
            src = q.parent.parent / (q.name.split(".")[0] + ".py")
            if src.is_file():
                fs.add(str(src.resolve()))
    fs |= {str(f.resolve()) for f in P.HERE.glob("*.py")}
    fs |= {str(f.resolve()) for f in (P.ENV / "pyaki_pkg" / "pyaki").glob("*.py")}
    return sorted(fs)


def dep_versions():
    q = "import json,importlib.metadata as m;print(json.dumps({p:m.version(p) for p in %r if __import__('importlib.util').util.find_spec(p.replace('-','_').lower() if p!='PyYAML' else 'yaml')}))"
    a = subprocess.run([sys.executable, "-I", "-c", q % ["pandas", "numpy", "PyYAML", "scipy"]], capture_output=True, text=True).stdout.strip()
    b = subprocess.run([str(P.ENV / "venv_pyaki" / "bin" / "python"), "-I", "-c", q % ["pandas", "numpy", "scipy"]], capture_output=True, text=True).stdout.strip()
    return {"ai_env": json.loads(a or "{}"), "venv_pyaki": json.loads(b or "{}"), "python": sys.version.split()[0]}


def hide_list():
    hs = [str(p) for p in P.HIDE if p.exists()]
    hs += [str(p) for p in Path.home().glob("medmap_*sealed*") if p.is_dir()]
    return sorted(set(hs))


def prepare(run: str, methods) -> Path:
    man = json.loads((P.DATA2 / "acquire_manifest.json").read_text())
    sb = P.SANDBOX / run
    (sb / "input").mkdir(parents=True, exist_ok=False)
    (sb / "out").mkdir()
    src = P.INPUTS / "inputs.csv"
    if sha(src) != man["outputs"]["inputs/inputs.csv"]:
        raise SystemExit("INPUT_HASH_MISMATCH_AT_SOURCE")
    shutil.copyfile(src, sb / "input" / "inputs.csv")
    import csv
    import acquire_b07b2 as AQ
    keys = sorted({r["case_key"] for r in csv.DictReader(open(src))})
    km = list(csv.DictReader(open(P.LABELS / "key_map.csv")))
    import gzip
    with gzip.open(P.DEMO_ICU, "rt") as f:
        icu = {int(r["stay_id"]): r["subject_id"] for r in csv.DictReader(f)}
    import pandas as pd
    all_stays = sorted(pd.read_excel(P.RAW_XLSX, usecols=["stay_id"])["stay_id"].unique())     # 확보 측(추론 밖)에서만 원본 접근 — 보호 키 계산
    protected = sorted(AQ.case_key(int(s)) for s in all_stays if AQ.renal07_holdout(icu[int(s)]))
    if set(protected) & set(keys) or len(km) != len(keys):
        raise SystemExit("PROTECTED_OR_KEYMAP_MISMATCH")
    files = code_files()
    pre = {"run": run, "created_utc": datetime.now(timezone.utc).isoformat(), "methods": list(methods),
           "input_sha256": sha(sb / "input" / "inputs.csv"), "allowed_case_keys": keys, "protected_case_keys": protected,
           "code_sha256": {f: sha(f) for f in files}, "dependencies": dep_versions(), "prereg_sha256": sha(PREREG),
           "eval_conditions": {"references": ["R1 human_*", "R2 vote→human(=machine)"], "unit": "시간(군집=체류)", "ci": "체류 군집 붓스트랩 2000 seed 20261130",
                               "denominators": ["방법별 전체", "공통 평가 가능 시점"], "metrics": "PREREG_B07B2_AKI.md §6"},
           "sys_path_prefix": [str(P.HERE), str(P.B07B), str(P.EXP / "base07a_real_eval")],
           "allowed_read_roots": sorted({sys.prefix, sys.base_prefix, "/usr", "/etc", "/proc", "/dev", "/sys", "/tmp", str(P.EXP), str(P.ENV),
                                         str(Path(sys.executable).resolve().parent.parent)} | {str(Path(f).parent) for f in files}),
           "code_env_roots": [str(P.EXP), str(P.ENV), sys.prefix, sys.base_prefix, "/usr", "/etc", "/proc", "/dev", "/sys"],
           "hidden_paths": hide_list()}
    (sb / "PREFREEZE.json").write_text(json.dumps(pre, ensure_ascii=False, indent=1))
    return sb


def run_method(sb: Path, m: str) -> int:
    pre = json.loads((sb / "PREFREEZE.json").read_text())
    mounts = " && ".join(f"mount -t tmpfs tmpfs {shlex.quote(h)}" for h in pre["hidden_paths"])
    cmd = f"{mounts} && exec {shlex.quote(sys.executable)} -I -B -W ignore {shlex.quote(str(P.HERE / 'infer_method_b07b2.py'))} {m} {shlex.quote(str(sb))}"
    log = open(sb / f"log_{m}.txt", "w")
    return subprocess.run(["unshare", "-Urm", "bash", "-c", cmd], stdout=log, stderr=subprocess.STDOUT).returncode


def finalize(sb: Path) -> dict:
    pre = json.loads((sb / "PREFREEZE.json").read_text())
    now = {f: sha(f) for f in pre["code_sha256"]}
    changed = sorted(f for f in now if now[f] != pre["code_sha256"][f])
    recs = {}
    for m in pre["methods"]:
        rf = sb / "out" / f"runrecord_{m}.json"
        if rf.exists():
            r = json.loads(rf.read_text())
            recs[m] = {"runrecord_sha256": sha(rf), "prediction_sha256_now": sha(sb / "out" / f"pred_{m}.csv"), "prediction_sha256_recorded": r["prediction_sha256"],
                       "nonce": r["nonce"], "code_changed_during_run": r["code_changed_during_run"], "opens_blocked": r["opens_blocked"]}
    pf = {"prefreeze_sha256": sha(sb / "PREFREEZE.json"), "finalized_utc": datetime.now(timezone.utc).isoformat(), "code_changed_after_prefreeze": changed, "methods": recs}
    (sb / "PREDFREEZE.json").write_text(json.dumps(pf, ensure_ascii=False, indent=1))
    return pf


if __name__ == "__main__":
    run = sys.argv[1]
    ms = sys.argv[2:] or list(METHODS)
    sb = prepare(run, ms)
    rcs = {m: run_method(sb, m) for m in ms}
    pf = finalize(sb)
    print("LAUNCH_DONE", run, rcs, "code_changed", len(pf["code_changed_after_prefreeze"]))
