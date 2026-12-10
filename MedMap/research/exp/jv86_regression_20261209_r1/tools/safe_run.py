"""BASE-19 제한 자료 안전 실행기(2026-12-04, 노출 사고 재발 방지).
사용: python tools/safe_run.py <작업이름> -- <python 스크립트> [인자…]
- 대상 스크립트의 표준출력·표준오류 전체를 local_protected/logs/<작업이름>.log 에만 저장(세션에서 이 로그를 읽지 않는다).
- 화면(세션)에는 종료 코드, 소요 시간, 예외 '종류 이름'(메시지 제외), 로그 줄 수만 출력.
- 결과는 각 스크립트가 outputs/*.json 집계로 남기고, 세션은 tools/safe_view.py 로 숫자·허용 키만 본다."""
import re, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
name = re.sub(r"[^A-Za-z0-9_.-]", "_", sys.argv[1]); cmd = sys.argv[sys.argv.index("--") + 1:]
log = HERE / "local_protected" / "logs" / f"{name}.log"; log.parent.mkdir(parents=True, exist_ok=True)
t0 = time.time()
with open(log, "w") as f:
    rc = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT)
txt = log.read_text(errors="replace").splitlines()
exc = [m.group(1) for l in txt[-30:] if (m := re.match(r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Interrupt|Exit))\b", l))]
print(f"[safe_run] {name} rc={rc} sec={time.time()-t0:.0f} log_lines={len(txt)} exception_type={exc[-1] if exc else None}")
sys.exit(rc)
