"""PHASE A 고정 파일 작성(코드·지식·설정 SHA256 + 지식 내용 해시)."""
import hashlib, json, sys
from pathlib import Path
FIX = Path(__file__).resolve().parent
E = FIX.parent
G = [("exp_do04b_fix", p) for p in ("md04bfix/*.py", "_paths.py", "tests/*.py", "evaluation/*.py", "repro/*.py")] + \
    [("exp_do04b_optimization", p) for p in ("md04b/*.py", "phase_a/*.py")] + \
    [("exp_do04_patient_kg_reasoning", p) for p in ("md04/*.py", "part_a/*.py", "part_a/*.json", "governance/*.py")] + \
    [("exp_do04a_knowledge_extension", p) for p in ("md04a/*.py", "knowledge/**/*.yaml", "knowledge/**/*.json")] + \
    [("exp_do03a_r1", p) for p in ("r1/*.py", "run_r1.py", "knowledge/*.json")] + \
    [("exp_do04_r1", p) for p in ("run_04r1.py", "PREREG_04R1.md", "tests/*.py")]
files = {str(f.relative_to(E)): hashlib.sha256(f.read_bytes()).hexdigest() for d, p in G for f in sorted((E / d).glob(p))}
sys.path.insert(0, str(E / "exp_do04_r1"))
sys.path.insert(0, str(FIX))
import _paths  # noqa: E402,F401
import _common  # noqa: E402,F401
import run_04r1 as R  # noqa: E402
cx = R.Ctx()
doc = {"version": "04B-FIX@2026-11-25-v2", "engine": "04B-B6s", "knowledge": {k: s.content_hash for k, (_, s) in cx.K.items()}, "files": files}
(FIX / "BASELINE_FROZEN_FIX.json").write_text(json.dumps(doc, indent=1, sort_keys=True))
print(len(files), doc["knowledge"], R.freeze_diff())
